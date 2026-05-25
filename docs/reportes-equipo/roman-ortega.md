# Reporte de actividades — Roman Yair Ortega Mendoza

**Rol:** Tester
**Proyecto:** Zona Segura v2 — Mapa coroplético de Michoacán
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-25

## Responsabilidades asumidas

Validación de la limpieza del CSV, pruebas manuales de la API y el
admin de Django, verificación visual del mapa en la EC2.

## Actividades ejecutadas

### 1. Análisis y validación del CSV fuente
- Inspección con `pandas` del CSV `onc-datos-abiertos.csv` (42,670 filas).
- Detección de **17 filas malformadas** en Oaxaca por coma sin escapar
  en el municipio "Heroica Villa Tezoatlán...". Ninguna afecta a Michoacán
  pero se documentó para que `limpiar_csv` las repare en lugar de
  descartarlas silenciosamente.
- Confirmación de que el CSV solo tiene **1 periodo (`2026-04`)** — no es
  serie temporal. Esto simplificó el diseño del frontend (sin filtros de
  rango de fechas).
- Verificación de que Michoacán tiene **114 municipios × 17 delitos = 1,938
  filas** y todos los conteos cuadran después de la ingesta.

### 2. Soporte al diseño del comando `limpiar_csv` (Paso 3)
- Acordé con Pablo el contrato del CSV limpio (columnas, tipos esperados).
- Validé que el comando imprime un reporte con las 5 métricas críticas
  (filas leídas, filas reparadas, filas retenidas, municipios, delitos).

### 3. Plan de pruebas manuales (a ejecutar tras el deploy)

| # | Caso | Esperado | OK |
|---|---|---|---|
| 1 | `python manage.py limpiar_csv` | "Municipios únicos: 114" en stdout | ☐ |
| 2 | `python manage.py importar_csv` | "Registros para 2026-04: 1,938" | ☐ |
| 3 | `SELECT COUNT(*) FROM michoacan_registrodelito;` | `1938` | ☐ |
| 4 | `curl /michoacan/api/delitos/` | 17 delitos, uno con `es_total_agregado=true` | ☐ |
| 5 | `curl /michoacan/api/registros/1100/` | 114 entradas para homicidio doloso | ☐ |
| 6 | `curl /michoacan/api/registros/99999/` | HTTP 404 + JSON con `error` | ☐ |
| 7 | Abrir `/michoacan/` en navegador | Mapa pintado, selector con 17 opciones | ☐ |
| 8 | Cambiar el selector a "Extorsión" | El mapa recolorea en < 1s | ☐ |
| 9 | Hover en un municipio | Tooltip con nombre + carpetas + tasa | ☐ |
| 10 | Login en `/admin/` | Listas navegables, filtros funcionando | ☐ |
| 11 | Re-correr `importar_csv` | No duplica registros (sigue en 1,938) | ☐ |
| 12 | Tasa máxima en el mapa | Coincide con `MAX(tasa) WHERE delito=...` en SQL | ☐ |

## Problemas que encontré y cómo los resolví

- **Mi primer parseo del CSV con `awk` reportó datos absurdos** (fechas
  como `42.42321398269133`). Era por las comas sin escapar; el `csv.reader`
  estándar de Python las maneja correctamente cuando se reparan las filas
  de 10 columnas. Lección: para CSVs reales nunca usar `awk -F,`.
- **El conteo inicial decía 32 entidades pero algunos nombres tenían
  variantes** (`Michoacan` sin acento en el CSV ONC, `Michoacán` en otras
  fuentes). Sugerí mantener el nombre tal cual viene del CSV y hacer el
  match por `cve_inegi` (numérico), evitando bugs por encoding.

## Aprendizajes

- El admin de Django es una herramienta de testing increíble — te ahorra
  escribir scripts para validar contenidos de la DB.
- Los flags `list_filter` y `search_fields` que sugerí a Pablo me
  permiten hacer en 2 clics lo que en SQL me tomaría 30 segundos.

## Pendientes a mi cargo

- [ ] Ejecutar los 12 casos de la tabla de pruebas en la EC2 tras
  el deploy y marcar los checkboxes.
- [ ] Reportar bugs como issues en GitHub si alguno falla.
