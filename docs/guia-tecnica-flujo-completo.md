# Guía técnica completa — Cómo funciona Zona Segura por dentro

**Proyecto:** Zona Segura (rama `v2-michoacan`)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Audiencia:** los tres integrantes del equipo + evaluador del curso.
**Estilo:** explicado en palabras sencillas, con analogías y diagramas.

---

## Índice

1. Para leerlo: cómo está organizado este documento
2. Vista macro del sistema
3. Qué hace cada archivo del proyecto
4. Recorrido de un request HTTP, paso a paso
5. La base de datos en profundidad
6. Cómo Django mueve las cosas (URL → vista → template)
7. El frontend: Leaflet, GeoJSON y fetch
8. Seguridad: las decisiones que protegen el sistema
9. Operación: gunicorn, tmux, WhiteNoise y el OOM que casi nos rompe
10. Por qué Django con templates fue una buena decisión
11. Glosario de términos
12. Mapa mental final

---

## 1. Para leerlo: cómo está organizado este documento

El proyecto tiene muchas piezas: una EC2 en AWS, PostgreSQL, Django, Leaflet, GeoJSON, CSV de la ONC… Cada pieza por separado es fácil, pero **el truco está en entender cómo se hablan entre ellas**.

Este documento sigue una idea simple: **cada capa explicada con palabras sencillas + un diagrama + un ejemplo concreto**. Si en algún punto aparece un término que no conoces, búscalo en el glosario al final.

---

## 2. Vista macro del sistema

Imagínalo así: tenemos **una sola computadora** (la EC2 en AWS) prendida en internet. Dentro de esa computadora corren tres cosas al mismo tiempo:

```
                                                    INTERNET
                                                       │
                                                       │  HTTP :6285
                                                       ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  EC2 Amazon Linux 2023  (3.134.138.142, t3.micro, 1 GB RAM)              │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  Sesión TMUX "zona-segura" (sobrevive al logout por linger)     │   │
│   │                                                                 │   │
│   │   GUNICORN (2 workers)                                          │   │
│   │   ─────────────────────────────────                             │   │
│   │   ▶ proceso 1 (master)                                          │   │
│   │   ▶ proceso 2 (worker)  ──┐                                     │   │
│   │   ▶ proceso 3 (worker)  ──┼──▶ DJANGO 5.2                       │   │
│   │                           │     ├── testing/wsgi.py             │   │
│   │                           │     ├── testing/settings.py         │   │
│   │                           │     ├── testing/urls.py             │   │
│   │                           │     └── michoacan/                  │   │
│   │                           │          ├── models.py              │   │
│   │                           │          ├── views.py               │   │
│   │                           │          ├── urls.py                │   │
│   │                           │          └── templates/, static/    │   │
│   │                           │                                     │   │
│   │                           └──▶ WhiteNoise (sirve /static/)      │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                  │                                       │
│                                  │  TCP 127.0.0.1:5432                   │
│                                  ▼                                       │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  POSTGRESQL 16 (servicio systemd)                               │   │
│   │  /var/lib/pgsql/data/                                           │   │
│   │                                                                 │   │
│   │   DB: zona_segura  (owner: zona_segura_user)                    │   │
│   │   ├── michoacan_entidad        (32 filas)                       │   │
│   │   ├── michoacan_municipio      (~2,457 filas)                   │   │
│   │   ├── michoacan_delito         (17 filas)                       │   │
│   │   └── michoacan_registrodelito (~1,169,532 filas)               │   │
│   │       índice (periodo, delito)                                  │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

**En palabras sencillas:**

- **Gunicorn** es el "recepcionista". Recibe cada visita web y la pasa a alguien que la atienda.
- **Django** es el "empleado" que decide qué hacer con cada visita: si pide una página, la arma; si pide datos, los busca en la base de datos.
- **PostgreSQL** es el "archivero". Guarda todos los datos en disco y los entrega cuando alguien se los pide.

Los tres conviven en la misma máquina. Eso simplifica todo (no hay red entre ellos) pero también significa que si la máquina se cae, todo cae.

---

## 3. Qué hace cada archivo del proyecto

Antes de meternos en el flujo, conviene saber qué archivo hace qué. Piensa en esto como el organigrama de la empresa.

```
Zona-Segura-/  (rama v2-michoacan)
│
├── manage.py                  Comando que ejecuta TODO lo de Django
│
├── testing/                   ◀── EL "PROYECTO" Django (configuración global)
│   ├── settings.py            Cómo se conecta a la DB, qué apps usa, etc.
│   ├── urls.py                Mapa principal de URLs (qué app responde dónde)
│   ├── wsgi.py                Punto donde gunicorn engancha a Django
│   └── asgi.py                Versión asíncrona del wsgi (no se usa)
│
├── michoacan/                 ◀── LA "APP" Django (toda la lógica del producto)
│   ├── apps.py                "Yo soy la app michoacan, regístrame"
│   ├── models.py              Las 4 tablas escritas como clases de Python
│   ├── admin.py               Hace que /admin/ muestre los modelos editables
│   ├── views.py               Las 8 funciones que responden a cada URL
│   ├── urls.py                Mapa de URLs específicas de esta app
│   │
│   ├── migrations/0001_initial.py    Script que crea las tablas en Postgres
│   │
│   ├── management/commands/   Comandos personalizados (manage.py X)
│   │   ├── descargar_csvs.py  Baja los CSV del Observatorio Nacional Ciudadano
│   │   ├── limpiar_csv.py     Arregla filas defectuosas, casteea tipos
│   │   └── importar_csv.py    Mete los datos a Postgres
│   │
│   ├── templates/michoacan/   HTMLs que se mandan al navegador
│   │   ├── mapa.html          Página del mapa de Michoacán
│   │   └── nacional.html      Página del mapa nacional
│   │
│   └── static/michoacan/      Archivos que el navegador descarga directo
│       ├── js/mapa.js              JavaScript del mapa Michoacán (Leaflet)
│       ├── js/mapa_nacional.js     JavaScript del mapa nacional
│       ├── css/mapa.css            Estilos
│       └── geo/                    Archivos GeoJSON con los polígonos
│
├── templates/base.html        Plantilla "padre" que todas las páginas heredan
│
├── data/                      Los 28 CSVs descargados (no se sube a Git)
│
├── scripts/run-gunicorn.sh    Script que arranca gunicorn en producción
│
├── docs/                      Toda la documentación (donde estás leyendo esto)
│
├── .env                       Credenciales reales (NO se sube a Git)
├── .env.example               Plantilla de credenciales (SÍ se sube)
├── .gitignore                 Lista de archivos que Git debe ignorar
└── requirements.txt           Las 5 librerías Python que el proyecto necesita
```

### Una distinción importante: "proyecto" vs "app" en Django

Django tiene dos conceptos parecidos pero distintos:

- **Proyecto** (`testing/`): la **configuración global**. Hay uno solo. Aquí vive `settings.py` con la conexión a la DB, la lista de apps instaladas, etc.
- **App** (`michoacan/`): un **módulo funcional autocontenido**. Puede haber muchas apps en un proyecto. Nuestra app `michoacan` contiene todos los modelos, vistas, templates y lógica del producto.

Piensa el proyecto como la "empresa" y las apps como "departamentos". Una empresa pequeña puede tener un solo departamento. Eso es lo que tenemos nosotros.

---

## 4. Recorrido de un request HTTP, paso a paso

Vamos a seguir un click del usuario hasta los datos de Postgres. Es el ejemplo más útil para entender el sistema completo.

**Escenario:** el usuario abre `http://3.134.138.142:6285/michoacan/nacional/` en su navegador.

