# =====================================================================
# URLs internas de la app "michoacan".
# Se incluyen desde testing/urls.py bajo el prefijo /michoacan/.
#
# Rutas finales (asumiendo prefijo /michoacan/):
#   /michoacan/                         -> vista_mapa (HTML)
#   /michoacan/api/municipios/          -> api_municipios (JSON)
#   /michoacan/api/delitos/             -> api_delitos (JSON)
#   /michoacan/api/registros/<id>/      -> api_registros_delito (JSON)
# =====================================================================
from django.urls import path

from . import views

# El namespace permite usar {% url 'michoacan:mapa' %} en templates.
app_name = "michoacan"

urlpatterns = [
    path("", views.vista_mapa, name="mapa"),
    path("api/municipios/", views.api_municipios, name="api_municipios"),
    path("api/delitos/", views.api_delitos, name="api_delitos"),
    path(
        "api/registros/<int:id_delito>/",
        views.api_registros_delito,
        name="api_registros",
    ),
]
