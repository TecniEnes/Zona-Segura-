# =====================================================================
# Configuración de la app "michoacan" para Django.
# Django requiere que cada app declare una clase AppConfig que él
# usa al cargar la aplicación (auto-discovery de modelos, signals, etc.)
# =====================================================================
from django.apps import AppConfig


class MichoacanConfig(AppConfig):
    # Tipo de campo por defecto para las claves primarias auto-generadas.
    default_auto_field = "django.db.models.BigAutoField"
    # Nombre del paquete Python de la app (debe coincidir con el folder).
    name = "michoacan"
    # Nombre legible que aparece en el sitio de administración de Django.
    verbose_name = "Mapa de delitos — Michoacán"
