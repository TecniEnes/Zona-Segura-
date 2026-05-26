# 05 — Despliegue en EC2 con gunicorn

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Humberto Medina (Líder Tecnología)
**Componente:** instancia `ec2-3-210-28-15.compute-1.amazonaws.com`
**Estado:** desplegado y verificado en `http://3.210.28.15:6285/michoacan/`

## Qué se hace (procedimiento real ejecutado)

### A) Setup de PostgreSQL (una sola vez)

PostgreSQL 16 ya venía instalado en la EC2. Crear usuario y DB:

```bash
ssh -i develomen.pem ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com

# Generar contraseña aleatoria fuerte.
DB_PWD=$(openssl rand -base64 24 | tr -d "=+/" | cut -c1-28)

# Crear usuario y DB owned por él.
sudo -u postgres psql <<SQL
CREATE USER zona_segura_user WITH PASSWORD '$DB_PWD';
CREATE DATABASE zona_segura OWNER zona_segura_user ENCODING 'UTF8';
GRANT ALL PRIVILEGES ON DATABASE zona_segura TO zona_segura_user;
SQL

# Test de conexión TCP (no hace falta modificar pg_hba.conf:
# la regla `host all all 127.0.0.1/32 scram-sha-256` ya lo cubre).
PGPASSWORD="$DB_PWD" psql -h 127.0.0.1 -U zona_segura_user -d zona_segura \
    -c "SELECT current_database();"
```

**Decisión clave:** usar `DB_HOST=127.0.0.1` en `.env` (no `localhost`).
Localhost hace conexión por socket Unix (requiere `peer` auth);
127.0.0.1 fuerza TCP loopback que usa la regla `scram-sha-256` ya
presente en `pg_hba.conf`. **Cero ediciones a la config de Postgres.**

### B) Clonar el repo y configurar la app

```bash
cd ~
git clone --branch v2-michoacan https://github.com/TecniEnes/Zona-Segura-.git zona-segura-v2
cd zona-segura-v2

# Usar el venv existente del equipo (tecni_enes con Django + gunicorn ya instalados).
source ~/venv/tecni_enes/bin/activate
pip install -r requirements.txt  # solo agrega psycopg2-binary, python-dotenv, whitenoise

# Crear .env (con la DB_PWD generada arriba).
umask 077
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

### C) Migración y carga de datos (v2.2 multi-periodo)

```bash
# Migraciones (ya vienen en 0001_initial.py).
python manage.py migrate
python manage.py createsuperuser     # interactivo (para acceder a /admin/)

# Descarga histórica de la ONC: 28 snapshots mensuales (~85 MB total, ~5 min).
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04

# Limpieza: genera un -limpio.csv por cada onc-YYYY-MM.csv encontrado.
python manage.py limpiar_csv

# Ingesta a Postgres: ~1.19 M registros en una transacción atómica (~2-3 min).
python manage.py importar_csv

# GeoJSON de municipios de Michoacán (PhantomInsights, CC-BY).
curl -L -sS -o michoacan/static/michoacan/geo/michoacan.geojson \
  "https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/Michoac%C3%A1n%20de%20Ocampo.json"

# GeoJSON de las 32 entidades federativas (strotgen/mexico-leaflet).
curl -L -sS -o michoacan/static/michoacan/geo/mexico-estados.geojson \
  "https://raw.githubusercontent.com/strotgen/mexico-leaflet/master/states.geojson"

python manage.py collectstatic --noinput
```

### C.bis) Upgrade desde v2.1 a v2.2 (multi-periodo)

v2.2 mantiene el mismo esquema de v2.1 (las 4 tablas no cambian), así
que `migrate` es no-op. Lo que cambia es la cantidad de datos: pasamos
de 1 periodo (`2026-04`) a 28. Procedimiento:

```bash
# Bajar gunicorn primero.
tmux kill-session -t zona-segura 2>/dev/null

# Sincronizar repo a la rama (la historia fue reescrita previamente).
cd ~/zona-segura-v2
git fetch origin v2-michoacan
git reset --hard origin/v2-michoacan
~/venv/tecni_enes/bin/pip install -r requirements.txt
source ~/venv/tecni_enes/bin/activate

# Wipe + reingesta (~7 min total).
PWD=$(grep DB_PASSWORD ~/zona-segura-v2/.env | cut -d= -f2)
sudo -u postgres psql -c "DROP DATABASE IF EXISTS zona_segura;"
sudo -u postgres psql -c "CREATE DATABASE zona_segura OWNER zona_segura_user ENCODING 'UTF8';"
python manage.py migrate
python manage.py createsuperuser

python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04   # ~5 min
python manage.py limpiar_csv                                       # ~30 s
python manage.py importar_csv                                      # ~3 min

python manage.py collectstatic --noinput

# Re-lanzar gunicorn (NUEVA sesión SSH para evitar el cortado del shell).
exit
ssh -i develomen.pem ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com \
  'tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"; echo exit:$?'
