# Zona Segura — Mapa de delitos en México

## ¿De qué trata este proyecto?

Zona Segura es una **aplicación web que pinta un mapa de México** con datos de delitos. La idea es sencilla: el usuario abre el navegador, elige un tipo de delito y un mes, y el mapa se colorea según qué tan altos son los números en cada estado o municipio. Si hace click sobre un estado, aparece un panel lateral con el desglose completo.

Hay dos mapas dentro de la aplicación:

- Un **mapa nacional** que muestra las 32 entidades federativas de México.
- Un **mapa de Michoacán** que baja al detalle de los 113 municipios del estado.

Los datos provienen del **Observatorio Nacional Ciudadano (ONC)**, que publica mensualmente estadísticas oficiales de carpetas de investigación abiertas en el país. El proyecto descarga esos datos, los limpia, los guarda en una base de datos PostgreSQL, y los expone mediante una API que el navegador consume para pintar el mapa.

Todo el sistema corre en una sola instancia de AWS EC2. El objetivo académico es **mostrar el ciclo completo de un servicio en la nube**: descarga de datos abiertos, procesamiento, persistencia, exposición vía HTTP, y visualización interactiva.

---

**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Equipo TecniEnes:**
- Humberto Medina Verduzco — Líder de Tecnología (infraestructura y despliegue)
- Pablo Adolfo Mijangos Pimienta — Developer (modelos, vistas, frontend)
- Roman Yair Ortega Mendoza — Tester (validación de datos y QA)

**Demo en vivo:**
- Mapa nacional: <http://3.134.138.142:6285/michoacan/nacional/>
- Mapa de Michoacán: <http://3.134.138.142:6285/michoacan/>

---

## Tabla de contenido

