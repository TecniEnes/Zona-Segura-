# 00 — Arquitectura general

**Fecha:** 2026-05-26 (v2.2)
**Equipo:** Humberto Medina (Líder Tec.), Pablo Mijangos (Developer), Roman Ortega (Tester)

## Objetivo

Mapa coroplético interactivo de delitos en México con dos niveles de
detalle:

- **Nacional** — 32 entidades federativas, métrica = total de carpetas.
- **Michoacán** (estudio particular) — 113 municipios, métrica = tasa /100k.

Datos del **Observatorio Nacional Ciudadano (ONC)**, persistidos en
PostgreSQL sobre la instancia EC2 del equipo (`ec2-3-210-28-15`). El
proyecto soporta múltiples snapshots mensuales (cargados con el
comando `descargar_csvs`) que el usuario navega con un selector de
periodo.

## Diagrama

```
┌────────────────────────────────────────────────────────────────────────┐
│  EC2 ubuntu@3.210.28.15  (puerto 6285)                                 │
│                                                                        │
│   ┌────────────┐    ┌────────────────────────┐    ┌──────────────┐    │
│   │  Navegador │───▶│ gunicorn + Django      │───▶│ PostgreSQL   │    │
│   │ (Leaflet + │    │ app: michoacan/        │    │ zona_segura  │    │
│   │  CARTO)    │    │  - vista_mapa          │    │              │    │
│   └────────────┘    │  - vista_nacional      │    │  Entidad     │    │
│        ▲            │  - 6 endpoints JSON    │    │  Municipio   │    │
│        │            │  - admin Django        │    │  Delito      │    │
│        │            │  - WhiteNoise (static) │    │  RegistroDel.│    │
│        │            └────────────────────────┘    └──────────────┘    │
│        │                                                               │
│        └─── /static/ (GeoJSON, JS Leaflet, CSS, tiles via CARTO CDN)   │
└────────────────────────────────────────────────────────────────────────┘
              ▲
              │ (descargar_csvs: 28 meses, requiere Referer)
   https://delitosmexico.onc.org.mx/v1.0/export/csv
```

## Decisiones técnicas

| Decisión | Elegido | Por qué |
|---|---|---|
| Framework | **Django 5.2** | ORM + admin + templates en un solo paquete; continuidad con el curso. |
| Base de datos | **PostgreSQL 16 en EC2** | Aprendizaje cloud real. Conexión TCP loopback (no requiere modificar `pg_hba.conf`). |
| Frontend | **Leaflet + Bootstrap (CDN)** | Sin npm, sin build step. |
| Tiles | **CARTO light_all** | OSM bloquea con 403 si el navegador no envía Referer; CARTO no lo exige. |
| Static en producción | **WhiteNoise** | Alternativa ligera a nginx, alineada con el plan de simpleza. |
| Persistencia gunicorn | **tmux + linger** | Sin systemd; basta para el alcance académico. |
| Estructura de la rama | **Solo lo indispensable** | El código v1 queda en `main`. La rama `v2-michoacan` solo contiene la app `michoacan/` y su soporte. |
| Multi-periodo | **`periodo CharField(7)`** en `RegistroDelito` | Cargar más snapshots no requiere migraciones. |

## Estructura de carpetas

```
Zona-Segura-/  (rama v2-michoacan)
├── michoacan/                  ← Única app del proyecto
│   ├── models.py               · 4 modelos
│   ├── views.py                · 2 vistas HTML + 6 endpoints JSON
│   ├── urls.py                 · namespace michoacan:
│   ├── admin.py                · 4 modelos registrados
│   ├── migrations/0001_initial.py
│   ├── management/commands/    · descargar_csvs, limpiar_csv, importar_csv
│   ├── static/michoacan/       · JS (mapa.js, mapa_nacional.js), CSS, GeoJSON
│   └── templates/michoacan/    · mapa.html, nacional.html
├── data/                       ← CSVs onc-YYYY-MM.csv (28 archivos al cargar histórico)
├── docs/                       ← Resúmenes ejecutivos + reportes por integrante
├── scripts/run-gunicorn.sh     ← Wrapper de tmux
├── templates/base.html         ← Layout compartido (navbar Nacional / Michoacán)
├── testing/                    ← Proyecto Django (settings, urls, wsgi)
├── .env.example
├── requirements.txt            ← 5 deps Python
└── manage.py
```

## Flujo end-to-end

```
1. ONC (https://delitosmexico.onc.org.mx/v1.0/export/csv)
         │  python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
         ▼
2. data/onc-YYYY-MM.csv    (28 archivos, ~3 MB cada uno)
         │  python manage.py limpiar_csv
         ▼
3. data/onc-YYYY-MM-limpio.csv
         │  python manage.py importar_csv  (transacción atómica)
         ▼
4. PostgreSQL zona_segura
         ├── michoacan_entidad        (32)
         ├── michoacan_municipio      (~2,457)
         ├── michoacan_delito         (17)
         └── michoacan_registrodelito (~1.2 M para 28 periodos)
         │  Django ORM (views.py)
         ▼
5. /michoacan/api/*  (JSON)
         │  fetch() en navegador (Leaflet + JS propio)
         ▼
6. Polígonos coloreados + tabla "Total por clasificación" + panel
   "Detalle al hacer click" (drill-down vía /api/totales/?cve_*=N)
```

## Pendientes / riesgos

- Ver `06-vista-nacional.md` para la lógica de la vista nacional y el
  panel "Total por clasificación".
- Ver `05-deploy-ec2.md` para el procedimiento de deploy y operación.
- Ver `resumen-ejecutivo-arquitectura.md` para el documento consolidado
  con todas las decisiones técnicas y configuraciones.