```

### D) Lanzar gunicorn de forma persistente

Para que gunicorn sobreviva al cierre de SSH se requieren **dos cosas**:

1. **Habilitar linger** del usuario (solo una vez):
   ```bash
   sudo loginctl enable-linger ubuntu
   ```
   Esto permite que procesos del usuario persistan tras logout.

2. **Lanzar dentro de tmux** (NO con `gunicorn --daemon` desde una sesión
   SSH normal: el SSH session-scope lo mata al cerrar):
   ```bash
   tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"
   ```
   El script `scripts/run-gunicorn.sh` ya está en el repo (activa el
   venv, `cd` al proyecto, exec gunicorn con bind 0.0.0.0:6285).

### E) Operaciones del día a día

```bash
# Ver estado del proceso
tmux ls
ps -ef | grep gunicorn

# Ver logs (en ~/ del usuario ubuntu)
tail -f ~/gunicorn-access.log
tail -f ~/gunicorn-error.log

# Reiniciar (después de un git pull, por ejemplo)
pkill -f "gunicorn.*testing"
tmux kill-session -t zona-segura 2>/dev/null
tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"

# Pull de cambios + restart
cd ~/zona-segura-v2 && git pull
~/venv/tecni_enes/bin/pip install -r requirements.txt   # si cambiaron deps
python manage.py migrate                                # si hay nuevas migraciones
python manage.py collectstatic --noinput                # si cambiaron static
# (luego restart gunicorn como arriba)
```

## Decisiones técnicas

- **DB_HOST=127.0.0.1 en lugar de localhost** — evita modificar `pg_hba.conf`.
- **WhiteNoise para servir static** — alternativa ligera a nginx, alineada
  con el plan de simpleza. Agregado al MIDDLEWARE en `testing/settings.py`.
- **tmux + linger en lugar de systemd unit** — el plan dijo "sin systemd".
  tmux es suficiente para el alcance académico; los logs van a archivos.
- **2 workers de gunicorn** — regla `(2 × vCPU) + 1`, la instancia tiene 1 vCPU.
- **`.env` con permisos 600** — credenciales solo legibles por `ubuntu`.
- **Lanzar gunicorn en SSH separado** — `tmux new-session -d` con un comando
  complejo (mucha tubería) en la misma sesión SSH corta el shell antes de
  iniciar tmux. Solución: SSH dedicada con un solo comando mínimo.

## Cómo verificarlo

Desde cualquier máquina con acceso a internet:

```bash
HOST=http://3.210.28.15:6285

# HTML
curl -sS -o /dev/null -w "  /michoacan/          %{http_code}\n" $HOST/michoacan/
curl -sS -o /dev/null -w "  /michoacan/nacional/ %{http_code}\n" $HOST/michoacan/nacional/

# APIs
for r in api/entidades/ api/delitos/ api/periodos/ api/totales/ \
         api/registros/1100/ api/nacional/registros/1100/; do
  curl -sS -o /dev/null -w "  /michoacan/$r %{http_code}\n" $HOST/michoacan/$r
done

# Drill-down (panel detalle al click)
curl -sS -o /dev/null -w "  /michoacan/api/totales/?cve_entidad=16    %{http_code}\n" \
  "$HOST/michoacan/api/totales/?cve_entidad=16"
curl -sS -o /dev/null -w "  /michoacan/api/totales/?cve_municipio=16001 %{http_code}\n" \
  "$HOST/michoacan/api/totales/?cve_municipio=16001"

# Static
curl -sS -o /dev/null -w "  /static/michoacan/geo/michoacan.geojson      %{http_code}\n" \
  $HOST/static/michoacan/geo/michoacan.geojson
curl -sS -o /dev/null -w "  /static/michoacan/geo/mexico-estados.geojson %{http_code}\n" \
  $HOST/static/michoacan/geo/mexico-estados.geojson
```

Esperado: todos 200, salvo `/michoacan/api/registros/99999/` que da 404.

En el navegador:
- <http://3.210.28.15:6285/michoacan/nacional/> — mapa MX con 32 estados.
- <http://3.210.28.15:6285/michoacan/> — mapa Michoacán con 113 municipios.

## Pendientes / riesgos

- **Sin auto-restart**: si gunicorn crashea, no se levanta solo. Para eso
  habría que migrar a `systemd --user` o agregar un cron de healthcheck.
- **Sin HTTPS**: el tráfico va en claro por el puerto 6285. Suficiente
  para el curso; para uso real habría que poner nginx + certbot.
- **Sin rotación de logs**: `~/gunicorn-*.log` crecen sin límite. Si el
  proyecto se mantiene varias semanas, agregar `logrotate`.
- **Backup de la DB**: no hay snapshots automáticos. Para un dump manual:
  ```bash
  PGPASSWORD=... pg_dump -h 127.0.0.1 -U zona_segura_user zona_segura > backup.sql
  ```
