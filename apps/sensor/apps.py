from django.apps import AppConfig

from apps import sensor


class SensorConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.sensor'
