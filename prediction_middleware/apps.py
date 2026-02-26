from django.apps import AppConfig


class PredictionMiddlewareConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'prediction_middleware'

    def ready(self):
        import prediction_middleware.signals
