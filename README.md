# Zona Segura — Mapa coroplético de delitos en México

## Objetivo del proyecto

**Zona Segura** es una aplicación web que permite **explorar visualmente la incidencia delictiva en México** a través de dos mapas coropléticos interactivos: uno a nivel nacional (las 32 entidades federativas) y otro centrado en los 113 municipios del estado de Michoacán. El usuario puede seleccionar el tipo de delito y el periodo mensual de interés, observar la distribución geográfica del fenómeno, y consultar el desglose detallado por estado o municipio mediante click directo sobre el mapa.

El objetivo académico es **demostrar el ciclo completo de un sistema de información geográfica desplegado en la nube**: descarga y limpieza de datos abiertos, persistencia en una base de datos relacional, exposición de los datos mediante una API HTTP, y visualización interactiva del lado del cliente. Todo el sistema se ejecuta sobre una sola instancia EC2 de AWS, configurada manualmente por el equipo, con datos provenientes del **Observatorio Nacional Ciudadano (ONC)**.

**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Equipo TecniEnes:**
- Humberto Medina Verduzco — Líder de Tecnología (infraestructura, despliegue)
- Pablo Adolfo Mijangos Pimienta — Developer (modelos, vistas, frontend)
- Roman Yair Ortega Mendoza — Tester (validación de datos, regresión, QA)

**Demo en vivo:**
- Nacional: <http://3.134.138.142:6285/michoacan/nacional/>
- Michoacán: <http://3.134.138.142:6285/michoacan/>

---

## Tabla de contenido

