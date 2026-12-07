#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# Check the first argument passed to the container
if [ "$1" = "celery" ]; then
    # If 'celery' is passed, start the Celery worker
    exec celery -A FedMORE worker --loglevel=info --concurrency=4
else
    echo "Applying migrations..."
    python manage.py migrate

    echo "Collecting static files..."
    python manage.py collectstatic --noinput

    echo "Starting Gunicorn..."
    exec gunicorn FedMORE.wsgi:application \
        --bind 0.0.0.0:8000 \
        --access-logfile - \
        --error-logfile - \
        --workers 3 \
        --threads 2
fi