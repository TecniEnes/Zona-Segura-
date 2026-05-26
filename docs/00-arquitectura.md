# 00 — Arquitectura general

**Fecha:** 2026-05-25 (v2.1)
**Equipo:** Humberto Medina (Líder Tec.), Pablo Mijangos (Developer), Roman Ortega (Tester)

## Objetivo

Mapa coroplético interactivo de delitos en México con dos niveles de
detalle:

- **Nacional** — 32 entidades federativas, métrica = total de carpetas.
- **Michoacán** (estudio particular) — 113 municipios, métrica = tasa /100k.

Datos del **Observatorio Nacional Ciudadano (ONC)**, persistidos en
PostgreSQL sobre la instancia EC2 del equipo (`ec2-3-210-28-15`).

## Diagrama

```
┌───────────────────────────────────────────────────────────────────────┐
│  EC2 ubuntu@3.210.28.15  (puerto 6285)                                │
│                                                                       │
│   ┌────────────┐    ┌───────────────────────┐    ┌──────────────┐    │
│   │  Navegador │───▶│ gunicorn + Django     │───▶│ PostgreSQL   │    │
│   │ (Leaflet)  │    │ app: michoacan/       │    │ zona_segura  │    │
│   └────────────┘    │  - vista_mapa         │    │              │    │
│        ▲            │  - vista_nacional     │    │  Entidad     │    │
│        │            │  - 5 endpoints JSON   │    │  Municipio   │    │
│        │            │  - admin Django       │    │  Delito      │    │
│        │            └───────────────────────┘    │  RegistroDel.│    │
│        │                                         └──────────────┘    │
│        └─── /static/ (WhiteNoise sirve GeoJSON + JS + CSS)            │
└───────────────────────────────────────────────────────────────────────┘
```

## Decisiones técnicas

| Decisión | Elegido | Por qué |
|---|---|---|
| Framework | **Django 5.2** | ORM + admin + templates en un solo paquete; continuidad con el curso. |
| Base de datos | **PostgreSQL 16 en EC2** | Aprendizaje cloud real. Conexión TCP loopback (no requiere modificar `pg_hba.conf`). |
| Frontend | **Leaflet + Bootstrap (CDN)** | Sin npm, sin build step. |
| Static en producción | **WhiteNoise** | Alternativa ligera a nginx, alineada con el plan de simpleza. |
| Persistencia gunicorn | **tmux + linger** | El plan dijo "sin systemd"; tmux basta para el alcance académico. |
| Estructura de la rama | **Solo lo indispensable** | El código de v1 (apps polls/core/xrayflares) queda en `main`. La rama `v2-michoacan` solo contiene la app `michoacan/` y su soporte. |
| Periodicidad | **N snapshots** | El esquema deja la columna `periodo` libre; hoy hay 1 (`2026-04`). |

## Estructura de carpetas

```
Zona-Segura-/  (rama v2-michoacan)
├── michoacan/              ← Única app del proyecto
├── data/onc-2026-04.csv    ← CSV ONC (todas las entidades)
├── docs/                   ← Resúmenes ejecutivos + reportes por integrante
├── scripts/run-gunicorn.sh ← Wrapper de tmux
├── templates/base.html     ← Layout compartido (navbar Nacional / Michoacán)
├── testing/                ← Proyecto Django (settings, urls, wsgi)
├── .env.example
├── requirements.txt
└── manage.py
```

## Flujo end-to-end

1. `python manage.py limpiar_csv` → procesa `data/onc-2026-04.csv`
   (42,670 filas, 32 entidades, ~17 filas malformadas reparadas) y
   genera `data/onc-2026-04-limpio.csv`.
2. `python manage.py importar_csv` → carga a Postgres:
   - 32 Entidades con nombres acentuados canónicos.
   - 2,469 Municipios con FK a su entidad.
   - 17 Delitos.
   - ~42,000 RegistroDelito (idempotente por periodo).
3. El usuario abre:
   - `/michoacan/nacional/` → mapa MX con 32 estados.
   - `/michoacan/` → mapa Michoacán con 113 municipios.

## Pendientes / riesgos

- Ver `06-vista-nacional.md` para los pendientes específicos de la v2.1.
- Ver `05-deploy-ec2.md` para el procedimiento de deploy y operación.
