# 01 — Descarga, limpieza e ingesta del CSV

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Roman Ortega (Tester) — validación
**Componente:** `michoacan/management/commands/{descargar_csvs,limpiar_csv,importar_csv}.py`

## Qué se hizo

Tres comandos de management que forman el pipeline de datos:

1. **`descargar_csvs`** — itera mes a mes y baja el CSV de cada periodo
   desde el endpoint `v1.0/export/csv` de la ONC. Por defecto cubre
   `2024-01` … `2026-04` (28 snapshots, ~3 MB cada uno).
2. **`limpiar_csv`** — procesa todos los `data/onc-YYYY-MM.csv` encontrados:
   repara filas malformadas, descarta filas con `tasa="false"` y castea
   tipos. Genera un `-limpio.csv` hermano por cada archivo.
3. **`importar_csv`** — vuelca todos los CSVs limpios a Postgres en
   una sola transacción atómica. Idempotente por periodo.

## Endpoint de descarga (hallazgo clave)

El endpoint `https://delitosmexico.onc.org.mx/v1.0/export/csv` requiere:

- Los **7 query params** que el frontend de ONC pasa (descubiertos en el
  bundle JS):
  `delito=0&year=YYYY&period=M&inegiEntidad=0&inegiMunicipality=0&group=month&search=`.
- El header **`Referer: https://delitosmexico.onc.org.mx`**. Sin él, el
  endpoint devuelve solo cabecera (85 bytes) sin error explícito.

`descargar_csvs.py` usa `urllib.request` (cero deps externas) y guarda
cada archivo como `data/onc-YYYY-MM.csv`.

## Hallazgos durante la limpieza

- **17 filas con coma sin escapar**: el municipio
  `"Heroica Villa Tezoatlán De Segura Y Luna, Cuna De La Independencia De Oaxaca"`
  tiene una coma literal en el nombre. `csv.reader` lo parte en 10
  campos en lugar de 9; el comando los une de vuelta.
- **Filas con `tasa="false"`**: la ONC usa esta marca para municipios
  sin geolocalización (ej. cve `16999` "No Especificado" de Michoacán).
  Por mes se descartan ~30-40 filas; en 28 meses ~900 filas totales.
- **113 municipios reales** de Michoacán (INEGI Marco Geoestadístico 2020),
  no 114 como suponía el plan inicial.

## Decisiones técnicas

- **`csv.reader` estándar** en lugar de pandas dentro de los comandos.
  Da control fino sobre filas con número anómalo de columnas y evita
  arrastrar pandas (~30 MB) por una operación que no lo justifica.
- **No corregir acentos** en municipios. El CSV los trae sin acento
  (`Apatzingan`); el match con el GeoJSON se hace por `cve_inegi`
  (numérico, estable).
- **`get_or_create` para catálogos** (Entidad, Municipio, Delito): se
  crean una vez y se reutilizan entre periodos.
- **Idempotencia por borrado del periodo** (no por fila): `importar_csv`
  borra los `RegistroDelito` del periodo y los re-inserta. Más simple
  que `update_or_create` y razonable porque cada CSV es la verdad
  completa para su mes.
- **Transacción atómica** envolviendo toda la importación: si algo
  falla, la DB no queda a medias.
- **`urllib.request` en lugar de `requests`** para `descargar_csvs`.
  Cero dependencias nuevas; los headers `User-Agent` y `Referer` son
  fáciles de pasar manualmente.

## Cómo verificarlo

```bash
# Desde la raíz del proyecto, con venv activo y .env configurado.

# (A) Descargar los 28 meses de histórico (toma ~3-5 min)
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
# Esperado: 28 archivos data/onc-YYYY-MM.csv, ~3 MB cada uno.

# (B) Limpiar todos los CSVs en data/
python manage.py limpiar_csv
# Esperado por archivo:
#   Filas leídas: ~42,670
#   Filas reparadas (10→9 cols): ~17
#   Filas descartadas (tasa NaN): ~30
#   Filas válidas: ~42,600
# Total agregado: 28 archivos, ~1.19 M filas válidas.

# (C) Importar a Postgres (toma ~2-3 min)
python manage.py importar_csv
# Esperado:
#   Entidades: 32
#   Municipios: ~2,457
#   Delitos: 17
#   Registros totales: ~1.19 M
#   Periodos en DB: 28 (2024-01 … 2026-04)
```

```sql
-- Verificación en Postgres
SELECT COUNT(*) FROM michoacan_entidad;                             -- 32
SELECT COUNT(*) FROM michoacan_municipio;                           -- ~2457
SELECT COUNT(DISTINCT periodo) FROM michoacan_registrodelito;       -- 28
SELECT COUNT(*) FROM michoacan_registrodelito;                      -- ~1.19M

-- Top 5 delitos nacionales acumulados de 2024-01 a 2026-04
SELECT d.nombre, SUM(r.carpetas) AS total
FROM michoacan_registrodelito r
JOIN michoacan_delito d ON r.delito_id = d.id
WHERE NOT d.es_total_agregado
GROUP BY d.nombre ORDER BY total DESC LIMIT 5;
```

## Pendientes / riesgos

- **Tamaño de la DB**: 1.19 M registros ocupan ~150 MB en Postgres
  (con índices). Manejable en `t2.micro` (~1 GB RAM) pero conviene
  monitorear si se decide bajar histórico anterior a 2024.
- **Carga incremental**: hoy el flujo recarga todos los CSVs. Para
  agregar solo un mes nuevo, basta con bajar ese y re-correr; los
  demás periodos no se tocan (idempotencia los protege).
- **Rate limiting de la ONC**: el endpoint no documentó límites pero
  conviene dejar un `sleep` entre requests si se baja mucho histórico
  (hoy no se hace; las 28 descargas son rápidas).
