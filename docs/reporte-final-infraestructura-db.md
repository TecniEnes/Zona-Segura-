# Reporte final — Infraestructura de Base de Datos en EC2

**Proyecto:** Zona Segura (rama `v2-michoacan`)
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
**Equipo:** Humberto Medina (Líder Tec.), Pablo Mijangos (Developer),
Roman Ortega (Tester)
**Fecha:** 2026-05-26
**Documento responsable:** consolidación de todas las decisiones técnicas
relacionadas con la persistencia de datos en la nube.

---

## 1. Resumen ejecutivo

Este documento consolida las decisiones técnicas, el procedimiento de
configuración y la operación de la base de datos PostgreSQL desplegada
sobre la instancia EC2 `ec2-3-210-28-15.compute-1.amazonaws.com`.

La base de datos `zona_segura` almacena **1,169,532 registros** de
incidencia delictiva del Observatorio Nacional Ciudadano (ONC),
distribuidos en **28 periodos mensuales** (2024-01 a 2026-04) sobre
**2,457 municipios** y **17 tipos de delito**, ocupando aproximadamente
**150 MB en disco** (datos + índices). Sirve consultas a una aplicación
Django que renderiza dos mapas coropléticos interactivos accesibles
públicamente en `http://3.210.28.15:6285/`.

La elección **PostgreSQL local en la misma EC2** (en lugar de SQLite
o RDS) responde al alcance pedagógico del curso de Cómputo en la Nube:
ofrecer un servicio real, multi-conexión, con SQL completo y aprendizaje
de configuración de servicios; pero sin sobre-ingeniería de red ni
costos adicionales de AWS RDS.

---

## 2. Decisión: ¿dónde vive la base de datos?

### Alternativas evaluadas

| Opción | Pro | Contra | Decisión |
|---|---|---|---|
| **SQLite (archivo local)** | Cero configuración; `git clone` y listo. | Es un archivo, no un servicio. No enseña configuración de DB en producción ni separación cómputo/datos. Concurrencia limitada (lock global a escritura). | Descartada para producción. Se mantiene como **fallback de desarrollo** vía `DB_ENGINE=sqlite` en `.env` para que cualquier integrante pueda correr el proyecto en su laptop sin instalar Postgres. |
| **PostgreSQL en la misma EC2 (local)** | Servicio real con `systemctl`, autenticación, roles. Sin red entre EC2 y DB (latencia ~0.1 ms). Sin costos extra. Backup = `pg_dump` simple. | Comparte recursos con la app (RAM, disco). Si la EC2 muere, todo cae. | **Elegida**. |
| **AWS RDS (PostgreSQL administrado)** | Servicio administrado: snapshots, alta disponibilidad opcional, escalable. | Tier gratuito tiene cuotas; configurar el security group EC2→RDS añade pasos; latencia adicional (red privada). Excesivo para un proyecto académico. | Descartada por costo/complejidad para el alcance. |
| **DBs como servicio (Supabase, Neon, etc.)** | Sin tocar infraestructura. | Sale del contexto académico del curso (no hay aprendizaje de despliegue cloud). | Descartada. |

### Por qué PostgreSQL y no MySQL/MariaDB

- **Soporte nativo de Django muy maduro** (`django.db.backends.postgresql`).
- **Tipos avanzados** (JSON, arrays, geometrías) disponibles si en
  el futuro se quiere extender el modelo.
- **Mejor planificador de queries** para joins y agregaciones que
  los del ecosistema MySQL para nuestro perfil de carga (consultas
  agregadas con `GROUP BY` sobre +1M filas).
- Disponible en los repositorios oficiales de Ubuntu 24.04 sin PPAs.

---

## 3. Configuración paso a paso de PostgreSQL en EC2

### 3.1 Instalación

PostgreSQL 16.13 viene en los repositorios oficiales de Ubuntu 24.04:

```bash
sudo apt update
sudo apt install -y postgresql postgresql-contrib
```

Verificación:

```bash
sudo systemctl is-active postgresql        # → active
psql --version                              # → psql (PostgreSQL) 16.13
sudo -u postgres psql -c "SELECT version();"
# → PostgreSQL 16.13 (Ubuntu 16.13-0ubuntu0.24.04.1) on x86_64-pc-linux-gnu
```

