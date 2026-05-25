# 05 — Despliegue en EC2 con gunicorn

**Fecha:** 2026-05-25
**Responsable:** Humberto Medina (Líder Tecnología)
**Componente:** instancia `ec2-3-210-28-15.compute-1.amazonaws.com`

## Qué se hace (procedimiento paso a paso)

### A) Instalación de PostgreSQL en la EC2 (una sola vez)

```bash
ssh -i develomen.pem ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com

sudo apt update
sudo apt install -y postgresql postgresql-contrib python3-venv python3-pip

# Crear usuario y base de datos del proyecto.
sudo -u postgres createuser --pwprompt zona_segura_user
# (anotar la contraseña — se necesita en .env)
sudo -u postgres createdb -O zona_segura_user zona_segura

# Permitir login por contraseña al usuario nuevo.
# Editar /etc/postgresql/<versión>/main/pg_hba.conf y cambiar la línea:
#   local   all   all   peer
# por:
#   local   all   zona_segura_user   md5
#   local   all   all                peer
sudo systemctl restart postgresql

# Verificar la conexión:
psql -U zona_segura_user -d zona_segura -h localhost -c "SELECT current_database();"
```

### B) Clonar el repo y configurar la app

```bash
cd ~
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura-
git checkout v2-michoacan

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Crear el archivo .env (NO se commitea).
cp .env.example .env
nano .env   # llenar DB_PASSWORD y DJANGO_SECRET_KEY

# Generar una SECRET_KEY nueva:
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### C) Cargar datos y migrar

```bash
# Subir el CSV crudo a la EC2 (desde tu máquina local):
scp -i develomen.pem /home/y4ga_/Descargas/onc-datos-abiertos.csv \
    ubuntu@ec2-3-210-28-15.compute-1.amazonaws.com:~/Zona-Segura-/data/onc-2026-04.csv

# Descargar el GeoJSON de Michoacán (en la EC2):
cd ~/Zona-Segura-/michoacan/static/michoacan/geo
curl -L -o michoacan.geojson \
  https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/16.json
cd ~/Zona-Segura-

# Crear tablas y poblar la DB:
python manage.py migrate
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py createsuperuser
python manage.py collectstatic --noinput
```

### D) Lanzar gunicorn

```bash
# Modo demonio (corre en background y suelta la sesión SSH):
gunicorn testing.wsgi:application \
    --bind 0.0.0.0:6285 \
    --workers 2 \
    --daemon \
    --access-logfile ~/gunicorn-access.log \
    --error-logfile ~/gunicorn-error.log

# Verificar:
curl http://localhost:6285/michoacan/api/delitos/
```

Abrir en el navegador: `http://3.210.28.15:6285/michoacan/`

### E) Detener gunicorn (cuando se necesite reiniciar)

```bash
pkill gunicorn
# y volver a lanzar con el comando del paso D.
```

## Decisiones técnicas

- **Sin nginx, sin TLS, sin systemd.** El puerto 6285 ya está abierto en
  el security group del EC2; gunicorn escucha directo. Para producción
  real habría que poner nginx delante y un servicio systemd, pero está
  fuera del alcance del curso.
- **2 workers de gunicorn.** Regla práctica `(2 × CPU) + 1`; la instancia
  tiene 1 vCPU por lo que 2-3 workers es lo correcto.
- **`.env` en el filesystem de la EC2, no en el repo.** `python-dotenv`
  lo lee al arrancar Django.

## Cómo verificarlo

```bash
# Desde tu máquina local:
curl -s http://3.210.28.15:6285/michoacan/api/delitos/ | python -m json.tool
curl -s "http://3.210.28.15:6285/michoacan/api/registros/1100/" | python -m json.tool | head
```

En el navegador abrir `http://3.210.28.15:6285/michoacan/` y validar el mapa.

## Pendientes / riesgos

- Si la EC2 se reinicia, gunicorn no se levanta solo (no hay systemd unit).
  El líder tec. debe re-ejecutar el comando del paso D después de cada reboot.
- Los logs van a archivos en `~/gunicorn-*.log` y crecen sin rotación.
  Si el espacio en disco se vuelve un problema, agregar logrotate.
