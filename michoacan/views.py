# =====================================================================
# Vistas de la app "michoacan".
#
# Hay 2 vistas HTML + 5 endpoints JSON, todas como funciones simples
# (sin Class-Based Views) para que sean fáciles de leer.
#
# HTML:
#   1) vista_mapa             -> /michoacan/           (mapa municipal MX-Michoacán)
#   2) vista_nacional         -> /michoacan/nacional/  (mapa nacional, 32 entidades)
#
# JSON:
#   3) api_entidades          -> /michoacan/api/entidades/
#   4) api_delitos            -> /michoacan/api/delitos/
#   5) api_periodos           -> /michoacan/api/periodos/
#   6) api_registros_delito   -> /michoacan/api/registros/<id_delito>/?periodo=
#   7) api_registros_nacional -> /michoacan/api/nacional/registros/<id_delito>/?periodo=
#
# Las APIs devuelven JsonResponse — no necesitamos DRF.
# =====================================================================
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render

from .models import Entidad, Delito, RegistroDelito


# Clave INEGI de Michoacán de Ocampo. Las vistas/APIs específicas de
# Michoacán filtran por esta clave para no depender del nombre.
CVE_MICHOACAN = 16


# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------

def _periodo_default():
    """Devuelve el periodo más reciente cargado en la DB, o None."""
    return (
        RegistroDelito.objects
        .order_by("-periodo")
        .values_list("periodo", flat=True)
        .first()
    )


# -------------------------------------------------------------------
# Vistas HTML
# -------------------------------------------------------------------

def vista_mapa(request):
    """Mapa coroplético de los municipios de Michoacán."""
    contexto = {
        "periodo_inicial": _periodo_default() or "",
        "vista_activa": "michoacan",
    }
    return render(request, "michoacan/mapa.html", contexto)


def vista_nacional(request):
    """Mapa coroplético de las 32 entidades federativas."""
    contexto = {
        "periodo_inicial": _periodo_default() or "",
        "vista_activa": "nacional",
    }
    return render(request, "michoacan/nacional.html", contexto)


# -------------------------------------------------------------------
# APIs JSON — catálogos
# -------------------------------------------------------------------

def api_entidades(request):
    """GET /michoacan/api/entidades/
    Devuelve las 32 entidades federativas (cve INEGI + nombre)."""
    datos = list(
        Entidad.objects
        .values("cve_inegi", "nombre")
        .order_by("nombre")
    )
    return JsonResponse({"entidades": datos})


def api_delitos(request):
    """GET /michoacan/api/delitos/
    Devuelve los 17 tipos de delito (1 marcado como agregado)."""
    datos = list(
        Delito.objects
        .values("id_delito", "nombre", "es_total_agregado")
        .order_by("nombre")
    )
    return JsonResponse({"delitos": datos})


def api_periodos(request):
    """GET /michoacan/api/periodos/
    Devuelve la lista de periodos disponibles en la DB (formato YYYY-MM),
    ordenados del más reciente al más antiguo. Sirve para llenar el
    selector de "año/mes" del frontend.
    """
    periodos = list(
        RegistroDelito.objects
        .values_list("periodo", flat=True)
        .distinct()
        .order_by("-periodo")
    )
    return JsonResponse({"periodos": periodos})


# -------------------------------------------------------------------
# APIs JSON — registros (Michoacán a nivel municipio)
# -------------------------------------------------------------------

def api_registros_delito(request, id_delito):
    """GET /michoacan/api/registros/<id_delito>/?periodo=YYYY-MM

    Devuelve para Michoacán: por cada municipio, sus métricas (carpetas
    + tasa por 100k) del delito y periodo elegidos.

        {
          "periodo": "2026-04",
          "delito": {"id_delito": 1100, "nombre": "Homicidio doloso"},
          "registros": {
            "16001": {"carpetas": 3, "tasa": 8.45, "municipio": "Acuitzio"},
            ...
          }
        }
    """
    periodo = request.GET.get("periodo") or _periodo_default()

    try:
        delito = Delito.objects.get(id_delito=id_delito)
    except Delito.DoesNotExist:
        return JsonResponse(
            {"error": f"No existe el delito con id_delito={id_delito}"},
            status=404,
        )

    qs = (
        RegistroDelito.objects
        .select_related("municipio")
        .filter(
            delito=delito,
            periodo=periodo,
            municipio__entidad__cve_inegi=CVE_MICHOACAN,
        )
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


# -------------------------------------------------------------------
# APIs JSON — registros (nacional a nivel entidad)
# -------------------------------------------------------------------

def api_registros_nacional(request, id_delito):
    """GET /michoacan/api/nacional/registros/<id_delito>/?periodo=YYYY-MM

    Devuelve para cada una de las 32 entidades el TOTAL de carpetas del
    delito y periodo elegidos. Como el CSV de la ONC trae datos a nivel
    municipio, agregamos con SUM por entidad. La tasa también se promedia
    (ponderar por población sería más correcto pero el CSV no la trae).

        {
          "periodo": "2026-04",
          "delito": {"id_delito": 1100, "nombre": "Homicidio doloso"},
          "registros": {
            "16": {"carpetas": 187, "entidad": "Michoacán de Ocampo"},
            ...
          }
        }
    """
    periodo = request.GET.get("periodo") or _periodo_default()

    try:
        delito = Delito.objects.get(id_delito=id_delito)
    except Delito.DoesNotExist:
        return JsonResponse(
            {"error": f"No existe el delito con id_delito={id_delito}"},
            status=404,
        )

    # Agregación por entidad: SUM(carpetas) de todos sus municipios.
    qs = (
        RegistroDelito.objects
        .filter(delito=delito, periodo=periodo)
        .values(
            "municipio__entidad__cve_inegi",
            "municipio__entidad__nombre",
        )
        .annotate(total_carpetas=Sum("carpetas"))
    )

    registros = {
        str(r["municipio__entidad__cve_inegi"]): {
            "carpetas": r["total_carpetas"],
            "entidad": r["municipio__entidad__nombre"],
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