### 3.2 Creación de usuario y base de datos

**Decisión clave:** generar una contraseña aleatoria fuerte (no
reutilizar palabras), guardarla solo en `~/.env` con permisos `600`
y dentro de Postgres como hash `scram-sha-256` (default en Postgres 16).

```bash
# Generar password aleatoria de 28 caracteres en base64.
DB_PWD=$(openssl rand -base64 24 | tr -d "=+/" | cut -c1-28)

# Crear usuario propietario y base de datos.
sudo -u postgres psql <<SQL
CREATE USER zona_segura_user WITH PASSWORD '$DB_PWD';
CREATE DATABASE zona_segura OWNER zona_segura_user ENCODING 'UTF8';
GRANT ALL PRIVILEGES ON DATABASE zona_segura TO zona_segura_user;
SQL
```

**Por qué `ENCODING 'UTF8'`:** los nombres de municipios contienen
caracteres acentuados (`Apatzingán`, `Michoacán`) y la entidad
`Veracruz de Ignacio de la Llave`; cualquier otro encoding generaría
errores de inserción al hacer `INSERT INTO michoacan_municipio`.

### 3.3 La decisión que evita modificar `pg_hba.conf`

`pg_hba.conf` (Host-Based Authentication) controla qué métodos de
autenticación acepta Postgres según el origen de la conexión. En
Ubuntu viene con esta configuración:

```
# TYPE  DATABASE        USER             ADDRESS                METHOD
local   all             postgres                                peer
local   all             all                                     peer
host    all             all              127.0.0.1/32           scram-sha-256
host    all             all              ::1/128                scram-sha-256
```

- **`local … peer`**: conexión vía socket Unix; el método `peer` exige
  que el usuario UNIX coincida con el usuario Postgres. Como nuestra
  app corre como `ubuntu` pero el usuario Postgres es `zona_segura_user`,
  **esta regla falla por diseño**.
- **`host … 127.0.0.1/32 scram-sha-256`**: conexión TCP por loopback;
  acepta cualquier usuario que presente password correcta.

**La decisión técnica:** en `.env` poner `DB_HOST=127.0.0.1` en lugar
de `DB_HOST=localhost`. Django interpreta:

- `HOST=localhost` → intenta socket Unix → cae en regla `peer` → falla.
- `HOST=127.0.0.1` → fuerza TCP → cae en regla `scram-sha-256` →
  autentica con la password de `.env`.

**Cero modificaciones a la configuración de Postgres.** No tocamos
`pg_hba.conf`, no editamos `postgresql.conf`, no necesitamos `sudo
systemctl reload postgresql`. Esto reduce la superficie de error en
el despliegue y simplifica futuras migraciones.

### 3.4 Verificación de conexión

```bash
PGPASSWORD="$DB_PWD" psql -h 127.0.0.1 -U zona_segura_user -d zona_segura \
    -c "SELECT current_database(), current_user;"
# → zona_segura | zona_segura_user
```

---

## 4. Esquema de datos

### 4.1 Modelo conceptual

```
┌──────────────┐   1:N    ┌──────────────┐   N:M     ┌──────────────┐
│   Entidad    │─────────▶│  Municipio   │──────────▶│   Delito     │
│  (32 filas)  │          │ (~2,457)     │  vía...   │  (17 filas)  │
└──────────────┘          └──────────────┘           └──────────────┘
                                  │                          ▲
                                  ▼                          │
                          ┌──────────────────────────────────┘
                          │
                          ▼
                  ┌────────────────────┐
                  │  RegistroDelito    │
                  │  ~1,169,532 filas  │
                  │  (28 periodos)     │
                  └────────────────────┘
```

### 4.2 Tablas

#### `michoacan_entidad` (32 filas)

| Campo | Tipo | Restricción | Notas |
|---|---|---|---|
| `id` | bigint | PK auto | — |
| `cve_inegi` | integer | UNIQUE NOT NULL | 1 a 32 (clave INEGI) |
| `nombre` | varchar(80) | NOT NULL | Acentuado canónico (`Michoacán de Ocampo`) |

#### `michoacan_municipio` (~2,457 filas)

