# Resumen ejecutivo — Arquitectura del proyecto

**Proyecto:** Zona Segura (rama `v2-michoacan`)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha:** 2026-05-26

---

## 1. Visión general

Aplicación web que visualiza la incidencia delictiva en México con datos del **Observatorio Nacional Ciudadano (ONC)**. Ofrece dos mapas coropléticos interactivos:

- **Nacional**: las 32 entidades federativas coloreadas por el total de carpetas de investigación abiertas para el tipo de delito y mes elegidos.
- **Michoacán**: los 113 municipios del estado coloreados por la tasa de delitos por cada 100 000 habitantes.

Se despliega sobre una instancia EC2 (Ubuntu 24.04) en `ec2-3-210-28-15.compute-1.amazonaws.com:6285`. El alcance es académico: **simpleza por encima de sofisticación**, sin renunciar a buenas prácticas básicas (variables de entorno, transacciones, índices, idempotencia, sin secretos en el repo).

---

## 2. Stack tecnológico

| Capa | Componente | Versión | Por qué |
|---|---|---|---|
| Sistema operativo | Ubuntu LTS | 24.04 | LTS en AWS, soportado hasta 2029. |
| Lenguaje backend | Python | 3.12.3 | Ya instalado en Ubuntu 24.04; soporte completo para Django 5. |
| Framework web | **Django** | 5.2.14 | ORM, admin, templates, URL routing y migraciones en un solo paquete; alineado con lo aprendido en clase. |
| Base de datos | **PostgreSQL** | 16.13 | Servicio del sistema, soporta agregaciones y joins eficientes en el ORM. |
| Driver SQL | psycopg2-binary | ≥2.9, <3 | Wheel precompilado; evita instalar `libpq-dev` y `gcc`. |
| Carga de `.env` | python-dotenv | ≥1.0 | Permite usar variables de entorno sin tocar el shell; tolera ausencia (try/except). |
| WSGI server | **gunicorn** | ≥21.0 | Servidor de producción estándar de Django; sirve la app en `0.0.0.0:6285`. |
| Static files | **WhiteNoise** | ≥6.6 | Sirve `/static/` desde el mismo gunicorn (no requiere nginx). |
| Sesión persistente | tmux + linger | nativo | Permite que gunicorn sobreviva al cierre del SSH sin systemd. |
| Mapas (frontend) | **Leaflet** | 1.9.4 | Librería estándar para mapas vectoriales; CDN, sin npm. |
| Tiles del mapa | CARTO Light Basemap | — | Tolera ausencia de Referer; estilo neutro para mapas coropléticos. |
| Estilos | Bootstrap | 5.3.3 | Layout responsivo + navbar + tipografía sin escribir CSS desde cero. |
| Datos geográficos | INEGI / PhantomInsights / strotgen | — | GeoJSON municipios Michoacán (113) y entidades MX (32). |
| Control de versiones | Git + GitHub | — | Repositorio `github.com/TecniEnes/Zona-Segura-`, rama `v2-michoacan`. |

---

## 3. Decisiones de arquitectura

### 3.1 Django sobre FastAPI

**Decisión:** Django como framework único.

**Por qué:** Para un dashboard con admin, vistas HTML y APIs JSON triviales, Django entrega más con menos código. FastAPI requeriría agregar SQLAlchemy + Alembic + Jinja2 o un frontend separado, multiplicando piezas para el mismo resultado. La materia ya cubrió Django, así que también hay continuidad pedagógica.

**Trade-off aceptado:** Si el día de mañana se necesita una API JSON pura para terceros, habrá que agregar Django REST Framework.

### 3.2 PostgreSQL local en la EC2 (no SQLite, no RDS)

**Decisión:** Postgres 16 instalado en la misma EC2, accedido vía TCP loopback en `127.0.0.1:5432`.

**Por qué:**
- **No SQLite**: el alcance académico pide aprendizaje real de cloud; SQLite es solo un archivo.
- **No RDS**: el tier gratuito tiene cuotas; configurar el security group EC2→RDS añade complejidad innecesaria.
- **Local en la EC2**: con `DB_HOST=127.0.0.1` (TCP loopback) usa la regla `host all all 127.0.0.1/32 scram-sha-256` que ya viene en `pg_hba.conf` — **cero modificaciones a la configuración de Postgres**.

**Configuración mínima:**
```sql
CREATE USER zona_segura_user WITH PASSWORD '<random>';
CREATE DATABASE zona_segura OWNER zona_segura_user ENCODING 'UTF8';
```

