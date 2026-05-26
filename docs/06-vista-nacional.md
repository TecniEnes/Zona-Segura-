# 06 — Vista nacional + selector de periodo

**Fecha:** 2026-05-25 (v2.1)
**Responsable:** Pablo Mijangos (Developer)
**Componente:** modelo `Entidad`, vistas `vista_nacional` + 3 APIs nuevas,
`mapa_nacional.js`, `templates/michoacan/nacional.html`

## Qué se hizo

Sobre la v2 (Michoacán municipal) se construyó una segunda capa de
visualización:

- **Vista nacional** (`/michoacan/nacional/`) — pinta las 32 entidades
  federativas por **total de carpetas de investigación** del delito
  y periodo elegidos. La métrica nacional es absoluta (suma), no tasa,
  porque la ONC no expone la población por entidad en este dataset.

- **Selector de periodo** (`<select id="selector-periodo">`) en ambos
  mapas. Se llena desde la nueva API `/api/periodos/` que devuelve los
  periodos distintos cargados en `RegistroDelito`. Hoy solo `2026-04`;
  cuando se carguen más snapshots (basta con re-correr `importar_csv`
  apuntando a otro CSV), el selector los recoge automáticamente.

- **Modelo `Entidad`** + FK desde `Municipio` para que las queries
  agregadas (`SUM(carpetas)` por entidad) sean rápidas y semánticamente
  claras.

- **Acotación visual a México** en ambos mapas vía `maxBounds` +
  `maxBoundsViscosity: 1.0` de Leaflet. El usuario no puede arrastrar
  fuera del país (nacional) o del estado (Michoacán).

## Decisiones técnicas

- **Agregación en query (no tabla precomputada).** 32 entidades × 17
  delitos × pocos periodos = miles de filas como máximo. `SUM` + `GROUP BY`
  por entidad con índice `(periodo, delito)` ya tarda <50 ms. Una tabla
  agregada extra sería sofisticación innecesaria.

- **Solo carpetas, no tasa, en el mapa nacional.** Promediar tasas
  municipales sin ponderar por población produce un número erróneo
  (Apatzingán cuenta igual que Lázaro Cárdenas). Mejor mostrar el valor
  absoluto (carpetas), que es directo y no engaña.

- **`mapa.js` y `mapa_nacional.js` separados** en lugar de un módulo
  compartido. Comparten ~70% del código pero la duplicación es trivial
  para principiantes y evita un build step de bundling.

- **`maxBoundsViscosity: 1.0`** — bloqueo total del arrastre fuera del
  bounding box. Es la decisión "foco exclusivo en México" del usuario.

- **Bug fix de leyenda duplicada:** cuando muchos municipios/entidades
  tienen 0 carpetas, los cuantiles p20/p40 caen ambos en 0 y la leyenda
  mostraba `0–0` dos veces. Ahora `calcularCortes()` colapsa cortes
  consecutivos iguales y `pintarLeyenda()` deduplica rangos antes de
  renderizar.

## Cómo verificarlo

```bash
# APIs:
curl -s http://3.210.28.15:6285/michoacan/api/entidades/ | python -m json.tool | head
# → 32 entidades

curl -s http://3.210.28.15:6285/michoacan/api/periodos/ | python -m json.tool
# → ["2026-04"]

curl -s "http://3.210.28.15:6285/michoacan/api/nacional/registros/1100/?periodo=2026-04" \
  | python -m json.tool | head -20
# → JSON con 32 entradas {cve_entidad: {carpetas, entidad}}

# SQL:
PGPASSWORD=... psql -h 127.0.0.1 -U zona_segura_user -d zona_segura -c "
SELECT e.nombre, SUM(r.carpetas) AS total
FROM michoacan_registrodelito r
JOIN michoacan_municipio m ON r.municipio_id = m.id
JOIN michoacan_entidad e ON m.entidad_id = e.id
JOIN michoacan_delito d ON r.delito_id = d.id
WHERE d.id_delito = 1100 AND r.periodo = '2026-04'
GROUP BY e.nombre ORDER BY total DESC LIMIT 5;
"
# → Top 5 estados con más homicidios dolosos.
```

En el navegador:
- <http://3.210.28.15:6285/michoacan/nacional/> — mapa MX con 32 estados coloreados.
- <http://3.210.28.15:6285/michoacan/> — mapa Michoacán (113 municipios).
- En ambos, el selector de delito y el de periodo recolorean en < 1 s.
- No se puede arrastrar el mapa fuera del país / del estado.

## Pendientes / riesgos

- **Tasa nacional ponderada por población**: requeriría incorporar
  población por entidad desde INEGI (Censo 2020). Mejora opcional.
- **Selector de periodo con un solo valor**: el frontend lo muestra
  pero deshabilita el cambio si solo hay un periodo. Cargar más
  snapshots solo requiere descargar nuevos CSVs en `data/` y re-correr
  `importar_csv` (el modelo ya soporta múltiples periodos).