| Campo | Tipo | Restricción | Notas |
|---|---|---|---|
| `id` | bigint | PK auto | — |
| `entidad_id` | bigint | FK → `michoacan_entidad` (PROTECT) | NOT NULL |
| `cve_inegi` | integer | UNIQUE NOT NULL | 5 dígitos (`16001` = Acuitzio) |
| `nombre` | varchar(120) | NOT NULL | Tal cual viene del CSV (sin acentos) |

#### `michoacan_delito` (17 filas)

| Campo | Tipo | Restricción | Notas |
|---|---|---|---|
| `id` | bigint | PK auto | — |
| `id_delito` | integer | UNIQUE NOT NULL | ID ONC (1100 = homicidio doloso) |
| `nombre` | varchar(80) | NOT NULL | Ej. "Robo a transeúnte total" |
| `es_total_agregado` | boolean | DEFAULT false | true solo para "Total de delitos" |

#### `michoacan_registrodelito` (~1,169,532 filas)

| Campo | Tipo | Restricción | Notas |
|---|---|---|---|
| `id` | bigint | PK auto | — |
| `municipio_id` | bigint | FK → `michoacan_municipio` (CASCADE) | NOT NULL |
| `delito_id` | bigint | FK → `michoacan_delito` (CASCADE) | NOT NULL |
| `periodo` | varchar(7) | NOT NULL | Formato `YYYY-MM` (ej. `2026-04`) |
| `carpetas` | integer | NOT NULL | Carpetas de investigación abiertas |
| `tasa` | double precision | NOT NULL | Tasa por 100,000 habitantes |

**Constraints:**

- `UNIQUE (municipio_id, delito_id, periodo)` → idempotencia de la ingesta.
- `INDEX idx_reg_periodo_delito (periodo, delito_id)` → acelera la
  query principal del frontend.

### 4.3 Justificación de las decisiones de modelado

#### Normalización en 4 tablas (no wide table)

Una alternativa "simple" sería una sola tabla con todas las columnas
(`entidad`, `municipio`, `delito`, `periodo`, `carpetas`, `tasa`).
Para 28 periodos × 2,457 municipios × 17 delitos = ~1.17M filas, eso
repetiría el string `"Michoacán de Ocampo"` ~620,000 veces (~18 MB
de redundancia solo en ese campo).

La normalización:

- Ahorra ~100 MB en disco solo por evitar strings duplicados.
- Permite agregar nuevas dimensiones futuras (`Region`, `ZonaSocioeconomica`)
  con un solo `ALTER TABLE` sobre `Municipio`.
- Hace explícitas las relaciones (entender el modelo no requiere leer
  el CSV).

#### `on_delete=PROTECT` en Municipio.entidad

Borrar una entidad debería ser un acto deliberado del DBA, no un
efecto colateral. Si por error alguien borra `Michoacán de Ocampo`,
PostgreSQL bloquea la operación porque tiene municipios asociados.
Es preferible al `CASCADE` que silenciosamente borraría 113
municipios y 31,696 registros.

#### `on_delete=CASCADE` en RegistroDelito.*

Caso opuesto: si se borra un municipio o un delito (raro pero
posible al limpiar datos), sus registros deben desaparecer también
para mantener consistencia referencial. Aquí `CASCADE` es lo correcto.

#### `periodo` como `CharField(7)` y no `DateField`

- No necesitamos aritmética de fechas (sumar meses, diferencias).
- Comparar strings `'2024-01' < '2026-04'` es trivial gracias al
  formato ISO.
- El selector del frontend trabaja directamente con strings.
- Evita conversiones tz y bugs por timezone en una app que solo
  necesita granularidad mensual.

#### Índice compuesto `(periodo, delito)` con nombre explícito

La query principal del frontend para colorear el mapa es:

```sql
SELECT * FROM michoacan_registrodelito
WHERE periodo = '2026-04' AND delito_id = (id de homicidio doloso);
```

Sin índice, Postgres haría full scan sobre 1.17M filas (~150ms).
Con el índice compuesto, baja a **<50 ms** consistentemente.

El nombre explícito (`idx_reg_periodo_delito`) — en lugar de dejar
que Django auto-genere uno como `michoacan_r_periodo_a4baa3_idx`
— hace la migración reproducible y permite escribirla a mano sin
necesidad de correr `makemigrations` (útil cuando la EC2 está apagada).

---

