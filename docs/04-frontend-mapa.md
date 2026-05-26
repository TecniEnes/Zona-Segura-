# 04 — Frontend del mapa coroplético

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Pablo Mijangos (Developer)
**Componente:**
- `templates/base.html`
- `michoacan/templates/michoacan/{mapa,nacional}.html`
- `michoacan/static/michoacan/js/{mapa,mapa_nacional}.js`
- `michoacan/static/michoacan/css/mapa.css`

## Qué se hizo

### Layout
- `base.html`: Bootstrap 5 (CDN), navbar con tres enlaces
  (Nacional / Michoacán / Admin) que resalta el activo, footer,
  bloques `{% block extra_css %}` y `{% block extra_js %}`.
- Templates de las vistas (`mapa.html`, `nacional.html`): heredan de
  `base.html` e inyectan los selectores, el contenedor del mapa,
  el panel "Total por clasificación" y el panel "Detalle al click".

### Mapas (Leaflet)
Ambos JS (`mapa.js` y `mapa_nacional.js`) siguen el mismo flujo:

1. **Init**: Leaflet con `maxBounds` (Michoacán o México continental),
   `maxBoundsViscosity: 1.0` (bloqueo total del arrastre fuera del
   bbox), tiles **CARTO `light_all`**.
2. **Carga inicial paralela**: `Promise.all([GeoJSON, delitos, periodos])`.
3. **Selectores**:
   - Delito (17 opciones; agregado al final).
   - Periodo (28 opciones, formateadas como "Abril 2026" en lugar de "2026-04").
4. **Render**: `fetch /api/registros/<id>/` y aplica color por
   cuantiles (5 cubetas verde→rojo adaptadas a la distribución).
5. **Tooltip al hover**: nombre + métricas.
6. **Click**: dispara `mostrarDetalle()` que pide
   `/api/totales/?cve_municipio=N` (o `cve_entidad=N`) y llena
   el panel "Detalle".
7. **Leyenda**: control Leaflet inferior derecha; deduplica cubetas
   cuando hay muchos ceros (evita "0–0 / 0–0").

### Interactividad (v2.2)
- **Transiciones CSS**: `path.leaflet-interactive { transition: fill 0.4s ease, fill-opacity 0.4s, stroke-width 0.15s }`. Los polígonos
  hacen fade al cambiar color en lugar de parpadear.
- **In-place restyling**: en lugar de borrar y recrear la capa GeoJSON
  al recolorear, `mapa.js` ahora hace `capaMunicipios.eachLayer(l => l.setStyle({...}))`. Esto permite que la transición CSS funcione (CSS
  no transiciona elementos recién creados).
- **Hover**: clase `.activo` agregada al `path` al `mouseover`. CSS la
  estiliza con `stroke: #000; stroke-width: 2.5; fill-opacity: 1`.
- **Click handler**: `layer.on('click', ...)` → llama API totales con el
  scope del polígono → llena `#detalle-click` con HTML formateado.

### Panel "Total por clasificación"
Sección debajo del mapa (`#tabla-totales`):

- Una `<li>` por delito con `<span class="nombre">`, `<span class="valor">`
  y una `<div class="barra-prop">` (gradiente verde→rojo).
- La barra usa `transform: scaleX(carpetas/max)` con
  `transition: transform 0.6s ease` para animar el crecimiento.
- La fila del delito agregado ("Total de delitos") usa `.agregado`
  con fondo destacado.

## Decisiones técnicas

- **CARTO `light_all` en lugar de OSM directo.** OSM bloquea con
  `403 Access blocked` cuando el navegador no envía Referer (común en
  HTTP). CARTO acepta requests sin Referer y ofrece un estilo neutro
  mejor para coropléticos.
- **Cuantiles para los cortes de color**. Cada delito tiene rangos de
  tasa muy distintos (homicidio: 0–80; violación: 0–5). Los cuantiles
  adaptan la escala al delito seleccionado.
- **Caché del GeoJSON** (`geojsonCache`): se descarga una vez al inicio;
  cambiar de delito/periodo solo refresca colores.
- **Match flexible de propiedades** (`CVEGEO || cvegeo || CVE_MUN` para
  municipios; `state_code || CVE_ENT || cve_ent` para entidades).
  Permite usar archivos de distintas fuentes sin reescribir el JS.
- **Variables `window.URL_*`** inyectadas desde Django vía `{% url %}` y
  `{% static %}`. El JS no hardcodea rutas.
- **Format helper `formatearPeriodo("2026-04") → "Abril 2026"`** centralizado;
  no hay strings de meses repetidos en el JS.
- **`maxBoundsViscosity: 1.0`**: bloqueo total del arrastre fuera del
  bbox. Es la decisión "foco exclusivo en México / Michoacán" del usuario.
- **API totales polimórfica usada en 2 contextos**:
  - Carga inicial → llena tabla de la vista (nacional o Michoacán).
  - Click en polígono → llena panel detalle con scope específico.

## Cómo verificarlo

1. Tener los 2 GeoJSON en `michoacan/static/michoacan/geo/`
   (`michoacan.geojson`, `mexico-estados.geojson`).
2. `python manage.py collectstatic --noinput`.
3. Abrir `http://3.210.28.15:6285/michoacan/nacional/`:
   - Mapa MX con 32 estados coloreados.
   - Tile de CARTO (sin 403 de OSM).
   - Selector de delito con 17 opciones; "Total de delitos (agregado)" al final.
   - Selector de periodo con 28 opciones ("Abril 2026" … "Enero 2024").
   - **Cambiar delito o periodo**: los polígonos hacen fade al nuevo color.
   - **Hover** en un estado: borde grueso negro alrededor.
   - **Click** en un estado: panel derecho carga su desglose por delito.
   - Tabla "Total por clasificación" debajo del mapa con barras animadas.
4. Igual flujo en `/michoacan/`, ahora con 113 municipios y métrica tasa.

## Pendientes / riesgos

- Sin GeoJSON el mapa queda en blanco (el JS muestra el error en `#resumen`).
- Cambio de periodo dispara dos fetches (`registros` + `totales`). Para
  28 periodos × N clicks no es problema; podría agruparse si crece el dataset.
- No hay animación al cambiar de vista (Nacional ↔ Michoacán) porque son
  páginas distintas. Hacerlo SPA cambiaría todo el approach.
