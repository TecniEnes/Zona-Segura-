# =====================================================================
# Registro de los modelos en el sitio de administración de Django.
# Esto da a los integrantes del equipo (sobre todo al Tester) una UI
# gratis en /admin/ para inspeccionar y editar los datos sin escribir
# SQL.
#
# Para entrar al admin necesitas un superuser:
#     python manage.py createsuperuser
# =====================================================================
from django.contrib import admin
from .models import Entidad, Municipio, Delito, RegistroDelito


@admin.register(Entidad)
class EntidadAdmin(admin.ModelAdmin):
    list_display = ("cve_inegi", "nombre")
    search_fields = ("nombre",)
    ordering = ("nombre",)


@admin.register(Municipio)
class MunicipioAdmin(admin.ModelAdmin):
    list_display = ("cve_inegi", "nombre", "entidad")
    search_fields = ("nombre", "cve_inegi")
    list_filter = ("entidad",)
    list_select_related = ("entidad",)
    ordering = ("nombre",)


@admin.register(Delito)
class DelitoAdmin(admin.ModelAdmin):
    list_display = ("id_delito", "nombre", "es_total_agregado")
    list_filter = ("es_total_agregado",)
    search_fields = ("nombre",)
    ordering = ("nombre",)


@admin.register(RegistroDelito)
class RegistroDelitoAdmin(admin.ModelAdmin):
    list_display = ("municipio", "delito", "periodo", "carpetas", "tasa")
    # Filtros laterales: muy útil para revisar por periodo o por delito.
    list_filter = ("periodo", "delito")
    # Búsqueda por nombre de municipio (sigue la FK con doble underscore).
    search_fields = ("municipio__nombre", "delito__nombre")
    # Carga eficiente: trae municipio y delito en el mismo query que
    # los registros (evita N+1 al renderizar la tabla).
    list_select_related = ("municipio", "delito")
    ordering = ("municipio__nombre", "delito__nombre")