1. [Workflow completo](#workflow-completo)
2. [Arquitectura desplegada en AWS](#arquitectura-desplegada-en-aws)
3. [Cómo funciona cada pieza de la arquitectura](#cómo-funciona-cada-pieza-de-la-arquitectura)
4. [Workflow A — Ingesta de datos (ONC → Postgres)](#workflow-a--ingesta-de-datos-onc--postgres)
5. [Workflow B — Despliegue (local → EC2)](#workflow-b--despliegue-local--ec2)
6. [Workflow C — Request HTTP (navegador → mapa pintado)](#workflow-c--request-http-navegador--mapa-pintado)
7. [Workflow D — Interacción del usuario](#workflow-d--interacción-del-usuario)
8. [Modelo de datos en profundidad](#modelo-de-datos-en-profundidad)
9. [Cómo Django y los templates trabajan juntos](#cómo-django-y-los-templates-trabajan-juntos)
10. [Decisiones técnicas](#decisiones-técnicas)
11. [Estructura del repositorio](#estructura-del-repositorio)
12. [Stack tecnológico](#stack-tecnológico)
13. [Quick reference](#quick-reference)
14. [Mapa mental final](#mapa-mental-final)

---

## Workflow completo

El proyecto está organizado en **cuatro flujos de trabajo** que conviven en la misma EC2. Cada flujo resuelve una etapa del ciclo de vida del sistema. Entender cómo se conectan equivale a entender el sistema completo.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│   ONC (delitosmexico.onc.org.mx)                                            │
│        │                                                                    │
│        │  (A) INGESTA: descarga de 28 CSVs mensuales                        │
│        ▼                                                                    │
│   data/onc-YYYY-MM.csv (28 archivos, ~1.19M filas en total)                 │
│        │                                                                    │
│        │  limpiar_csv  →  importar_csv (streaming, idempotente)             │
│        ▼                                                                    │
│   ┌──────────────────────────────────────────────────────────────┐          │
│   │  POSTGRESQL 16 en EC2                                        │          │
│   │  4 tablas: entidad / municipio / delito / registrodelito     │◀────┐    │
│   └──────────────────────────────────────────────────────────────┘     │    │
│                                                                        │    │
│   git push (rama v2-michoacan)                                         │    │
│        │                                                               │    │
│        │  (B) DESPLIEGUE: git pull en la EC2, migrate, collectstatic   │    │
│        ▼                                                               │    │
│   tmux session "zona-segura"  →  gunicorn (2 workers)  →  Django ─────┘    │
│        │                                                                    │
│        ▼                                                                    │
│   Usuario abre http://3.134.138.142:6285/michoacan/nacional/                │
│        │                                                                    │
│        │  (C) REQUEST: HTML + 3 fetches JSON paralelos + GeoJSON            │
│        ▼                                                                    │
│   Mapa pintado en el navegador (Leaflet + tiles CARTO)                      │
│        │                                                                    │
│        │  (D) INTERACCIÓN: click sobre estado o municipio                   │
│        ▼                                                                    │
│   Panel lateral con desglose por delito (fetch a /api/totales/)             │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

Los cuatro flujos se ejecutan en momentos diferentes:
- **Workflow A** se ejecuta una vez al desplegar, y cada vez que el ONC publica nuevos meses.
- **Workflow B** se ejecuta cada vez que hay cambios de código que llegan a producción.
- **Workflow C** se ejecuta cada vez que un usuario abre la aplicación en su navegador.
- **Workflow D** se ejecuta cada vez que un usuario interactúa con el mapa o los selectores.

---

## Arquitectura desplegada en AWS

Todo el sistema se ejecuta dentro de **una sola instancia EC2** del tipo `t3.micro` (1 vCPU, 1 GB de RAM) con sistema operativo Amazon Linux 2023. La instancia tiene asignada una **Elastic IP fija** (`3.134.138.142`) que sobrevive a reinicios, y un **Security Group** que abre únicamente los puertos TCP 22 (acceso SSH para administración) y 6285 (puerto en el que escucha gunicorn). El puerto 5432 de PostgreSQL **no está abierto al exterior**: la base de datos solo es accesible desde dentro de la misma máquina mediante la interfaz de loopback (`127.0.0.1`).

Dentro de la instancia conviven tres procesos principales (gunicorn, Django y PostgreSQL) más una capa de soporte (WhiteNoise dentro de Django, tmux fuera de él). La elección de mantener todos los procesos en la misma máquina reduce la latencia de las consultas (no hay red entre la aplicación y la base de datos) y simplifica la operación al precio de no tener alta disponibilidad — un trade-off correcto para el alcance del proyecto.

```
                                                INTERNET
                                                   │
                                                   │  HTTP :6285
                                                   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  EC2 Amazon Linux 2023  (3.134.138.142, t3.micro, 1 GB RAM)              │
│  Elastic IP fija | SG: TCP 22 + 6285 abiertos                            │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  Sesión TMUX "zona-segura" (sobrevive al logout por linger)     │   │
│   │                                                                 │   │
│   │   GUNICORN (master + 2 workers)                                 │   │
│   │              │                                                  │   │
│   │              ▼                                                  │   │
│   │   DJANGO 5.2                                                    │   │
│   │     ├─ testing/         (proyecto: settings, urls, wsgi)        │   │
│   │     └─ michoacan/       (app: models, views, urls, templates)   │   │
│   │              │                                                  │   │
│   │              ├──▶ WhiteNoise (sirve /static/ sin nginx)         │   │
│   │              │                                                  │   │
│   │              ▼ TCP 127.0.0.1:5432                               │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  POSTGRESQL 16 (servicio systemd)                               │   │
│   │  DB: zona_segura   |   Auth: scram-sha-256 (loopback only)      │   │
│   │  ─────────────────────────────────────────────────────────      │   │
│   │  ├─ michoacan_entidad         (32 filas)                        │   │
│   │  ├─ michoacan_municipio       (~2,457 filas)                    │   │
│   │  ├─ michoacan_delito          (17 filas)                        │   │
│   │  └─ michoacan_registrodelito  (~1,169,532 filas)                │   │
│   │     idx: (periodo, delito_id)                                   │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Cómo funciona cada pieza de la arquitectura

A continuación se explica, con fragmentos de código reales del proyecto, qué hace cada componente y cómo se conecta con los demás.

### Gunicorn — el servidor de aplicación

Gunicorn es un servidor WSGI escrito en Python. Su trabajo es **aceptar conexiones HTTP en un puerto, mantener varios procesos worker en paralelo, y entregar cada request al código Django** para que lo procese. En la EC2 se lanza con dos workers (regla aproximada `(2 × CPU) + 1` en una máquina de 1 CPU):

```bash
gunicorn testing.wsgi:application \
    --bind 0.0.0.0:6285 \
    --workers 2 \
    --access-logfile /home/ec2-user/gunicorn-access.log \
    --error-logfile  /home/ec2-user/gunicorn-error.log
```

El argumento `testing.wsgi:application` le dice a gunicorn dónde encontrar la aplicación Django: dentro del archivo `testing/wsgi.py` hay una variable llamada `application` que Django expone como punto de entrada estándar WSGI. Con dos workers, hasta dos requests se atienden en paralelo; los demás esperan brevemente en cola.

### Django — el framework de aplicación

Django enruta cada URL a una **función vista** en Python. La configuración del enrutamiento vive en dos archivos: `testing/urls.py` (el mapa global) y `michoacan/urls.py` (el mapa específico de la app):

```python
# testing/urls.py
urlpatterns = [
    path("admin/",     admin.site.urls),
    path("michoacan/", include("michoacan.urls")),
]

# michoacan/urls.py
app_name = "michoacan"
urlpatterns = [
    path("",                       views.vista_mapa,         name="mapa"),
    path("nacional/",              views.vista_nacional,     name="nacional"),
    path("api/delitos/",           views.api_delitos,        name="api_delitos"),
    path("api/periodos/",          views.api_periodos,       name="api_periodos"),
    path("api/totales/",           views.api_totales,        name="api_totales"),
    path("api/registros/<int:id_delito>/",
         views.api_registros_delito, name="api_registros"),
    ...
]
```

Cada vista es una función que recibe un `request` y devuelve un `response`. Para endpoints JSON, la vista consulta la base de datos mediante el ORM de Django y devuelve un `JsonResponse`:

```python
# michoacan/views.py
def api_delitos(request):
    datos = list(
        Delito.objects.values("id_delito", "nombre", "es_total_agregado")
                      .order_by("nombre")
    )
    return JsonResponse({"delitos": datos})
```

### PostgreSQL — el motor de base de datos

PostgreSQL guarda los datos en disco y los entrega a Django cuando los pide. La comunicación se hace mediante TCP a `127.0.0.1:5432` con autenticación `scram-sha-256`. Django no escribe SQL manualmente: traduce expresiones Python a SQL mediante su ORM. Por ejemplo:

```python
# Código Python (Django ORM):
RegistroDelito.objects.filter(periodo="2026-04", delito__id_delito=1100)
```

Se traduce internamente a:

```sql
SELECT * FROM michoacan_registrodelito r
JOIN michoacan_delito d ON r.delito_id = d.id
WHERE r.periodo = '2026-04' AND d.id_delito = 1100;
```

El driver `psycopg2-binary` es quien lleva el SQL hasta Postgres y devuelve las filas, que Django convierte en objetos Python.

### WhiteNoise — servidor de archivos estáticos

Cuando `DEBUG=False`, Django se niega a servir archivos estáticos por seguridad. **WhiteNoise** es un middleware que se inserta en la cadena de Django y atiende cualquier request que comience con `/static/` directamente desde el disco:

```python
# testing/settings.py
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # ◀── justo después de Security
    "django.contrib.sessions.middleware.SessionMiddleware",
    ...
]
```

Esto evita la necesidad de instalar y configurar nginx solo para servir CSS, JS y GeoJSON.

### tmux + linger — persistencia del proceso

Por defecto, cuando se cierra una sesión SSH, los procesos lanzados desde ella mueren. Para mantener gunicorn corriendo después del logout se usan dos mecanismos combinados:

```bash
# Una sola vez por usuario:
sudo loginctl enable-linger ec2-user

# Cada vez que se reinicia gunicorn:
tmux new-session -d -s zona-segura "/home/ec2-user/run-gunicorn.sh"
```

`loginctl enable-linger` autoriza a systemd a mantener procesos del usuario `ec2-user` incluso después de que cierre sesión. `tmux new-session -d` crea una sesión en segundo plano llamada `zona-segura` dentro de la cual gunicorn vive sin estar atado a la terminal SSH.

### Elastic IP — dirección pública estable

La EC2 tiene una **Elastic IP** asignada (`3.134.138.142`). Sin ella, AWS asigna una IP nueva cada vez que la instancia se reinicia, lo que obligaría a modificar `ALLOWED_HOSTS` en `settings.py` y a comunicar la nueva IP al equipo. Con Elastic IP, la dirección se mantiene fija:

```python
# testing/settings.py
ALLOWED_HOSTS = [
    "3.134.138.142",
    "ec2-3-134-138-142.us-east-2.compute.amazonaws.com",
    "127.0.0.1", "localhost",
]
```

---

## Workflow A — Ingesta de datos (ONC → Postgres)

La ingesta se ejecuta mediante tres comandos personalizados de `manage.py`, cada uno con una responsabilidad clara. Se ejecutan en orden y son idempotentes (pueden re-correrse sin causar duplicados ni inconsistencias).

```
┌──────────────────────┐
│  manage.py           │
│  descargar_csvs      │  ── header Referer obligatorio ──▶  delitosmexico.onc.org.mx
│  --desde 2024-01     │
│  --hasta 2026-04     │
└──────────┬───────────┘
           │  baja 28 archivos
           ▼
   data/onc-2024-01.csv
   data/onc-2024-02.csv
   ...                       (~3 MB cada uno)
   data/onc-2026-04.csv
           │
           ▼
┌──────────────────────┐
│  manage.py           │
│  limpiar_csv         │  repara filas malformadas (comas sin escapar),
│                      │  normaliza acentos, descarta filas inválidas
└──────────┬───────────┘
           │  sobrescribe los CSV en sitio
           ▼
┌──────────────────────┐
│  manage.py           │
│  importar_csv        │  ┐ procesa UN ARCHIVO A LA VEZ:
└──────────┬───────────┘  │   1. abre CSV
           │              │   2. DELETE FROM registrodelito WHERE periodo='YYYY-MM'
           │              │   3. bulk_create de los nuevos registros
           │              │   4. del filas; libera RAM
           ▼              ┘
   PostgreSQL ── ~1.17M filas insertadas en ~25 minutos
```

El comando `descargar_csvs` debe enviar el header `Referer: https://delitosmexico.onc.org.mx` en cada petición, de lo contrario el endpoint del ONC devuelve solo una cabecera vacía de 85 bytes. El comando `limpiar_csv` repara las filas que vienen con comas sin escapar (por ejemplo, el municipio oaxaqueño "Heroica Villa Tezoatlán..." cuyo nombre completo contiene una coma) y normaliza los acentos. El comando `importar_csv` procesa **un solo archivo a la vez** para mantener el pico de uso de RAM por debajo de 30 MB, evitando que el kernel dispare el OOM-killer en la `t3.micro`.

---

## Workflow B — Despliegue (local → EC2)

El flujo de despliegue tiene dos modalidades. La primera, **despliegue continuo**, es el caso común: actualizar el código en la EC2 cuando hay cambios nuevos. La segunda, **despliegue desde cero**, ocurre una sola vez al provisionar una instancia nueva.

### Despliegue continuo (caso común)

```
┌─────────────────────────────────┐
│  LOCAL (workstation del dev)    │
│                                 │
│   editar código                 │
│   git add / git commit          │
│   git push origin v2-michoacan  │
└────────────────┬────────────────┘
                 │
                 ▼ GitHub
                 │
                 │  ssh ec2-user@3.134.138.142
                 ▼
┌─────────────────────────────────────────────────────┐
│  EC2 (sesión SSH del Líder Tec.)                    │
│                                                     │
│   cd /home/ec2-user/Zona-Segura-                    │
│   git pull origin v2-michoacan                      │
│                                                     │
│   source venv/bin/activate                          │
│   pip install -r requirements.txt   (si cambió)     │
│   python manage.py migrate          (si hay nueva)  │
│   python manage.py collectstatic --noinput          │
│                                                     │
│   tmux kill-session -t zona-segura                  │
│   tmux new-session -d -s zona-segura \              │
│        "/home/ec2-user/run-gunicorn.sh"             │
│                                                     │
│   curl -I http://localhost:6285/michoacan/          │
└─────────────────────────────────────────────────────┘
```

### Despliegue desde cero (una sola vez por instancia)

```
1.  AWS Console
       ├─ Lanzar EC2 t3.micro (Amazon Linux 2023)
       ├─ Asignar Elastic IP → 3.134.138.142
       └─ Security Group: TCP 22 (SSH) + TCP 6285 (gunicorn)
                                          (NO abrir 5432)
2.  SSH a la EC2:
       ├─ sudo dnf install postgresql16-server python3.12 git tmux
       ├─ sudo postgresql-setup --initdb
       ├─ sudo systemctl enable --now postgresql
       │
       ├─ sudo -u postgres createuser --pwprompt zona_segura_user
       ├─ sudo -u postgres createdb -O zona_segura_user zona_segura
       │
       ├─ git clone https://github.com/TecniEnes/Zona-Segura-.git
       ├─ cd Zona-Segura- && git checkout v2-michoacan
       │
       ├─ python3 -m venv venv && source venv/bin/activate
       ├─ pip install -r requirements.txt
       │
       ├─ crear .env (DB_HOST=127.0.0.1, DB_PASSWORD, SECRET_KEY, DEBUG=False)
       ├─ python manage.py migrate
       ├─ python manage.py descargar_csvs && limpiar_csv && importar_csv
       ├─ python manage.py collectstatic --noinput
       │
       ├─ sudo loginctl enable-linger ec2-user
       └─ tmux new-session -d -s zona-segura "/home/ec2-user/run-gunicorn.sh"

3.  Navegador: http://3.134.138.142:6285/michoacan/nacional/  ✓
```

---

## Workflow C — Request HTTP (navegador → mapa pintado)

Este es el flujo más importante de comprender, ya que toca todas las capas del sistema en una sola operación del usuario. A continuación se describe paso a paso lo que ocurre cuando el navegador solicita la URL del mapa nacional.

```
USUARIO teclea:  http://3.134.138.142:6285/michoacan/nacional/
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 1 — Resolución de la URL (servidor)                                │
│                                                                          │
│  [1] El navegador resuelve la IP y abre una conexión TCP al puerto 6285  │
│  [2] Gunicorn (master) acepta la conexión y la entrega a un worker libre │
│  [3] El worker invoca a Django a través de testing/wsgi.py::application  │
│  [4] Django consulta testing/urls.py:                                    │
│         path('michoacan/', include('michoacan.urls'))  ─── MATCH         │
│  [5] Django consulta michoacan/urls.py con el resto del path:            │
│         path('nacional/', views.vista_nacional)  ─── MATCH               │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 2 — Ejecución de la vista                                          │
│                                                                          │
│  [6] Se ejecuta views.vista_nacional(request)                            │
│  [7] La vista llama _periodo_default(), que ejecuta una query al ORM:    │
│                                                                          │
│         RegistroDelito.objects                                           │
│            .order_by("-periodo").values_list("periodo", flat=True)       │
│            .first()                                                      │
│                                                                          │
│      Django traduce esto a SQL y lo envía a Postgres por psycopg2:       │
│                                                                          │
│         SELECT periodo FROM michoacan_registrodelito                     │
│         ORDER BY periodo DESC LIMIT 1;                                   │
│                                                                          │
│      Postgres devuelve "2026-04".                                        │
│                                                                          │
│  [8] La vista arma un diccionario "contexto" con esta variable y llama:  │
│         return render(request, "michoacan/nacional.html", contexto)      │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 3 — Renderizado del template                                       │
│                                                                          │
│  [9] Django carga michoacan/nacional.html y procesa sus directivas:      │
│        {% extends "base.html" %}    ── trae el layout padre              │
│        {{ periodo_inicial }}        ── se sustituye por "2026-04"        │
│        {% url 'michoacan:api_delitos' %}   ── se sustituye por           │
│                                              "/michoacan/api/delitos/"   │
│        {% static '...mapa_nacional.js' %}  ── se sustituye por           │
│                                       "/static/michoacan/js/mapa_n.js"   │
│  [10] El resultado es un HttpResponse con HTML puro (sin {{ }} ni {% %}) │
│  [11] Gunicorn lo envía al navegador con status 200                      │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 4 — Descarga de assets (cliente)                                   │
│                                                                          │
│  [12] El navegador parsea el HTML y descubre que necesita:               │
│         - CSS de Bootstrap y Leaflet (desde CDNs externos)               │
│         - CSS propio: /static/michoacan/css/mapa.css                     │
│         - JS de Leaflet (CDN)                                            │
│         - JS propio: /static/michoacan/js/mapa_nacional.js               │
│  [13] Las peticiones a /static/ las atiende WhiteNoise directamente      │
│       desde disco, sin pasar por la lógica de Django ni por la DB.       │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 5 — Bootstrap del frontend (cliente)                               │
│                                                                          │
│  [14] mapa_nacional.js arranca al disparar el evento DOMContentLoaded:   │
│         iniciarMapa();                                                   │
│         cargarInicial();                                                 │
│                                                                          │
│  [15] cargarInicial() ejecuta 3 fetches en paralelo (Promise.all):       │
│         - /static/.../geo/mexico-estados.geojson  (capa vectorial)       │
│         - /michoacan/api/delitos/                 (catálogo de delitos)  │
│         - /michoacan/api/periodos/                (catálogo de periodos) │
│                                                                          │
│  [16] Cada fetch dispara una versión reducida de las fases 1-3, pero la  │
│       respuesta es JSON en lugar de HTML. Las vistas api_delitos y       │
│       api_periodos solo consultan tablas pequeñas y devuelven JSON.      │
│                                                                          │
│  [17] Cuando los 3 fetches retornan, el JS:                              │
│         - llena el <select> de delitos (17 opciones)                     │
│         - llena el <select> de periodos (28 opciones)                    │
│         - inicializa Leaflet y le pasa el GeoJSON                        │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 6 — Pintado del mapa (cliente)                                     │
│                                                                          │
│  [18] El JS hace un último fetch con el delito y periodo iniciales:      │
│         /michoacan/api/nacional/registros/<id_delito>/?periodo=2026-04   │
│                                                                          │
│       Django responde con JSON del tipo:                                 │
│         {"registros": {"01": {carpetas: 87}, "02": {...}, ...}}          │
│                                                                          │
│  [19] El JS calcula la escala de color (5 cubetas verde → rojo) usando   │
│       cuantiles sobre los valores de "carpetas" recibidos.               │
│                                                                          │
│  [20] Para cada polígono del GeoJSON, aplica:                            │
│         layer.setStyle({ fillColor: colorDe(reg.carpetas) })             │
│                                                                          │
│       El CSS aplica  transition: fill 0.4s ease  → fade entre colores.   │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
   MAPA PINTADO + SELECTORES LISTOS PARA INTERACCIÓN
```

### La frontera cliente / servidor

| Lado | Quién corre | Qué hace |
|---|---|---|
| **Servidor** (EC2) | Gunicorn + Django + Postgres | Recibe HTTP, decide qué responder, consulta DB, devuelve HTML o JSON |
| **Cliente** (navegador) | JavaScript + Leaflet | Pinta el mapa, captura eventos, ejecuta fetches adicionales |

Una vez que el navegador tiene HTML + JS + GeoJSON, **todas las interacciones posteriores son fetches AJAX que devuelven JSON pequeño**. La página nunca se recarga. Esto reduce el ancho de banda usado y mejora la sensación de interactividad.

---

## Workflow D — Interacción del usuario

Cuando el usuario hace click sobre un polígono del mapa, o cambia el tipo de delito o el periodo en los selectores, el JavaScript captura el evento y dispara un fetch al backend.

```
USUARIO hace click en "Chihuahua"
   │
   ▼
JS captura el evento en el polígono:
   layer.on('click', () => mostrarDetalle("entidad", 8))
   │
   ▼
fetch /michoacan/api/totales/?cve_entidad=8
   │
   ├──▶ Gunicorn ──▶ views.api_totales(request)
   │                     │
   │                     │  detecta query param "cve_entidad"
   │                     │  agrega registros del ámbito entidad con un SUM
   │                     ▼
   │                Postgres:
   │                  SELECT delito_id, SUM(carpetas)
   │                  FROM michoacan_registrodelito r
   │                  JOIN michoacan_municipio m ON r.municipio_id = m.id
   │                  WHERE m.entidad_id = (entidad cve 8)
   │                  GROUP BY delito_id
   │
   ◀── JSON {ambito: {...}, totales: [{nombre, carpetas, tasa}, ...]}
   │
   ▼
JS actualiza #detalle-click con el desglose de los 17 delitos
   │
   ▼
PANEL LATERAL pintado, ordenado de mayor a menor por carpetas
```

Cuando el usuario cambia el delito o el periodo en los selectores, el JS re-pinta el mapa **sin pedir el GeoJSON nuevamente** (se guardó en caché en la fase 5). Solo hace un fetch al endpoint de registros y aplica `layer.setStyle({...})` a cada polígono. Esto, combinado con la transición CSS `transition: fill 0.4s ease`, produce un efecto de fade entre colores en lugar de un cambio abrupto.

---

## Modelo de datos en profundidad

La base de datos está normalizada en **cuatro tablas relacionadas** mediante claves foráneas. La normalización persigue tres objetivos: ahorrar espacio en disco, acelerar consultas con índices y joins, y garantizar consistencia (evitar que un mismo nombre aparezca con variantes en filas distintas).

```
   ┌──────────────────────┐
   │  ENTIDAD             │   32 filas
   │  ──────────────────  │
   │  id          PK      │   ← entero autoincremental (Django)
   │  cve_inegi   UNIQUE  │   ← 1..32, clave estándar INEGI
   │  nombre              │
   └──────────────────────┘
              ▲
              │  FK (PROTECT)
              │
   ┌──────────────────────┐
   │  MUNICIPIO           │   ~2,457 filas
   │  ──────────────────  │
   │  id           PK     │
   │  entidad_id   FK     │   ← apunta a entidad.id
   │  cve_inegi    UNIQUE │   ← 5 dígitos: 2 entidad + 3 municipio
   │  nombre              │
   └──────────────────────┘
              ▲
              │  FK (CASCADE)
              │
   ┌──────────────────────┐   ┌──────────────────────────────┐
   │  DELITO              │   │  REGISTRODELITO              │   ~1,169,532 filas
   │  ──────────────────  │   │  ───────────────────────     │
   │  id          PK      │◀──│  id              PK          │
   │  id_delito   UNIQUE  │FK │  municipio_id    FK          │
   │  nombre              │   │  delito_id       FK          │
   │  es_total_agregado   │   │  periodo  CharField(7)       │
   └──────────────────────┘   │  carpetas                    │
                              │  tasa                        │
                              │  ─────                       │
                              │  UNIQUE(municipio, delito, periodo) │
                              │  INDEX idx_reg_periodo_delito       │
                              └──────────────────────────────┘
```

### Análisis de cada tabla

**`michoacan_entidad`** representa el catálogo de las 32 entidades federativas de México. La columna `cve_inegi` es la clave oficial del INEGI (1 a 32) y se marca como `UNIQUE` para que no haya duplicados. El nombre se guarda con acentos correctos (el CSV del ONC viene sin acentos: `"Michoacan"` en lugar de `"Michoacán"`), normalizado durante la fase de limpieza.

**`michoacan_municipio`** representa los ~2,457 municipios del país, cada uno con su clave INEGI de 5 dígitos (los primeros 2 codifican la entidad, los últimos 3 el municipio dentro de esa entidad). La relación con `Entidad` se declara con `on_delete=PROTECT`: si alguien intenta borrar una entidad que tiene municipios, la operación falla con un error en lugar de borrar los municipios en cascada. Esto se eligió así porque borrar una entidad sería un error semántico, no un caso esperado.

**`michoacan_delito`** contiene 17 entradas: 16 delitos individuales (Homicidio doloso, Robo a casa habitación, Extorsión, etc.) más una entrada agregada `"Total de delitos"` marcada con el flag `es_total_agregado=True`. Este flag permite excluirla cuando se quieren mostrar solo delitos individuales (por ejemplo, en gráficas de proporción) sin perder la posibilidad de sumar todo cuando se necesita el total.

**`michoacan_registrodelito`** es la tabla de hechos: una fila por cada combinación de `(municipio, delito, periodo)` con sus métricas `carpetas` (número absoluto de carpetas de investigación abiertas) y `tasa` (carpetas por cada 100,000 habitantes). Esta es la tabla grande (~1.17 millones de filas) y la que recibe la mayoría de las consultas.

### Restricciones y constraints

```python
class RegistroDelito(models.Model):
    municipio = models.ForeignKey(Municipio, on_delete=models.CASCADE, ...)
    delito    = models.ForeignKey(Delito,    on_delete=models.CASCADE, ...)
    periodo   = models.CharField(max_length=7)
    carpetas  = models.IntegerField()
    tasa      = models.FloatField()

    class Meta:
        unique_together = ("municipio", "delito", "periodo")
        indexes = [
            models.Index(fields=["periodo", "delito"],
                         name="idx_reg_periodo_delito"),
        ]
```

El `unique_together` declara que la combinación `(municipio, delito, periodo)` debe ser única en toda la tabla. Esta restricción es la que hace posible que la importación sea **idempotente**: el comando `importar_csv` borra los registros del periodo que va a importar y luego los reinserta; si por error intentara insertar el mismo trío dos veces, Postgres lo rechazaría.

El `on_delete=CASCADE` en las dos foreign keys indica que si se borra un municipio o un delito, sus registros desaparecen automáticamente. A diferencia de Entidad → Municipio (donde se usa PROTECT), aquí el borrado en cascada es seguro porque los registros no tienen valor sin su municipio o delito de referencia.

### El índice clave

```sql
CREATE INDEX idx_reg_periodo_delito
ON michoacan_registrodelito (periodo, delito_id);
```

La consulta más frecuente del frontend (cuando el usuario cambia el delito o el periodo) tiene la forma:

```sql
SELECT * FROM michoacan_registrodelito
WHERE periodo = '2026-04' AND delito_id = 5;
```

Sin índice, Postgres debe recorrer las ~1.17 millones de filas una por una. Con el índice compuesto sobre `(periodo, delito_id)`, Postgres construye un árbol B que le permite saltar directamente a las filas relevantes. **El tiempo de la query baja de ~150 ms a menos de 50 ms.** Es la diferencia entre un mapa que se siente lento y uno que se siente instantáneo.

### Por qué `periodo` es `CharField` y no `DateField`

Los periodos siempre tienen el formato `YYYY-MM` (por ejemplo `"2026-04"`). Guardarlos como string es más simple, ocupa menos espacio (7 bytes vs. 4 bytes pero con overhead de tipo) y permite comparaciones lexicográficas que funcionan igual que cronológicas (`"2024-12" < "2025-01"`). El proyecto no necesita aritmética de fechas (sumar días, restar meses), así que la simplicidad gana.

### Idempotencia: re-correr `importar_csv` sin riesgo

```python
for entrada in archivos:
    with entrada.open() as f:
        filas = list(csv.DictReader(f))
    periodo = filas[0]["periodo"]
    with transaction.atomic():
        RegistroDelito.objects.filter(periodo=periodo).delete()
        RegistroDelito.objects.bulk_create(registros_nuevos, batch_size=1000)
    del filas, registros_nuevos
```

Para cada periodo, el comando primero borra los registros existentes y luego inserta los nuevos dentro de una transacción atómica. Si la operación falla a la mitad, el `ROLLBACK` deja la tabla como estaba antes. Si la operación termina, el periodo queda actualizado. Como cada periodo se procesa independientemente, **fallar en un mes no compromete los anteriores ya importados**, y reintentarlo no duplica nada.

---

## Cómo Django y los templates trabajan juntos

Una de las características más útiles de Django para este proyecto es su **motor de templates**, que permite separar la lógica (en `views.py`) de la presentación (en archivos `.html` con sintaxis declarativa). Esta sección explica el mecanismo.

### El template como HTML con marcadores

Un template es un archivo HTML que contiene **marcadores especiales** entre `{{ }}` (variables) y `{% %}` (directivas). Cuando Django renderiza un template, sustituye estos marcadores por valores reales antes de enviar el HTML al navegador.

```html
{# michoacan/templates/michoacan/nacional.html #}
{% extends "base.html" %}
{% load static %}

{% block content %}
  <h1>Delitos en México — nivel nacional</h1>
  <p>Periodo inicial: <strong>{{ periodo_inicial }}</strong></p>

  <div id="mapa"></div>

  <script>
    window.URL_API_DELITOS  = "{% url 'michoacan:api_delitos' %}";
    window.URL_API_PERIODOS = "{% url 'michoacan:api_periodos' %}";
  </script>
  <script src="{% static 'michoacan/js/mapa_nacional.js' %}"></script>
{% endblock %}
```

Y la vista que lo invoca:

```python
def vista_nacional(request):
    contexto = {
        "periodo_inicial": _periodo_default() or "",
        "vista_activa": "nacional",
    }
    return render(request, "michoacan/nacional.html", contexto)
```

Cuando Django procesa el template:
- `{{ periodo_inicial }}` se reemplaza por `"2026-04"` (valor que pasó la vista).
- `{% url 'michoacan:api_delitos' %}` se resuelve a `/michoacan/api/delitos/` consultando `urls.py`.
- `{% static '...' %}` se resuelve a la ruta pública del archivo estático.
- `{% extends "base.html" %}` embebe este bloque dentro del layout padre.

El navegador recibe HTML completamente expandido, sin rastro de la sintaxis de template.

### Herencia de templates

`base.html` define la estructura común (navbar, footer, links a Bootstrap) y declara **bloques** que los templates hijos pueden sobrescribir:

```html
{# templates/base.html #}
<!DOCTYPE html>
<html lang="es">
<head>
  <title>{% block title %}Zona Segura{% endblock %}</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/.../bootstrap.min.css">
</head>
<body>
  <nav>...</nav>
  <main>
    {% block content %}{% endblock %}   ← aquí se inserta el contenido del hijo
  </main>
  <footer>...</footer>
</body>
</html>
```

Esto significa que el navbar, el footer y la carga de Bootstrap están escritos **una sola vez** en `base.html`. Si en el futuro se modifica el footer, el cambio se propaga automáticamente a todas las páginas del sitio.

### Por qué este patrón ahorra trabajo

Sin templates, cada vista tendría que construir el HTML completo como string, repitiendo el navbar y el footer en cada página. Con templates:
- El HTML vive como **archivos `.html` legibles**, editables por cualquiera (incluso sin saber Python).
- La lógica vive en Python (`views.py`), donde es fácil de probar.
- Cambios visuales no requieren tocar Python; cambios de lógica no requieren tocar HTML.
- Django se encarga del escapado automático de variables para prevenir XSS (inyección de HTML malicioso a través de los datos).

---

## Decisiones técnicas

Cada decisión técnica del proyecto responde a un problema concreto del contexto: una EC2 pequeña, un equipo de tres personas, un alcance académico, y la necesidad de explicar y mantener el código sin abstracciones innecesarias.

### Django como framework

Django incluye en una sola pieza el ORM, el sistema de templates, el panel de administración (`/admin/`), el sistema de migraciones, autenticación, y el enrutamiento. Para un equipo pequeño, esto significa que con cinco dependencias de Python se cubre todo el backend. El panel `/admin/` además sirve como herramienta de QA: el Tester puede inspeccionar datos sin escribir SQL ni construir una UI específica.

### PostgreSQL en la misma EC2

PostgreSQL es un motor relacional robusto, estándar en la industria, y se instala en minutos. Mantenerlo en la misma instancia que la aplicación elimina la latencia de red entre Django y la base de datos, y evita el costo y la complejidad de un servicio gestionado como RDS. Para un proyecto académico que no requiere alta disponibilidad, este trade-off es correcto.

### Normalización en cuatro tablas

Guardar los datos en una sola tabla denormalizada implicaría repetir `"Michoacán"` unas 620,000 veces y `"Homicidio doloso"` unas 70,000 veces. La normalización en cuatro tablas ahorra aproximadamente 100 MB de disco, acelera las consultas (los joins comparan enteros, no cadenas largas), y garantiza que un nombre no aparezca con variantes en filas distintas.

### Índice compuesto `(periodo, delito_id)`

La consulta más frecuente del frontend filtra por estos dos campos. Sin índice, Postgres recorre 1.17 millones de filas. Con el índice, la query baja de ~150 ms a menos de 50 ms — diferencia perceptible cuando el usuario cambia los selectores.

### `DB_HOST=127.0.0.1` en lugar de `localhost`

PostgreSQL trae dos reglas en `pg_hba.conf`: una para conexiones por socket Unix (autenticación `peer`, que exige que el usuario UNIX coincida con el usuario Postgres), y otra para conexiones TCP loopback (autenticación `scram-sha-256` con contraseña). Usar `127.0.0.1` fuerza la segunda regla, evitando el conflicto con `peer` y permitiendo que Django (que corre como `ec2-user`) se conecte como `zona_segura_user` sin modificar la configuración por defecto de Postgres.

### WhiteNoise en lugar de nginx

Para servir archivos estáticos en producción, Django requiere un servidor externo. nginx es la opción estándar, pero implica instalarlo, configurarlo y mantenerlo. WhiteNoise es un middleware Python que cumple la misma función dentro del propio proceso de gunicorn, suficiente para el volumen de tráfico del proyecto.

### tmux con `loginctl enable-linger`

Mantener gunicorn corriendo después de cerrar la sesión SSH requiere desacoplar el proceso del entorno del usuario. Una unit de systemd sería más robusta pero requiere permisos de root y editar archivos del sistema. tmux + linger ofrece el mismo resultado con dos comandos y sin sudo en cada cambio.

### Importación en modo streaming

La versión inicial de `importar_csv` cargaba los 28 CSVs completos en memoria antes de hacer `bulk_create`, alcanzando un pico de ~500 MB de RAM. La instancia `t3.micro` tiene 1 GB de RAM total y Postgres ocupa ~300 MB, lo que disparaba el OOM-killer del kernel y mataba el proceso silenciosamente. Procesar un archivo a la vez y liberar memoria entre iteraciones baja el pico a ~30 MB.

### `delete()` + `bulk_create()` por periodo

En lugar de usar `update_or_create` fila por fila (que ejecuta una query por registro), se borra el periodo completo y se reinsertan todas las filas con `bulk_create`. Esto es aproximadamente 100 veces más rápido, mantiene la idempotencia, y el código es más simple.

### Tiles de CARTO en lugar de OpenStreetMap

OpenStreetMap requiere que las peticiones a sus tiles incluyan un header `Referer`. Cuando la página se sirve por HTTP plano (sin TLS), algunos navegadores omiten ese header, lo que provoca que OSM responda 403 y el mapa quede sin fondo. CARTO no exige ese header, por lo que funciona en ambos casos.

### Migración inicial escrita a mano

La migración `0001_initial.py` se escribió manualmente en lugar de generarla con `makemigrations`. Esto se hizo porque al diseñar el esquema la EC2 estaba apagada y `makemigrations` requiere ejecutar Django con su configuración cargada. Una migración escrita a mano es además más reproducible y queda como documentación explícita del esquema inicial.

### Elastic IP

Sin Elastic IP, AWS asigna una IP pública nueva cada vez que la instancia se reinicia. Esto obligaría a actualizar `ALLOWED_HOSTS` en `settings.py` y comunicar la nueva IP al equipo después de cada reinicio. Con Elastic IP, la dirección `3.134.138.142` se mantiene fija.

### Vanilla JavaScript sin framework

El frontend solo necesita manejar el mapa Leaflet y un par de selectores. No hay estado complejo del lado del cliente, ni componentes anidados, ni necesidad de routing. JavaScript nativo (con `fetch`, `async/await` y manipulación directa del DOM) basta y evita la sobrecarga de un build step (npm, bundler, watcher). El repositorio se mantiene en ~10 MB sin `node_modules`.

---

## Estructura del repositorio

El proyecto sigue la convención estándar de Django: un **proyecto** (`testing/`) que contiene la configuración global, y una o más **apps** (`michoacan/`) que contienen la lógica del producto. Cada archivo cumple un rol específico dentro del workflow.

```
Zona-Segura-/  (rama v2-michoacan)
│
├── manage.py                  ← Punto de entrada de Django (todos los comandos)
│
├── testing/                   ◀── PROYECTO Django (configuración global)
│   ├── settings.py            Conexión a Postgres, ALLOWED_HOSTS, middlewares
│   ├── urls.py                Mapa raíz de URLs (delega a las apps)
│   ├── wsgi.py                Punto donde gunicorn engancha a Django
│   └── asgi.py                Versión asíncrona (no se usa)
│
├── michoacan/                 ◀── APP Django (toda la lógica del producto)
│   ├── apps.py                Declaración de la app
│   ├── models.py              ── Las 4 tablas como clases (workflow A destino)
│   ├── admin.py               Registro de modelos para /admin/
│   ├── views.py               ── 2 vistas HTML + 6 APIs JSON (workflow C/D)
│   ├── urls.py                Mapa de URLs específicas de la app
│   │
│   ├── migrations/
│   │   └── 0001_initial.py    Script que crea las tablas en Postgres
│   │
│   ├── management/commands/   Comandos personalizados de manage.py
│   │   ├── descargar_csvs.py  ── Workflow A paso 1: baja CSVs del ONC
│   │   ├── limpiar_csv.py     ── Workflow A paso 2: repara filas
│   │   └── importar_csv.py    ── Workflow A paso 3: carga a Postgres
│   │
│   ├── templates/michoacan/   HTMLs que se mandan al navegador
│   │   ├── mapa.html          Página del mapa de Michoacán
│   │   └── nacional.html      Página del mapa nacional
│   │
│   └── static/michoacan/      Archivos que el navegador descarga directo
│       ├── js/mapa.js              JavaScript del mapa Michoacán (Leaflet)
│       ├── js/mapa_nacional.js     JavaScript del mapa nacional
│       ├── css/mapa.css            Estilos (transiciones, panel detalle)
│       └── geo/                    GeoJSON estados + municipios
│
├── templates/
│   └── base.html              Plantilla padre (navbar + footer + Bootstrap)
│
├── data/                      Los 28 CSVs descargados (no se sube a Git)
│
├── scripts/
│   └── run-gunicorn.sh        Script que arranca gunicorn en producción
│
├── docs/                      Documentación técnica y reportes del equipo
│   ├── guia-tecnica-flujo-completo.md     ── lectura recomendada
│   ├── resumen-ejecutivo-arquitectura.md
│   ├── reporte-final-infraestructura-db.md
│   ├── 00-arquitectura.md … 06-vista-nacional.md  ── un doc por capa
│   └── reportes-equipo/       Reporte individual de cada integrante
│
├── .env                       Credenciales reales (NO se sube a Git)
├── .env.example               Plantilla de credenciales (SÍ se sube)
├── .gitignore                 Lista de archivos que Git debe ignorar
└── requirements.txt           Las 5 librerías Python del proyecto
```

### Distinción "proyecto" vs "app"

- **Proyecto** (`testing/`): contiene la configuración global del sitio. Hay uno solo. Aquí vive `settings.py` con la conexión a la DB, la lista de apps instaladas, los middlewares y `ALLOWED_HOSTS`.
- **App** (`michoacan/`): es un módulo funcional autocontenido con sus propios modelos, vistas, URLs, templates y comandos. Un proyecto puede tener múltiples apps; este tiene una sola.

Una analogía útil: el proyecto es la "empresa" y las apps son los "departamentos". En proyectos académicos pequeños, una sola app suele bastar.

---

## Stack tecnológico

| Capa | Tecnología | Versión |
|---|---|---|
| Backend | Django | 5.2 |
| Lenguaje | Python | 3.12 |
| Base de datos | PostgreSQL | 16 |
| Servidor WSGI | gunicorn | 26 |
| Archivos estáticos | WhiteNoise | 6 |
| Frontend (mapas) | Leaflet | 1.9 |
| Frontend (UI) | Bootstrap | 5 (CDN) |
| Tiles del mapa | CARTO basemaps | — |
| Infraestructura | AWS EC2 + Elastic IP | t3.micro / AL2023 |
| Persistencia de proceso | tmux + systemd linger | — |
| Control de versiones | Git + GitHub | rama `v2-michoacan` |

**Dependencias Python:** 5 paquetes (`django`, `psycopg2-binary`, `python-dotenv`, `whitenoise`, `gunicorn`). El repositorio no usa `node_modules` ni build step.

---

## Quick reference

### URLs en producción

| URL | Tipo | Devuelve |
|---|---|---|
| `/michoacan/` | HTML | Mapa de Michoacán (113 municipios) |
| `/michoacan/nacional/` | HTML | Mapa nacional (32 entidades) |
| `/michoacan/api/entidades/` | JSON | Las 32 entidades federativas |
| `/michoacan/api/delitos/` | JSON | 17 categorías de delito |
| `/michoacan/api/periodos/` | JSON | 28 strings `YYYY-MM` |
| `/michoacan/api/totales/?cve_entidad=N` o `?cve_municipio=N` | JSON | Desglose de delitos para un ámbito |
| `/michoacan/api/registros/<id_delito>/?periodo=YYYY-MM` | JSON | Municipios de Michoacán con tasa y carpetas |
| `/michoacan/api/nacional/registros/<id_delito>/?periodo=YYYY-MM` | JSON | 32 entidades con carpetas |
| `/admin/` | HTML | Admin Django para inspección de datos |

### Quick start local

```bash
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura- && git checkout v2-michoacan

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

echo "DB_ENGINE=sqlite" > .env       # desarrollo sin Postgres

python manage.py migrate
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py runserver 0.0.0.0:6285
```

Abre <http://localhost:6285/michoacan/nacional/>.

### Fuente de datos

| Campo | Descripción |
|---|---|
| Origen | Observatorio Nacional Ciudadano — `delitosmexico.onc.org.mx` |
| Endpoint | `v1.0/export/csv?...` (requiere header `Referer`) |
| Distribución | 28 CSVs mensuales `onc-YYYY-MM.csv` |
| Periodo cargado | 2024-01 a 2026-04 |
| Total de registros | ~1,169,532 filas |
| GeoJSON municipios | [`PhantomInsights/mexico-geojson`](https://github.com/PhantomInsights/mexico-geojson) (CC-BY) |
| GeoJSON estados | [`strotgen/mexico-leaflet`](https://github.com/strotgen/mexico-leaflet) |

---

## Mapa mental final

```
                            ZONA SEGURA — Mapa de delitos en México
                                          │
              ┌───────────────────────────┼───────────────────────────┐
              │                           │                           │
        INFRAESTRUCTURA               BACKEND                      FRONTEND
              │                           │                           │
   ┌──────────┼──────────┐         ┌──────┼──────┐            ┌──────┼──────┐
   │          │          │         │      │      │            │      │      │
   EC2     PostgreSQL   tmux    Django  ORM   templates   Leaflet  fetch  GeoJSON
   │       4 tablas    linger     │      │       │           │      │       │
   │           │                  ▼      ▼       ▼           ▼      ▼       ▼
   Elastic   idx               urls   views   base.html   capa   APIs   estados/
   IP        (periodo,         │      │       mapa.html   vector JSON   municipios
   3.134.    delito_id)      8 rutas 7 APIs  nacional.html (SVG)
   138.142   bulk_create
             scram-sha-256
   │
   ├── Security Group (TCP 22, 6285)
   ├── Gunicorn (2 workers)
   ├── WhiteNoise (static files)
   └── 1,169,532 registros (28 periodos mensuales)
```

El sistema completo se reduce a tres capas que se hablan entre sí: **infraestructura** (la EC2 con sus servicios), **backend** (Django enrutando URLs a vistas que consultan la DB y renderizan templates o JSON) y **frontend** (Leaflet pintando el GeoJSON con datos de fetches asíncronos). Cada decisión técnica del proyecto se justifica por su contribución a mantener esas tres capas simples, rápidas y verificables.

---

## Información académica

**Universidad Nacional Autónoma de México (UNAM)**
Escuela Nacional de Estudios Superiores, Unidad Morelia (ENES Morelia)
Licenciatura en Tecnologías para la Información en Ciencias

**Materia:** Cómputo en la Nube
**Periodo lectivo:** Semestre 2026-2
**Equipo TecniEnes:**

| Integrante | Rol | Responsabilidades |
|---|---|---|
| Humberto Medina Verduzco | Líder de Tecnología | Provisión y configuración de la EC2, instalación de PostgreSQL, despliegue con gunicorn + tmux, gestión del repositorio. |
| Pablo Adolfo Mijangos Pimienta | Developer | Modelos de datos, vistas, APIs JSON, templates HTML, frontend con Leaflet, comandos de management. |
| Roman Yair Ortega Mendoza | Tester | Validación del CSV fuente, plan de pruebas de regresión, verificación visual del mapa, hallazgos sobre el endpoint del ONC. |

**Repositorio:** <https://github.com/TecniEnes/Zona-Segura->
**Rama activa:** `v2-michoacan`
**Demo en producción:** <http://3.134.138.142:6285/michoacan/nacional/>

---

> *Este proyecto es un trabajo académico desarrollado con fines educativos en el marco de la materia Cómputo en la Nube. Los datos utilizados provienen del Observatorio Nacional Ciudadano (ONC) y se emplean exclusivamente con propósitos didácticos y de visualización. Los autores no se hacen responsables del uso interpretativo de los datos fuera del contexto académico.*
