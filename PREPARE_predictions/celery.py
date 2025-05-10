# myproject/celery.py

import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "PREPARE_predictions.settings")

app = Celery("PREPARE_predictions")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