```
[1]  Usuario teclea la URL y presiona Enter
              │
              ▼
[2]  El navegador resuelve la IP y manda un GET HTTP al puerto 6285
              │
              │  Esto significa: "Hola servidor, mándame el HTML de /michoacan/nacional/"
              ▼
[3]  Gunicorn (el master) recibe la conexión TCP y la entrega a un worker libre
              │
              │  Gunicorn corre con 2 workers porque la EC2 tiene 1 CPU.
              │  Cada worker es un proceso Python independiente que tiene a Django
              │  cargado en memoria, listo para responder.
              ▼
[4]  El worker llama a la función Django (testing/wsgi.py expone una "application")
              │
              ▼
[5]  Django consulta testing/urls.py para ver quién responde
              │
              │  testing/urls.py:
              │    urlpatterns = [
              │      path('admin/',     admin.site.urls),
              │      path('michoacan/', include("michoacan.urls")),   ◀── MATCH
              │    ]
              │
              │  Django ve que /michoacan/... la atiende la app michoacan,
              │  así que entra a michoacan/urls.py con el resto del path.
              ▼
[6]  Django entra a michoacan/urls.py con "nacional/"
              │
              │  michoacan/urls.py:
              │    urlpatterns = [
              │      path("",          views.vista_mapa,     name="mapa"),
              │      path("nacional/", views.vista_nacional, name="nacional"),  ◀── MATCH
              │      ...
              │    ]
              ▼
[7]  Django ejecuta michoacan/views.py::vista_nacional(request)
              │
              │  def vista_nacional(request):
              │      contexto = {
              │          "periodo_inicial": _periodo_default(),     ◀── pega a Postgres
              │          "vista_activa": "nacional",
              │      }
              │      return render(request, "michoacan/nacional.html", contexto)
              │
              │  La función arma un "contexto" (un diccionario con datos)
              │  y le dice a Django: "renderiza este template con este contexto".
              ▼
[8]  _periodo_default() ejecuta una consulta SQL a Postgres
              │
              │  RegistroDelito.objects
              │      .order_by("-periodo")
              │      .values_list("periodo", flat=True)
              │      .first()
              │
              │  Eso se traduce internamente a:
              │      SELECT periodo FROM michoacan_registrodelito
              │      ORDER BY periodo DESC LIMIT 1;
              │
              │  ┌──────────────────────────────────────────────┐
              │  │ Django ORM ─▶ psycopg2 ─▶ Postgres :5432     │
              │  └──────────────────────────────────────────────┘
              │                              │
              │                       devuelve: "2026-04"
              ▼
[9]  Django carga el template michoacan/nacional.html
              │
              │  - Ve {% extends "base.html" %} y trae base.html
              │  - Sustituye {{ periodo_inicial }} por "2026-04"
              │  - Resuelve {% url 'michoacan:api_delitos' %} → "/michoacan/api/delitos/"
              │  - Resuelve {% static 'michoacan/js/mapa_nacional.js' %}
              │  - Combina todo en un HTML final
              ▼
[10] Django devuelve un HttpResponse con el HTML completo (texto)
              │
              ▼
[11] Gunicorn envía la respuesta al navegador
              │
              ▼
[12] El navegador parsea el HTML y descubre que tiene que descargar más cosas:
              │
              │  - CSS de Bootstrap (desde un CDN externo)
              │  - CSS de Leaflet (desde otro CDN)
              │  - CSS propio: /static/michoacan/css/mapa.css
              │  - JS de Leaflet (CDN)
              │  - JS propio: /static/michoacan/js/mapa_nacional.js
              ▼
[13] Cuando llegan los /static/, gunicorn los entrega vía WhiteNoise
              │
              │  WhiteNoise es un middleware que lee archivos de disco directamente
              │  y los manda con headers de cache. No vuelve a tocar la DB ni Django.
              ▼
[14] El JS arranca en el navegador y hace su propio trabajo:
              │
              │  document.addEventListener("DOMContentLoaded", () => {
              │      iniciarMapa();
              │      cargarInicial();   // 3 fetches en paralelo:
              │                          //  - /static/.../mexico-estados.geojson
              │                          //  - /michoacan/api/delitos/
              │                          //  - /michoacan/api/periodos/
              │  });
              ▼
[15] Cada fetch dispara una nueva ronda de los pasos 3-10, pero esta vez
     la response no es HTML sino JSON
              │
              │  La función api_delitos hace:
              │      Delito.objects.values("id_delito", "nombre", ...)
              │  y Django serializa la lista a JSON automáticamente.
              ▼
[16] Cuando los 3 fetches devuelven, el JS:
              │
              │  - Llena el <select> de delitos con 17 opciones
              │  - Llena el <select> de periodos con 28 opciones
              │  - Inicializa Leaflet y le pasa el GeoJSON
              │  - Hace OTRO fetch a /api/registros/<delito>/ para colorear
              ▼
[17] Usuario ve el mapa pintado y los selectores listos
```

