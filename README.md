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
- Selector de **periodo** (preparado para múltiples snapshots; hoy `2026-04`).
- Visualización acotada al territorio mexicano.
- Tooltip con métricas al pasar el cursor.
- Escala de color adaptativa (cuantiles) con leyenda dinámica.

## Fuente de datos

| Campo | Descripción |
|---|---|
| Origen | Observatorio Nacional Ciudadano (ONC) — `delitosmexico.onc.org.mx` |
| Distribución | CSV `onc-datos-abiertos.csv` (42,670 filas, 32 entidades) |
| Periodo cargado | `2026-04` (snapshot mensual) |
| Variables | Municipio (INEGI), tipo de delito, carpetas, tasa /100k habitantes |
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
│   ├── views.py                      — vistas (Michoacán + nacional) + 5 APIs JSON
│   ├── urls.py
│   ├── admin.py
│   ├── management/commands/
│   │   ├── limpiar_csv.py            — limpia el CSV (todas las entidades)
│   │   └── importar_csv.py           — carga a Postgres de forma idempotente
│   ├── static/michoacan/
│   │   ├── js/mapa.js                — mapa Michoacán (municipios)
│   │   ├── js/mapa_nacional.js       — mapa nacional (entidades)
│   │   ├── css/mapa.css
│   │   └── geo/                      — GeoJSON municipios + estados
│   └── templates/michoacan/
│       ├── mapa.html
│       └── nacional.html
├── data/onc-2026-04.csv              — CSV crudo de la ONC
├── docs/                             — resúmenes ejecutivos + reportes por integrante
├── scripts/run-gunicorn.sh           — wrapper para tmux en producción
├── templates/base.html               — layout compartido
├── testing/                          — proyecto Django (settings, urls, wsgi)
├── .env.example
├── requirements.txt
└── manage.py
```

## Documentación

| Doc | Tema |
|---|---|
| [`docs/00-arquitectura.md`](docs/00-arquitectura.md) | Diagrama y decisiones |
| [`docs/01-limpieza-csv.md`](docs/01-limpieza-csv.md) | Comandos de ingesta |
| [`docs/02-modelo-datos.md`](docs/02-modelo-datos.md) | Esquema de tablas |
| [`docs/03-api-vistas.md`](docs/03-api-vistas.md) | Endpoints JSON |
| [`docs/04-frontend-mapa.md`](docs/04-frontend-mapa.md) | Mapa Leaflet de Michoacán |
| [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md) | Despliegue en producción |
| [`docs/06-vista-nacional.md`](docs/06-vista-nacional.md) | Mapa nacional y selector de periodo |
| [`docs/reportes-equipo/`](docs/reportes-equipo/) | Reporte individual de cada integrante |
