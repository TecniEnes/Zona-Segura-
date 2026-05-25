# =====================================================================
# Vistas de la app "michoacan".
#
# Hay 4 vistas, todas funciones simples (no Class-Based Views) para
# que sean fáciles de leer:
#
#   1) vista_mapa            -> renderiza el template HTML del mapa.
#   2) api_municipios        -> JSON con los 114 municipios.
#   3) api_delitos           -> JSON con los 17 tipos de delito.
#   4) api_registros_delito  -> JSON con {cve_inegi: {carpetas, tasa}}
#                               para un delito dado (lo usa el frontend
#                               para colorear el mapa).
#
# Las APIs devuelven JsonResponse — no necesitamos DRF por la simpleza
# del esquema (lectura pura, sin POST).
# =====================================================================
from django.http import JsonResponse
from django.shortcuts import render

from .models import Municipio, Delito, RegistroDelito


# Periodo por defecto cuando el cliente no especifica uno.
# El dataset actual solo tiene este periodo cargado.
PERIODO_DEFECTO = "2026-04"


def vista_mapa(request):
    """Renderiza la página del mapa coroplético de Michoacán.

    El template incluye Leaflet (desde CDN) y un selector de delito;
    el JavaScript hace los fetches a las APIs de abajo.
    """
    # Contexto enviado al template: solo el periodo, para mostrarlo
    # como subtítulo. Los demás datos los carga el JS por AJAX.
    contexto = {"periodo": PERIODO_DEFECTO}
    return render(request, "michoacan/mapa.html", contexto)


def api_municipios(request):
    """GET /michoacan/api/municipios/

    Devuelve la lista completa de municipios de Michoacán con su
    clave INEGI (para hacer match con el GeoJSON) y su nombre.
    """
    # .values(...) genera una lista de diccionarios directamente,
    # más eficiente que instanciar modelos completos.
    datos = list(Municipio.objects.values("cve_inegi", "nombre"))
    return JsonResponse({"municipios": datos})


def api_delitos(request):
    """GET /michoacan/api/delitos/

    Devuelve la lista de tipos de delito (17), incluyendo el
    flag es_total_agregado para que el frontend lo marque distinto.
    """
    datos = list(
        Delito.objects
        .values("id_delito", "nombre", "es_total_agregado")
        .order_by("nombre")
    )
    return JsonResponse({"delitos": datos})


def api_registros_delito(request, id_delito):
    """GET /michoacan/api/registros/<id_delito>/?periodo=2026-04

    Devuelve un diccionario indexado por cve_inegi del municipio
    con sus métricas (carpetas, tasa) para el delito y periodo
    pedidos. Es la consulta que dispara el coloreado del mapa.

    Forma:
        {
            "periodo": "2026-04",
            "delito": {"id_delito": 1100, "nombre": "Homicidio doloso"},
            "registros": {
                "16001": {"carpetas": 3,  "tasa": 8.45,  "municipio": "Acuitzio"},
                "16002": {"carpetas": 27, "tasa": 32.10, "municipio": "Aguililla"},
                ...
            }
        }
    """
    # Periodo opcional por query string (?periodo=YYYY-MM).
    periodo = request.GET.get("periodo", PERIODO_DEFECTO)

    # Validamos que exista el delito (404 limpio si no).
    try:
        delito = Delito.objects.get(id_delito=id_delito)
    except Delito.DoesNotExist:
        return JsonResponse(
            {"error": f"No existe el delito con id_delito={id_delito}"},
            status=404,
        )

    # select_related trae el municipio en el mismo SELECT (evita N+1).
    qs = (
        RegistroDelito.objects
        .select_related("municipio")
        .filter(delito=delito, periodo=periodo)
    )

    registros = {
        str(r.municipio.cve_inegi): {
            "carpetas": r.carpetas,
            "tasa": r.tasa,
            "municipio": r.municipio.nombre,
        }
        for r in qs
    }

    return JsonResponse({
        "periodo": periodo,
        "delito": {
            "id_delito": delito.id_delito,
            "nombre": delito.nombre,
            "es_total_agregado": delito.es_total_agregado,
        },
        "registros": registros,
    })
