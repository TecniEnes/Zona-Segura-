# 00 — Arquitectura general

**Fecha:** 2026-05-25
**Versión:** v2 (rama `v2-michoacan`)
**Equipo:** Humberto Medina (Líder Tec.), Pablo Mijangos (Developer), Roman Ortega (Tester)

## Objetivo

Reemplazar la v1 (apps `polls`, `core`, `xrayflares` con CSV descargado en
caliente y sin persistencia) por un mapa coroplético interactivo que muestre
la incidencia delictiva en los 114 municipios de Michoacán para el periodo
2026-04, usando datos del Observatorio Nacional Ciudadano (ONC).

## Diagrama

```
┌──────────────────────────────────────────────────────────────────┐
│  EC2 ubuntu@3.210.28.15  (puerto 6285 abierto en SG)             │
│                                                                  │
│   ┌────────────┐    ┌──────────────────────┐    ┌────────────┐   │
│   │ Navegador  │───▶│ gunicorn + Django    │───▶│ PostgreSQL │   │
│   │ (Leaflet)  │    │ app: michoacan/      │    │ zona_seg.. │   │
│   └────────────┘    │  - vista_mapa        │    └────────────┘   │
│        ▲            │  - 3 endpoints JSON  │                     │
│        │            │  - admin Django      │                     │
│        │            └──────────────────────┘                     │
│        └─── /static/michoacan/geo/michoacan.geojson (INEGI)      │
└──────────────────────────────────────────────────────────────────┘
```

## Decisiones técnicas

| Decisión | Elegido | Por qué |
|---|---|---|
| Framework | **Django 5.2** | Continuidad con el curso. Trae ORM + admin + templates en un solo paquete. No requiere DRF para esta API mínima. |
| Base de datos | **PostgreSQL en EC2** | Aprendizaje cloud real. Settings cae a SQLite si `DB_ENGINE=sqlite` para desarrollo local sin Postgres. |
| Frontend | **Leaflet + Bootstrap (CDN)** | Sin npm, sin build step. Alineado con el requisito de simplicidad. |
| Coexistencia | **Apps viejas (polls, core, xrayflares) intactas** | Sirven como referencia académica de etapas previas del curso. La app nueva `michoacan/` vive en paralelo. |
| Periodicidad | **1 snapshot mensual (2026-04)** | El CSV de la ONC es un snapshot puntual; el esquema deja la columna `periodo` para cargar más en el futuro. |

## Estructura de carpetas

```
Zona-Segura-v2/
├── michoacan/              ← APP NUEVA — todo el trabajo de v2 vive aquí
├── polls/ core/ xrayflares/← heredadas, sin tocar
├── testing/                ← settings.py y urls.py del proyecto (modificados)
├── data/                   ← CSV crudo y CSV limpio
├── templates/base.html     ← layout compartido
├── docs/                   ← resúmenes ejecutivos y reportes por integrante
├── .env.example            ← plantilla de credenciales (NO commitear .env)
└── requirements.txt
```

## Flujo end-to-end

1. `python manage.py limpiar_csv` lee `data/onc-2026-04.csv`, filtra
   Michoacán, repara filas malformadas y produce `data/michoacan-2026-04-limpio.csv`.
2. `python manage.py importar_csv` carga el CSV limpio a Postgres
   (modelos `Municipio`, `Delito`, `RegistroDelito`).
3. El usuario abre `http://3.210.28.15:6285/michoacan/`:
   - `mapa.html` arranca Leaflet con el GeoJSON de Michoacán.
   - JavaScript hace `fetch` a `/api/delitos/` para llenar el selector.
   - Al elegir un delito, `fetch` a `/api/registros/<id>/` y se colorea
     el mapa con 5 cubetas según la tasa por 100k habitantes.

## Pendientes / riesgos

- `michoacan.geojson` no está descargado todavía; ver instrucciones en
  `michoacan/static/michoacan/geo/README.md`.
- La instalación de PostgreSQL en la EC2 se realiza en el [paso 05](05-deploy-ec2.md).
- No hay HTTPS (puerto 6285 abierto en HTTP). Fuera de alcance del curso.