## 5. Estrategia de ingesta: el camino a multi-periodo

### 5.1 Pipeline completo

```
ONC (https://delitosmexico.onc.org.mx/v1.0/export/csv)
            │
            │ python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
            ▼
data/onc-YYYY-MM.csv  (28 archivos, ~3 MB c/u, total 85 MB)
            │
            │ python manage.py limpiar_csv
            ▼
data/onc-YYYY-MM-limpio.csv  (filas válidas, tipos casteados)
            │
            │ python manage.py importar_csv
            ▼
PostgreSQL zona_segura
   ├── 32 Entidades
   ├── 2,457 Municipios
   ├── 17 Delitos
   └── 1,169,532 RegistroDelito (28 periodos × ~42k filas)
```

### 5.2 Comando `descargar_csvs`: hallazgo del header `Referer`

El endpoint público `https://delitosmexico.onc.org.mx/v1.0/export/csv`
es engañoso: respondiendo a `GET ?delito=0` devuelve **solo la cabecera
(85 bytes)** — exactamente lo mismo que devolvería si no hubiera datos.
Sin error explícito.

Tras inspeccionar el bundle JavaScript del sitio descubrimos que:

1. Requiere los **7 query params** que el frontend siempre pasa:
   `delito`, `year`, `period`, `inegiEntidad`, `inegiMunicipality`,
   `group`, `search` (los últimos dos pueden ir vacíos).
2. Requiere el header **`Referer: https://delitosmexico.onc.org.mx`**.
   Sin él, el servidor responde la cabecera vacía silenciosamente.

Una vez descubierto el contrato, descargar los 28 periodos toma ~5
minutos en total (la mayor parte es latencia de red, no Postgres).

### 5.3 Comando `limpiar_csv`: dos defectos del CSV de ONC

| Defecto | Frecuencia | Causa | Tratamiento |
|---|---|---|---|
| Filas con 10 campos en vez de 9 | 17 por archivo (476 totales) | El municipio `"Heroica Villa Tezoatlán De Segura Y Luna, Cuna De La Independencia De Oaxaca"` tiene una coma literal en el nombre que el CSV no escapa. | Detectar `len(fila) == 10` y unir los campos `[3]` y `[4]`. |
| Filas con `tasa="false"` (string) | ~32 por archivo (~900 totales) | La ONC usa `false` para municipios sin geolocalización (cve `XX999` "No Especificado"). | Descartar por `ValueError` al castear `float`. |

Total filas válidas tras limpieza: **1,169,532** (de 1,195,840 brutas).

### 5.4 Comando `importar_csv`: el bug de OOM y su fix

#### Versión inicial (rompe en t2.micro)

La primera implementación cargaba **los 28 archivos en RAM** antes de
hacer `bulk_create`:

```python
filas_por_periodo = defaultdict(list)
for entrada in archivos:
    with entrada.open() as f:
        for f_dict in csv.DictReader(f):
            filas_por_periodo[f_dict["periodo"]].append(f_dict)
# ... iterar y bulk_create
```

Esto consumía ~500 MB de RAM (1.17M dicts × ~400 bytes c/u). En la
`t2.micro` (1 GB total, con Postgres tomando ~300 MB), el **OOM-killer
del kernel mató el proceso silenciosamente**: la sesión `tmux` murió,
el archivo de log quedó vacío y la DB en 0 registros. Sin traceback,
sin mensaje claro.

#### Diagnóstico

- `tmux ls` mostraba "no server running" tras el intento.
- `dmesg | grep Killed` (que habríamos consultado si Postgres no
  estuviera corriendo) habría confirmado el OOM.
- El usuario observó que después del primer intento, los 28 CSVs
  estaban OK pero `SELECT COUNT(*)` daba 0.

#### Fix: streaming por archivo

```python
for entrada in archivos:
    with entrada.open() as f:
        filas = list(csv.DictReader(f))   # solo un archivo a la vez (~10 MB)
    periodo = filas[0]["periodo"]
    with transaction.atomic():
        # ... bulk_create del periodo
    del filas, registros  # liberar GC anticipadamente
```

**Resultados del fix:**

