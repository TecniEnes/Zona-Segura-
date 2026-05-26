# 03 — Vistas, URLs y API JSON

**Fecha:** 2026-05-25 (v2.1)
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `michoacan/views.py`, `michoacan/urls.py`,
`testing/urls.py`

## Rutas

Bajo el prefijo `/michoacan/`:

| Ruta | Método | Devuelve |
|---|---|---|
| `/michoacan/` | GET | HTML — mapa de Michoacán (municipios) |
| `/michoacan/nacional/` | GET | HTML — mapa nacional (32 entidades) |
| `/michoacan/api/entidades/` | GET | JSON — catálogo de las 32 entidades |
| `/michoacan/api/delitos/` | GET | JSON — catálogo de los 17 delitos |
| `/michoacan/api/periodos/` | GET | JSON — lista de periodos cargados |
| `/michoacan/api/registros/<id_delito>/?periodo=YYYY-MM` | GET | JSON — registros Michoacán por municipio |
| `/michoacan/api/nacional/registros/<id_delito>/?periodo=YYYY-MM` | GET | JSON — registros agregados por entidad |

## Formato JSON

**`api/periodos/`** — lista simple para llenar el `<select>` de "año-mes":
```json
{"periodos": ["2026-04"]}
```

**`api/registros/<id>/`** (Michoacán):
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

- **Vistas-función, no CBV.** Para principiantes, una función con un
  decorador `@require_GET` (implícito) es más legible que `View.dispatch`.
- **`JsonResponse` directo, sin DRF.** Solo GETs, sin paginación, sin
  autenticación. DRF sería sofisticación innecesaria.
- **`select_related('municipio')`** en `api_registros_delito` — evita
  N+1 queries (1 query en lugar de 1+113).
- **`.values('municipio__entidad__cve_inegi').annotate(Sum('carpetas'))`**
  en `api_registros_nacional` — agregación en SQL, no en Python.
- **`?periodo=YYYY-MM`** como query string (no path segment). Permite
  omitirlo y caer al periodo más reciente automáticamente.
- **404 en delito inexistente.** `api_registros_*` devuelven 404 + JSON
  con `error` si el `id_delito` no existe.

## Cómo verificarlo

```bash
HOST=http://3.210.28.15:6285

# Códigos esperados:
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/                        # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/nacional/               # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/entidades/          # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/delitos/            # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/periodos/           # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/registros/1100/     # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/nacional/registros/1100/  # 200
curl -sS -o /dev/null -w "%{http_code}\n" $HOST/michoacan/api/registros/99999/    # 404

# Conteos:
curl -sS $HOST/michoacan/api/entidades/ | python -c "import sys,json; print('entidades:', len(json.load(sys.stdin)['entidades']))"
# → entidades: 32

curl -sS "$HOST/michoacan/api/nacional/registros/1100/?periodo=2026-04" \
  | python -c "import sys,json; d=json.load(sys.stdin); print('entidades:', len(d['registros']))"
# → entidades: 32 (todas con datos)
```
