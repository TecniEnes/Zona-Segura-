# 01 — Limpieza e ingesta del CSV

**Fecha:** 2026-05-25
**Responsable:** Roman Ortega (Tester) — validación
**Componente:** `michoacan/management/commands/limpiar_csv.py` + `importar_csv.py`

## Qué se hizo

- Se identificó el CSV fuente `onc-datos-abiertos.csv` (Observatorio Nacional
  Ciudadano), 42,670 filas, 1 periodo único: `2026-04`.
- Se escribió `limpiar_csv` que filtra solo Michoacán (1,938 filas), repara
  las 17 filas con coma sin escapar (municipio largo de Oaxaca) y casta los
  tipos. Salida: `data/michoacan-2026-04-limpio.csv`.
- Se escribió `importar_csv` que normaliza los datos en 3 tablas Postgres y
  es idempotente (re-ejecutable sin duplicar).

## Decisiones técnicas

- **No corregir acentos en nombres de municipios.** El CSV los trae sin
  acento (`Apatzingan`, `Cheran`). Como el match con el GeoJSON se hace por
  `cve_inegi` (no por nombre), no afecta el render. Mantenemos los nombres
  tal cual para fidelidad con la fuente.
- **`csv.reader` estándar en vez de pandas** dentro de `limpiar_csv`. Da
  control fino sobre filas con número anómalo de columnas, sin sumar una
  dependencia pesada para 2k filas.
- **Idempotencia por borrado del periodo.** `importar_csv` borra
  `RegistroDelito` del periodo a importar antes de insertar. Más simple
  que `update_or_create` y suficiente porque los catálogos (Municipio,
  Delito) no cambian entre snapshots.

## Cómo verificarlo

```bash
# Desde la raíz del proyecto, con el venv activo y .env configurado:
python manage.py limpiar_csv
# Esperado:
#   Filas leídas: 42,670
#   Filas reparadas (10→9 cols): 17
#   Filas de Michoacán retenidas: 1,938
#   Municipios únicos: 114
#   Delitos únicos: 17

python manage.py importar_csv
# Esperado:
#   Municipios en DB: 114
#   Delitos en DB: 17
#   Registros para 2026-04: 1,938
```

```sql
-- Consultas de validación en Postgres:
SELECT COUNT(*) FROM michoacan_registrodelito;             -- 1938
SELECT COUNT(DISTINCT municipio_id) FROM michoacan_registrodelito;  -- 114
SELECT nombre FROM michoacan_delito WHERE es_total_agregado;        -- "Total de delitos"
```

## Pendientes / riesgos

- Si la ONC publica más snapshots (otros meses), basta con reemplazar
  `data/onc-2026-04.csv` y re-correr ambos comandos. No requiere cambios
  de código.
- El esquema soporta múltiples periodos en la misma DB, pero el frontend
  actualmente solo muestra `2026-04` (constante `PERIODO_DEFECTO` en
  `views.py`). Si se cargan más, agregar un segundo selector.
