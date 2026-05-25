# Reporte de actividades — Humberto Medina Verduzco

**Rol:** Líder de Tecnología
**Proyecto:** Zona Segura v2 — Mapa coroplético de Michoacán
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-25

## Responsabilidades asumidas

Infraestructura del proyecto: repositorio, base de datos en EC2,
despliegue del servidor.

## Actividades ejecutadas

### 1. Setup del repositorio (Paso 1)
- Clonado de `https://github.com/TecniEnes/Zona-Segura-.git` en una
  carpeta nueva paralela `Zona-Segura-v2/` para no contaminar el clon
  anterior del equipo.
- Creación de la rama `v2-michoacan` desde `main`.
- Actualización de `.gitignore` con reglas robustas (excluye `*.pem`,
  `.env`, `venv/`, `staticfiles/`, archivos de autosave de Emacs).
- Copia del CSV original a `data/onc-2026-04.csv` dentro del repo.

### 2. Configuración de PostgreSQL en la EC2 (Paso 5)
- Instalación de `postgresql` y `postgresql-contrib` en la instancia
  `ec2-3-210-28-15`.
- Creación del usuario `zona_segura_user` y la base `zona_segura`.
- Ajuste de `pg_hba.conf` para permitir login `md5` al usuario de la app.
- Actualización del `settings.py` para leer las credenciales de un
  archivo `.env` (con `python-dotenv`), evitando que las credenciales
  vivan en el repo.
- Creación de `.env.example` como plantilla para el equipo.

### 3. Despliegue con gunicorn (Paso 8)
- Procedimiento documentado paso a paso en `docs/05-deploy-ec2.md`.
- Comando final: `gunicorn testing.wsgi:application --bind 0.0.0.0:6285 --workers 2 --daemon`.
- Validación del endpoint en producción: `http://3.210.28.15:6285/michoacan/`.

## Problemas que encontré y cómo los resolví

- **Llave SSH `develomen.pem` en el directorio del proyecto sin estar
  en `.gitignore`**. Verifiqué con `git log --diff-filter=A -- '*.pem'`
  que nunca se commiteó, y agregué `*.pem` a `.gitignore` antes del
  primer commit de la nueva rama.
- **Tokens y certificados en plano en `YAGAAAAA.txt`** (GitHub PATs,
  Cloudflare). Está fuera del repo (carpeta padre), pero los rotaré
  como medida preventiva.

## Aprendizajes

- La diferencia entre `peer` y `md5` en `pg_hba.conf` y por qué Django
  necesita `md5` (porque se conecta como `zona_segura_user`, no como el
  usuario UNIX `ubuntu`).
- `python-dotenv` es opcional gracias al `try/except ImportError` en
  `settings.py`: si en local no está instalado, Django sigue funcionando
  leyendo del entorno del shell.

## Pendientes a mi cargo

- [ ] Crear un servicio `systemd` para que gunicorn arranque al
  reiniciar la EC2 (actualmente requiere relanzar a mano).
- [ ] Rotar los tokens expuestos en `YAGAAAAA.txt`.
- [ ] Configurar `logrotate` para los logs de gunicorn.