**Observación importante:** los pasos [3] al [11] ocurren del lado del servidor; del [12] en adelante son del lado del navegador. Esa frontera (servidor/cliente) es clave para entender el resto.

---

## 5. La base de datos en profundidad

Esta es probablemente la capa más interesante porque ahí ocurre la mayor parte del trabajo "invisible".

### 5.1 Cómo Django se conecta a Postgres

Imagina un teléfono entre Django y Postgres. El teléfono se llama **psycopg2** (un módulo de Python que sabe hablar el protocolo de Postgres). Cuando Django ejecuta una query, lo que pasa es:

```
   Tu código Python:
   RegistroDelito.objects.filter(periodo="2026-04")
              │
              ▼
   Django ORM lo traduce a SQL:
   SELECT * FROM michoacan_registrodelito WHERE periodo = '2026-04'
              │
              ▼
   psycopg2 lo manda por TCP al puerto 5432 de Postgres
   (en la misma máquina, 127.0.0.1)
              │
              ▼
   Postgres recibe, ejecuta, devuelve filas
              │
              ▼
   psycopg2 las recibe y las pasa de vuelta a Django
              │
              ▼
   Django las convierte en una lista de objetos Python (instancias de RegistroDelito)
```

El paso clave es el **traductor** (ORM = Object-Relational Mapper). Tú escribes Python, Django escribe SQL por ti.

### 5.2 Las 4 tablas y por qué están separadas

Cuando descargamos los CSVs de la ONC, cada fila tiene esta forma:

```
inegi_entidad | entidad   | inegi_municipio | municipio  | id_delito | delito              | carpetas | tasa  | fecha
16            | Michoacan | 16001           | Acuitzio   | 1100      | Homicidio doloso    | 3        | 8.45  | 2026-04
```

Si guardáramos cada fila tal cual en una sola tabla, tendríamos:

- "Michoacan" repetido en ~620,000 filas (una por cada municipio × delito × periodo).
- "Homicidio doloso" repetido en ~70,000 filas.
- "Acuitzio" repetido en ~476 filas (17 delitos × 28 periodos).

Eso es muchísimo desperdicio. Por eso normalizamos en 4 tablas:

```
   ┌──────────────────────┐
   │  michoacan_entidad   │   32 filas
   │  ──────────────────  │
   │  id          (PK)    │   El "id" es un número que Postgres asigna solo
   │  cve_inegi   1..32   │   La clave INEGI: número estándar de México
   │  nombre              │
   └──────────────────────┘
              ▲
              │ apunta a (foreign key)
              │
   ┌──────────────────────┐
   │  michoacan_municipio │   ~2,457 filas
   │  ──────────────────  │
   │  id           (PK)   │
   │  entidad_id          │   ◀── número que referencia a una entidad
   │  cve_inegi    5 dig  │
   │  nombre              │
   └──────────────────────┘
              ▲
              │
   ┌──────────────────────┐   ┌──────────────────────────────┐
   │  michoacan_delito    │   │  michoacan_registrodelito    │   ~1,169,532 filas
   │  ──────────────────  │◀──│  ───────────────────────     │
   │  id          (PK)    │   │  id              (PK)        │
   │  id_delito           │   │  municipio_id    (FK)        │
   │  nombre              │   │  delito_id       (FK)        │
   │  es_total_agregado   │   │  periodo                     │
   └──────────────────────┘   │  carpetas                    │
                              │  tasa                        │
                              └──────────────────────────────┘
```

Ahora, en la tabla grande `michoacan_registrodelito`, no guardamos strings — guardamos **números** (`municipio_id`, `delito_id`) que apuntan a las otras tablas. Esto:

- **Ahorra disco**: ~100 MB menos.
- **Hace queries más rápidas**: comparar números es más rápido que comparar strings largos.
- **Garantiza consistencia**: si alguien escribe "Michoacán" en una fila y "Michoacan" en otra, las queries verían dos cosas distintas. Con foreign keys, solo hay UNA versión del nombre.

### 5.3 El índice mágico que hace todo rápido

Vamos a ver una query real que el frontend hace constantemente:

```sql
SELECT * FROM michoacan_registrodelito
WHERE periodo = '2026-04' AND delito_id = 5;
```

Sin índice, Postgres tiene que revisar las **1,169,532 filas** una por una para encontrar las que coinciden. Tarda ~150 ms. No es lento, pero si tienes 10 usuarios haciendo eso al mismo tiempo, ya se nota.

Cuando creamos un **índice** sobre `(periodo, delito_id)`, Postgres construye una estructura especial (un árbol B) que le permite saltar directamente a las filas relevantes sin revisar las demás. Esa misma query baja a **<50 ms**.

```python
# En michoacan/models.py
class RegistroDelito(models.Model):
    ...
    class Meta:
        indexes = [
            models.Index(
                fields=["periodo", "delito"],
                name="idx_reg_periodo_delito",   # nombre explícito
            ),
        ]
```

Esa configuración genera (durante la migración) este SQL:

```sql
CREATE INDEX idx_reg_periodo_delito
ON michoacan_registrodelito (periodo, delito_id);
```

**Analogía:** un índice es como el índice alfabético al final de un libro. Sin él, para encontrar la palabra "Michoacán" tienes que leer el libro entero. Con él, vas directo a la página.

### 5.4 Idempotencia: re-ejecutar sin miedo

Una de las decisiones más útiles es que `importar_csv` se puede **re-ejecutar varias veces sin causar problemas**. Esto se llama **idempotencia**.

¿Cómo? Para cada periodo que va a importar, primero borra los registros existentes de ese periodo y luego los re-inserta:

```python
for periodo, filas in archivos:
    RegistroDelito.objects.filter(periodo=periodo).delete()   # borra previos
    RegistroDelito.objects.bulk_create(registros_nuevos)      # inserta limpios
```

Beneficios concretos:

