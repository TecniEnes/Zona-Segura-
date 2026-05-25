# 03 — Vistas, URLs y API JSON

**Fecha:** 2026-05-25
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `michoacan/views.py`, `michoacan/urls.py`, `testing/urls.py`

## Qué se hizo

Cuatro vistas-función bajo el prefijo `/michoacan/`:

| Ruta | Método | Devuelve |
|---|---|---|
| `/michoacan/` | GET | HTML del mapa (`mapa.html`) |
| `/michoacan/api/municipios/` | GET | JSON `{municipios: [{cve_inegi, nombre}]}` |
| `/michoacan/api/delitos/` | GET | JSON `{delitos: [{id_delito, nombre, es_total_agregado}]}` |
| `/michoacan/api/registros/<id>/?periodo=YYYY-MM` | GET | JSON `{periodo, delito, registros: {cve_inegi: {carpetas, tasa, municipio}}}` |

## Decisiones técnicas

- **Vistas-función, no CBV**. Más legibles para principiantes; el dominio
  no justifica clases.
- **`JsonResponse` directo, no DRF**. Solo hay GETs, sin paginación ni
  filtros complejos. Agregar DRF sería sofisticación innecesaria.
- **`select_related('municipio')`** en `api_registros_delito`. Evita el
  problema N+1: una sola query SQL trae los 114 registros con su municipio
  asociado en lugar de 1 + 114 queries.
- **Diccionario `{cve_inegi: {...}}` como forma de respuesta** en lugar
  de lista. Permite al frontend hacer lookup directo `data.registros[cve]`
  al colorear cada polígono del GeoJSON.
- **`PERIODO_DEFECTO = "2026-04"` como constante**. Si más adelante se
  cargan más periodos, se puede leer del query string o calcular el más
  reciente con un `MAX(periodo)`.

## Cómo verificarlo

```bash
curl -s http://localhost:6285/michoacan/api/delitos/ | python -m json.tool | head -20
curl -s http://localhost:6285/michoacan/api/municipios/ | python -m json.tool | head -10
curl -s "http://localhost:6285/michoacan/api/registros/1100/" | python -m json.tool | head -20
# 1100 = Homicidio doloso. Debe devolver 114 entradas (una por municipio).

curl -s -o /dev/null -w "%{http_code}\n" \
  http://localhost:6285/michoacan/api/registros/99999/  # → 404
```

## Pendientes / riesgos

- No hay autenticación en las APIs. Aceptable para un dataset público de la
  ONC; si después se agregan datos sensibles, proteger con `LoginRequiredMixin`
  o un token simple en header.
- No hay rate limit. El servidor `gunicorn` con 2 workers aguanta tráfico
  normal del curso pero se caería bajo abuso.
