# 02 — Modelo de datos

**Fecha:** 2026-05-25
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `michoacan/models.py`, `michoacan/admin.py`

## Qué se hizo

- Se definieron tres modelos Django normalizados:
  - `Municipio(cve_inegi, nombre)` — 114 filas.
  - `Delito(id_delito, nombre, es_total_agregado)` — 17 filas.
  - `RegistroDelito(municipio FK, delito FK, periodo, carpetas, tasa)` —
    1,938 filas para `2026-04`.
- Se registraron los tres modelos en el admin de Django con `list_display`,
  `list_filter`, `search_fields` y `list_select_related` para inspección rápida.

## Decisiones técnicas

- **Normalización 3-tablas** en vez de una única tabla wide. Reduce
  duplicación de strings (`"Michoacan"` repetido 1,938 veces) y facilita
  futuros joins (ej. agregar `Region` con un FK a `Municipio`).
- **`periodo` como `CharField(7)`** en formato `YYYY-MM`. Más simple que
  `DateField` y suficiente para la granularidad mensual del dataset.
- **`unique_together = (municipio, delito, periodo)`** + índice compuesto
  `(periodo, delito)`. El primero garantiza idempotencia de la ingesta;
  el segundo hace la consulta del frontend (`filter(delito=X, periodo=Y)`)
  casi instantánea.
- **`es_total_agregado` como flag explícito** en `Delito`. Marca la fila
  `"Total de delitos"` para que el frontend la ponga al final del selector
  y no se mezcle con delitos individuales en estadísticas.

## Cómo verificarlo

```bash
python manage.py makemigrations michoacan
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:6285
```

Abrir `http://localhost:6285/admin/` y navegar:
- *Municipios*: lista alfabética de 114 entradas.
- *Tipos de delito*: 17 entradas, una con `es_total_agregado=True`.
- *Registros de delito*: 1,938 filas con filtros laterales por periodo y delito.

## Pendientes / riesgos

- No hay tabla `Region` (subdivisión socioeconómica de Michoacán). Si el
  curso lo pide, se agrega como FK opcional desde `Municipio`.
