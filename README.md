# Proyecto Zona Segura — TecniEnes

**Materia:** Cómputo en la Nube — ENES Morelia, UNAM

**Equipo:**
- Humberto Medina Verduzco — Líder de Tecnología
- Pablo Adolfo Mijangos Pimienta — Developer
- Roman Yair Ortega Mendoza — Tester

---

## Versiones del proyecto

| Versión | Rama | Estado | Descripción |
|---|---|---|---|
| **v1** | `main` | Histórica | Apps `polls`, `core`, `xrayflares`. Descarga el CSV de homicidios en cada request y renderiza HTML inline. Sirve como referencia académica. |
| **v2** | `v2-michoacan` | **Activa** | App nueva `michoacan/`: mapa coroplético de los 114 municipios de Michoacán con datos del Observatorio Nacional Ciudadano (ONC), persistidos en PostgreSQL. |

Ambas versiones coexisten en el repo: las apps viejas no se eliminan.

---

## v2 — Mapa coroplético de Michoacán

### ¿Qué hace?

Muestra un mapa interactivo (Leaflet) de los **114 municipios de Michoacán**
coloreado por la tasa de delitos por cada 100,000 habitantes. El usuario
puede cambiar el tipo de delito (17 categorías de la ONC: homicidio doloso,
feminicidio, extorsión, robos, violencia familiar, etc.) y el mapa
recolorea en menos de un segundo.

### Fuente de datos

| Campo | Descripción |
|---|---|
| Origen | Observatorio Nacional Ciudadano (ONC) — `delitosmexico.onc.org.mx` |
| Distribución | CSV `onc-datos-abiertos.csv` (42,670 filas, 32 entidades) |
| Periodo cargado | **2026-04** (snapshot mensual) |
| Variables | Municipio (INEGI), tipo de delito, carpetas, tasa /100k habitantes |
| Filas para Michoacán | 1,938 (114 municipios × 17 delitos × 1 periodo) |

### Arquitectura

```
EC2 ubuntu@3.210.28.15  (puerto 6285)
   ├── gunicorn + Django (app michoacan/)
   ├── PostgreSQL (DB: zona_segura)
   └── GeoJSON municipios Michoacán (INEGI, servido como static)
```

### Tecnologías

| Componente | Tecnología |
|---|---|
| Backend | Django 5.2 / Python 3 |
| Base de datos | PostgreSQL 14+ (en la misma EC2) |
| Ingesta de datos | `csv` estándar + comandos de management Django |
| Frontend | Leaflet 1.9 + Bootstrap 5 (ambos CDN) |
| Servidor | gunicorn (2 workers) |
| Infraestructura | AWS EC2 (Ubuntu) |
| Control de versiones | Git / GitHub (rama `v2-michoacan`) |

### Quick start (local con SQLite, sin Postgres)

```bash
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura-
git checkout v2-michoacan

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Modo desarrollo sin Postgres:
echo "DB_ENGINE=sqlite" > .env
python manage.py migrate
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py runserver 0.0.0.0:6285
```

Abrir: <http://localhost:6285/michoacan/>

### Deploy en EC2 (Postgres real)

Ver [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md) para el procedimiento
completo paso a paso.

### Documentación

| Documento | Tema |
|---|---|
| [`docs/00-arquitectura.md`](docs/00-arquitectura.md) | Diagrama y decisiones de diseño |
| [`docs/01-limpieza-csv.md`](docs/01-limpieza-csv.md) | Comandos de limpieza e ingesta |
| [`docs/02-modelo-datos.md`](docs/02-modelo-datos.md) | Modelos Django y admin |
| [`docs/03-api-vistas.md`](docs/03-api-vistas.md) | Vistas y endpoints JSON |
| [`docs/04-frontend-mapa.md`](docs/04-frontend-mapa.md) | Mapa Leaflet y JS |
| [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md) | Despliegue paso a paso |
| [`docs/reportes-equipo/`](docs/reportes-equipo/) | Reporte individual de cada integrante |

---

## Estructura del repositorio

```
Zona-Segura-/
├── michoacan/              ← APP NUEVA v2 (mapa coroplético)
│   ├── models.py           — Municipio, Delito, RegistroDelito
│   ├── views.py            — vista mapa + 3 endpoints JSON
│   ├── urls.py
│   ├── management/commands/
│   │   ├── limpiar_csv.py  — filtra y repara el CSV de la ONC
│   │   └── importar_csv.py — vuelca a la DB de forma idempotente
│   ├── static/michoacan/   — JS Leaflet, CSS, GeoJSON
│   └── templates/michoacan/mapa.html
├── polls/, core/, xrayflares/  ← APPS HEREDADAS v1 (sin tocar)
├── testing/                — settings.py y urls.py del proyecto
├── data/                   — CSV original y CSV limpio
├── docs/                   — resúmenes ejecutivos y reportes
├── templates/base.html     — layout compartido
├── .env.example            — plantilla de credenciales
└── requirements.txt
```