1. [El sistema en una imagen](#el-sistema-en-una-imagen)
2. [Cómo está montado en AWS](#cómo-está-montado-en-aws)
3. [Las piezas que viven dentro de la EC2](#las-piezas-que-viven-dentro-de-la-ec2)
4. [Los cuatro flujos del proyecto](#los-cuatro-flujos-del-proyecto)
5. [Flujo A — Cómo entran los datos](#flujo-a--cómo-entran-los-datos)
6. [Flujo B — Cómo se actualiza el servidor](#flujo-b--cómo-se-actualiza-el-servidor)
7. [Flujo C — Lo que pasa cuando alguien abre el mapa](#flujo-c--lo-que-pasa-cuando-alguien-abre-el-mapa)
8. [Flujo D — Lo que pasa cuando alguien hace click](#flujo-d--lo-que-pasa-cuando-alguien-hace-click)
9. [Cómo guardamos los datos](#cómo-guardamos-los-datos)
10. [Django y los templates](#django-y-los-templates)
11. [Por qué tomamos cada decisión](#por-qué-tomamos-cada-decisión)
12. [Cómo está organizado el código](#cómo-está-organizado-el-código)
13. [Stack y versiones](#stack-y-versiones)
14. [Cómo correrlo en tu propia computadora](#cómo-correrlo-en-tu-propia-computadora)
15. [Mapa mental final](#mapa-mental-final)
16. [Licencia](#licencia)

---

## El sistema en una imagen

El proyecto tiene **cuatro flujos** que ocurren en momentos diferentes. La gráfica de abajo los muestra a todos juntos para tener la vista general:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│   ONC (delitosmexico.onc.org.mx)                                            │
│        │                                                                    │
│        │  (A) Descarga de 28 archivos CSV                                   │
│        ▼                                                                    │
│   data/onc-YYYY-MM.csv   (un archivo por mes, 28 en total)                  │
│        │                                                                    │
│        │  Limpieza y carga a la base de datos                               │
│        ▼                                                                    │
│   ┌──────────────────────────────────────────────────────────────┐          │
│   │  PostgreSQL dentro de la EC2                                 │          │
│   │  4 tablas: entidad, municipio, delito, registrodelito        │◀────┐    │
│   └──────────────────────────────────────────────────────────────┘     │    │
│                                                                        │    │
│   git push (desde la laptop del equipo)                                │    │
│        │                                                               │    │
│        │  (B) git pull en la EC2 y reinicio del servidor               │    │
│        ▼                                                               │    │
│   tmux session "zona-segura"  →  gunicorn  →  Django ─────────────────┘    │
│        │                                                                    │
│        ▼                                                                    │
│   El usuario abre la URL en su navegador                                    │
│        │                                                                    │
│        │  (C) Llega el HTML, después el CSS, JS y datos en JSON             │
│        ▼                                                                    │
│   Mapa pintado y listo (Leaflet con tiles de CARTO)                         │
│        │                                                                    │
│        │  (D) Usuario hace click o cambia de delito/mes                     │
│        ▼                                                                    │
│   Panel lateral con el desglose o recoloreo del mapa                        │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

Cada flujo se ejecuta en un momento distinto:

- **Flujo A (Ingesta):** se corre cuando hay datos nuevos que cargar.
- **Flujo B (Despliegue):** se corre cuando hay cambios de código que publicar.
- **Flujo C (Request):** se ejecuta cada vez que alguien abre la página.
- **Flujo D (Interacción):** se ejecuta cada vez que el usuario hace algo en el mapa.

---

## Cómo está montado en AWS

Todo el sistema vive dentro de **una sola máquina virtual de AWS**. Es una instancia EC2 del tipo `t3.micro`, con 1 vCPU y 1 GB de RAM. El sistema operativo es Amazon Linux 2023. La instancia tiene una **Elastic IP**, que es básicamente una dirección IP pública que no cambia aunque la máquina se reinicie.

Para que la EC2 sea alcanzable desde internet, AWS exige configurar un **Security Group**, que es como un firewall que controla qué puertos están abiertos al exterior. En este proyecto solo abrimos dos puertos:

- **Puerto 22**, que es el puerto estándar de SSH, para que el equipo pueda entrar a administrar la máquina.
- **Puerto 6285**, donde escucha el servidor web que sirve la aplicación.

El **puerto 5432** de PostgreSQL **no se abre al exterior**. Esto es deliberado: la base de datos solo es accesible desde dentro de la misma máquina, lo que evita exponerla a ataques desde internet.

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
│   │  Sesión TMUX "zona-segura" (sigue viva aunque se cierre el SSH) │   │
│   │                                                                 │   │
│   │   GUNICORN (master + 2 workers)                                 │   │
│   │              │                                                  │   │
│   │              ▼                                                  │   │
│   │   DJANGO 5.2                                                    │   │
│   │     ├─ testing/         (configuración global)                  │   │
│   │     └─ michoacan/       (toda la lógica del producto)           │   │
│   │              │                                                  │   │
│   │              ├──▶ WhiteNoise (sirve los archivos estáticos)     │   │
│   │              │                                                  │   │
│   │              ▼ TCP 127.0.0.1:5432                               │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  POSTGRESQL 16                                                  │   │
│   │  Base de datos "zona_segura" con 4 tablas                       │   │
│   │  ─────────────────────────────────────────────────────────      │   │
│   │  ├─ michoacan_entidad         (32 filas)                        │   │
│   │  ├─ michoacan_municipio       (~2,457 filas)                    │   │
│   │  ├─ michoacan_delito          (17 filas)                        │   │
│   │  └─ michoacan_registrodelito  (~1,169,532 filas)                │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

La decisión de poner todo en la misma máquina (servidor web + base de datos en una sola EC2) hace que la aplicación sea muy rápida, porque Django y PostgreSQL se hablan dentro de la misma computadora sin pasar por la red. La contraparte es que, si esa máquina se cae, se cae todo el servicio. Para un proyecto académico es un intercambio razonable.

---

## Las piezas que viven dentro de la EC2

Dentro de la instancia conviven tres procesos principales que trabajan juntos para responder a cada visita al sitio. A continuación se explica qué hace cada uno y cómo se conectan.

### Gunicorn — el que recibe las visitas

**Gunicorn** es un servidor web escrito en Python. Su trabajo es **estar siempre escuchando en un puerto, aceptar las conexiones HTTP que llegan, y entregarlas al código de Django** para que las procese. Lo lanzamos con dos procesos worker para que pueda atender dos visitas al mismo tiempo:

```bash
gunicorn testing.wsgi:application \
    --bind 0.0.0.0:6285 \
    --workers 2 \
    --access-logfile /home/ec2-user/gunicorn-access.log \
    --error-logfile  /home/ec2-user/gunicorn-error.log
```

El argumento `testing.wsgi:application` le indica a Gunicorn dónde encontrar la aplicación: dentro del archivo `testing/wsgi.py` hay una variable llamada `application` que Django expone como punto de entrada estándar.

### Django — el que decide qué hacer con cada visita

**Django** es el framework que organiza toda la aplicación. Cuando llega una visita a una URL, Django se encarga de:

1. Mirar la URL y decidir qué función de Python debe ejecutarse para responderla.
2. Ejecutar esa función, que normalmente consulta la base de datos.
3. Formatear la respuesta (puede ser HTML para una página o JSON para datos).
4. Entregar la respuesta a Gunicorn, que la enviará al navegador.

La configuración de qué URL responde con qué función vive en dos archivos:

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
    ...
]
```

### PostgreSQL — el que guarda los datos

**PostgreSQL** es la base de datos relacional donde viven los millones de registros. Django se comunica con ella mediante un protocolo estándar, sobre la red interna de la máquina (`127.0.0.1`, que es la dirección que cada computadora usa para hablar consigo misma).

Django no escribe las consultas SQL a mano. Las expresa en Python y un componente llamado **ORM** (Object-Relational Mapper) las traduce a SQL automáticamente. Por ejemplo:

```python
# Lo que escribimos en Python:
RegistroDelito.objects.filter(periodo="2026-04", delito__id_delito=1100)

# Lo que el ORM traduce y manda a Postgres:
SELECT * FROM michoacan_registrodelito r
JOIN michoacan_delito d ON r.delito_id = d.id
WHERE r.periodo = '2026-04' AND d.id_delito = 1100;
```

### WhiteNoise — el que sirve los archivos estáticos

Cuando Django está en modo producción (con `DEBUG=False`), no sirve archivos estáticos como CSS, JavaScript o imágenes. **WhiteNoise** es un complemento que se instala dentro de Django y se encarga de atender esas peticiones. Cuando el navegador pide `/static/michoacan/css/mapa.css`, WhiteNoise lo lee directo de disco y lo entrega sin tocar el resto de la aplicación. Así evitamos tener que instalar y configurar un servidor adicional como nginx.

```python
# testing/settings.py
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # ◀── justo después
    ...
]
```

### tmux + linger — los que mantienen vivo el proceso

Por defecto, cuando alguien cierra la sesión SSH, Linux mata los procesos que esa sesión había lanzado. Si Gunicorn fuera lanzado directamente desde SSH, moriría en cuanto se cerrara la terminal. Para evitar eso, usamos dos herramientas combinadas:

```bash
# Una sola vez por usuario:
sudo loginctl enable-linger ec2-user

# Cada vez que reiniciamos el servidor:
tmux new-session -d -s zona-segura "/home/ec2-user/run-gunicorn.sh"
```

`loginctl enable-linger` le dice al sistema operativo que está bien mantener procesos del usuario incluso después de que cierre sesión. `tmux new-session -d` crea una sesión en segundo plano que actúa como contenedor donde Gunicorn vive aislado de la terminal.

### Elastic IP — la dirección estable

La EC2 tiene asignada una IP pública fija llamada **Elastic IP** (`3.134.138.142`). Sin esto, AWS asigna una IP nueva cada vez que la máquina se reinicia, lo que nos obligaría a actualizar la configuración del proyecto y a avisar al equipo cada vez. Con Elastic IP la dirección se mantiene aunque la instancia se apague y prenda.

---

## Los cuatro flujos del proyecto

A continuación se describen los cuatro flujos completos. Cada uno ocurre en un momento distinto del ciclo de vida del sistema, pero juntos forman la operación completa del proyecto.

---

## Flujo A — Cómo entran los datos

Antes de que cualquier mapa se pueda pintar, los datos tienen que estar dentro de la base de datos. Este flujo se ejecuta **la primera vez** cuando montamos el proyecto, y luego cada vez que el ONC publica nuevos meses de datos.

La carga se hace con tres comandos personalizados que añadimos a Django, cada uno con una tarea muy específica:

```
┌──────────────────────┐
│  manage.py           │
│  descargar_csvs      │  ── Visita el sitio del ONC y descarga
│  --desde 2024-01     │     los 28 archivos CSV mensuales
│  --hasta 2026-04     │
└──────────┬───────────┘
           │
           ▼
   data/onc-2024-01.csv
   data/onc-2024-02.csv
   ...
   data/onc-2026-04.csv
           │
           ▼
┌──────────────────────┐
│  manage.py           │
│  limpiar_csv         │  Repara filas defectuosas, corrige acentos,
│                      │  descarta datos inválidos
└──────────┬───────────┘
           │
           ▼
┌──────────────────────┐
│  manage.py           │
│  importar_csv        │  Lee los archivos limpios uno por uno y los
└──────────┬───────────┘  carga a PostgreSQL
           │
           ▼
   PostgreSQL con ~1.17 millones de filas
```

Hay tres detalles importantes sobre este flujo:

**El sitio del ONC pide un header específico.** Cuando el script descarga los CSVs, tiene que mandar un header HTTP llamado `Referer` con el valor `https://delitosmexico.onc.org.mx`. Si no lo manda, el ONC responde con un archivo vacío en lugar del CSV real.

**La limpieza arregla datos defectuosos.** Algunos municipios tienen comas en su nombre (por ejemplo `"Heroica Villa Tezoatlán..."`) y el CSV no las escapa correctamente, lo que rompe el parseo. El comando de limpieza detecta esas filas y las repara.

**La importación procesa un archivo a la vez.** Si intentáramos cargar los 28 CSVs juntos en memoria, el pico de RAM superaría 500 MB y el sistema operativo mataría el proceso por falta de memoria (la `t3.micro` solo tiene 1 GB y PostgreSQL ya consume ~300 MB). Procesarlos de uno en uno mantiene el uso de RAM por debajo de 30 MB.

El comando de importación es **idempotente**: se puede correr varias veces sin que los datos se dupliquen. Esto se logra porque cada periodo se borra y se reinserta dentro de una transacción atómica. Si la importación falla a la mitad, los meses ya cargados quedan intactos.

---

## Flujo B — Cómo se actualiza el servidor

Cada vez que hay cambios de código que tienen que llegar a producción, seguimos un procedimiento estándar de despliegue. La idea es: el código vive en GitHub, y la EC2 lo descarga desde ahí.

```
┌─────────────────────────────────┐
│  Laptop del desarrollador       │
│                                 │
│   editar código                 │
│   git commit                    │
│   git push origin v2-michoacan  │
└────────────────┬────────────────┘
                 │
                 ▼ GitHub
                 │
                 │  ssh ec2-user@3.134.138.142
                 ▼
┌─────────────────────────────────────────────────────┐
│  EC2 (administrador conectado por SSH)              │
│                                                     │
│   cd ~/zona-segura-v2                               │
│   git pull origin v2-michoacan                      │
│                                                     │
│   source ~/venv/bin/activate                        │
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

Después de bajar el código nuevo, hay que reiniciar Gunicorn para que cargue los cambios. Eso se hace matando la sesión de tmux activa y creando una nueva. El último `curl` es solo para verificar que el servidor sigue respondiendo correctamente.

La primera vez que se despliega en una máquina nueva, el procedimiento es más largo: hay que instalar PostgreSQL, crear el usuario y la base de datos, configurar el firewall, asignar la Elastic IP, crear el archivo `.env` con las credenciales, correr las migraciones y descargar los datos. Pero una vez hecho eso, el despliegue continuo se reduce a un `git pull` y un reinicio de Gunicorn.

---

## Flujo C — Lo que pasa cuando alguien abre el mapa

Este flujo es probablemente el más importante de entender, porque **toca todas las capas del sistema en una sola operación**. Veamos paso a paso lo que ocurre cuando un usuario teclea la URL del mapa nacional en su navegador.

```
USUARIO teclea:  http://3.134.138.142:6285/michoacan/nacional/
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 1 — La URL llega al servidor                                       │
│                                                                          │
│  [1] El navegador resuelve la IP y abre una conexión al puerto 6285      │
│  [2] Gunicorn acepta y entrega la conexión a uno de sus workers          │
│  [3] El worker invoca a Django                                           │
│  [4] Django revisa testing/urls.py y ve que "michoacan/" lo atiende      │
│      la app michoacan                                                    │
│  [5] Django revisa michoacan/urls.py y ve que "nacional/" lo atiende     │
│      la función vista_nacional                                           │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 2 — La vista hace su trabajo                                       │
│                                                                          │
│  [6] Se ejecuta views.vista_nacional(request)                            │
│                                                                          │
│  [7] La vista consulta cuál es el periodo más reciente cargado en la DB. │
│      Para eso usa el ORM:                                                │
│                                                                          │
│          RegistroDelito.objects                                          │
│             .order_by("-periodo").values_list("periodo", flat=True)      │
│             .first()                                                     │
│                                                                          │
│      El ORM traduce esto a SQL y se lo manda a PostgreSQL:               │
│                                                                          │
│          SELECT periodo FROM michoacan_registrodelito                    │
│          ORDER BY periodo DESC LIMIT 1;                                  │
│                                                                          │
│      Postgres responde "2026-04".                                        │
│                                                                          │
│  [8] La vista prepara un diccionario con esta variable y llama a:        │
│          render(request, "michoacan/nacional.html", contexto)            │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 3 — Django arma el HTML                                            │
│                                                                          │
│  [9] Django abre nacional.html y procesa sus marcadores especiales:      │
│        {% extends "base.html" %}     ── trae el layout padre             │
│        {{ periodo_inicial }}         ── lo cambia por "2026-04"          │
│        {% url 'michoacan:api_delitos' %} → "/michoacan/api/delitos/"     │
│        {% static '...mapa_nacional.js' %} → "/static/.../mapa_n.js"      │
│                                                                          │
│  [10] El resultado es HTML normal, sin rastro de las llaves dobles ni    │
│       los porcentajes                                                    │
│  [11] Gunicorn manda este HTML al navegador con código 200               │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 4 — El navegador descarga los archivos adicionales                 │
│                                                                          │
│  [12] El navegador lee el HTML y descubre que necesita:                  │
│         - CSS y JS de Bootstrap y Leaflet (vienen de CDNs externos)      │
│         - CSS propio: /static/michoacan/css/mapa.css                     │
│         - JS propio: /static/michoacan/js/mapa_nacional.js               │
│  [13] Las peticiones a /static/ las responde WhiteNoise directo de       │
│       disco, sin tocar la base de datos                                  │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 5 — El JavaScript arranca y pide datos                             │
│                                                                          │
│  [14] mapa_nacional.js se ejecuta cuando el HTML termina de cargar       │
│                                                                          │
│  [15] Hace 3 peticiones al servidor en paralelo:                         │
│         - /static/.../geo/mexico-estados.geojson (mapa vectorial)        │
│         - /michoacan/api/delitos/                (catálogo de delitos)   │
│         - /michoacan/api/periodos/               (catálogo de meses)     │
│                                                                          │
│  [16] Cada petición pasa por el mismo camino de las fases 1-3, pero en   │
│       lugar de devolver HTML, las APIs devuelven JSON                    │
│                                                                          │
│  [17] Cuando las 3 respuestas llegan, el JS:                             │
│         - llena el selector de delitos con las 17 opciones               │
│         - llena el selector de periodos con los 28 meses                 │
│         - inicializa Leaflet y le entrega el GeoJSON                     │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FASE 6 — Se pinta el mapa                                               │
│                                                                          │
│  [18] El JS hace una última petición con el delito y mes iniciales:      │
│         /michoacan/api/nacional/registros/<id_delito>/?periodo=2026-04   │
│                                                                          │
│       Django responde con un JSON parecido a:                            │
│         {"registros": {"01": {carpetas: 87}, "02": {...}, ...}}          │
│                                                                          │
│  [19] El JS calcula 5 cubetas de color en escala verde → rojo, basadas   │
│       en los valores recibidos                                           │
│                                                                          │
│  [20] Para cada polígono del mapa, aplica el color correspondiente.      │
│       El CSS aplica una transición de 0.4 segundos para que el cambio    │
│       de color se vea suave en lugar de brusco                           │
└──────────────────────────────────────────────────────────────────────────┘
   │
   ▼
   MAPA LISTO Y PINTADO
```

### El cliente y el servidor

Es importante notar que el sistema tiene **dos lados que hacen cosas distintas**:

| Lado | Quién corre | Qué hace |
|---|---|---|
| **Servidor** (la EC2) | Gunicorn + Django + PostgreSQL | Recibe peticiones HTTP, decide qué responder, consulta la base de datos, devuelve HTML o JSON |
| **Cliente** (el navegador) | JavaScript + Leaflet | Pinta el mapa, escucha clicks, hace peticiones adicionales según lo que pase |

Una vez que el navegador tiene el HTML inicial, los archivos CSS y JS, y el GeoJSON, **todo lo demás se hace con peticiones AJAX que devuelven JSON pequeño**. La página nunca se recarga completa, lo que hace que la interfaz se sienta muy fluida.

---

## Flujo D — Lo que pasa cuando alguien hace click

Cuando el usuario hace click sobre un estado o municipio en el mapa, o cambia el delito o el periodo en los selectores, no se recarga la página completa. Solo se hacen peticiones específicas al servidor para pedir lo que se necesita.

```
USUARIO hace click en "Chihuahua"
   │
   ▼
El JS captura el evento sobre el polígono:
   layer.on('click', () => mostrarDetalle("entidad", 8))
   │
   ▼
Petición HTTP: /michoacan/api/totales/?cve_entidad=8
   │
   ├──▶ Gunicorn ──▶ views.api_totales(request)
   │                     │
   │                     │  detecta que viene cve_entidad
   │                     │  arma una consulta agregada (SUM)
   │                     ▼
   │                PostgreSQL:
   │                  SELECT delito_id, SUM(carpetas)
   │                  FROM michoacan_registrodelito r
   │                  JOIN michoacan_municipio m ON r.municipio_id = m.id
   │                  WHERE m.entidad_id = (entidad de Chihuahua)
   │                  GROUP BY delito_id
   │
   ◀── JSON con el desglose de todos los delitos para Chihuahua
   │
   ▼
El JS actualiza el panel lateral con el desglose
   │
   ▼
USUARIO ve el panel con la información detallada
```

Cuando el usuario cambia el delito o el periodo en los selectores, el flujo es similar pero más eficiente: el JavaScript **no vuelve a pedir el GeoJSON** (porque ya lo guardó en memoria desde la primera carga). Solo pide los nuevos datos numéricos al endpoint correspondiente y aplica el nuevo color a cada polígono.

Combinado con la transición CSS de 400 milisegundos, el resultado es un efecto visual donde el mapa cambia de colores suavemente en lugar de saltar de un color a otro.

---

## Cómo guardamos los datos

La base de datos está organizada en **cuatro tablas**. Esta organización tiene tres propósitos: ahorrar espacio en disco, hacer las consultas más rápidas, y asegurar que los datos sean consistentes (que un nombre no aparezca con diferentes variantes en filas distintas).

```
   ┌──────────────────────┐
   │  ENTIDAD             │   32 filas (los 32 estados de México)
   │  ──────────────────  │
   │  id          PK      │   ← número autoincremental que Django asigna
   │  cve_inegi   UNIQUE  │   ← clave oficial INEGI (1 a 32)
   │  nombre              │
   └──────────────────────┘
              ▲
              │  Relación: cada municipio pertenece a una entidad
              │
   ┌──────────────────────┐
   │  MUNICIPIO           │   ~2,457 filas (todos los municipios del país)
   │  ──────────────────  │
   │  id           PK     │
   │  entidad_id   FK     │   ← apunta al id de su entidad
   │  cve_inegi    UNIQUE │   ← clave INEGI de 5 dígitos
   │  nombre              │
   └──────────────────────┘
              ▲
              │
   ┌──────────────────────┐   ┌──────────────────────────────┐
   │  DELITO              │   │  REGISTRODELITO              │   ~1,169,532 filas
   │  ──────────────────  │   │  ───────────────────────     │
   │  id          PK      │◀──│  id              PK          │
   │  id_delito   UNIQUE  │   │  municipio_id    FK          │
   │  nombre              │   │  delito_id       FK          │
   │  es_total_agregado   │   │  periodo  (string "YYYY-MM") │
   └──────────────────────┘   │  carpetas                    │
                              │  tasa                        │
                              └──────────────────────────────┘
```

### Qué guarda cada tabla

**`michoacan_entidad`** contiene los 32 estados del país. Cada uno tiene su clave oficial del INEGI (un número del 1 al 32) y su nombre escrito con acentos correctos. Aunque el CSV original viene sin acentos (dice `"Michoacan"` en vez de `"Michoacán"`), el comando de limpieza los agrega de regreso.

**`michoacan_municipio`** contiene los ~2,457 municipios del país. Cada uno tiene una clave INEGI de 5 dígitos, donde los primeros 2 indican el estado al que pertenece. Por ejemplo, el municipio `16001` es Acuitzio, en Michoacán (estado 16, municipio 001).

**`michoacan_delito`** contiene 17 entradas: 16 categorías de delito individuales (Homicidio doloso, Robo a casa habitación, Extorsión, etc.) más una entrada agregada llamada `"Total de delitos"` que tiene marcado el campo `es_total_agregado=True`. Esa marca permite excluirla cuando se quieren mostrar solo los delitos individuales.

**`michoacan_registrodelito`** es la tabla grande, con más de un millón de filas. Cada fila representa **un municipio, un delito y un mes**, junto con las dos métricas que mide el ONC: cuántas carpetas de investigación se abrieron (número absoluto) y cuál fue la tasa por cada 100,000 habitantes.

### Por qué no guardar todo en una sola tabla

Si guardáramos los datos tal como vienen del CSV en una sola tabla, el nombre `"Michoacán"` aparecería repetido unas 620,000 veces y `"Homicidio doloso"` unas 70,000 veces. Eso ocupa mucho disco innecesariamente y hace las consultas más lentas. Al separar los nombres en tablas pequeñas y referenciarlas con números, **ahorramos ~100 MB de espacio y las consultas son más rápidas** porque los números se comparan más rápido que los textos largos.

### El índice que hace el mapa rápido

Cada vez que el usuario cambia el delito o el periodo, el servidor ejecuta una consulta como esta:

```sql
SELECT * FROM michoacan_registrodelito
WHERE periodo = '2026-04' AND delito_id = 5;
```

Sin un índice, PostgreSQL tendría que revisar las 1.17 millones de filas una por una hasta encontrar las que cumplen las dos condiciones. Eso tomaría unos 150 milisegundos, que se sienten como una pequeña pausa cada vez que el usuario interactúa.

Para acelerar esto creamos un **índice compuesto** sobre los dos campos:

```sql
CREATE INDEX idx_reg_periodo_delito
ON michoacan_registrodelito (periodo, delito_id);
```

Un índice es como el índice alfabético al final de un libro: en lugar de leer todo el libro para encontrar una palabra, vas directo a la página correcta. Con este índice, la consulta baja de 150 ms a menos de 50 ms.

### Por qué la importación es segura de repetir

El comando que carga los datos puede ejecutarse varias veces sin causar duplicados. La lógica es: **para cada mes, primero borra los registros existentes de ese mes y luego inserta los nuevos**. Todo dentro de una transacción atómica, lo que significa que si algo falla a la mitad, los datos quedan como estaban antes.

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

Esta propiedad se llama **idempotencia**: ejecutar el comando una o cien veces produce el mismo resultado final. Es muy útil porque si el ONC corrige un mes histórico, basta con re-bajarlo y re-correr la importación; los demás meses no se tocan.

---

## Django y los templates

Una de las características más útiles de Django para este proyecto es su **motor de templates**. Permite separar la lógica de la presentación: la lógica vive en Python (en `views.py`) y la presentación vive en archivos `.html` con sintaxis especial.

### Cómo se ve un template

Un template es un archivo HTML que contiene **marcadores especiales** entre `{{ }}` (para variables) y `{% %}` (para directivas). Cuando Django va a enviar la página al navegador, **sustituye estos marcadores por valores reales antes de mandarla**.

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
- `{{ periodo_inicial }}` se reemplaza por `"2026-04"` (que es el valor que pasó la vista).
- `{% url 'michoacan:api_delitos' %}` se resuelve consultando `urls.py` y se convierte en `/michoacan/api/delitos/`.
- `{% static '...' %}` se convierte en la ruta pública del archivo estático.
- `{% extends "base.html" %}` embebe este contenido dentro del layout padre.

El navegador recibe HTML normal, sin ningún rastro de la sintaxis de template.

### Herencia: lo común se escribe una sola vez

`base.html` define la estructura común de todas las páginas (barra de navegación, pie de página, links a Bootstrap) y declara **bloques vacíos** que los templates hijos van rellenando:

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
    {% block content %}{% endblock %}   ← aquí va el contenido del hijo
  </main>
  <footer>...</footer>
</body>
</html>
```

Esto significa que la navbar y el footer **están escritos una sola vez**. Si en el futuro hay que cambiar algo del layout (un nuevo link en el menú, por ejemplo), se modifica `base.html` y el cambio aparece automáticamente en todas las páginas.

---

## Por qué tomamos cada decisión

Cada decisión técnica del proyecto responde a un problema concreto: una EC2 pequeña, un equipo de tres personas, un alcance académico, y la necesidad de mantener el código simple y comprensible.

### Por qué Django

Django incluye en una sola pieza todo lo que necesitamos: ORM, templates, panel de administración, sistema de migraciones, autenticación y enrutamiento. Para un equipo pequeño esto significa que con cinco dependencias Python tenemos cubierto todo el backend. Además, el panel `/admin/` sirve como herramienta de QA: el Tester puede inspeccionar los datos sin escribir SQL.

### Por qué PostgreSQL en la misma EC2

PostgreSQL es un motor robusto, estándar en la industria, y se instala en minutos. Mantenerlo en la misma máquina que la aplicación elimina la latencia de red entre Django y la base de datos, y evita el costo y la complejidad de un servicio gestionado como RDS. Para un proyecto académico que no requiere alta disponibilidad, este intercambio es el correcto.

### Por qué cuatro tablas separadas

Guardar todo en una sola tabla implicaría repetir `"Michoacán"` 620,000 veces y `"Homicidio doloso"` 70,000 veces. Separar los nombres en tablas pequeñas ahorra ~100 MB de disco, acelera las consultas (los números son más rápidos de comparar que los textos), y garantiza que un nombre solo exista en un único lugar.

### Por qué un índice sobre (periodo, delito)

Es la combinación de campos por la que más se filtra en las consultas del mapa. Sin índice, cada consulta toma ~150 ms; con índice, baja a menos de 50 ms. Esa diferencia se nota cuando el usuario cambia rápidamente entre delitos o periodos.

### Por qué `DB_HOST=127.0.0.1` en lugar de `localhost`

PostgreSQL tiene dos formas de autenticar conexiones: una que usa el usuario del sistema operativo (`peer`) y otra que pide contraseña (`scram-sha-256`). La primera falla en nuestro caso porque Django corre como `ec2-user` pero queremos conectarnos como `zona_segura_user`. Usar `127.0.0.1` fuerza el segundo método y evita tener que modificar la configuración de Postgres.

### Por qué WhiteNoise en lugar de nginx

Para servir CSS, JS e imágenes en producción, Django requiere un servidor externo. La opción estándar es nginx, pero requiere instalarlo, configurarlo y mantenerlo. WhiteNoise hace lo mismo pero dentro del propio proceso de Gunicorn, sin servicios extra, y es suficiente para el tráfico del proyecto.

### Por qué tmux + linger en lugar de systemd

Una unit de systemd sería más robusta (con auto-reinicio si el proceso muere, logs unificados, etc.) pero requiere permisos de root y editar archivos del sistema. tmux + linger logra el mismo objetivo con dos comandos y sin sudo en cada cambio. Para el alcance académico es la opción pragmática.

### Por qué procesar la importación archivo por archivo

La versión inicial cargaba los 28 CSVs juntos en memoria, llegando a ~500 MB de RAM. En una `t3.micro` con 1 GB total y PostgreSQL consumiendo 300 MB, el sistema operativo mataba el proceso por falta de memoria. Procesar un archivo a la vez y liberar memoria entre iteraciones baja el pico a 30 MB.

### Por qué borrar y reinsertar por mes en lugar de actualizar fila por fila

Actualizar registro por registro implicaría hacer 1.17 millones de consultas a la base de datos. Borrar todo el mes con un solo `DELETE` y reinsertarlo con `bulk_create` baja eso a unas 1,170 consultas, **aproximadamente 100 veces más rápido**, y mantiene la idempotencia.

### Por qué tiles de CARTO en lugar de OpenStreetMap

OpenStreetMap exige que las peticiones a sus tiles incluyan un header llamado `Referer`. Cuando la página se sirve por HTTP plano (sin TLS), algunos navegadores omiten ese header y OSM responde con un error 403, dejando el mapa sin fondo. CARTO no exige ese header y funciona en ambos casos.

### Por qué Elastic IP

Sin Elastic IP, AWS asigna una IP pública nueva cada vez que la instancia se reinicia. Esto obligaría a actualizar la configuración del proyecto y avisar al equipo cada vez. Con Elastic IP la dirección se mantiene fija.

### Por qué JavaScript vanilla (sin React ni Vue)

El frontend solo maneja un mapa y un par de selectores. No hay estado complejo del lado del cliente. JavaScript nativo es suficiente y evita la sobrecarga de un build step (npm, bundler, etc.). El repositorio se mantiene en ~10 MB sin la carpeta `node_modules`.

---

## Cómo está organizado el código

El proyecto sigue la convención estándar de Django: un **proyecto** (`testing/`) que contiene la configuración global, y una o más **apps** (`michoacan/`) que contienen la lógica del producto.

```
Zona-Segura-/  (rama v2-michoacan)
│
├── manage.py                  ← Punto de entrada para todos los comandos
│
├── testing/                   ◀── PROYECTO Django (configuración global)
│   ├── settings.py            Conexión a Postgres, ALLOWED_HOSTS, middleware
│   ├── urls.py                Mapa raíz de URLs (delega a las apps)
│   ├── wsgi.py                Punto de enganche para Gunicorn
│   └── asgi.py                Versión asíncrona (no se usa)
│
├── michoacan/                 ◀── APP Django (toda la lógica del producto)
│   ├── apps.py                Declaración de la app
│   ├── models.py              Las 4 tablas como clases de Python
│   ├── admin.py               Registro de modelos para /admin/
│   ├── views.py               2 vistas HTML + 6 APIs JSON
│   ├── urls.py                Mapa de URLs específicas de la app
│   │
│   ├── migrations/
│   │   └── 0001_initial.py    Script que crea las tablas en Postgres
│   │
│   ├── management/commands/   Comandos personalizados de manage.py
│   │   ├── descargar_csvs.py  ── Flujo A paso 1
│   │   ├── limpiar_csv.py     ── Flujo A paso 2
│   │   └── importar_csv.py    ── Flujo A paso 3
│   │
│   ├── templates/michoacan/   HTMLs que se envían al navegador
│   │   ├── mapa.html          Página del mapa de Michoacán
│   │   └── nacional.html      Página del mapa nacional
│   │
│   └── static/michoacan/      Archivos que el navegador descarga directo
│       ├── js/mapa.js              JavaScript del mapa Michoacán
│       ├── js/mapa_nacional.js     JavaScript del mapa nacional
│       ├── css/mapa.css            Estilos (transiciones, panel detalle)
│       └── geo/                    GeoJSON estados + municipios
│
├── templates/
│   └── base.html              Plantilla padre (navbar + footer)
│
├── data/                      Los 28 CSVs descargados (no se sube a Git)
│
├── scripts/
│   └── run-gunicorn.sh        Script que arranca Gunicorn en producción
│
├── .env                       Credenciales reales (NO se sube a Git)
├── .env.example               Plantilla de credenciales (SÍ se sube)
├── .gitignore                 Lista de archivos que Git debe ignorar
└── requirements.txt           Las 5 librerías Python del proyecto
```

### Una nota sobre "proyecto" y "app"

Django usa dos términos que pueden confundir al principio:

- Un **proyecto** (`testing/` en nuestro caso) es la **configuración global** del sitio. Solo hay uno. Aquí vive el archivo de configuración principal, la conexión a la base de datos y la lista de apps instaladas.
- Una **app** (`michoacan/` en nuestro caso) es un **módulo funcional con sus propios modelos, vistas, URLs y templates**. Un proyecto puede tener varias apps; este tiene solo una.

Una forma útil de pensarlo: el proyecto es como una empresa, y las apps son como sus departamentos. En proyectos pequeños, una empresa de un solo departamento es lo más común.

---

## Stack y versiones

| Capa | Tecnología | Versión |
|---|---|---|
| Backend | Django | 5.2 |
| Lenguaje | Python | 3.12 |
| Base de datos | PostgreSQL | 16 |
| Servidor web | Gunicorn | 26 |
| Archivos estáticos | WhiteNoise | 6 |
| Frontend (mapas) | Leaflet | 1.9 |
| Frontend (estilos) | Bootstrap | 5 (CDN) |
| Tiles del mapa | CARTO basemaps | — |
| Infraestructura | AWS EC2 + Elastic IP | t3.micro / Amazon Linux 2023 |
| Persistencia | tmux + systemd linger | — |
| Control de versiones | Git + GitHub | rama `v2-michoacan` |

**Dependencias de Python:** 5 paquetes (`django`, `psycopg2-binary`, `python-dotenv`, `whitenoise`, `gunicorn`). El repositorio no usa `node_modules` ni build step.

---

## Cómo correrlo en tu propia computadora

```bash
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura- && git checkout v2-michoacan

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

echo "DB_ENGINE=sqlite" > .env       # para desarrollo sin Postgres

python manage.py migrate
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py runserver 0.0.0.0:6285
```

Abre <http://localhost:6285/michoacan/nacional/> y deberías ver el mapa funcionando.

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
   Elastic   índice              urls   views   base.html   capa   APIs   estados/
   IP        compuesto         │      │       mapa.html   vector JSON   municipios
   3.134.    bulk_create     8 rutas 7 APIs  nacional.html (SVG)
   138.142   scram-sha-256
   │
   ├── Security Group (puertos 22 y 6285)
   ├── Gunicorn (2 workers)
   ├── WhiteNoise (archivos estáticos)
   └── ~1.17 millones de registros (28 periodos mensuales)
```

El sistema completo se reduce a **tres capas que se hablan entre sí**: la infraestructura que mantiene viva la máquina, el backend que procesa las peticiones y consulta los datos, y el frontend que pinta el mapa en el navegador. Cada decisión técnica del proyecto se justifica por mantener estas tres capas simples, rápidas y verificables.

---

## Licencia

El código y la documentación de este proyecto se distribuyen bajo la **licencia MIT**. El texto completo de la licencia, junto con las notas sobre los datos y recursos de terceros que utiliza el proyecto, está en el archivo [`LICENSE`](LICENSE).

En términos prácticos, esto significa que cualquier persona puede usar, copiar, modificar, redistribuir o incorporar este código a otros proyectos —incluso con fines comerciales— siempre y cuando conserve el aviso de copyright original.

**Importante sobre los datos:** la licencia MIT se aplica únicamente al código y la documentación producidos por el equipo TecniEnes. Los datos del **Observatorio Nacional Ciudadano (ONC)** que el proyecto descarga y visualiza conservan su licencia original y se utilizan exclusivamente con fines educativos. Los archivos GeoJSON (municipios y entidades) provienen de proyectos de terceros con sus propias licencias (Creative Commons Attribution para los municipios), y las librerías de frontend y backend conservan también sus respectivas licencias.

```
SPDX-License-Identifier: MIT
Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
```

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
| Humberto Medina Verduzco | Líder de Tecnología | Configuración de la EC2, instalación de PostgreSQL, despliegue con Gunicorn y tmux, gestión del repositorio. |
| Pablo Adolfo Mijangos Pimienta | Developer | Modelos de datos, vistas, APIs JSON, templates HTML, frontend con Leaflet, comandos de management. |
| Roman Yair Ortega Mendoza | Tester | Validación del CSV fuente, plan de pruebas de regresión, verificación visual del mapa, hallazgos sobre el endpoint del ONC. |

**Repositorio:** <https://github.com/TecniEnes/Zona-Segura->
**Rama activa:** `v2-michoacan`
**Demo en producción:** <http://3.134.138.142:6285/michoacan/nacional/>

---

> *Este proyecto es un trabajo académico desarrollado con fines educativos en el marco de la materia Cómputo en la Nube. Los datos utilizados provienen del Observatorio Nacional Ciudadano (ONC) y se emplean exclusivamente con propósitos didácticos y de visualización. Los autores no se hacen responsables del uso interpretativo de los datos fuera del contexto académico.*