- Si la ONC corrige un mes histórico, basta con re-bajar ese mes y re-correr. Los demás no se tocan.
- Si la importación falla a la mitad, puedes reintentarla y los periodos ya importados se reemplazan sin duplicar.
- Cualquier integrante del equipo puede ejecutar el comando sin miedo a "ensuciar" la DB.

### 5.5 El ciclo de migraciones de Django

Las migraciones son la forma en que Django convierte cambios en `models.py` (Python) a cambios en la DB (SQL). Funciona así:

```
1. Cambias models.py (agregas una columna nueva, por ejemplo)
              ▼
2. python manage.py makemigrations
              ▼
   Django compara los modelos actuales contra el último estado conocido
   y genera un archivo nuevo en migrations/0002_xxxxx.py con las diferencias
              ▼
3. python manage.py migrate
              ▼
   Django toma cada migration sin aplicar y ejecuta su SQL contra la DB.
   Lleva un registro en la tabla django_migrations de cuáles ya están aplicadas
   para no repetirlas.
```

En nuestro caso, escribimos la migración inicial **a mano** (`0001_initial.py`) en lugar de generarla con `makemigrations`. ¿Por qué? Porque la EC2 estaba apagada y `makemigrations` requiere conectarse a Django con todo el entorno. Escribirla a mano hizo la migración más reproducible.

La estructura básica de una migración:

```python
class Migration(migrations.Migration):
    initial = True
    dependencies = []  # ninguna previa
    operations = [
        migrations.CreateModel(
            name="Entidad",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("cve_inegi", models.IntegerField(unique=True)),
                ("nombre", models.CharField(max_length=80)),
            ],
        ),
        # ... más CreateModel para Municipio, Delito, RegistroDelito
    ]
```

Cuando corres `migrate`, Django ejecuta:

```sql
CREATE TABLE michoacan_entidad (
    id BIGSERIAL PRIMARY KEY,
    cve_inegi INTEGER NOT NULL UNIQUE,
    nombre VARCHAR(80) NOT NULL
);
-- ... etc.
```

---

## 6. Cómo Django mueve las cosas (URL → vista → template)

Esta es la "magia" más importante de Django y la que más ahorra código.

### 6.1 La cadena URL → vista

Empezamos arriba (en `testing/urls.py`) y bajamos:

```python
# testing/urls.py — el "directorio" del edificio
urlpatterns = [
    path('admin/',     admin.site.urls),
    path('michoacan/', include("michoacan.urls")),
    #     ^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^^^^^^^^
    #     prefijo      lleva al "directorio" de la app
]
```

Cuando llega `/michoacan/nacional/`, Django ve que el prefijo `michoacan/` coincide y entrega el resto (`nacional/`) a `michoacan.urls`:

```python
# michoacan/urls.py — el "directorio" de la app
app_name = "michoacan"
urlpatterns = [
    path("",                          views.vista_mapa,           name="mapa"),
    path("nacional/",                 views.vista_nacional,       name="nacional"),
    path("api/entidades/",            views.api_entidades,        name="api_entidades"),
    path("api/delitos/",              views.api_delitos,          name="api_delitos"),
    path("api/periodos/",             views.api_periodos,         name="api_periodos"),
    path("api/totales/",              views.api_totales,          name="api_totales"),
    path("api/registros/<int:id_delito>/",          views.api_registros_delito,    name="api_registros"),
    path("api/nacional/registros/<int:id_delito>/", views.api_registros_nacional,  name="api_registros_nacional"),
]
```

El `<int:id_delito>` es un **parámetro de URL**: Django captura el número del path y se lo pasa como argumento a la vista. Si la URL es `/michoacan/api/registros/1100/`, Django llama `api_registros_delito(request, id_delito=1100)`.

El `name="mapa"` permite que otras partes del código (sobre todo los templates) generen esa URL sin tener que escribirla a mano — útil si después cambia.

### 6.2 La vista: el "qué hacer"

Una vista es una **función Python** que recibe un `request` y devuelve un `response`. Ejemplo simplificado:

```python
def api_delitos(request):
    datos = list(
        Delito.objects.values("id_delito", "nombre").order_by("nombre")
    )
    return JsonResponse({"delitos": datos})
```

Eso es todo. Django se encarga de:

- Convertir la URL en una llamada a esta función.
- Pasarle el `request` con todos los datos del HTTP request (headers, query string, body).
- Tomar lo que la función devuelve (un `JsonResponse`) y convertirlo en bytes HTTP de regreso.

### 6.3 El template: el "qué se ve"

Cuando una vista devuelve HTML, en lugar de escribir el HTML como string en Python (que sería horrible), Django usa **templates**: archivos `.html` con sintaxis especial para insertar variables y lógica.

Veamos `mapa.html` simplificado:

```html
{% extends "base.html" %}            ← reusa el navbar y footer de base.html
{% load static %}                    ← habilita la función "static"

{% block content %}
  <h1>Delitos en Michoacán</h1>
  <p>Periodo: <strong>{{ periodo_inicial }}</strong></p>
                              ↑
                       variable que viene del contexto
                       que la vista pasó (ej. "2026-04")

  <div id="mapa"></div>

  <script>
    window.URL_API_DELITOS = "{% url 'michoacan:api_delitos' %}";
                                  ↑
                                  Django pone aquí "/michoacan/api/delitos/"
                                  al renderizar. El JS lo usa sin hardcodear.
  </script>
  <script src="{% static 'michoacan/js/mapa.js' %}"></script>
                              ↑
                              Genera "/static/michoacan/js/mapa.js"
{% endblock %}
```

Cuando Django renderiza este template, **antes de enviarlo al navegador**, sustituye:

- `{{ periodo_inicial }}` → `"2026-04"` (porque la vista pasó eso en el contexto).
- `{% url 'michoacan:api_delitos' %}` → `"/michoacan/api/delitos/"`.
- `{% static 'michoacan/js/mapa.js' %}` → `"/static/michoacan/js/mapa.js"`.
- `{% extends "base.html" %}` → embebe el contenido dentro de base.html.

El navegador recibe HTML puro, sin nada de `{{ }}` ni `{% %}`. Toda la magia ocurre del lado del servidor.

### 6.4 La herencia de templates: el ahorro real

`base.html` define la estructura común:

```html
<!DOCTYPE html>
<html>
<head>
  <title>{% block title %}Zona Segura{% endblock %}</title>
</head>
<body>
  <nav>...</nav>
  <main>
    {% block content %}{% endblock %}    ← aquí se inserta el contenido específico
  </main>
  <footer>...</footer>
</body>
</html>
```

Y `mapa.html` "hereda" de base.html y solo cambia los bloques específicos:

```html
{% extends "base.html" %}
{% block title %}Mapa Michoacán{% endblock %}
{% block content %}
  <!-- aquí va el contenido del mapa -->
{% endblock %}
```

**Resultado:** el navbar, el footer y la estructura de la página están escritos UNA SOLA VEZ en `base.html`. Si mañana cambias el footer, el cambio aparece en TODAS las páginas automáticamente.

---

## 7. El frontend: Leaflet, GeoJSON y fetch

Aquí pasamos al lado del navegador. El servidor ya terminó su trabajo; ahora JavaScript toma el control.

### 7.1 Qué es Leaflet

Leaflet es una **librería JavaScript para mapas**. Te da:

- Un canvas donde dibujar el mapa (`L.map("mapa")`).
- Capa base con tiles (las "fotos" del mapa que cambian al hacer zoom).
- Capas vectoriales (polígonos, líneas) que tú puedes pintar encima.
- Manejo de eventos (zoom, click, hover).

Nosotros usamos **tiles de CARTO** (un servicio gratuito que respeta nuestro origen HTTP) como capa base, y dibujamos polígonos vectoriales encima usando GeoJSON.

### 7.2 Qué es GeoJSON

GeoJSON es un **formato estándar** (JSON) para describir geografía. Cada "feature" representa un objeto geográfico (un país, un estado, un municipio) y trae:

- `geometry`: las coordenadas (latitud/longitud) que dibujan el polígono.
- `properties`: metadatos (nombre, clave INEGI, etc.).

Ejemplo recortado para el estado de Michoacán:

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "properties": {
        "state_code": 16,
        "state_name": "Michoacán de Ocampo"
      },
      "geometry": {
        "type": "Polygon",
        "coordinates": [[[-100.4, 19.7], [-100.5, 19.8], ...]]
      }
    },
    ...
  ]
}
```

**Tenemos dos archivos GeoJSON:**

1. `mexico-estados.geojson` (32 features): contornos de los 32 estados.
2. `michoacan.geojson` (113 features): contornos de los 113 municipios de Michoacán.

Esos archivos los descargamos UNA VEZ y los servimos desde `/static/`. El navegador los pide, los pintas con Leaflet, y listo.

### 7.3 Fetch: cómo el JS pide datos a Django sin recargar la página

`fetch()` es una función nativa de JavaScript que hace peticiones HTTP **desde el navegador**. La diferencia con cargar una nueva página es que `fetch` NO recarga; trae datos en background y los procesa con JS.

Flujo en `mapa_nacional.js`:

```javascript
async function cargarInicial() {
    // 3 fetches en paralelo (Promise.all = espera a que terminen los 3)
    const [geojson, delitos, periodos] = await Promise.all([
        fetch(window.URL_GEOJSON_NAC).then(r => r.json()),
        fetch(window.URL_API_DELITOS).then(r => r.json()),
        fetch(window.URL_API_PERIODOS).then(r => r.json()),
    ]);
    geojsonCache = geojson;            // guardamos en variable global
    llenarSelectorDelitos(delitos.delitos);
    llenarSelectorPeriodos(periodos.periodos);
    dispararRender();
}
```

Cada `fetch` es un GET HTTP. Django responde en JSON. Cuando los 3 vuelven, llenamos los selectores y disparamos el render del mapa.

### 7.4 Cómo coloreamos los polígonos

Cuando el usuario elige un delito (ej. "Homicidio doloso"), el JS hace:

```javascript
async function render(idDelito, periodo) {
    // 1. Pide los datos del delito al servidor
    const url = `/michoacan/api/nacional/registros/${idDelito}/?periodo=${periodo}`;
    const data = await fetch(url).then(r => r.json());
    // data.registros = { "16": { carpetas: 187, entidad: "Michoacán" }, ... }

    // 2. Calcula la escala de color (5 cubetas verde→rojo)
    const carpetas = Object.values(data.registros).map(r => r.carpetas).sort();
    const cortes = calcularCortes(carpetas);   // [20, 50, 100, 200] por ejemplo
    const colorDe = n => /* ... mira cortes y devuelve un color ... */;

    // 3. Aplica el color a cada polígono del GeoJSON
    capaEstados.eachLayer(layer => {
        const cve = layer.feature.properties.state_code;   // 1..32
        const reg = data.registros[String(cve)];
        layer.setStyle({
            fillColor: reg ? colorDe(reg.carpetas) : "#cccccc"
        });
    });
}
```

**Pieza clave:** `layer.setStyle({...})` cambia el color del polígono **in-place**, sin re-crear el SVG. Eso le permite a CSS aplicar `transition: fill 0.4s ease` y hacer fade entre colores.

### 7.5 El click handler

Cuando el usuario hace click en un estado:

```javascript
layer.on('click', () => {
    mostrarDetalle("entidad", cve);   // cve = clave del estado
});