### 3.3 Esquema normalizado en 4 tablas

```
Entidad (32)
  └── 1:N
      Municipio (~2,469)
        └── N:M (vía RegistroDelito)
            Delito (17)
```

`RegistroDelito` lleva las métricas (`carpetas`, `tasa`, `periodo`) y dos FKs.

**Por qué:**
- Evita repetir el string `"Michoacán de Ocampo"` ~12 000 veces por snapshot.
- Permite agregar futuras dimensiones (Región, Zona socioeconómica) con un FK adicional.
- Las queries del frontend (`SUM(carpetas) GROUP BY entidad`) son directas en SQL.

**Optimización clave:** índice compuesto `(periodo, delito)` con nombre explícito `idx_reg_periodo_delito`. La consulta principal del mapa filtra por estos dos campos; con el índice baja de full-scan a <50 ms incluso con 1.2 M filas.

### 3.4 Idempotencia por periodo

Cada CSV mensual de ONC tiene una columna `fecha` con el periodo (`2026-04`). El comando `importar_csv`:
1. Detecta los periodos presentes en los CSVs limpios.
2. Para cada periodo, **borra** los `RegistroDelito` previos y los **re-inserta**.

**Por qué:** re-ejecutar el comando con un CSV revisado nunca duplica datos. Si la ONC corrige un mes histórico, basta con re-descargarlo y re-importar.

### 3.5 WhiteNoise en lugar de nginx

**Decisión:** WhiteNoise middleware sirve `/static/*` desde el mismo gunicorn cuando `DEBUG=False`.

**Por qué:** nginx + uWSGI sería el setup "profesional", pero introduce dos servicios adicionales y un archivo `nginx.conf` que mantener. Para el tráfico esperado (uso académico, demos), WhiteNoise es suficiente y mantiene la configuración en **un único proceso y un único archivo `settings.py`**.

### 3.6 tmux + linger en lugar de systemd

**Decisión:** Gunicorn corre dentro de una sesión `tmux` con `linger` habilitado para el usuario `ubuntu`.

**Por qué:** crear un `systemd .service` en `/etc/systemd/system/` requiere sudo, modifica configuración persistente del sistema y obliga a un ciclo de `daemon-reload` para cada cambio. `tmux + linger` es:
- **Reproducible**: un solo comando lanza el servicio.
- **Sin sudo**: las modificaciones permanentes se limitan a `enable-linger` (una vez).
- **Visible**: `tmux attach` permite ver logs en vivo.

**Trade-off aceptado:** si la EC2 reinicia, hay que relanzar manualmente. Está documentado en `docs/05-deploy-ec2.md`.

### 3.7 Tiles CARTO en lugar de OpenStreetMap directo

**Decisión:** `basemaps.cartocdn.com/light_all`.

**Por qué:** los tile servers oficiales de OSM bloquean con `403 Access blocked` cuando el navegador no envía `Referer`, lo cual ocurre con frecuencia en sitios HTTP (que es nuestro caso). CARTO usa el mismo dato OSM pero acepta requests sin Referer y ofrece un estilo neutro mejor para mapas coropléticos.

### 3.8 Coexistencia con la v1 vía ramas

**Decisión:** la rama `main` mantiene las apps del curso (`polls`, `core`, `xrayflares`); la rama `v2-michoacan` contiene **solo** la app `michoacan/` y su soporte.

**Por qué:** el material académico previo no se pierde (queda como referencia histórica), pero la rama de trabajo activa no carga ese peso conceptual y es navegable por evaluadores externos.

### 3.9 Multi-periodo con un solo selector

**Decisión:** la columna `periodo` (`CharField(7)`, formato `YYYY-MM`) en `RegistroDelito` permite múltiples snapshots en la misma DB; el frontend descubre los periodos disponibles vía `/api/periodos/`.

**Por qué:** descargando los CSVs históricos de la ONC (2024-01 a 2026-04 = 28 meses) se obtienen ~1.2 M registros que se almacenan sin cambio de esquema. El selector del mapa se llena automáticamente con cualquier periodo nuevo que se agregue.

### 3.10 Endpoint `/api/totales/` polimórfico

**Decisión:** un solo endpoint sirve:
- Totales nacionales (sin parámetros de scope).
- Totales de una entidad (`?cve_entidad=16`).
- Totales de un municipio (`?cve_municipio=16001`).

**Por qué:** los tres casos comparten estructura (lista de delitos con sus carpetas) y se diferencian por un `filter()` adicional. Un solo endpoint es más simple de testear y documentar que tres rutas distintas.

