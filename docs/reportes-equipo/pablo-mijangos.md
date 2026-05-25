# Reporte de actividades — Pablo Adolfo Mijangos Pimienta

**Rol:** Developer
**Proyecto:** Zona Segura v2 — Mapa coroplético de Michoacán
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-25

## Responsabilidades asumidas

Desarrollo de la app Django `michoacan/`: modelo de datos, APIs,
templates y frontend del mapa.

## Actividades ejecutadas

### 1. Modelos y admin (Paso 4)
- `michoacan/models.py`:
  - `Municipio(cve_inegi, nombre)`.
  - `Delito(id_delito, nombre, es_total_agregado)`.
  - `RegistroDelito(municipio FK, delito FK, periodo, carpetas, tasa)`
    con `unique_together` e índice compuesto `(periodo, delito)` para
    acelerar la query principal del frontend.
- `michoacan/admin.py` con `list_display`, `list_filter`, `search_fields`
  y `list_select_related` para evitar N+1 al navegar el admin.

### 2. Vistas y APIs (Paso 6)
- 4 vistas-función en `michoacan/views.py`:
  - `vista_mapa` renderiza `mapa.html`.
  - `api_municipios`, `api_delitos`: catálogos para llenar el selector.
  - `api_registros_delito` devuelve `{cve_inegi: {carpetas, tasa, municipio}}`
    para que el frontend haga lookup directo al pintar polígonos.
- URLs bajo prefijo `/michoacan/` con namespace `michoacan:`.
- Edición mínima de `testing/urls.py` para incluir las rutas nuevas.

### 3. Frontend del mapa (Paso 7)
- `templates/base.html` a nivel proyecto (navbar + footer + bloques)
  reutilizable por cualquier app, derivado del `base.html` que vivía
  dentro de `xrayflares/templates/`.
- `michoacan/templates/michoacan/mapa.html` con selector de delito y
  contenedor del mapa.
- `michoacan/static/michoacan/js/mapa.js`:
  - Leaflet centrado en Michoacán (zoom 7).
  - Carga paralela GeoJSON + lista de delitos con `Promise.all`.
  - Coloreado por cuantiles (5 cubetas verde→rojo) adaptado a cada delito.
  - Tooltip con métricas y leyenda dinámica.
- `michoacan/static/michoacan/css/mapa.css` con alturas responsivas
  para el contenedor del mapa.

## Problemas que encontré y cómo los resolví

- **`select_related` olvidado en la API de registros** hacía una query
  por cada municipio (114 queries para una sola petición HTTP). Lo
  detecté con `django.db.connection.queries` y agregué
  `.select_related('municipio')`; bajó a 1 query.
- **Nombres de propiedades del GeoJSON inconsistentes entre fuentes**
  (`CVEGEO` en INEGI, `cvegeo` en PhantomInsights). Resuelto con
  fallback en cascada `CVEGEO || cvegeo || CVE_MUN` en `mapa.js`.
- **Cortes fijos de color daban mapas en un solo tono** para delitos
  con tasas bajas (violación promedio 1.5). Cambié a cuantiles (p20,
  p40, p60, p80) para que cada delito tenga su propia escala adaptativa.

## Aprendizajes

- Los `JsonResponse` directos cubren el 80% de casos donde uno
  pensaría en DRF — vale la pena medir si la sofisticación se justifica.
- `{% static %}` + variables `window.URL_*` permite mantener el JS
  agnóstico a la ruta donde Django sirve la app.

## Pendientes a mi cargo

- [ ] Validar el render con el GeoJSON real una vez que Humberto lo
  descargue en la EC2.
- [ ] Agregar un selector de periodo si el equipo decide cargar más
  snapshots de la ONC.
