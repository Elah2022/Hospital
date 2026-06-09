#!/usr/bin/env bash
# Script de build para Render (se ejecuta en cada despliegue)
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Crea el superusuario la primera vez (si defines las variables en Render).
# Es idempotente: si ya existe, no falla el build.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ]; then
  python manage.py createsuperuser --noinput || true
fi