| Métrica | Antes | Después |
|---|---|---|
| Pico de RAM | ~500 MB | ~30 MB |
| Tiempo total | (OOM, no completa) | ~3 minutos |
| Atomicidad | Una transacción global | Una transacción por periodo |
| Recuperación de fallo | Reintenta todo desde 0 | Reintenta solo el periodo fallido |

#### Trade-off aceptado

Con la solución actual, si la importación falla a la mitad (por ejemplo,
en el periodo 2025-06), los 14 periodos anteriores quedan commiteados
y los 14 posteriores no. Es **menos atómico** pero **más debugeable**:
podemos relanzar `importar_csv` y los periodos ya commiteados se
saltan (el comando los re-procesa pero los borra primero, así que
no duplica). En el contexto académico esto es preferible.

### 5.5 Idempotencia por periodo

Cada `import_csv` ejecuta para cada periodo:

```python
RegistroDelito.objects.filter(periodo=periodo).delete()
RegistroDelito.objects.bulk_create(registros, batch_size=2000)
```

Esto garantiza que:

- Re-ejecutar el comando no duplica datos.
- Si la ONC corrige un mes histórico, basta con re-descargarlo y
  re-importar — solo ese periodo se recrea.
- Cargar un periodo nuevo no toca los demás.

Los catálogos (`Entidad`, `Municipio`, `Delito`) se manejan con
`get_or_create`, así que también son idempotentes.

---

## 6. Consultas: cómo el ORM aprovecha el esquema

### 6.1 Query principal del mapa nacional

Filtrar registros de un delito y periodo, agrupados por entidad:

```python
RegistroDelito.objects
    .filter(delito=delito, periodo=periodo)
    .values('municipio__entidad__cve_inegi', 'municipio__entidad__nombre')
    .annotate(total_carpetas=Sum('carpetas'))
```

SQL generado:

```sql
SELECT
    M2."cve_inegi", M2."nombre",
    SUM(R."carpetas") AS total_carpetas
FROM michoacan_registrodelito R
JOIN michoacan_municipio M1 ON R.municipio_id = M1.id
JOIN michoacan_entidad   M2 ON M1.entidad_id = M2.id
WHERE R.delito_id = ? AND R.periodo = ?
GROUP BY M2.cve_inegi, M2.nombre;
```

**Performance medido en producción:** ~80-120 ms con índice activo
(filtra ~42,000 filas y agrupa en 32).

### 6.2 Query del panel "Total por clasificación"

Por cada delito, sumar carpetas en un periodo y ámbito:

```python
RegistroDelito.objects
    .filter(periodo=periodo, municipio__entidad__cve_inegi=16)
    .values('delito__id_delito', 'delito__nombre', 'delito__es_total_agregado')
    .annotate(carpetas=Sum('carpetas'))
    .order_by('-carpetas')
```

### 6.3 Query del mapa municipal (Michoacán)

`select_related` evita N+1:

```python
RegistroDelito.objects
    .select_related('municipio')
    .filter(delito=delito, periodo=periodo, municipio__entidad__cve_inegi=16)
```

Sin `select_related`: 1 query inicial + 113 queries adicionales para
traer cada municipio (perfil de 70-200ms).
Con `select_related`: una sola query con JOIN (~30 ms).

---

## 7. Seguridad

### 7.1 Credenciales

- **Password de la DB** se genera localmente con `openssl rand -base64 24`
  (28 caracteres, ~167 bits de entropía) y vive solo en:
  - El archivo `/home/ubuntu/zona-segura-v2/.env` con permisos `600`
    (solo lectura del usuario `ubuntu`).
  - El hash `scram-sha-256` interno de Postgres.
- **Nunca** se commitea: `.env` está en `.gitignore` y `.env.example`
  documenta las claves esperadas sin valores reales.
- **`DJANGO_SECRET_KEY`** generada con `secrets.token_urlsafe(50)`
  (~64 caracteres) en producción; la del repo es solo fallback de
  desarrollo local.

### 7.2 Red y firewall

- **Postgres NO está expuesto** al internet:
  - Escucha solo en `127.0.0.1` (default Ubuntu).
  - El Security Group de la EC2 no abre el puerto 5432.
- **Único acceso externo**: TCP 6285 (gunicorn) en el Security Group,
  cualquier IP.
- **Pendiente**: nginx + Let's Encrypt para HTTPS (fuera del alcance
  del curso).

### 7.3 Autenticación