---

## 4. Estructura del repositorio

```
Zona-Segura-/                          (rama v2-michoacan)
├── michoacan/                         App Django principal
│   ├── apps.py                        Config básica (default_auto_field)
│   ├── models.py                      Entidad, Municipio, Delito, RegistroDelito
│   ├── admin.py                       Registro de los 4 modelos
│   ├── views.py                       2 vistas HTML + 5 APIs JSON
│   ├── urls.py                        7 rutas bajo namespace michoacan:
│   ├── migrations/0001_initial.py     Migración inicial (declarativa, sin RunPython)
│   ├── management/commands/
│   │   ├── descargar_csvs.py          Baja CSVs históricos de ONC
│   │   ├── limpiar_csv.py             Limpia + repara filas malformadas
│   │   └── importar_csv.py            Vuelca a Postgres con idempotencia
│   ├── static/michoacan/
│   │   ├── js/mapa.js                 Mapa de Michoacán (Leaflet)
│   │   ├── js/mapa_nacional.js        Mapa de las 32 entidades
│   │   ├── css/mapa.css               Transiciones + tabla de totales
│   │   └── geo/
│   │       ├── michoacan.geojson      113 municipios (PhantomInsights)
│   │       └── mexico-estados.geojson 32 entidades (strotgen)
│   └── templates/michoacan/
│       ├── mapa.html                  Vista municipal de Michoacán
│       └── nacional.html              Vista de entidades
├── testing/                           Proyecto Django (settings + urls)
│   ├── settings.py                    Postgres + WhiteNoise + dotenv
│   ├── urls.py                        Sólo /admin/ y /michoacan/
│   ├── wsgi.py                        Entrada para gunicorn
│   └── asgi.py                        (no se usa, dejado por convención)
├── templates/base.html                Layout compartido (Bootstrap + navbar)
├── data/                              CSVs crudos y limpios (.gitignore para los limpios)
├── docs/                              Resúmenes ejecutivos por implementación
├── scripts/run-gunicorn.sh            Wrapper que activa venv y ejec gunicorn
├── .env.example                       Plantilla de credenciales
├── .gitignore                         Excluye *.pem, .env, __pycache__, staticfiles/
├── requirements.txt                   Dependencias Python (6 paquetes)
├── manage.py                          CLI de Django
└── README.md
```

---

## 5. Paso a paso de configuración (desde cero)

### Paso 5.1 — Instancia EC2

1. **Lanzar la instancia** en AWS (Ubuntu 24.04, t2/t3.micro, par de llaves `develomen.pem`).
2. **Security Group**: regla de entrada TCP 6285 desde `0.0.0.0/0`.
3. **Conexión inicial**: `ssh -i develomen.pem ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com`.

### Paso 5.2 — Software base en la EC2

```bash
sudo apt update
sudo apt install -y postgresql postgresql-contrib python3-venv python3-pip git tmux
sudo loginctl enable-linger ubuntu   # permite que tmux sobreviva al logout
```

### Paso 5.3 — Base de datos

```bash
DB_PWD=$(openssl rand -base64 24 | tr -d "=+/" | cut -c1-28)

sudo -u postgres psql <<SQL
CREATE USER zona_segura_user WITH PASSWORD '$DB_PWD';
CREATE DATABASE zona_segura OWNER zona_segura_user ENCODING 'UTF8';
GRANT ALL PRIVILEGES ON DATABASE zona_segura TO zona_segura_user;
SQL

# Verificación
PGPASSWORD="$DB_PWD" psql -h 127.0.0.1 -U zona_segura_user -d zona_segura -c "SELECT current_database();"
```

**Detalle clave**: `pg_hba.conf` no se toca; se usa la regla `host all all 127.0.0.1/32 scram-sha-256` que ya viene de fábrica.

### Paso 5.4 — Repo y entorno virtual

```bash
cd ~
git clone --branch v2-michoacan https://github.com/TecniEnes/Zona-Segura-.git zona-segura-v2
cd zona-segura-v2

python3 -m venv ~/venv/tecni_enes
source ~/venv/tecni_enes/bin/activate
pip install -r requirements.txt
```

### Paso 5.5 — Variables de entorno

```bash
umask 077                              # asegura permisos 600 al crear .env
cat > .env <<ENV
DJANGO_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(50))")
DJANGO_DEBUG=False
DB_ENGINE=postgres
DB_NAME=zona_segura
DB_USER=zona_segura_user
DB_PASSWORD=$DB_PWD
DB_HOST=127.0.0.1
DB_PORT=5432
ENV
```

