#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
# =====================================================================
# Lanza gunicorn con la configuración de producción del proyecto.
# Se usa desde tmux para tener un proceso persistente en la EC2:
#
#   tmux new-session -d -s zona-segura "/home/ubuntu/zona-segura-v2/scripts/run-gunicorn.sh"
#
# Requisitos previos en la EC2:
#   - venv en ~/venv/tecni_enes con todas las deps de requirements.txt
#   - archivo .env en /home/ubuntu/zona-segura-v2/ con DB_PASSWORD etc.
#   - linger habilitado para el usuario (sudo loginctl enable-linger ubuntu)
# =====================================================================
set -euo pipefail

cd /home/ubuntu/zona-segura-v2
source /home/ubuntu/venv/tecni_enes/bin/activate

# exec reemplaza el shell por gunicorn — un proceso menos en el árbol.
exec gunicorn testing.wsgi:application \
  --bind 0.0.0.0:6285 \
  --workers 2 \
  --access-logfile /home/ubuntu/gunicorn-access.log \
  --error-logfile /home/ubuntu/gunicorn-error.log