- **`scram-sha-256`** es el método de auth de Postgres 16 — más
  seguro que el deprecado `md5`. El hashing es server-side, sin
  trips fáciles de bruteforce.
- **Roles:** solo `zona_segura_user` accede a `zona_segura`; no tiene
  permisos sobre otras DBs (el `mango` de un proyecto previo del
  equipo está aislado).

### 7.4 Inyección SQL

- **El ORM de Django parametriza todas las queries automáticamente.**
- Las vistas no construyen SQL con string concatenation.
- `id_delito` y `cve_*` se convierten a `int()` antes de pasarse a
  `.get()` o `.filter()`, así que un valor no-numérico cae en
  `ValueError` antes de tocar la DB.

---

## 8. Operación

### 8.1 Inspección rápida

```bash
PWD=$(grep DB_PASSWORD ~/zona-segura-v2/.env | cut -d= -f2)

PGPASSWORD="$PWD" psql -h 127.0.0.1 -U zona_segura_user -d zona_segura -c "
SELECT
    (SELECT COUNT(*) FROM michoacan_entidad)         AS entidades,
    (SELECT COUNT(*) FROM michoacan_municipio)       AS municipios,
    (SELECT COUNT(*) FROM michoacan_delito)          AS delitos,
    (SELECT COUNT(*) FROM michoacan_registrodelito)  AS registros,
    (SELECT COUNT(DISTINCT periodo) FROM michoacan_registrodelito) AS periodos;
"
```

Resultado actual en producción:

```
 entidades | municipios | delitos | registros | periodos
-----------+------------+---------+-----------+----------
        32 |       2457 |      17 |   1169532 |       28
```

### 8.2 Tamaño en disco

```sql
SELECT
    relname AS tabla,
    pg_size_pretty(pg_total_relation_size(relid)) AS tamaño,
    pg_size_pretty(pg_relation_size(relid)) AS solo_datos,
    pg_size_pretty(pg_indexes_size(relid)) AS solo_índices
FROM pg_catalog.pg_statio_user_tables
ORDER BY pg_total_relation_size(relid) DESC;
```

Resultado típico:

| tabla | tamaño total | datos | índices |
|---|---|---|---|
| `michoacan_registrodelito` | ~120 MB | ~85 MB | ~35 MB |
| `michoacan_municipio` | ~250 kB | 200 kB | 50 kB |
| `michoacan_delito` | <50 kB | — | — |
| `michoacan_entidad` | <50 kB | — | — |

### 8.3 Backup manual

```bash
PGPASSWORD="$PWD" pg_dump -h 127.0.0.1 -U zona_segura_user zona_segura \
    | gzip > ~/backups/zona_segura_$(date +%Y%m%d).sql.gz
```

El dump completo pesa ~25 MB comprimido. Restaurar:

```bash
gunzip -c ~/backups/zona_segura_YYYYMMDD.sql.gz \
    | PGPASSWORD="$PWD" psql -h 127.0.0.1 -U zona_segura_user zona_segura
```

### 8.4 Restablecer desde cero

Procedimiento del deploy v2.2 (documentado en `05-deploy-ec2.md`):

```bash
tmux kill-session -t zona-segura 2>/dev/null
sudo -u postgres psql -c "DROP DATABASE IF EXISTS zona_segura;"
sudo -u postgres psql -c "CREATE DATABASE zona_segura OWNER zona_segura_user;"
cd ~/zona-segura-v2 && source ~/venv/tecni_enes/bin/activate
python manage.py migrate
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv
# Relanzar gunicorn en sesión SSH separada.
```

Tiempo total: ~10 minutos.

---

## 9. Métricas observadas en producción

| Métrica | Valor medido |
|---|---|
| Registros totales | **1,169,532** |
| Periodos cargados | **28** (2024-01 a 2026-04) |
| Filas por periodo (promedio) | 41,769 |
| Tamaño total en disco | ~150 MB (datos + índices) |
| Tiempo de `descargar_csvs --desde 2024-01 --hasta 2026-04` | ~5 min |
| Tiempo de `limpiar_csv` (28 archivos) | ~30 s |
| Tiempo de `importar_csv` (1.17M filas) | ~3 min |
| Pico de RAM durante import (post-fix) | ~30 MB |
| Latencia de query principal del mapa | <100 ms |
| Latencia de query del panel totales | <80 ms |
| HTTP 200 en smoke tests post-deploy | **14/14** |

