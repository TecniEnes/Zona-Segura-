# 06 — Vista nacional, selector de periodo y panel "Total por clasificación"

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Pablo Mijangos (Developer)
**Componente:** modelo `Entidad`, vistas `vista_nacional` + APIs
nuevas, `mapa_nacional.js`, `templates/michoacan/nacional.html`,
panel `#tabla-totales` + panel `#detalle-click`

## Qué se hizo

### v2.1 (base de la vista nacional)
- **Vista nacional** (`/michoacan/nacional/`) — pinta las 32 entidades
  federativas por **total de carpetas de investigación** del delito
  y periodo elegidos. La métrica nacional es absoluta (suma), no tasa,
  porque la ONC no expone la población por entidad en este dataset.
- **Modelo `Entidad`** + FK desde `Municipio` para que las queries
  agregadas (`SUM(carpetas)` por entidad) sean rápidas y semánticamente
  claras.
- **Acotación visual a México** en ambos mapas vía `maxBounds` +
  `maxBoundsViscosity: 1.0` de Leaflet.

### v2.2 (esta entrega)
- **Selector de periodo** ahora con 28 opciones (`2024-01` … `2026-04`),
  llenado desde `/api/periodos/` y mostradas como "Abril 2026" en lugar
  de "2026-04".
- **Panel "Total por clasificación"** debajo del mapa: lista con todos
  los delitos del periodo, ordenados por carpetas descendentes, con
  barra de proporción animada (verde→rojo). La fila del delito agregado
  ("Total de delitos") va destacada al inicio.
- **Panel "Detalle al hacer click"** a la derecha del de totales: al
  hacer click en una entidad/municipio, llama
  `/api/totales/?cve_entidad=N` o `?cve_municipio=N` y muestra el total
  agregado + top 3 delitos individuales del scope.
- **Transiciones CSS** en los polígonos: `transition: fill 0.4s ease`.
  Al cambiar de delito o periodo, los estados hacen fade entre colores.
- **Hover** con clase `.activo`: borde grueso negro al pasar el cursor.
- **Tile CARTO** en lugar de OSM (OSM bloquea por Referer en HTTP).

## Decisiones técnicas

- **Agregación en query (no tabla precomputada).** Con índice
  `(periodo, delito)`, el `SUM` + `GROUP BY` sobre 1.19 M filas tarda
  <100 ms. Una tabla agregada extra sería sofisticación innecesaria.

- **Solo carpetas, no tasa, en el mapa nacional.** Promediar tasas
  municipales sin ponderar por población produce un número erróneo
  (Apatzingán cuenta igual que Lázaro Cárdenas). Mejor mostrar el valor
  absoluto.

- **`mapa.js` y `mapa_nacional.js` separados** en lugar de un módulo
  compartido. Comparten ~70% del código pero la duplicación es trivial
  para principiantes y evita un build step de bundling.

- **`maxBoundsViscosity: 1.0`** — bloqueo total del arrastre fuera del
  bounding box. Es la decisión "foco exclusivo en México" del usuario.

- **In-place restyling con `eachLayer().setStyle()`** en lugar de
  borrar + recrear la capa GeoJSON. Permite que las transiciones CSS
  funcionen (CSS no anima elementos recién creados).

- **`api_totales` polimórfico** usado en 2 contextos: carga inicial
  llena la tabla; click en polígono llena el panel detalle. Reusar el
  mismo endpoint reduce superficie de testing.

- **Format helper `formatearPeriodo("2026-04") → "Abril 2026"`**
  centralizado para que los selectores se vean amigables.

- **Bug fix de leyenda duplicada:** cuando muchos municipios/entidades
  tienen 0 carpetas, los cuantiles p20/p40 caen ambos en 0 y la leyenda
  mostraba `0–0` dos veces. `calcularCortes()` colapsa cortes
  consecutivos iguales y `pintarLeyenda()` deduplica rangos.

## Cómo verificarlo

```bash
HOST=http://3.210.28.15:6285

# Periodos cargados
curl -s $HOST/michoacan/api/periodos/ | python -m json.tool
# → ["2026-04", "2026-03", ..., "2024-01"]   (28 entradas)

# Totales nacionales del periodo más reciente
curl -s "$HOST/michoacan/api/totales/?periodo=2026-04" | python -m json.tool | head -30
# → 17 entradas ordenadas por carpetas DESC

# Drill-down: totales para Michoacán
curl -s "$HOST/michoacan/api/totales/?periodo=2026-04&cve_entidad=16" | python -m json.tool | head

# Drill-down: totales para Morelia (cve 16053)
curl -s "$HOST/michoacan/api/totales/?periodo=2026-04&cve_municipio=16053" | python -m json.tool | head

# Top 5 estados con más homicidios en abril 2026
PGPASSWORD=... psql -h 127.0.0.1 -U zona_segura_user -d zona_segura -c "
SELECT e.nombre, SUM(r.carpetas) AS total
FROM michoacan_registrodelito r
JOIN michoacan_municipio m ON r.municipio_id = m.id
JOIN michoacan_entidad e ON m.entidad_id = e.id
JOIN michoacan_delito d ON r.delito_id = d.id
WHERE d.id_delito = 1100 AND r.periodo = '2026-04'
GROUP BY e.nombre ORDER BY total DESC LIMIT 5;
"
```

En el navegador:
- <http://3.210.28.15:6285/michoacan/nacional/>:
  - 32 estados coloreados (tile CARTO claro).
  - Selector de delito (17 opciones) + selector de periodo (28 opciones).
  - Tabla "Total por clasificación" debajo del mapa.
  - **Cambiar delito o periodo**: los polígonos hacen fade.
  - **Hover en un estado**: borde grueso negro.
  - **Click en un estado**: panel derecho carga su desglose.
- <http://3.210.28.15:6285/michoacan/>: idem con 113 municipios y métrica tasa.

## Pendientes / riesgos

- **Tasa nacional ponderada por población**: requeriría incorporar
  población por entidad desde INEGI Censo 2020. Mejora opcional.
- **Selector de periodo** ya tiene 28 opciones; si se carga histórico
  más profundo conviene paginarlo o agrupar por año + mes en dos selectores.
- **Click handler dispara 1 fetch adicional** por interacción. Para uso
  académico es trivial; bajo carga conviene cachear con `Cache-Control`.
- **Sin animación de transición entre vistas** (Nacional ↔ Michoacán)
  porque son páginas distintas. Hacerlo SPA cambiaría todo el approach.
