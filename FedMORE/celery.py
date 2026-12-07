# myproject/celery.py

import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "FedMORE.settings")

app = Celery("FedMORE")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