### Paso 5.6 — Migraciones y datos

```bash
python manage.py migrate
python manage.py createsuperuser           # interactivo, para acceder a /admin/

# Datos (multi-periodo)
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv

# GeoJSON
curl -L -o michoacan/static/michoacan/geo/michoacan.geojson \
  "https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/Michoac%C3%A1n%20de%20Ocampo.json"
curl -L -o michoacan/static/michoacan/geo/mexico-estados.geojson \
  "https://raw.githubusercontent.com/strotgen/mexico-leaflet/master/states.geojson"

python manage.py collectstatic --noinput
```

### Paso 5.7 — Arranque del servidor

Desde una sesión SSH **separada** (porque tmux con comando complejo en la misma sesión cierra el SSH abruptamente):

```bash
ssh -i develomen.pem ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com \
  'tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"; echo exit:$?'
```

El script `scripts/run-gunicorn.sh`:

```bash
#!/bin/bash
set -euo pipefail
cd /home/ubuntu/zona-segura-v2
source /home/ubuntu/venv/tecni_enes/bin/activate
exec gunicorn testing.wsgi:application \
  --bind 0.0.0.0:6285 \
  --workers 2 \
  --access-logfile /home/ubuntu/gunicorn-access.log \
  --error-logfile /home/ubuntu/gunicorn-error.log
```

**Por qué 2 workers**: regla práctica `(2 × CPU) + 1`, con 1 vCPU en la instancia → 2-3 workers.
**`exec gunicorn`**: reemplaza el shell por gunicorn (un proceso menos en el árbol; señales se propagan limpias).

### Paso 5.8 — Verificación end-to-end

```bash
HOST=http://3.210.28.15:6285
for r in "michoacan/" "michoacan/nacional/" "michoacan/api/entidades/" \
         "michoacan/api/delitos/" "michoacan/api/periodos/" \
         "michoacan/api/registros/1100/" "michoacan/api/nacional/registros/1100/" \
         "michoacan/api/totales/" \
         "static/michoacan/geo/michoacan.geojson" \
         "static/michoacan/geo/mexico-estados.geojson"; do
  curl -sS -o /dev/null -w "  %-55s %s\n" "/$r" "$HOST/$r"
done
```

Todos deben devolver `200` (salvo `/api/registros/99999/` que debe devolver `404`).

---

## 6. Flujo de datos end-to-end

```
1. ONC (https://delitosmexico.onc.org.mx/v1.0/export/csv)
        │ (HTTPS, Referer requerido)
        ▼
2. data/onc-YYYY-MM.csv  (28 archivos, ~3 MB cada uno)
        │ python manage.py limpiar_csv
        ▼
3. data/onc-YYYY-MM-limpio.csv  (filas válidas, tipos casteados)
        │ python manage.py importar_csv (transacción atómica)
        ▼
4. PostgreSQL zona_segura
        ├── michoacan_entidad         (32)
        ├── michoacan_municipio       (2,457)
        ├── michoacan_delito          (17)
        └── michoacan_registrodelito  (~1.2 M)
        │ Django ORM (vistas en views.py)
        ▼
5. /michoacan/api/*  (JSON)
        │ fetch() en navegador
        ▼
6. Leaflet recolorea polígonos del GeoJSON
   + Tabla "Total por clasificación" + Panel detalle al click
```

---

## 7. Endpoints y rutas

| Ruta | Método | Función | Devuelve |
|---|---|---|---|
| `/michoacan/` | GET | `vista_mapa` | HTML del mapa de Michoacán (113 municipios) |
| `/michoacan/nacional/` | GET | `vista_nacional` | HTML del mapa nacional (32 entidades) |
| `/michoacan/api/entidades/` | GET | `api_entidades` | JSON con 32 entidades (`cve_inegi`, `nombre`) |
| `/michoacan/api/delitos/` | GET | `api_delitos` | JSON con 17 delitos |
| `/michoacan/api/periodos/` | GET | `api_periodos` | JSON con los periodos cargados |
| `/michoacan/api/totales/?periodo=&cve_entidad=&cve_municipio=` | GET | `api_totales` | JSON con carpetas por delito para el ámbito |
| `/michoacan/api/registros/<id>/?periodo=` | GET | `api_registros_delito` | JSON `{cve_municipio: {carpetas, tasa}}` (Michoacán) |
| `/michoacan/api/nacional/registros/<id>/?periodo=` | GET | `api_registros_nacional` | JSON `{cve_entidad: {carpetas}}` (suma 32 entidades) |
| `/admin/` | GET | Django admin | Inspección de las 4 tablas |

