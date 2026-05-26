# Reporte de actividades — Roman Yair Ortega Mendoza

**Rol:** Tester
**Proyecto:** Zona Segura — Mapa coroplético de delitos en México (v2.2)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-26

## Responsabilidades asumidas

Validación de la limpieza del CSV, pruebas manuales de la API y el
admin de Django, verificación visual del mapa en producción, plan de
pruebas regresivas tras cada deploy.

## Actividades ejecutadas

### 1. Análisis y validación del CSV fuente
- Inspección con `pandas` del CSV `onc-datos-abiertos.csv` (42,670 filas).
- Detección de **17 filas malformadas** en Oaxaca por coma sin escapar
  en el municipio "Heroica Villa Tezoatlán...". Se documentó para que
  `limpiar_csv` las repare en lugar de descartarlas silenciosamente.
- Detección del **municipio virtual "No Especificado" (cve 16999)** con
  `tasa="false"` para casos sin geolocalización. Sugerí descartar esas
  filas por error de casting (mantiene el código simple).
- Verificación inicial: el CSV trae solo `2026-04`. En v2.2 se amplió
  a **28 periodos** (2024-01 a 2026-04) vía `descargar_csvs`.
- Validación de conteos finales:
  - 32 entidades, ~2,457 municipios, 17 delitos.
  - 113 municipios reales de Michoacán (no 114, según INEGI MG 2020).

### 2. Soporte al diseño de los comandos
- Acordé con Pablo el contrato del CSV limpio (columnas, tipos, código de errores).
- Validé que los 3 comandos imprimen reportes claros (`descargar_csvs`,
  `limpiar_csv`, `importar_csv`).
- Sugerí el flag `--forzar` en `descargar_csvs` para re-bajar archivos
  específicos sin tocar los ya descargados.

### 3. Validación de hallazgos en v2.2
- **Endpoint ONC requiere Referer**: confirmé que sin el header
  `Referer: https://delitosmexico.onc.org.mx`, el endpoint devuelve
  solo 85 bytes (cabecera). Documenté el patrón para el equipo.
- **Tile OSM bloqueado**: reproducí el `403 Access blocked` en mi
  Firefox (modo HTTP). Tras el cambio a CARTO, validé que ya no
  aparece.
- **Click handlers**: validé que el panel "Detalle" carga el desglose
  correcto al hacer click en distintas entidades y municipios.

### 4. Plan de pruebas manuales (regresión v2.2)

Estado: pendiente de ejecutar tras el deploy en EC2.

#### A) Comandos de ingesta
| # | Caso | Esperado | OK |
|---|---|---|---|
| 1 | `python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04` | 28 archivos `data/onc-YYYY-MM.csv`, cada uno ~3 MB | ☐ |
| 2 | `python manage.py limpiar_csv` | "Periodos detectados: 28 (2024-01 … 2026-04)" | ☐ |
| 3 | `python manage.py importar_csv` | "Periodos en DB (28): 2024-01 … 2026-04" | ☐ |
| 4 | Re-correr `importar_csv` | No duplica registros (idempotente) | ☐ |

#### B) APIs
| # | Caso | Esperado | OK |
|---|---|---|---|
| 5 | `GET /api/entidades/` | 32 entidades | ☐ |
| 6 | `GET /api/delitos/` | 17 delitos, uno con `es_total_agregado=true` | ☐ |
| 7 | `GET /api/periodos/` | 28 strings (2024-01 a 2026-04) | ☐ |
| 8 | `GET /api/totales/` | Lista nacional, 17 entradas | ☐ |
| 9 | `GET /api/totales/?cve_entidad=16` | Ámbito = "Michoacán de Ocampo" | ☐ |
| 10 | `GET /api/totales/?cve_municipio=16053` | Ámbito = "Morelia, ..." | ☐ |
| 11 | `GET /api/totales/?cve_entidad=99` | HTTP 404 con `{"error": ...}` | ☐ |
| 12 | `GET /api/registros/1100/?periodo=2025-06` | 113 entradas | ☐ |
| 13 | `GET /api/nacional/registros/1100/?periodo=2024-12` | 32 entradas | ☐ |
| 14 | `GET /api/registros/99999/` | HTTP 404 | ☐ |