async function mostrarDetalle(tipo, cve) {
    const url = `/michoacan/api/totales/?cve_entidad=${cve}`;
    const data = await fetch(url).then(r => r.json());
    // data.totales = lista de todos los delitos con sus carpetas

    document.getElementById("detalle-click").innerHTML = `
        <h3>${data.ambito.nombre}</h3>
        <ul>
            ${data.totales.map(t =>
                `<li>${t.nombre}: ${t.carpetas} carpetas</li>`
            ).join("")}
        </ul>
    `;
}
```

El panel lateral se llena dinámicamente. Sin recargar página, sin ir al servidor por la página completa — solo pide los datos específicos.

---

## 8. Seguridad: las decisiones que protegen el sistema

Esta sección suele ignorarse en proyectos académicos, pero vale la pena entenderla porque toca decisiones técnicas reales.

### 8.1 Las credenciales NO viven en el código

El archivo `.env` (en la EC2, NO en Git) tiene los secretos:

```
DJANGO_SECRET_KEY=VhTKAoxhGRqoGKQJFek6hZwxsoFn-0uxAL6...
DB_PASSWORD=LGjfFQlAuzRRmhYit5ZLnoKVjhD0
```

Reglas que aplicamos:

- `.env` tiene permisos `600` (solo el usuario `ec2-user` puede leerlo).
- `.env` está en `.gitignore` → nunca se sube a GitHub.
- `.env.example` (la plantilla) sí está en Git, pero con valores placeholder.

Si alguien clona el repo de GitHub, puede ver el código pero **no puede conectarse a nuestra DB** porque no tiene la password.

### 8.2 Cómo Postgres autentica al usuario

PostgreSQL tiene un archivo `pg_hba.conf` que define **cómo se autentican las conexiones** según de dónde vengan:

```
local   all   all                   peer            ← conexión por socket Unix
host    all   all   127.0.0.1/32    scram-sha-256   ← conexión TCP local
host    all   all   ::1/128         scram-sha-256   ← TCP local IPv6
```

- **`peer`** verifica que el usuario UNIX coincida con el usuario Postgres. Si Django corre como `ec2-user` pero quiere conectarse como `zona_segura_user`, falla.
- **`scram-sha-256`** verifica con password. Funciona para cualquier usuario que presente el hash correcto.

**Decisión clave** que tomamos: en `.env` ponemos `DB_HOST=127.0.0.1` (no `localhost`). Eso fuerza TCP loopback (la segunda regla), evitando `peer`. **Cero modificaciones a `pg_hba.conf`** — todo funciona con la config de fábrica.

### 8.3 SQL injection: cómo Django la previene

Imagina que escribieras esto (NUNCA hagas esto):

```python
# MAL: construye SQL con string concatenation
cve = request.GET["cve"]
sql = f"SELECT * FROM entidad WHERE cve_inegi = {cve}"
cursor.execute(sql)
```

Si un atacante mete `cve=1; DROP TABLE entidad`, se ejecutaría `DROP TABLE`. **Catastrófico.**

Django ORM hace esto:

```python
# BIEN: el ORM parametriza la query
Entidad.objects.filter(cve_inegi=request.GET["cve"])
```

Internamente, Django manda el SQL con placeholders y el valor por separado:

```
SQL:  SELECT * FROM entidad WHERE cve_inegi = $1
VAL:  ["1; DROP TABLE entidad"]
```

Postgres ve `$1` como un valor literal, NO como código. Imposible escapar.

### 8.4 ALLOWED_HOSTS: el cinturón de seguridad de Django

Django solo responde a requests cuyo header `Host` coincida con `ALLOWED_HOSTS`. Si DEBUG=False y alguien manda un request con `Host: malicioso.com`, Django responde 400 (Bad Request) y no procesa nada.

¿Por qué? Porque sin esto, alguien podría redirigir tráfico a tu app (DNS rebinding) o explotar URLs absolutas que Django genera (ej. en emails de reset de password).

Nuestra config:

```python
ALLOWED_HOSTS = [
    "3.210.28.15",                                       # EC2 Humberto
    "ec2-3-210-28-15.compute-1.amazonaws.com",
    "3.134.138.142",                                     # EC2 Yair (Elastic IP)
    "ec2-3-134-138-142.us-east-2.compute.amazonaws.com",
    "127.0.0.1",
    "localhost",
]
```

### 8.5 CSRF: protección contra cross-site request forgery

Django incluye automáticamente un token CSRF en formularios POST. Si alguien intenta hacer un POST desde otro sitio (un ataque CSRF), no tiene el token y Django lo rechaza.

En nuestro caso, **todas las vistas son GET** (solo lectura). El CSRF aplica más a formularios. Pero el middleware está activo por si en el futuro agregamos un endpoint POST (ej. para que un admin importe un CSV desde la web).

### 8.6 DEBUG=False en producción

Cuando `DEBUG=True`, si una vista lanza una excepción, Django muestra una **página de error con el traceback completo**: rutas de archivos, configuración, variables… Información oro para un atacante.

En la EC2 ponemos `DJANGO_DEBUG=False` en `.env`. Si algo falla, el usuario ve un "500 Server Error" genérico y nosotros revisamos el log de gunicorn (`~/gunicorn-error.log`).

### 8.7 El puerto 5432 (Postgres) NO está abierto al internet

El Security Group de la EC2 abre:

- TCP 22 (SSH) — para administración.
- TCP 6285 (gunicorn) — para servir la app.

**No** abre 5432. Postgres está accesible solo desde dentro de la EC2 misma (vía `127.0.0.1`). Si alguien fuera intenta `psql -h 3.134.138.142`, el firewall bloquea antes de llegar.

Es un patrón estándar de "DB no expuesta": solo la app puede tocarla, y la app está protegida por su propia autenticación.

---

## 9. Operación: gunicorn, tmux, WhiteNoise y el OOM que casi nos rompe

### 9.1 Gunicorn: el "servidor de aplicación"

Django por sí solo no está listo para producción. Necesita un **servidor WSGI** que:

- Acepte conexiones HTTP del puerto que indiquemos.
- Mantenga varios procesos worker en paralelo.
- Maneje señales del sistema (reload, restart, shutdown).
- Capture errores y reinicie workers crasheados.

**Gunicorn** hace todo eso. Lo lanzamos así:

```bash
gunicorn testing.wsgi:application \
  --bind 0.0.0.0:6285 \
  --workers 2 \
  --access-logfile /home/ec2-user/gunicorn-access.log \
  --error-logfile /home/ec2-user/gunicorn-error.log
