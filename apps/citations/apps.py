from django.apps import AppConfig


class CitationsConfig(AppConfig):
    name = "apps.citations"

    def ready(self):
        from . import signals  # noqa: F401