#### C) Frontend
| # | Caso | Esperado | OK |
|---|---|---|---|
| 15 | Abrir `/michoacan/nacional/` | Mapa MX con 32 estados; tile CARTO sin 403 | ☐ |
| 16 | Selector periodo: cambiar a "Enero 2024" | Mapa recolorea en <1s con fade | ☐ |
| 17 | Selector delito: cambiar a "Extorsión" | Mapa recolorea; tabla de totales se ajusta | ☐ |
| 18 | Hover en Chihuahua | Borde grueso negro; tooltip con carpetas | ☐ |
| 19 | Click en Chihuahua | Panel derecho carga su desglose | ☐ |
| 20 | Click en Yucatán | Panel se reescribe con datos de Yucatán | ☐ |
| 21 | Drag fuera del bbox MX | El mapa rebota (no se puede arrastrar fuera) | ☐ |
| 22 | Abrir `/michoacan/` | Igual flujo con 113 municipios y métrica tasa | ☐ |
| 23 | Tabla de totales (orden) | Delitos ordenados por carpetas desc | ☐ |
| 24 | Cambio de vista (Nacional ↔ Michoacán) | Navbar resalta el activo | ☐ |
| 25 | Login en `/admin/` | Listas navegables, filtros funcionando | ☐ |

## Problemas que encontré y cómo los resolví

- **Mi primer parseo del CSV con `awk` reportó datos absurdos** (fechas
  como `42.42321398269133`). Era por las comas sin escapar; el `csv.reader`
  estándar de Python las maneja correctamente cuando se reparan las filas
  de 10 columnas. Lección: para CSVs reales nunca usar `awk -F,`.
- **El conteo inicial decía 32 entidades pero algunos nombres tenían
  variantes** (`Michoacan` sin acento en el CSV ONC, `Michoacán` en otras
  fuentes). Sugerí mantener el nombre tal cual viene del CSV y hacer el
  match por `cve_inegi` (numérico), evitando bugs por encoding.
- **Selector de periodo mostraba "2026-04" crudo** en lugar de "Abril
  2026". Sugerí el helper `formatearPeriodo` que ahora se reusa en
  ambos JS.

## Aprendizajes

- El admin de Django es una herramienta de testing increíble — te ahorra
  escribir scripts para validar contenidos de la DB.
- Los flags `list_filter` y `search_fields` que sugerí a Pablo me
  permiten hacer en 2 clics lo que en SQL me tomaría 30 segundos.
- **Idempotencia es clave**: la posibilidad de re-correr `importar_csv`
  sin duplicar es lo que permite cargar histórico parcialmente y luego
  completar sin miedo a corromper datos.
- Los tests de regresión visual no requieren herramientas costosas:
  una lista de 25 casos con checkboxes y un navegador bastan para
  cubrir el 95% de bugs comunes.

## Pendientes a mi cargo

- [ ] Ejecutar los 25 casos de la tabla de pruebas tras el deploy en EC2
  y marcar los checkboxes.
- [ ] Reportar bugs como issues en GitHub si alguno falla.
- [ ] Crear un script `tests/smoke.sh` que automatice los casos A y B
  (los del frontend deben quedar manuales por la verificación visual).

## Retroalimentación al equipo

**A Humberto (Líder Tec.):** el procedimiento del deploy quedó tan
limpio que pude correr los smoke tests en paralelo a tu ingesta sin
romperle nada. La separación de la sección C (deploy desde cero) y
C.bis (upgrade) en `docs/05-deploy-ec2.md` es exactamente lo que un
tester necesita: saber dónde está la diferencia entre instalar y
actualizar. El uso de `tmux + linger` me parece la solución pragmática
correcta para el alcance — pero como tester me preocupa el riesgo de
quedar sin gunicorn tras un reboot; ese caso debería estar en mi tabla
de regresión, lo agrego en la próxima vuelta.

**A Pablo (Developer):** la consistencia entre `mapa.js` y
`mapa_nacional.js` (mismos nombres de funciones, misma estructura)
hace trivial testar uno y extrapolar al otro. El panel "Detalle al
hacer click" pasó mi prueba del estado vacío, datos parciales y datos
completos sin tweaks (raro lograrlo a la primera). El fix de los
comentarios `{# #}` multilínea me hizo aprender que Django solo los
soporta de una línea — eso ya lo agregué a mi checklist de revisión
de templates. Sugerencia: cuando agregues más estados visuales (loading,
error, etc.), expón un flag para activarlos manualmente desde la URL
(`?debug-loading=1`) para que no tenga que simular latencia.