```

- `testing.wsgi:application`: dónde encontrar la app Django (el archivo `testing/wsgi.py`, variable `application`).
- `--bind 0.0.0.0:6285`: escucha en todas las interfaces de red en el puerto 6285.
- `--workers 2`: 2 procesos worker. La regla es `(2 × CPU) + 1`; con 1 CPU, 2-3 workers es óptimo.
- `--access-logfile` y `--error-logfile`: dónde guardar los logs.

Con 2 workers, hasta 2 requests se atienden en paralelo. Si llegan más, esperan en cola.

### 9.2 tmux: el "screen multiplexer" que mantiene gunicorn vivo

Problema: si lanzamos gunicorn desde una sesión SSH y cerramos el SSH, normalmente el proceso muere (porque pertenece al "session group" del SSH).

Solución: **tmux** es un programa que crea sesiones independientes del SSH. Lanzas tmux, lanzas tu programa adentro, y aunque cierres el SSH, tmux y todo lo que corre dentro sigue vivo.

```bash
tmux new-session -d -s zona-segura "/home/ec2-user/run-gunicorn.sh"
```

- `new-session -d`: crea una sesión nueva y la deja en background (`-d` = detached).
- `-s zona-segura`: la sesión se llama "zona-segura" (puedes verla con `tmux ls`).
- El comando dentro arranca gunicorn.

### 9.3 linger: el truco que hace que tmux realmente sobreviva

Aún con tmux, hay un detalle más. En Linux moderno con systemd, cuando un usuario cierra sesión, **systemd mata sus procesos** salvo que el usuario tenga **linger** habilitado.

Lo activamos UNA SOLA VEZ:

```bash
sudo loginctl enable-linger ec2-user
```

Eso le dice a systemd: "ec2-user puede tener procesos corriendo aunque no esté logueado". Después de eso, tmux + gunicorn sobreviven al cierre del SSH y a los reboots de la instancia (siempre que sea ejecutado de nuevo tras el boot).

### 9.4 WhiteNoise: cómo servir archivos estáticos sin nginx

En desarrollo, Django sirve `/static/*` solo (cuando `DEBUG=True`). En producción, `DEBUG=False` y Django **se niega** a servir static. La razón es que servir archivos no es el trabajo de Django; debería hacerlo un servidor más eficiente (nginx).

Pero instalar y configurar nginx solo para esto es overkill. La alternativa es **WhiteNoise**, un middleware que:

- Lee los archivos de `staticfiles/` (la carpeta que genera `collectstatic`).
- Los sirve directamente con los headers correctos (cache, content-type).
- Está dentro de Django como middleware, no es un servicio aparte.

En `settings.py`:

```python
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   ← justo después de Security
    "django.contrib.sessions.middleware.SessionMiddleware",
    ...
]
```

Cuando una request llega a `/static/michoacan/js/mapa.js`, WhiteNoise la intercepta antes de que Django la procese y devuelve el archivo directamente desde disco. Es muy rápido y suficiente para nuestro tráfico.

### 9.5 El OOM que casi nos rompe (lección importante)

Durante el deploy v2.2, la importación de los 28 CSVs (~1.17M filas) **mató silenciosamente al proceso** sin error visible. La tmux session moría, el log quedaba vacío, la DB en 0 registros.

**Diagnóstico:** la versión original de `importar_csv` cargaba TODOS los CSVs a memoria antes de hacer `bulk_create`:

```python
filas_por_periodo = defaultdict(list)
for entrada in archivos:               # 28 archivos
    with entrada.open() as f:
        for fila in csv.DictReader(f):
            filas_por_periodo[fila["periodo"]].append(fila)
# ... ahora bulk_create con todo
```

Eso consumía ~500 MB de RAM. En una `t2.micro` con 1 GB total y Postgres tomando ~300 MB, el kernel disparó el **OOM-killer**: el proceso que más memoria consume se mata sin aviso.

**Fix** (commit `1d7664b`): procesar **un archivo a la vez**.

```python
for entrada in archivos:
    with entrada.open() as f:
        filas = list(csv.DictReader(f))   # solo un archivo
    with transaction.atomic():
        # ... bulk_create de este periodo
    del filas   # libera memoria explícitamente
```

Pico de RAM bajó de ~500 MB a ~30 MB. Trade-off: ahora la transacción no es global; si falla a la mitad, los periodos ya importados quedan. Para el contexto académico es preferible (puedes reintentar solo lo que falló).

**Lección general:** en instancias pequeñas (`t2.micro`, `t3.micro`), procesar datos en streaming (poco a poco) en lugar de cargar todo a memoria es obligatorio.

---

## 10. Por qué Django con templates fue una buena decisión

Llegado este punto, vale la pena preguntarse: **¿por qué no usamos algo más moderno, como React + FastAPI?**

### 10.1 Lo que tendríamos que escribir con la alternativa

| Capa | Lo que tenemos (Django) | Lo que necesitaríamos (React + FastAPI) |
|---|---|---|
| Backend routing | 8 líneas en `urls.py` | Igual, 8 endpoints |
| ORM | Django ORM (built-in) | SQLAlchemy + Alembic (separados) |
| Templates | Django templates (built-in) | Jinja2 o frontend separado |
| Admin UI | 18 líneas → admin completo | Construirla a mano (semanas) |
| Auth | Cookies de Django (built-in) | JWT + refresh tokens + middleware |
| Static files | WhiteNoise (1 línea) | CDN + cache invalidation + hashing |
| Build step | Ninguno | `npm install` + Vite + watch |
| Hot reload | `runserver` lo trae | Vite dev server + config |
| **Dependencias** | **5 paquetes Python** | **~1,000+ con node_modules** |
| **Tamaño del repo** | **~10 MB sin data** | **200+ MB con node_modules** |

### 10.2 Para qué tipo de proyecto Django brilla

Django + templates es el "sweet spot" cuando:

- La UI **no necesita interactividad rica del lado cliente** (no es un editor estilo Figma).
- Hay **muchos formularios y vistas server-rendered** (CRUDs, dashboards, reportes).
- Necesitas un **admin** para que personas no técnicas inspeccionen datos.
- El equipo es **pequeño** (1-3 personas) y no quieres separar frontend/backend.

Nuestro caso encaja perfecto:

- Solo necesitamos interactividad puntual (el mapa Leaflet). Eso lo hace el JS embebido.
- Pocos formularios, mucha lectura.
- Roman (Tester) usa `/admin/` para validar datos sin escribir SQL.
- Somos 3 personas y todos tocamos backend y frontend.

### 10.3 Cuándo NO usaríamos Django

- Si el frontend fuera muy complejo (chat en tiempo real, edición colaborativa, mucha animación), React/Vue ganan porque manejan estado del cliente mejor.
- Si la API se consumiera desde **móvil + web + terceros**, conviene una API JSON pura (FastAPI o DRF) y un frontend completamente separado.
- Si el equipo tuviera roles muy distintos (frontend y backend desarrollándose en paralelo), las APIs JSON desacoplan el trabajo.

Ninguno aplica a nuestro caso, así que Django ganó.

---

## 11. Glosario de términos

| Término | Definición sencilla |
|---|---|
| **ORM** | "Object-Relational Mapper". El traductor entre Python (clases) y SQL (tablas). |
| **WSGI** | "Web Server Gateway Interface". El estándar Python para que servidores HTTP hablen con apps Python. Gunicorn habla WSGI, Django ofrece WSGI. |
| **Middleware** | Una capa que intercepta requests/responses para procesar algo común (auth, logging, compresión, etc.). |
| **Foreign Key (FK)** | Columna en una tabla que apunta al `id` de otra tabla. Cómo relacionas datos. |
| **Migración** | Archivo Python que describe un cambio en el esquema de la DB (crear tabla, agregar columna, etc.). |
| **Índice** | Estructura auxiliar de la DB que acelera queries con `WHERE`. Como el índice alfabético al final de un libro. |
| **Idempotencia** | Propiedad de un comando que produce el mismo resultado aunque lo ejecutes varias veces. |
| **Transacción** | Bloque de queries que ocurren como UNA SOLA cosa (todo o nada). |
| **JSON** | Formato de texto para representar datos estructurados. Lo que Django responde en las APIs. |
| **GeoJSON** | JSON especializado para geografía (puntos, líneas, polígonos). |
| **Tile** | Pieza cuadrada del mapa (256×256 px). Cuando haces zoom, el mapa carga más tiles. |
| **CDN** | "Content Delivery Network". Servidor distribuido que sirve archivos estáticos rápidamente desde la ubicación más cercana al usuario. |
| **Elastic IP** | IP pública fija que AWS te asigna; sobrevive a reboots de la instancia. Sin ella, AWS reasigna IPs nuevas. |
| **Security Group** | Firewall lógico de AWS. Define qué puertos están abiertos y desde qué IPs. |
| **OOM-killer** | "Out Of Memory killer". Cuando Linux se queda sin RAM, mata al proceso que más consume. |
| **systemd** | El sistema de servicios de Linux moderno. Arranca y supervisa procesos. |
| **linger** | Configuración de systemd que permite a un usuario tener procesos corriendo aunque no esté logueado. |
| **scram-sha-256** | Método moderno de autenticación de Postgres con password. Reemplaza al deprecated `md5`. |
| **CSRF** | "Cross-Site Request Forgery". Ataque donde un sitio malicioso te hace enviar requests a otro sitio donde estás logueado. |
| **SPA** | "Single Page Application". App web donde toda la navegación ocurre en JS sin recargar la página (React, Vue). |

---

## 12. Mapa mental final

```
                            ZONA SEGURA - Mapa de delitos en México
                                          │
              ┌───────────────────────────┼───────────────────────────┐
              │                           │                           │
        INFRAESTRUCTURA               BACKEND                       FRONTEND
              │                           │                           │
   ┌──────────┼──────────┐         ┌──────┼──────┐            ┌──────┼──────┐
   │          │          │         │      │      │            │      │      │
   EC2     PostgreSQL   tmux    Django  ORM   templates   Leaflet  fetch  GeoJSON
   │      (4 tablas)   linger     │      │       │           │      │       │
   │           │                  ▼      ▼       ▼           ▼      ▼       ▼
   IP        índices            urls  views    base.html   capa   APIs   estados/
   Elastic   bulk_create        │      │       mapa.html   vector JSON   municipios
   3.134.    SCRAM            8 rutas 6 APIs  nacional.html (SVG)
   138.142   IDs únicos
   │
   ├── Security Group (TCP 22, 6285)
   ├── Gunicorn (2 workers)
   ├── WhiteNoise (static files)
   └── 1.169.532 registros (28 periodos)
```

---

## Para cerrar

Si llegaste hasta aquí, ya tienes el modelo mental completo del proyecto. Las decisiones técnicas que tomamos no son arbitrarias — cada una resuelve un problema concreto:

- **Postgres en la EC2 (no SQLite, no RDS):** balance entre servicio real y simpleza operacional.
- **Normalización en 4 tablas:** ahorro de disco y rapidez de queries.
- **Índice `(periodo, delito)`:** la query del mapa baja de 150 ms a <50 ms.
- **DB_HOST=127.0.0.1 (no localhost):** evita modificar `pg_hba.conf`.
- **WhiteNoise (no nginx):** static files sin un servicio extra.
- **tmux + linger (no systemd unit):** persistencia ligera, sin sudo.
- **Importación streaming:** evita OOM en t3.micro.
- **Django + templates (no SPA):** sweet spot para el alcance del proyecto.

Cada decisión está documentada en su propio archivo dentro de `docs/`, pero este documento debería darte el "mapa" para navegar todo lo demás.

---

## Documentos relacionados

| Documento | Tema específico |
|---|---|
| [`00-arquitectura.md`](00-arquitectura.md) | Diagrama y decisiones generales |
| [`01-limpieza-csv.md`](01-limpieza-csv.md) | Pipeline de descarga + limpieza |
| [`02-modelo-datos.md`](02-modelo-datos.md) | Esquema de las 4 tablas |
| [`03-api-vistas.md`](03-api-vistas.md) | Contrato de las 6 APIs JSON |
| [`04-frontend-mapa.md`](04-frontend-mapa.md) | Lógica de Leaflet |
| [`05-deploy-ec2.md`](05-deploy-ec2.md) | Procedimiento de despliegue |
| [`06-vista-nacional.md`](06-vista-nacional.md) | Vista nacional y panel totales |
| [`resumen-ejecutivo-arquitectura.md`](resumen-ejecutivo-arquitectura.md) | Resumen consolidado |
| [`reporte-final-infraestructura-db.md`](reporte-final-infraestructura-db.md) | Reporte ejecutivo de DB |
| [`reportes-equipo/`](reportes-equipo/) | Reportes individuales |

---

**Fin de la guía.**
