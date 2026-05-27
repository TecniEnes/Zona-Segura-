# Proyecto Zona Segura — TecniEnes

Mapa coroplético interactivo de delitos en México con foco en Michoacán.

**Materia:** Cómputo en la Nube — ENES Morelia, UNAM

**Equipo:**
- Humberto Medina Verduzco — Líder de Tecnología
- Pablo Adolfo Mijangos Pimienta — Developer
- Roman Yair Ortega Mendoza — Tester

## Versiones del repositorio

| Versión | Rama | Estado | Descripción |
|---|---|---|---|
| v1 | `main` | Histórica | Apps de ejemplo del curso (polls, core, xrayflares) que descargaban un CSV remoto en cada request. Se conserva como referencia académica. |
| **v2** | `v2-michoacan` | **Activa** | Reescritura completa: una sola app `michoacan/`, PostgreSQL, mapa coroplético Leaflet, vista nacional y vista de Michoacán a nivel municipio. |

## ¿Qué hace v2?

Dos mapas coropléticos interactivos basados en datos del **Observatorio Nacional Ciudadano (ONC)**:

1. **Mapa nacional** (`/michoacan/nacional/`) — pinta las **32 entidades federativas** según el número total de carpetas de investigación abiertas para el tipo de delito seleccionado.
2. **Mapa de Michoacán** (`/michoacan/`) — pinta los **113 municipios** de Michoacán según la tasa por 100k habitantes para el delito y periodo elegidos.

Ambos mapas:
- Selector dinámico de **tipo de delito** (17 categorías ONC).
- Selector de **periodo año-mes** (28 snapshots de 2024-01 a 2026-04).
- Visualización acotada al territorio mexicano (`maxBounds` de Leaflet).
- **Transiciones CSS** al recolorear y **hover** con realce.
- **Click** en estado/municipio: panel lateral con desglose por delito.
- Panel "Total por clasificación" con barra de proporción animada.
- Tile **CARTO** (sin issue de Referer en HTTP).
- Escala de color adaptativa (cuantiles) con leyenda dinámica.

## Fuente de datos

| Campo | Descripción |
|---|---|
| Origen | Observatorio Nacional Ciudadano (ONC) — `delitosmexico.onc.org.mx` |
| Endpoint | `v1.0/export/csv?delito=0&year=&period=&inegiEntidad=0&inegiMunicipality=0&group=month&search=` (requiere `Referer`) |
| Distribución | 28 CSVs mensuales `onc-YYYY-MM.csv` (~3 MB cada uno, ~1.19 M registros totales) |
| Periodo cargado | **2024-01 … 2026-04** (28 snapshots mensuales) |
| Variables | Entidad/Municipio (INEGI), tipo de delito, carpetas, tasa /100k habitantes |
| GeoJSON municipios MX (Michoacán) | [`PhantomInsights/mexico-geojson`](https://github.com/PhantomInsights/mexico-geojson) — CC-BY |
| GeoJSON estados MX | [`strotgen/mexico-leaflet`](https://github.com/strotgen/mexico-leaflet) |

## Arquitectura

```
EC2 ubuntu@3.210.28.15 (puerto 6285)
   ├── gunicorn + Django 5.2 (app michoacan/)
   ├── PostgreSQL 16 (DB: zona_segura)
   ├── WhiteNoise sirve GeoJSON + JS + CSS
   └── tmux + linger para persistencia
```

| Componente | Tecnología |
|---|---|
| Backend | Django 5.2 / Python 3.12 |
| Base de datos | PostgreSQL 16 (en la misma EC2, TCP loopback) |
| Frontend | Leaflet 1.9 + Bootstrap 5 (CDN, sin npm) |
| Servidor | gunicorn 26 + WhiteNoise |
| Infraestructura | AWS EC2 (Ubuntu 24.04) |
| Control de versiones | Git / GitHub (rama `v2-michoacan`) |

## Quick start local

```bash
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura-
git checkout v2-michoacan

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Para desarrollo sin Postgres, usa SQLite:
echo "DB_ENGINE=sqlite" > .env
python manage.py migrate
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py runserver 0.0.0.0:6285
```

Abre <http://localhost:6285/michoacan/> (mapa Michoacán) o <http://localhost:6285/michoacan/nacional/> (mapa nacional).

## Deploy en EC2

Procedimiento completo paso a paso en [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md).

## Estructura del repositorio

```
Zona-Segura-/  (rama v2-michoacan)
├── michoacan/                        ← App principal
│   ├── models.py                     — Entidad, Municipio, Delito, RegistroDelito
│   ├── views.py                      — 2 vistas HTML + 6 APIs JSON (incl. /api/totales/)
│   ├── urls.py
│   ├── admin.py
│   ├── management/commands/
│   │   ├── descargar_csvs.py         — baja snapshots de la ONC mes a mes
│   │   ├── limpiar_csv.py            — limpia todos los CSVs en data/
│   │   └── importar_csv.py           — carga a Postgres de forma idempotente
│   ├── static/michoacan/
│   │   ├── js/mapa.js                — mapa Michoacán (municipios + click + transiciones)
│   │   ├── js/mapa_nacional.js       — mapa nacional (entidades + click + transiciones)
│   │   ├── css/mapa.css              — transiciones, tabla totales, panel detalle
│   │   └── geo/                      — GeoJSON municipios + estados
│   └── templates/michoacan/
│       ├── mapa.html                 — selectores + mapa + panel totales + panel detalle
│       └── nacional.html             — idem para nivel nacional
├── data/                             — onc-YYYY-MM.csv (28 archivos al cargar histórico)
├── docs/                             — resúmenes ejecutivos + reportes por integrante
├── scripts/run-gunicorn.sh           — wrapper para tmux en producción
├── templates/base.html               — layout compartido (navbar Nacional/Michoacán)
├── testing/                          — proyecto Django (settings, urls, wsgi)
├── .env.example
├── requirements.txt                  — 5 paquetes Python
└── manage.py
```

## Documentación

| Doc | Tema |
|---|---|
| [`docs/guia-tecnica-flujo-completo.md`](docs/guia-tecnica-flujo-completo.md) | **Guía para el equipo** — flujo técnico completo en lenguaje sencillo (lectura recomendada) |
| [`docs/resumen-ejecutivo-arquitectura.md`](docs/resumen-ejecutivo-arquitectura.md) | **Documento consolidado** con todo el stack, decisiones y paso a paso |
| [`docs/reporte-final-infraestructura-db.md`](docs/reporte-final-infraestructura-db.md) | **Reporte final** específico de infraestructura DB en EC2 (12 secciones extensas) |
| [`docs/00-arquitectura.md`](docs/00-arquitectura.md) | Diagrama y decisiones |
| [`docs/01-limpieza-csv.md`](docs/01-limpieza-csv.md) | Descarga + comandos de ingesta |
| [`docs/02-modelo-datos.md`](docs/02-modelo-datos.md) | Esquema de tablas |
| [`docs/03-api-vistas.md`](docs/03-api-vistas.md) | Endpoints JSON (6 APIs) |
| [`docs/04-frontend-mapa.md`](docs/04-frontend-mapa.md) | Mapas Leaflet + interactividad |
| [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md) | Despliegue en producción |
| [`docs/06-vista-nacional.md`](docs/06-vista-nacional.md) | Vista nacional + selector año + panel totales |
| [`docs/reportes-equipo/`](docs/reportes-equipo/) | Reporte individual de cada integrante |
