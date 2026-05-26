# Reporte de actividades — Pablo Adolfo Mijangos Pimienta

**Rol:** Developer
**Proyecto:** Zona Segura — Mapa coroplético de delitos en México (v2.2)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Fecha de corte:** 2026-05-26

## Responsabilidades asumidas

Desarrollo de la app Django `michoacan/`: modelo de datos, vistas y
APIs, templates y todo el frontend del mapa.

## Actividades ejecutadas

### 1. Modelos y admin
- `michoacan/models.py` (4 modelos normalizados):
  - `Entidad(cve_inegi, nombre)` — 32 entidades federativas.
  - `Municipio(cve_inegi, nombre, entidad FK PROTECT)` — ~2,457 municipios.
  - `Delito(id_delito, nombre, es_total_agregado)` — 17 tipos.
  - `RegistroDelito(municipio FK, delito FK, periodo, carpetas, tasa)`
    con `unique_together = (municipio, delito, periodo)` e índice
    compuesto **con nombre explícito** `idx_reg_periodo_delito` para
    acelerar la query principal del frontend (`<50 ms` sobre 1.19M filas).
- `michoacan/admin.py` con `list_display`, `list_filter`, `search_fields`
  y `list_select_related` para evitar N+1 al navegar el admin.
- Migración inicial escrita a mano (sin `makemigrations`) para que sea
  reproducible cuando la EC2 esté apagada.

### 2. Vistas y APIs
- **2 vistas HTML**: `vista_mapa` (Michoacán) y `vista_nacional` (32 entidades).
- **6 endpoints JSON** bajo `/michoacan/api/`:
  - `entidades`, `delitos`, `periodos` — catálogos.
  - `totales` — polimórfico (nacional / entidad / municipio según query params).
  - `registros/<id>` — por municipio (Michoacán).
  - `nacional/registros/<id>` — agregado por entidad (`Sum('carpetas')` en el ORM).
- URLs bajo prefijo `/michoacan/` con namespace `michoacan:`.

### 3. Frontend del mapa
- `templates/base.html` a nivel proyecto (navbar con tabs Nacional /
  Michoacán + footer + bloques) reutilizable por ambas vistas.
- Dos templates: `mapa.html` (Michoacán) y `nacional.html` (entidades).
- Dos scripts JS: `mapa.js` y `mapa_nacional.js`. Cada uno:
  - Leaflet acotado al bbox correspondiente (`maxBounds` + `viscosity:1.0`).
  - Tiles **CARTO `light_all`** (no OSM directo; OSM bloquea sin Referer).
  - Selector de delito (17 opciones) + selector de periodo (28 opciones
    formateadas como "Abril 2026" en lugar de "2026-04").
  - Coloreado por **cuantiles** (5 cubetas verde→rojo) adaptado al delito.
  - **Render in-place** con `eachLayer().setStyle()` (no recreación)
    para que las transiciones CSS funcionen.
  - **Hover** con clase `.activo` (borde grueso).
  - **Click** en polígono → llama `/api/totales/?cve_*=N` → llena panel.
- `mapa.css` con `transition: fill 0.4s ease` en `.leaflet-interactive`,
  estilos para tabla de totales (barras con `transform: scaleX` animado)
  y para panel de detalle.

### 4. v2.2 — Panel "Total por clasificación" y drill-down (esta entrega)
- Endpoint `api_totales` polimórfico (un solo endpoint sirve 3 ámbitos
  según los query params; reduce superficie de testing).
- Panel `#tabla-totales` debajo del mapa en ambas vistas: lista de
  delitos del periodo con barra de proporción animada; categoría
  agregada destacada.
- Panel `#detalle-click` a la derecha: al click en una entidad o
  municipio, pide su desglose y muestra total + top 3 delitos.
- Helper `formatearPeriodo("2026-04") → "Abril 2026"` centralizado.

## Problemas que encontré y cómo los resolví

