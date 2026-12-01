"""Celery application – the worker imports only thin task modules from `tasks/`."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("factory", include=["tasks.health", "tasks.runs"])
app.config_from_object("django.conf:settings", namespace="CELERY")
