# 03 — Vistas, URLs y API JSON

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `michoacan/views.py`, `michoacan/urls.py`, `testing/urls.py`

## Rutas

Bajo el prefijo `/michoacan/`:

| Ruta | Método | Devuelve |
|---|---|---|
| `/michoacan/` | GET | HTML — mapa de Michoacán (113 municipios) |
| `/michoacan/nacional/` | GET | HTML — mapa nacional (32 entidades) |
| `/michoacan/api/entidades/` | GET | JSON — catálogo de las 32 entidades |
| `/michoacan/api/delitos/` | GET | JSON — catálogo de los 17 delitos |
| `/michoacan/api/periodos/` | GET | JSON — lista de periodos cargados (28 en v2.2) |
| `/michoacan/api/totales/?periodo=&cve_entidad=&cve_municipio=` | GET | JSON — totales por delito (3 ámbitos: nacional / entidad / municipio) |
| `/michoacan/api/registros/<id_delito>/?periodo=YYYY-MM` | GET | JSON — registros Michoacán por municipio |
| `/michoacan/api/nacional/registros/<id_delito>/?periodo=YYYY-MM` | GET | JSON — registros agregados por entidad |

Total: **2 vistas HTML + 6 endpoints JSON**.

## Formato JSON

**`api/periodos/`** — lista simple para llenar el `<select>` de "año-mes":
```json
{"periodos": ["2026-04", "2026-03", "2026-02", ..., "2024-01"]}
```

**`api/totales/`** (nacional o filtrado por ámbito):
```json
{
  "periodo": "2026-04",
  "ambito": {"tipo": "entidad", "cve": 16, "nombre": "Michoacán de Ocampo"},
  "totales": [
    {"id_delito": 0, "nombre": "Total de delitos",
     "es_total_agregado": true, "carpetas": 47812},
    {"id_delito": 1100, "nombre": "Homicidio doloso",
     "es_total_agregado": false, "carpetas": 1429},
    ...
  ]
}
```

**`api/registros/<id>/`** (Michoacán por municipio):
```json
{
  "periodo": "2026-04",
  "delito": {"id_delito": 1100, "nombre": "Homicidio doloso", "es_total_agregado": false},
  "registros": {
    "16001": {"carpetas": 3, "tasa": 8.45, "municipio": "Acuitzio"},
    ...
  }
}
```

**`api/nacional/registros/<id>/`** (suma por entidad):
```json
{
  "periodo": "2026-04",
  "delito": {"id_delito": 1100, "nombre": "Homicidio doloso", "es_total_agregado": false},
  "registros": {
    "16": {"carpetas": 187, "entidad": "Michoacán de Ocampo"},
    ...
  }
}
```

Las claves son strings (cve_inegi del municipio o entidad) para que el
frontend haga lookup directo `data.registros[cve]` al colorear el GeoJSON.

## Decisiones técnicas

- **Vistas-función, no CBV.** Para principiantes, una función simple es
  más legible que `View.dispatch`.
- **`JsonResponse` directo, sin DRF.** Solo GETs, sin paginación. DRF
  sería sofisticación innecesaria.
- **`api_totales` polimórfico.** Un solo endpoint sirve los 3 ámbitos
  (nacional / entidad / municipio) según los query params; reduce
  superficie de testing vs tres rutas separadas.
- **`select_related('municipio')`** en `api_registros_delito` — evita
  N+1 queries (1 query en lugar de 1+113).
- **`.values(...).annotate(Sum('carpetas'))`** en `api_registros_nacional`
  y `api_totales` — agregación en SQL, no en Python.
- **`?periodo=YYYY-MM`** como query string opcional. Si se omite, las
  vistas caen al periodo más reciente vía `_periodo_default()` que hace
  `RegistroDelito.objects.order_by("-periodo").values_list("periodo", flat=True).first()`.
- **404 en delito/entidad/municipio inexistente.** `api_registros_*` y
  `api_totales` devuelven 404 + JSON con `error` si la clave no existe.

## Cómo verificarlo

```bash
HOST=http://3.210.28.15:6285

# Códigos esperados
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/                                       # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/nacional/                              # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/entidades/                         # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/delitos/                           # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/periodos/                          # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/totales/                           # 200
curl -sS -o /dev/null -w "%{http_code}\n" "$HOST/michoacan/api/totales/?cve_entidad=16"          # 200
curl -sS -o /dev/null -w "%{http_code}\n" "$HOST/michoacan/api/totales/?cve_municipio=16001"     # 200
curl -sS -o /dev/null -w "%{http_code}\n" "$HOST/michoacan/api/totales/?cve_entidad=99"          # 404
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/registros/1100/                    # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/nacional/registros/1100/           # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/registros/99999/                   # 404

# Conteos
curl -sS $HOST/michoacan/api/entidades/ | python -c "import sys,json; print('entidades:', len(json.load(sys.stdin)['entidades']))"
# → entidades: 32

curl -sS $HOST/michoacan/api/periodos/ | python -c "import sys,json; p=json.load(sys.stdin)['periodos']; print(f'{len(p)} periodos ({p[-1]} … {p[0]})')"
# → 28 periodos (2024-01 … 2026-04)

curl -sS "$HOST/michoacan/api/totales/?periodo=2026-04&cve_entidad=16" \
  | python -c "import sys,json; d=json.load(sys.stdin); print('ambito:', d['ambito']['nombre']); print('delitos:', len(d['totales']))"
# → ambito: Michoacán de Ocampo
# → delitos: 17
```

## Pendientes / riesgos

- Sin autenticación en las APIs (dato público de la ONC). Si después se
  agregan datos sensibles, proteger con `LoginRequiredMixin` o token simple.
- Sin rate limit. Con 2 workers de gunicorn aguanta el tráfico del
  curso pero caería bajo abuso.
- Selector de periodo solo en frontend; las APIs no exponen un endpoint
  para `MIN/MAX(periodo)` — se infiere desde `/api/periodos/`.
