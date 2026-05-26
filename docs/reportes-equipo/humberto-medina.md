# Reporte de actividades — Humberto Medina Verduzco

**Rol:** Líder de Tecnología
**Proyecto:** Zona Segura — Mapa coroplético de delitos en México (v2.2)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-26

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
- Creación del usuario `zona_segura_user` con password aleatoria
  (`openssl rand -base64 24`) y la base `zona_segura`.
- **Decisión clave**: usar `DB_HOST=127.0.0.1` en `.env` para forzar
  TCP loopback y aprovechar la regla `host all all 127.0.0.1/32 scram-sha-256` que ya viene en `pg_hba.conf` — **cero modificaciones
  a la config de Postgres**, simplificando la operación.
- Actualización del `settings.py` para leer las credenciales de un
  archivo `.env` (con `python-dotenv`), evitando que las credenciales
  vivan en el repo.
- Creación de `.env.example` como plantilla para el equipo.

### 3. Despliegue con gunicorn (Paso 8)
- Procedimiento documentado paso a paso en `docs/05-deploy-ec2.md`.
- Habilitación de `loginctl enable-linger ubuntu` para que los
  procesos del usuario sobrevivan al cierre del SSH.
- Lanzamiento dentro de `tmux` (sin `--daemon`) usando el wrapper
  `scripts/run-gunicorn.sh`.
- Adición de **WhiteNoise** al MIDDLEWARE para servir `/static/` desde
  el mismo gunicorn (evita instalar nginx).
- Validación del endpoint en producción: `http://3.210.28.15:6285/michoacan/`.

### 4. v2.2 — Carga histórica multi-periodo (esta entrega)
- Investigación del endpoint `v1.0/export/csv` de la ONC: descubrí
  que requiere los 7 query params del frontend + header `Referer`.
- Operación del comando `descargar_csvs` para bajar 28 snapshots
  (2024-01 a 2026-04, ~85 MB total).
- Procedimiento de upgrade documentado en `docs/05-deploy-ec2.md`
  sección "C.bis" (drop + create DB + reingesta multi-periodo).
- Migración del tile provider de OSM a CARTO para evitar el `403
  Access blocked` que aparecía en el navegador HTTP.

## Problemas que encontré y cómo los resolví

- **Llave SSH `develomen.pem` en el directorio del proyecto sin estar
  en `.gitignore`**. Verifiqué con `git log --diff-filter=A -- '*.pem'`
  que nunca se commiteó, y agregué `*.pem` a `.gitignore` antes del
  primer commit de la nueva rama.
- **Tokens y certificados en plano en `YAGAAAAA.txt`** (GitHub PATs,
  Cloudflare). Está fuera del repo (carpeta padre), pero los rotaré
  como medida preventiva.
- **Procesos hijos del SSH morían al cerrar la sesión** aunque el SSH
  retornara OK. La causa fue que `linger` estaba deshabilitado para
  `ubuntu`: systemd-logind mata todos los procesos del session-scope
  al cerrar el SSH. Solución: `sudo loginctl enable-linger ubuntu`.
- **`tmux new-session -d` con un comando largo en la misma sesión SSH
  cerraba el SSH abruptamente** sin error visible. Workaround: lanzar
  desde una sesión SSH dedicada con un solo comando mínimo.
- **Endpoint de ONC devolvía solo headers** cuando lo invocaba sin el
  header `Referer`. Descubrí (inspeccionando el bundle JS del sitio)
  que el servidor valida Referer y requiere los 7 query params del
  frontend (`delito`, `year`, `period`, `inegiEntidad`,
  `inegiMunicipality`, `group`, `search`).

## Aprendizajes

- La diferencia entre `peer` y `md5`/`scram-sha-256` en `pg_hba.conf`
  y cómo `DB_HOST=127.0.0.1` fuerza el path TCP en lugar del socket
  Unix, evitando tocar la config.
- `python-dotenv` es opcional gracias al `try/except ImportError` en
  `settings.py`: si en local no está instalado, Django sigue funcionando
  leyendo del entorno del shell.
- `loginctl enable-linger` + `tmux` son una alternativa válida a
  `systemd --user` cuando se busca persistencia ligera sin sudo.
- La diferencia entre `--daemon` de gunicorn (sigue ligado al
  session-scope del SSH) y `tmux new-session -d` (corre fuera del
  scope cuando hay linger).

## Pendientes a mi cargo

- [ ] Crear un servicio `systemd --user` para que gunicorn arranque
  solo al reiniciar la EC2 (actualmente requiere relanzar a mano).
- [ ] Rotar los tokens expuestos en `YAGAAAAA.txt`.
- [ ] Configurar `logrotate` para los logs de gunicorn (crecen sin
  límite, 28 periodos × N visitas pueden llenar disco eventualmente).
- [ ] Documentar procedimiento de backup periódico de la DB
  (`pg_dump` semanal a S3 o similar).

## Retroalimentación al equipo

**A Pablo (Developer):** el diseño polimórfico de `api_totales` me
ahorró tres rutas separadas en el deploy y simplificó la documentación
del endpoint. La decisión de migrar a CARTO ante el 403 de OSM fue
acertada y rapidísima de aplicar. El uso de `tmux` para diagnosticar
gunicorn cuando arrancaba y moría me ahorró horas; ojalá hubiera
adoptado el patrón del wrapper script (`scripts/run-gunicorn.sh`) antes.
Sugerencia: cuando agregues más endpoints, dejarme un heads-up para
que actualice el procedimiento de smoke tests en `docs/05-deploy-ec2.md`
en paralelo.

**A Roman (Tester):** las 25 líneas del plan de pruebas regresivas
v2.2 (`docs/reportes-equipo/roman-ortega.md`) son las que más me
ayudaron en el deploy — particularmente las del bloque B (APIs) que
detectaron el bug del `Municipio is not defined` antes de que se viera
desde el frontend. El hallazgo del header `Referer` requerido por la
ONC fue clave; sin esa pista habría pensado que el endpoint estaba
roto. Sugerencia: automatizar el bloque A y B en un `tests/smoke.sh`
ejecutable desde CI cuando lo agreguemos.
