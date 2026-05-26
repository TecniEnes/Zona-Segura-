# 05 — Despliegue en EC2 con gunicorn

**Fecha:** 2026-05-25
**Responsable:** Humberto Medina (Líder Tecnología)
**Componente:** instancia `ec2-3-210-28-15.compute-1.amazonaws.com`
**Estado:** ✅ desplegado y verificado en `http://3.210.28.15:6285/michoacan/`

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

### C) Migración y carga de datos

```bash
python manage.py makemigrations michoacan
python manage.py migrate
python manage.py limpiar_csv       # genera data/michoacan-2026-04-limpio.csv
python manage.py importar_csv      # carga 1,921 registros (113 mun × 17 delitos)

# GeoJSON de municipios desde PhantomInsights/mexico-geojson (CC-BY).
curl -L -sS -o michoacan/static/michoacan/geo/michoacan.geojson \
  "https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/Michoac%C3%A1n%20de%20Ocampo.json"
# Verificar: 113 features con propiedad CVEGEO.

python manage.py collectstatic --noinput
python manage.py createsuperuser    # interactivo (para acceder a /admin/)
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

## Cómo verificarlo

Desde cualquier máquina con acceso a internet:

```bash
curl -sS -o /dev/null -w "%{http_code}\n" http://3.210.28.15:6285/michoacan/
# → 200

curl -sS http://3.210.28.15:6285/michoacan/api/delitos/ | python -m json.tool | head
# → JSON con 17 delitos

curl -sS -o /dev/null -w "%{http_code}\n" http://3.210.28.15:6285/michoacan/api/registros/1100/
# → 200

curl -sS -o /dev/null -w "%{http_code}\n" http://3.210.28.15:6285/michoacan/api/registros/99999/
# → 404

curl -sS -o /dev/null -w "%{http_code}\n" http://3.210.28.15:6285/static/michoacan/geo/michoacan.geojson
# → 200
```

Y en el navegador: <http://3.210.28.15:6285/michoacan/>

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
