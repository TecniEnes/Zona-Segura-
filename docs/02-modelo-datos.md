# 02 — Modelo de datos

**Fecha:** 2026-05-26 (v2.2)
**Responsable:** Pablo Mijangos (Developer)
**Componente:** `michoacan/models.py`, `michoacan/admin.py`,
`michoacan/migrations/0001_initial.py`

## Esquema

```
Entidad (32 filas: las 32 entidades federativas)
   │
   │  1:N
   ▼
Municipio (~2,457 filas: todos los municipios MX, FK a Entidad)
   │
   │  N:M (vía RegistroDelito)
   ▼
Delito (17 filas: 16 delitos individuales + 1 agregado "Total de delitos")

RegistroDelito (~1.19 M filas con 28 periodos cargados)
   municipio FK, delito FK, periodo, carpetas, tasa
   unique_together: (municipio, delito, periodo)
   index: (periodo, delito)   ← acelera la query del mapa
```

> **v2.2** no cambia el esquema: el modelo aguanta múltiples periodos
> tal cual fue diseñado en v2.1. Lo único que crece es la cantidad de
> filas en `RegistroDelito` (de ~42k a ~1.19M al cargar histórico
> 2024-01 a 2026-04).

## Modelos

| Modelo | Campos clave | Notas |
|---|---|---|
| `Entidad` | `cve_inegi` unique (1-32), `nombre` | Nombres acentuados canónicos (`Michoacán de Ocampo`); el CSV de la ONC trae sin acentos pero el match se hace por `cve_inegi`. |
| `Municipio` | `cve_inegi` unique (5 dígitos), `nombre`, FK `entidad` (PROTECT) | 5 dígitos = `entidad×1000 + municipio` (ej. `16001` = Acuitzio). |
| `Delito` | `id_delito` unique, `nombre`, `es_total_agregado` | El flag distingue el agregado del catálogo individual. |
| `RegistroDelito` | FKs (CASCADE), `periodo` CharField(7), `carpetas` int, `tasa` float | `periodo` formato `YYYY-MM` para simpleza. |

## Decisiones técnicas

- **Normalización en 4 tablas** (en lugar de wide table). Evita repetir
  strings (`"Michoacán de Ocampo"` × 1,938 veces) y permite agregar
  fácilmente futuras dimensiones (Región, Zona, etc.).

- **`Municipio.entidad` con `on_delete=PROTECT`.** Borrar una entidad
  con municipios sería un bug, no un caso esperado.

- **`RegistroDelito.*` con `on_delete=CASCADE`.** Si se borra un municipio
  o delito (raro), sus registros también desaparecen — mantiene
  consistencia.

- **`unique_together = (municipio, delito, periodo)`.** Garantiza
  idempotencia de la ingesta y previene duplicados al cargar el mismo
  snapshot dos veces.

- **Índice `(periodo, delito)`** con nombre explícito
  `idx_reg_periodo_delito`. La query principal del frontend filtra por
  estos dos campos; con el índice baja de full scan a < 50 ms.

- **`periodo` como `CharField(7)` (`YYYY-MM`)** en lugar de `DateField`.
  No necesitamos aritmética de fechas; comparar strings es trivial y
  evita conversiones.

## Admin de Django

Los 4 modelos están registrados con `list_display`, `search_fields`,
`list_filter` y `list_select_related` para que el Tester pueda
inspeccionar la DB sin escribir SQL:

- `/admin/michoacan/entidad/` — lista alfabética, 32 entradas.
- `/admin/michoacan/municipio/` — filtrable por entidad.
- `/admin/michoacan/delito/` — filtrable por `es_total_agregado`.
- `/admin/michoacan/registrodelito/` — filtrable por periodo y delito;
  búsqueda por nombre de municipio o delito.

## Cómo verificarlo

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py limpiar_csv && python manage.py importar_csv
```

```sql
SELECT COUNT(*) FROM michoacan_entidad;            -- 32
SELECT COUNT(*) FROM michoacan_municipio;          -- ~2,457
SELECT COUNT(*) FROM michoacan_delito;             -- 17
SELECT COUNT(*) FROM michoacan_registrodelito;     -- ~1.19 M (28 periodos)
SELECT COUNT(DISTINCT periodo) FROM michoacan_registrodelito;  -- 28

SELECT entidad_id, COUNT(*) FROM michoacan_municipio
GROUP BY entidad_id ORDER BY 2 DESC LIMIT 5;       -- top 5 entidades por # municipios
```

## Tamaño en disco

Con los 28 periodos cargados y los índices, las 4 tablas ocupan ~150 MB
en Postgres (incluido el índice `idx_reg_periodo_delito` que pesa ~30 MB).
Manejable en una instancia `t2.micro` (~1 GB RAM) sin pressure.
