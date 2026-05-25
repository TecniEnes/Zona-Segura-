# 04 — Frontend del mapa coroplético

**Fecha:** 2026-05-25
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `templates/base.html`, `michoacan/templates/michoacan/mapa.html`,
`michoacan/static/michoacan/{js/mapa.js, css/mapa.css}`

## Qué se hizo

- `base.html` a nivel proyecto con Bootstrap 5 (navbar, footer, bloques
  para CSS/JS extra), reutilizable por cualquier app.
- `mapa.html` extiende `base.html` y agrega: selector `<select>` de delito,
  caja de resumen, contenedor `<div id="mapa">`.
- `mapa.js` orquesta:
  1. Inicializa Leaflet centrado en Michoacán (zoom 7).
  2. Carga en paralelo el GeoJSON y la lista de delitos.
  3. Llena el selector; arranca por defecto con "Homicidio doloso" si existe.
  4. Al cambiar el selector, hace `fetch` a `/api/registros/<id>/` y
     colorea cada polígono según la tasa con 5 cubetas (verde→rojo)
     calculadas por cuantiles (p20, p40, p60, p80).
  5. Tooltip al hover: municipio + carpetas + tasa.
  6. Leyenda dinámica en la esquina inferior derecha del mapa.

## Decisiones técnicas

- **Leaflet + OpenStreetMap (CDN)** en vez de Mapbox/Google Maps. Sin
  API keys, sin costo, sin npm.
- **Cuantiles para los cortes de color** en vez de cortes fijos. Cada
  delito tiene rangos de tasa muy distintos (homicidio: 0–80; violación:
  0–5). Los cuantiles adaptan la escala al delito seleccionado, lo que
  hace el mapa siempre informativo.
- **Caché del GeoJSON** (`geojsonCache`) — se descarga una sola vez al
  inicio; cambiar de delito solo refresca colores, no re-descarga geometría.
- **Match flexible de propiedades del GeoJSON** (`CVEGEO || cvegeo || CVE_MUN`).
  Permite usar archivos de distintas fuentes sin reescribir el JS.
- **Variables `window.URL_*` inyectadas desde Django** vía `{% url %}` /
  `{% static %}`. El JS no hardcodea rutas — si el prefijo cambia, no se rompe.

## Cómo verificarlo

1. Colocar `michoacan.geojson` en `michoacan/static/michoacan/geo/`
   (ver `geo/README.md` para descargarlo).
2. `python manage.py collectstatic --noinput` (en deploy) o
   `python manage.py runserver` (en local con DEBUG=True).
3. Abrir `http://localhost:6285/michoacan/`:
   - El mapa debe mostrar el contorno de Michoacán con sus 114 municipios.
   - El selector debe tener 17 opciones; "Total de delitos (agregado)" al final.
   - Cambiar el delito recolorea el mapa en menos de 1 segundo.
   - Hover en cualquier municipio muestra el tooltip con nombre + métricas.
   - La leyenda inferior derecha muestra las cubetas con los rangos
     calculados para ese delito.

## Pendientes / riesgos

- Sin GeoJSON el mapa se queda en blanco (con error en consola). El JS
  ya muestra el error en la caja de resumen.
- No hay control de cambio de periodo en la UI (el periodo viene fijo del
  template). Si se cargan más, agregar un segundo selector.