- **`select_related` olvidado en la API de registros** hacía una query
  por cada municipio (114 queries para una sola petición HTTP). Lo
  detecté con `django.db.connection.queries` y agregué
  `.select_related('municipio')`; bajó a 1 query.
- **Nombres de propiedades del GeoJSON inconsistentes entre fuentes**
  (`CVEGEO` en INEGI, `cvegeo` en PhantomInsights, `state_code` en
  strotgen). Resuelto con fallback en cascada en el JS.
- **Cortes fijos de color daban mapas en un solo tono** para delitos
  con tasas bajas (violación promedio 1.5). Cambié a cuantiles (p20,
  p40, p60, p80) para escala adaptativa por delito.
- **Leyenda mostraba "0–0 / 0–0"** cuando muchos municipios tenían 0
  carpetas (p20 = p40 = 0). Agregué deduplicación de cubetas en
  `calcularCortes()` y `pintarLeyenda()`.
- **Templates Django no encontraban `base.html`** con error
  "TemplateDoesNotExist: base.html". Causa: comentarios `{# ... #}`
  multilínea (que Django solo soporta de una línea) hicieron que el
  literal `{% extends "base.html" %}` dentro del "comentario" se
  ejecutara, creando recursión. Reemplazo por `{% comment %}...{% endcomment %}`.
- **Transiciones CSS no funcionaban** la primera vez. Causa: recreaba
  la capa GeoJSON en cada render. Solución: `setStyle()` in-place
  sobre los layers existentes.

## Aprendizajes

- Los `JsonResponse` directos cubren el 80% de casos donde uno
  pensaría en DRF; agregar DRF sería sofisticación innecesaria para
  un dashboard de solo lectura.
- `{% static %}` + variables `window.URL_*` permite mantener el JS
  agnóstico a la ruta donde Django sirve la app.
- Las animaciones CSS sobre SVG en Leaflet requieren que los elementos
  preexistan; `setStyle()` actualiza atributos, no recrea nodos.
- Un endpoint **polimórfico** (los 3 ámbitos en uno) es más fácil de
  documentar y testear que tres rutas distintas con lógica duplicada.

## Pendientes a mi cargo

- [ ] Implementar **autocomplete** en el selector de delito (cuando
  sean muchos más).
- [ ] Considerar un selector de **rango de periodos** (no solo punto)
  para análisis de tendencia.
- [ ] Evaluar agregar gráfica `data/timeline` de la ONC para mostrar
  serie histórica del delito seleccionado.

## Retroalimentación al equipo

**A Humberto (Líder Tec.):** la decisión `DB_HOST=127.0.0.1` para
saltar la modificación de `pg_hba.conf` me sorprendió por lo elegante
— es el tipo de fix que solo aparece después de leerse la docs entera
de Postgres. El descubrimiento de `loginctl enable-linger` para que
`tmux` sobreviva al cierre del SSH fue clave para mí porque mis
primeros intentos de gunicorn `--daemon` se morían sin pista. El
procedimiento documentado en la sección C.bis del deploy es lo que
hizo que la migración v2 → v2.2 fuera un ejercicio mecánico en lugar
de una tarde de debugging. Sugerencia: cuando crees el systemd unit,
documentar también la transición desde tmux para que no haya periodo
ambiguo.

**A Roman (Tester):** tu insistencia en el match por `cve_inegi`
numérico (no por nombre) me ahorró un bug enorme cuando el GeoJSON
nacional usa `state_code` y el de PhantomInsights usa `CVEGEO`. La
detección temprana de los 17 strings `tasa="false"` me salvó de
escribir un `try/except` defensivo en el frontend. Y el haber definido
los 25 casos de regresión ANTES del deploy ahorró iteraciones — el
bug del `Municipio not defined` lo cazaste con el caso #10 de tu
tabla. Sugerencia: agregar 2-3 casos visuales (capturas) al reporte
para que sirva de evidencia ante el evaluador del curso.