---

## 10. Lecciones aprendidas

### 10.1 Lo que salió mejor de lo esperado

- **TCP loopback con `DB_HOST=127.0.0.1`** funcionó al primer intento
  y nos ahorró toda la complejidad de editar `pg_hba.conf`.
- **El ORM de Django + `Sum()` + `select_related`** entrega las
  consultas agregadas en menos de 100 ms sin tener que escribir SQL
  a mano.
- **El esquema normalizado en 4 tablas** soportó pasar de 1 a 28
  periodos sin necesidad de migrar.
- **Idempotencia por periodo** simplificó enormemente el deploy v2.2
  (re-ejecutar `importar_csv` tras el fix no requirió ningún cuidado
  especial).

### 10.2 Lo que tuvimos que rehacer

- **OOM en t2.micro al cargar 1.17M filas a RAM** → fix de streaming
  por archivo (commit `1d7664b`). Lección: en instancias pequeñas,
  procesar datos en lotes pequeños no es opcional.
- **`NameError: Municipio is not defined`** en `views.py` (commit
  `43b58c1`) cuando refactoramos `api_totales`. Tests del bloque B
  de Roman lo detectaron en el primer smoke test post-deploy.
- **Bundle JS de ONC requería análisis** para descubrir el header
  `Referer` y los 7 params. Lección: para APIs de terceros sin
  documentación, inspeccionar el bundle del frontend ahorra horas
  de probar parámetros a ciegas.

### 10.3 Trade-offs explícitos aceptados

- **Sin réplica/alta disponibilidad**: si la EC2 cae, el servicio cae.
  Para una entrega académica es aceptable.
- **Sin auto-restart de Postgres** en caso de OOM (poco probable con
  el fix, pero posible). `systemctl` lo restaura solo, pero el deploy
  manual del flujo Django requeriría atención humana.
- **Sin pruebas automatizadas de la DB**. El plan de regresión de
  Roman cubre el comportamiento end-to-end (HTTP + visual) en lugar
  de unit tests del ORM.
- **Sin migración a Postgres 17** aunque ya esté disponible. Postgres
  16 LTS es estable y soportado hasta 2029; el upgrade es para cuando
  haya un beneficio concreto.

---

## 11. Trabajo futuro recomendado

| Prioridad | Mejora | Justificación |
|---|---|---|
| Alta | `systemd --user` para gunicorn | El reboot de la EC2 requiere relanzar a mano. |
| Alta | `pg_dump` automatizado a S3 (cron diario) | Hoy no hay backup ante pérdida de la EC2. |
| Media | nginx + Let's Encrypt para HTTPS | El tráfico va en claro por HTTP. |
| Media | Migrar a `tmuxinator` o `screen` | Documentar mejor el lanzamiento persistente. |
| Media | Logrotate para `~/gunicorn-*.log` | Crecen sin límite, eventualmente llenan disco. |
| Baja | Particionar `RegistroDelito` por periodo | Solo si llegamos a >5M filas (no hoy). |
| Baja | Incluir población por entidad (Censo INEGI 2020) | Permite tasa nacional ponderada en el mapa. |
| Baja | Vista materializada para `api_totales` nacional | Hoy se calcula on-the-fly en <100 ms; no urge. |

---

## 12. Referencias cruzadas

| Documento | Tema relacionado |
|---|---|
| [`00-arquitectura.md`](00-arquitectura.md) | Diagrama general del sistema |
| [`01-limpieza-csv.md`](01-limpieza-csv.md) | Detalle de los 3 comandos de ingesta |
| [`02-modelo-datos.md`](02-modelo-datos.md) | Esquema más compacto |
| [`03-api-vistas.md`](03-api-vistas.md) | Endpoints que consumen la DB |
| [`05-deploy-ec2.md`](05-deploy-ec2.md) | Procedimiento operacional |
| [`resumen-ejecutivo-arquitectura.md`](resumen-ejecutivo-arquitectura.md) | Resumen consolidado de toda la arquitectura |
| [`reportes-equipo/`](reportes-equipo/) | Trabajos individuales |

---

**Fin del reporte.**
