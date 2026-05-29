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






##Diagrama AWS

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

El argumento `testing.wsgi:application` le indica a Gunicorn dónde encontrar la aplicación: dentro del archivo `testing/wsgi.py` hay una variable llamada `application` que Django expone como punto de entrada estándar.

### Django — el que decide qué hacer con cada visita


### PostgreSQL  es la base de datos relacional donde viven los millones de registros. Django se comunica con ella mediante un protocolo estándar, sobre la red interna de la máquina (`127.0.0.1`, que es la dirección que cada computadora usa para hablar consigo misma).


### WhiteNoise — el que sirve los archivos estáticos

Cuando Django está en modo producción (con `DEBUG=False`), no sirve archivos estáticos como CSS, JavaScript o imágenes. **WhiteNoise** es un complemento que se instala dentro de Django y se encarga de atender esas peticiones. Cuando el navegador pide `/static/michoacan/css/mapa.css`, WhiteNoise lo lee directo de disco y lo entrega sin tocar el resto de la aplicación. Así evitamos tener que instalar y configurar un servidor adicional como nginx.

### Elastic IP — la dirección estable

La EC2 tiene asignada una IP pública fija llamada **Elastic IP** (`3.134.138.142`). Sin esto, AWS asigna una IP nueva cada vez que la máquina se reinicia, lo que nos obligaría a actualizar la configuración del proyecto y a avisar al equipo cada vez. Con Elastic IP la dirección se mantiene aunque la instancia se apague y prenda.



## Flujo A — Cómo entran los datos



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
   Mapa listo
```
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


## Cómo está organizado el código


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

**Dependencias de Python:** 5 paquetes (`django`, `psycopg2-binary`, `python-dotenv`, `whitenoise`, `gunicorn`). 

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