---

## 8. Comandos de management

| Comando | Ubicación | Función |
|---|---|---|
| `python manage.py descargar_csvs --desde YYYY-MM --hasta YYYY-MM` | `michoacan/management/commands/descargar_csvs.py` | Itera mes a mes y baja cada CSV de la ONC (header `Referer` + 7 params requeridos por el endpoint). |
| `python manage.py limpiar_csv` | `michoacan/management/commands/limpiar_csv.py` | Procesa todos los `data/onc-YYYY-MM.csv`: repara filas con coma sin escapar (Oaxaca), descarta filas con `tasa="false"` (municipios sin geo), castea tipos. Genera `-limpio.csv` por cada uno. |
| `python manage.py importar_csv` | `michoacan/management/commands/importar_csv.py` | Lee todos los `*-limpio.csv`, consolida en RAM y vuelca a Postgres en una sola transacción. Idempotente por periodo. |
| `python manage.py migrate` | Django nativo | Aplica la migración 0001_initial (4 tablas). |
| `python manage.py createsuperuser` | Django nativo | Crea usuario admin para `/admin/`. |
| `python manage.py collectstatic --noinput` | Django nativo | Copia static/ a `staticfiles/` para que WhiteNoise los sirva con cache headers. |

---

## 9. Seguridad y secretos

- **Llave SSH `develomen.pem`**: vive en el equipo del líder, **nunca** se commitea (`*.pem` en `.gitignore`).
- **Credenciales DB**: solo en `/home/ubuntu/zona-segura-v2/.env` con permisos `600`. `.env` está en `.gitignore`.
- **`DJANGO_SECRET_KEY`**: generada con `secrets.token_urlsafe(50)`. Distinta a la del repo (esa es solo fallback para desarrollo local).
- **`ALLOWED_HOSTS`**: limita Host headers a la IP pública + localhost.
- **`DEBUG=False` en producción**: no expone tracebacks ni el filesystem.
- **`pg_hba.conf` no modificado**: TCP loopback usa `scram-sha-256` por defecto.

---

## 10. Operación y mantenimiento

| Operación | Comando |
|---|---|
| Ver estado de gunicorn | `tmux ls && ps -ef \| grep gunicorn` |
| Ver logs en vivo | `tail -f ~/gunicorn-access.log ~/gunicorn-error.log` |
| Reiniciar gunicorn | `tmux kill-session -t zona-segura && (en SSH nuevo) tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"` |
| Pull de cambios | `cd ~/zona-segura-v2 && git pull --rebase origin v2-michoacan` |
| Re-migrar tras cambios de modelo | `python manage.py migrate` |
| Cargar nuevo periodo | Re-correr `descargar_csvs` → `limpiar_csv` → `importar_csv` |
| Backup de la DB | `PGPASSWORD=... pg_dump -h 127.0.0.1 -U zona_segura_user zona_segura > backup.sql` |
| Restore de la DB | `PGPASSWORD=... psql -h 127.0.0.1 -U zona_segura_user zona_segura < backup.sql` |

---

## 11. Pendientes documentados

- **Auto-restart de gunicorn** tras reboot de la EC2 (migrar a `systemd --user` cuando el equipo decida).
- **HTTPS** vía nginx + certbot (fuera del alcance del curso).
- **Rotación de logs** con `logrotate` para `~/gunicorn-*.log`.
- **Tasa nacional ponderada por población**: requiere incorporar datos del Censo INEGI 2020.

---

## 12. Documentos relacionados

| Doc | Tema específico |
|---|---|
| [`00-arquitectura.md`](00-arquitectura.md) | Diagrama y decisiones generales |
| [`01-limpieza-csv.md`](01-limpieza-csv.md) | Detalle de `limpiar_csv` e `importar_csv` |
| [`02-modelo-datos.md`](02-modelo-datos.md) | Esquema de las 4 tablas |
| [`03-api-vistas.md`](03-api-vistas.md) | Contrato de las 7 APIs |
| [`04-frontend-mapa.md`](04-frontend-mapa.md) | Lógica de Leaflet para Michoacán |
| [`05-deploy-ec2.md`](05-deploy-ec2.md) | Procedimiento completo de despliegue |
| [`06-vista-nacional.md`](06-vista-nacional.md) | Mapa nacional y selector de periodo |
| [`reportes-equipo/*.md`](reportes-equipo/) | Actividades por integrante |
