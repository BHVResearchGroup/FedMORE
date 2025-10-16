#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# Check the first argument passed to the container
if [ "$1" = "celery" ]; then
    # If 'celery' is passed, start the Celery worker
    exec celery -A PREPARE_predictions worker --loglevel=info
else
    # Run Django commands
    python manage.py collectstatic --noinput
    python manage.py makemigrations
    python manage.py migrate
    exec python manage.py runserver 0.0.0.0:8000
fi