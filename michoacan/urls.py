# SPDX-License-Identifier: MIT
# Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
# =====================================================================
# URLs internas de la app "michoacan".
# Se incluyen desde testing/urls.py bajo el prefijo /michoacan/.
#
# Rutas finales (asumiendo prefijo /michoacan/):
#
#   HTML
#   ----
#   /michoacan/                              -> vista_mapa      (Michoacán municipal)
#   /michoacan/nacional/                     -> vista_nacional  (32 entidades)
#
#   JSON (catálogos)
#   ----------------
#   /michoacan/api/entidades/                -> 32 entidades
#   /michoacan/api/delitos/                  -> 17 delitos
#   /michoacan/api/periodos/                 -> periodos disponibles
#
#   JSON (registros)
#   ----------------
#   /michoacan/api/registros/<id>/           -> registros Michoacán por municipio
#   /michoacan/api/nacional/registros/<id>/  -> registros agregados por entidad
# =====================================================================
from django.urls import path

from . import views

app_name = "michoacan"

urlpatterns = [
    # --- Vistas HTML ---
    path("", views.vista_mapa, name="mapa"),
    path("nacional/", views.vista_nacional, name="nacional"),

    # --- APIs JSON: catálogos ---
    path("api/entidades/", views.api_entidades, name="api_entidades"),
    path("api/delitos/", views.api_delitos, name="api_delitos"),
    path("api/periodos/", views.api_periodos, name="api_periodos"),
    path("api/totales/", views.api_totales, name="api_totales"),

    # --- APIs JSON: registros ---
    path(
        "api/registros/<int:id_delito>/",
        views.api_registros_delito,
        name="api_registros",
    ),
    path(
        "api/nacional/registros/<int:id_delito>/",
        views.api_registros_nacional,
        name="api_registros_nacional",
    ),
]
