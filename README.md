# Zona Segura — Mapa coroplético de delitos en México

> Visualización interactiva de incidencia delictiva nacional y de Michoacán, basada en datos abiertos del **Observatorio Nacional Ciudadano (ONC)**. Proyecto académico que despliega un stack real en AWS (EC2 + PostgreSQL + Django + Leaflet) bajo la materia **Cómputo en la Nube** de la ENES Morelia, UNAM.

**Equipo TecniEnes:**
- Humberto Medina Verduzco — Líder de Tecnología (infraestructura, despliegue)
- Pablo Adolfo Mijangos Pimienta — Developer (modelos, vistas, frontend)
- Roman Yair Ortega Mendoza — Tester (validación de datos, regresión, QA)

**Demo en vivo:**
- Nacional: <http://3.134.138.142:6285/michoacan/nacional/>
- Michoacán: <http://3.134.138.142:6285/michoacan/>

---

## Tabla de contenido

1. [Workflow completo (vista de pájaro)](#workflow-completo-vista-de-pájaro)
2. [Arquitectura desplegada en AWS](#arquitectura-desplegada-en-aws)
3. [Workflow A — Ingesta de datos (ONC → Postgres)](#workflow-a--ingesta-de-datos-onc--postgres)
4. [Workflow B — Despliegue (local → EC2)](#workflow-b--despliegue-local--ec2)
5. [Workflow C — Request HTTP (navegador → mapa pintado)](#workflow-c--request-http-navegador--mapa-pintado)
6. [Workflow D — Interacción del usuario (click → panel detalle)](#workflow-d--interacción-del-usuario-click--panel-detalle)
7. [Modelo de datos](#modelo-de-datos)
8. [Decisiones técnicas](#decisiones-técnicas)
9. [Stack tecnológico](#stack-tecnológico)
10. [Quick reference](#quick-reference)
11. [Documentación](#documentación)

---

## Workflow completo (vista de pájaro)

El proyecto tiene **cuatro flujos de trabajo** que conviven. Entender cómo se conectan es entender todo el sistema.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│   ONC (delitosmexico.onc.org.mx)                                            │
│        │                                                                    │
│        │  (A) INGESTA: descarga 28 CSVs mensuales                           │
│        ▼                                                                    │
│   data/onc-YYYY-MM.csv (28 archivos, ~1.19M filas)                          │
│        │                                                                    │
│        │  limpiar_csv  →  importar_csv (streaming, idempotente)             │
│        ▼                                                                    │
│   ┌──────────────────────────────────────────────────────────────┐          │
│   │  POSTGRESQL en EC2                                           │          │
│   │  4 tablas: entidad / municipio / delito / registrodelito     │◀────┐    │
│   └──────────────────────────────────────────────────────────────┘     │    │
│                                                                        │    │
│   git push (rama v2-michoacan)                                         │    │
│        │                                                               │    │
│        │  (B) DESPLIEGUE: git pull en la EC2, migrate, collectstatic   │    │
│        ▼                                                               │    │
│   tmux session "zona-segura"  →  gunicorn (2 workers)  →  Django ─────┘    │
│        │                                                                    │
│        │                                                                    │
│   Usuario abre http://3.134.138.142:6285/michoacan/nacional/                │
│        │                                                                    │
│        │  (C) REQUEST: HTML + 3 fetches JSON paralelos + GeoJSON            │
│        ▼                                                                    │
│   Mapa pintado en el navegador (Leaflet + tiles CARTO)                      │
│        │                                                                    │
│        │  (D) INTERACCIÓN: usuario hace click en un estado/municipio        │
│        ▼                                                                    │
│   Panel lateral con desglose por delito (fetch a /api/totales/)             │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Analogía rápida:**
- (A) **Ingesta** = traer la materia prima al almacén.
- (B) **Despliegue** = encender la tienda y abrir las puertas.
- (C) **Request** = el cliente entra y le entregan el catálogo.
- (D) **Interacción** = el cliente apunta a un producto y le explican los detalles.

---

## Arquitectura desplegada en AWS

Todo corre dentro de **una sola EC2 t3.micro** (1 vCPU, 1 GB RAM). Esta decisión es deliberada: simplicidad operacional sobre escalabilidad — alcance académico.

```
                                                INTERNET
                                                   │
                                                   │  HTTP :6285
                                                   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  EC2 Amazon Linux 2023  (3.134.138.142, t3.micro, 1 GB RAM)              │
│  Elastic IP fija | SG: TCP 22 + 6285 abiertos                            │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  Sesión TMUX "zona-segura" (sobrevive al logout por linger)     │   │
│   │                                                                 │   │
│   │   GUNICORN (master + 2 workers)                                 │   │
│   │              │                                                  │   │
│   │              ▼                                                  │   │
│   │   DJANGO 5.2                                                    │   │
│   │     ├─ testing/         (proyecto: settings, urls, wsgi)        │   │
│   │     └─ michoacan/       (app: models, views, urls, templates)   │   │
│   │              │                                                  │   │
│   │              ├──▶ WhiteNoise (sirve /static/ sin nginx)         │   │
│   │              │                                                  │   │
│   │              ▼ TCP 127.0.0.1:5432                               │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  POSTGRESQL 16                                                  │   │
│   │  DB: zona_segura   |   Auth: scram-sha-256 (loopback only)      │   │
│   │  ─────────────────────────────────────────────────────────      │   │
│   │  ├─ michoacan_entidad         (32 filas)                        │   │
│   │  ├─ michoacan_municipio       (~2,457 filas)                    │   │
│   │  ├─ michoacan_delito          (17 filas)                        │   │
│   │  └─ michoacan_registrodelito  (~1,169,532 filas)                │   │
│   │     idx: (periodo, delito_id)                                   │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

| Pieza | Rol (analogía) | Realidad técnica |
|---|---|---|
| **Gunicorn** | Recepcionista que recibe cada visita | Servidor WSGI con 2 workers en paralelo |
| **Django** | Empleado que decide qué hacer con cada visita | Framework que enruta URL → vista → template/JSON |
| **PostgreSQL** | Archivero que guarda y entrega datos | RDBMS con 4 tablas normalizadas y un índice clave |
| **WhiteNoise** | Buzón directo para archivos | Middleware que sirve `/static/` sin pasar por Django |
| **tmux + linger** | El "no apagues la luz al salir" | Sesión que sobrevive a logout SSH y reboots |
| **Elastic IP** | Dirección postal permanente | IP pública fija que no cambia entre reboots |

---

## Workflow A — Ingesta de datos (ONC → Postgres)

**Cuándo se ejecuta:** la primera vez al desplegar, y cada vez que el ONC publica nuevos meses.

```
┌──────────────────────┐
│  manage.py           │
│  descargar_csvs      │  ── header Referer obligatorio ──▶  delitosmexico.onc.org.mx
│  --desde 2024-01     │
│  --hasta 2026-04     │
└──────────┬───────────┘
           │  baja 28 archivos
           ▼
   data/onc-2024-01.csv
   data/onc-2024-02.csv
   ...                       (~3 MB cada uno)
   data/onc-2026-04.csv
           │
           ▼
┌──────────────────────┐
│  manage.py           │
│  limpiar_csv         │  repara filas malformadas (comas sin escapar),
│                      │  normaliza acentos, descarta filas inválidas
└──────────┬───────────┘
           │  sobrescribe los CSV en sitio
           ▼
┌──────────────────────┐
│  manage.py           │
│  importar_csv        │  ┐
└──────────┬───────────┘  │ procesa UN ARCHIVO A LA VEZ
           │              │   1. abre CSV
           │              │   2. DELETE FROM registrodelito WHERE periodo='YYYY-MM'
           │              │   3. bulk_create de los nuevos registros
           │              │   4. del filas; libera RAM
           ▼              ┘
   PostgreSQL ── ~1.17M filas insertadas en ~25 minutos
```

### Por qué importar archivo por archivo (no todo de golpe)

| | Versión inicial (rota) | Versión actual |
|---|---|---|
| Estrategia | Cargar 28 CSVs en RAM, luego `bulk_create` global | Procesar un periodo, commit, liberar RAM, siguiente |
| Pico de RAM | ~500 MB | ~30 MB |
| Resultado en t3.micro (1 GB) | **OOM-killer mata el proceso** sin error visible | Completa en ~25 min |

### Idempotencia: re-correr el comando es seguro

Para cada periodo: primero `DELETE` luego `INSERT`. Si re-corres `importar_csv` ningún registro se duplica. Si la ONC corrige un mes, basta con re-bajar ese mes y re-correr.

> **Detalle completo:** [`docs/01-limpieza-csv.md`](docs/01-limpieza-csv.md)

---

## Workflow B — Despliegue (local → EC2)

**Cuándo se ejecuta:** cada vez que hay un cambio en `v2-michoacan` que debe estar en producción.

```
┌─────────────────────────────────┐
│  LOCAL (workstation del dev)    │
│                                 │
│   editar código                 │
│   git add / git commit          │
│   git push origin v2-michoacan  │
└────────────────┬────────────────┘
                 │
                 ▼ GitHub
                 │
                 │  ssh ec2-user@3.134.138.142
                 ▼
┌─────────────────────────────────────────────────────┐
│  EC2 (sesión SSH del Líder Tec.)                    │
│                                                     │
│   cd /home/ec2-user/Zona-Segura-                    │
│   git pull origin v2-michoacan                      │
│                                                     │
│   source venv/bin/activate                          │
│   pip install -r requirements.txt   (si cambió)     │
│   python manage.py migrate          (si hay nueva)  │
│   python manage.py collectstatic --noinput          │
│                                                     │
│   tmux kill-session -t zona-segura                  │
│   tmux new-session -d -s zona-segura \              │
│        "/home/ec2-user/run-gunicorn.sh"             │
│                                                     │
│   curl -I http://localhost:6285/michoacan/          │
└─────────────────────────────────────────────────────┘
```

### Diagrama del primer despliegue (one-time setup)

```
1.  AWS Console
       │
       ├─ Lanzar EC2 t3.micro (Amazon Linux 2023)
       ├─ Asignar Elastic IP → 3.134.138.142
       └─ Security Group: TCP 22 (SSH) + TCP 6285 (gunicorn)
                                          (NO abrir 5432)
2.  SSH a la EC2 ── y luego:
       │
       ├─ sudo dnf install postgresql16-server python3.12 git tmux
       ├─ sudo postgresql-setup --initdb
       ├─ sudo systemctl enable --now postgresql
       │
       ├─ sudo -u postgres createuser --pwprompt zona_segura_user
       ├─ sudo -u postgres createdb -O zona_segura_user zona_segura
       │
       ├─ git clone https://github.com/TecniEnes/Zona-Segura-.git
       ├─ cd Zona-Segura- && git checkout v2-michoacan
       │
       ├─ python3 -m venv venv && source venv/bin/activate
       ├─ pip install -r requirements.txt
       │
       ├─ crear .env (DB_HOST=127.0.0.1, DB_PASSWORD, SECRET_KEY, DEBUG=False)
       ├─ python manage.py migrate
       ├─ python manage.py descargar_csvs && limpiar_csv && importar_csv
       ├─ python manage.py collectstatic --noinput
       │
       ├─ sudo loginctl enable-linger ec2-user
       └─ tmux new-session -d -s zona-segura "/home/ec2-user/run-gunicorn.sh"

3.  Navegador: http://3.134.138.142:6285/michoacan/nacional/  ✓
```

> **Procedimiento paso a paso:** [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md)

---

## Workflow C — Request HTTP (navegador → mapa pintado)

**Lo que pasa cuando un usuario abre la URL del mapa.** Este es el flujo más importante de entender — toca todas las capas del sistema.

```
USUARIO teclea:  http://3.134.138.142:6285/michoacan/nacional/
   │
   ▼
┌──────────────────────────────────────────────────────────┐
│  FASE 1 — Servir el HTML (1 round-trip)                  │
│                                                          │
│  Navegador ──GET /michoacan/nacional/──▶ Gunicorn        │
│                                              │           │
│                                              ▼           │
│                              testing/urls.py             │
│                                  │ matchea "michoacan/"  │
│                                  ▼                       │
│                              michoacan/urls.py           │
│                                  │ matchea "nacional/"   │
│                                  ▼                       │
│                              views.vista_nacional()      │
│                                  │                       │
│                                  │ SELECT periodo        │
│                                  │ FROM registrodelito   │
│                                  │ ORDER BY periodo DESC │
│                                  │ LIMIT 1               │
│                                  ▼                       │
│                              Postgres → "2026-04"        │
│                                  │                       │
│                                  ▼                       │
│                              render("nacional.html")     │
│                                  │  resuelve {% extends %}│
│                                  │  resuelve {% url %}    │
│                                  │  sustituye {{ var }}   │
│                                  ▼                       │
│  Navegador ◀──HTML────── Gunicorn                        │
└──────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────┐
│  FASE 2 — Cargar CSS, JS y assets (varios round-trips)   │
│                                                          │
│  Navegador ──GET /static/.../mapa.css──▶  WhiteNoise     │
│  Navegador ──GET /static/.../mapa_nacional.js──▶ WhiteNoise │
│  Navegador ──GET https://cdn.../leaflet.css──▶  CDN externo │
│  Navegador ──GET https://cdn.../bootstrap.css──▶ CDN externo │
└──────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────┐
│  FASE 3 — Bootstrap del frontend (3 fetches paralelos)   │
│                                                          │
│  JS arranca → Promise.all([                              │
│      fetch /static/.../mexico-estados.geojson,           │
│      fetch /michoacan/api/delitos/,                      │
│      fetch /michoacan/api/periodos/,                     │
│  ])                                                      │
│      │                                                   │
│      ▼                                                   │
│  Llenar <select> de delitos (17)                         │
│  Llenar <select> de periodos (28)                        │
│  Inicializar Leaflet con el GeoJSON                      │
└──────────────────────────────────────────────────────────┘
   │
   ▼
┌──────────────────────────────────────────────────────────┐
│  FASE 4 — Pintar el mapa (1 fetch)                       │
│                                                          │
│  fetch /michoacan/api/nacional/registros/<delito>/?periodo=2026-04 │
│      │                                                   │
│      ▼ {"registros": {"01": {carpetas: 87}, ...}}        │
│                                                          │
│  Calcular cortes (cuantiles) → 5 cubetas verde→rojo      │
│                                                          │
│  Para cada polígono del GeoJSON:                         │
│      layer.setStyle({ fillColor: colorDe(reg.carpetas) })│
│                                                          │
│  CSS aplica transition: fill 0.4s ease → fade entre     │
│  colores en lugar de un cambio abrupto                   │
└──────────────────────────────────────────────────────────┘
   │
   ▼
   MAPA PINTADO + SELECTORES LISTOS
```

### La frontera cliente/servidor

| Lado | Quién corre | Qué hace |
|---|---|---|
| **Servidor** (EC2) | Gunicorn + Django + Postgres | Recibe HTTP, decide qué responder, consulta DB, devuelve HTML/JSON |
| **Cliente** (navegador) | JS + Leaflet | Pinta el mapa, captura clicks, hace fetches adicionales |

Una vez que el navegador tiene HTML + JS, **todo lo demás son llamadas AJAX**. La página nunca se recarga.

---

## Workflow D — Interacción del usuario (click → panel detalle)

**Cuando el usuario hace click en un estado o municipio:**

```
USUARIO hace click en "Chihuahua"
   │
   ▼
JS captura el evento del polígono:
   layer.on('click', () => mostrarDetalle("entidad", 8))
   │
   ▼
fetch /michoacan/api/totales/?cve_entidad=8
   │
   ├──▶ Gunicorn ──▶ views.api_totales(request)
   │                     │
   │                     │  detecta query param "cve_entidad"
   │                     │  agrega registros del ámbito entidad
   │                     │
   │                     ▼
   │                Postgres:
   │                  SELECT delito_id, SUM(carpetas)
   │                  FROM registrodelito r
   │                  JOIN municipio m ON r.municipio_id = m.id
   │                  WHERE m.entidad_id = (entidad de cve 8)
   │                  GROUP BY delito_id
   │
   ◀── JSON {ambito: {...}, totales: [{nombre, carpetas, tasa}, ...]}
   │
   ▼
JS actualiza #detalle-click con el desglose de los 17 delitos
   │
   ▼
PANEL LATERAL pintado, ordenado de mayor a menor carpetas
```

**Si el usuario hace click en otro estado**, el JS reusa el panel: hace otro fetch y sobrescribe el contenido. Sin recargar la página, sin parpadeo.

```
                Selección de periodo  (28 opciones)
                Selección de delito   (17 opciones)
                        │                   │
                        └────────┬──────────┘
                                 │  cualquier cambio dispara:
                                 ▼
                        render(idDelito, periodo)
                                 │
                                 ▼
                        fetch /api/...registros/...?periodo=...
                                 │
                                 ▼
                        Recolorear polígonos in-place
                                 │
                                 ▼
                        Refrescar panel "Total por clasificación"
```

> **Lógica frontend completa:** [`docs/04-frontend-mapa.md`](docs/04-frontend-mapa.md) y [`docs/06-vista-nacional.md`](docs/06-vista-nacional.md)

---

## Modelo de datos

```
   ┌──────────────────────┐
   │  ENTIDAD             │   32 filas (las 32 entidades federativas de México)
   │  ──────────────────  │
   │  id          PK      │
   │  cve_inegi   1..32   │   ← clave estándar INEGI
   │  nombre              │
   └──────────────────────┘
              ▲
              │  FK
   ┌──────────────────────┐
   │  MUNICIPIO           │   ~2,457 filas (todos los municipios de México)
   │  ──────────────────  │
   │  id           PK     │
   │  entidad_id   FK     │
   │  cve_inegi    5 dig  │
   │  nombre              │
   └──────────────────────┘
              ▲
              │  FK
   ┌──────────────────────┐   ┌──────────────────────────────┐
   │  DELITO              │   │  REGISTRODELITO              │   ~1,169,532 filas
   │  ──────────────────  │◀──│  ───────────────────────     │
   │  id          PK      │FK │  id              PK          │
   │  id_delito           │   │  municipio_id    FK          │
   │  nombre              │   │  delito_id       FK          │
   │  es_total_agregado   │   │  periodo  CharField(7)       │
   └──────────────────────┘   │  carpetas                    │
                              │  tasa                        │
                              │  ─────                       │
                              │  unique(municipio,delito,periodo) │
                              │  idx_reg_periodo_delito      │
                              └──────────────────────────────┘
```

### Por qué normalizado en 4 tablas (no 1 tabla "ancha")

Si guardáramos cada fila tal como viene del CSV:
- `"Michoacán"` se repetiría ~620,000 veces
- `"Homicidio doloso"` se repetiría ~70,000 veces

La normalización:
- **Ahorra ~100 MB de disco**
- **Acelera queries** (comparar enteros es más rápido que strings)
- **Garantiza consistencia** (un solo lugar donde se escribe el nombre)

### El índice clave

```sql
CREATE INDEX idx_reg_periodo_delito ON michoacan_registrodelito (periodo, delito_id);
```

La query del mapa (`WHERE periodo='2026-04' AND delito_id=5`) baja de **~150 ms a <50 ms**. Sin él, el mapa se sentiría lento al cambiar selectores.

> **Detalle de cada modelo:** [`docs/02-modelo-datos.md`](docs/02-modelo-datos.md)

---

## Decisiones técnicas

Las decisiones del proyecto **no son arbitrarias** — cada una resuelve un problema concreto. Aquí está el resumen, con la alternativa que descartamos y por qué.

| Decisión | Alternativa | Por qué la actual |
|---|---|---|
| **Django + templates** | React + FastAPI | Equipo de 3, interactividad solo en el mapa, admin built-in para QA. Sin build step, 5 deps Python en total. |
| **Postgres en la misma EC2** | SQLite o AWS RDS | SQLite no muestra cloud real; RDS añade costo y latencia para un proyecto académico. |
| **4 tablas normalizadas** | 1 tabla denormalizada | Ahorra ~100 MB y permite joins indexados. |
| **Índice `(periodo, delito_id)`** | Sin índice | Query del mapa: 150 ms → <50 ms. |
| **`DB_HOST=127.0.0.1`** | `localhost` | Fuerza la regla TCP `scram-sha-256` de `pg_hba.conf` y evita modificarlo. Cero ediciones a la config de Postgres. |
| **WhiteNoise** | nginx | Static files sin un servicio extra. |
| **tmux + `loginctl enable-linger`** | systemd unit con sudo | Persistencia ligera; el dev no necesita root para reiniciar. |
| **Importación streaming** | `bulk_create` global | Pico de RAM 30 MB en vez de 500 MB → evita OOM en t3.micro. |
| **`delete()` + re-insert por periodo** | `update_or_create` por fila | Idempotente, ~100× más rápido, código más simple. |
| **Tiles CARTO** | OpenStreetMap | OSM responde 403 sin header `Referer`; CARTO no lo exige. |
| **Migración `0001_initial.py` a mano** | `makemigrations` | EC2 apagada al diseñar el esquema; migración explícita = reproducible sin Django corriendo. |
| **Elastic IP** | IP pública efímera | Sobrevive a reboots; no hay que actualizar `ALLOWED_HOSTS` cada vez. |
| **Vanilla JS (sin framework)** | React / Vue | El mapa no necesita estado complejo; un solo archivo JS por página basta. |
| **Bootstrap por CDN** | npm + bundler | Sin `node_modules`, sin build, repo de 10 MB. |

### Seguridad: capas activas

```
┌──────────────────────────────────────────────────────────────────┐
│  CAPA 1 — Red                                                    │
│    Security Group: solo TCP 22 y 6285 abiertos al mundo.         │
│    TCP 5432 (Postgres) NO está expuesto → solo loopback 127.0.0.1│
├──────────────────────────────────────────────────────────────────┤
│  CAPA 2 — Aplicación                                             │
│    DEBUG=False → no expone tracebacks ni rutas internas          │
│    ALLOWED_HOSTS → solo responde a hostnames legítimos           │
│    CSRF middleware activo (por si se agregan POSTs)              │
├──────────────────────────────────────────────────────────────────┤
│  CAPA 3 — Base de datos                                          │
│    Postgres auth: scram-sha-256 (no md5, no trust)               │
│    Django ORM parametriza queries → SQL injection imposible      │
├──────────────────────────────────────────────────────────────────┤
│  CAPA 4 — Secretos                                               │
│    .env con permisos 600 (solo ec2-user lee)                     │
│    .env en .gitignore (nunca se sube a GitHub)                   │
│    .env.example sí en Git, con placeholders                      │
└──────────────────────────────────────────────────────────────────┘
```

> **Análisis profundo de cada decisión:** [`docs/guia-tecnica-flujo-completo.md`](docs/guia-tecnica-flujo-completo.md)

---

## Stack tecnológico

| Capa | Tecnología | Versión |
|---|---|---|
| Backend | Django | 5.2 |
| Lenguaje | Python | 3.12 |
| Base de datos | PostgreSQL | 16 |
| Servidor WSGI | gunicorn | 26 |
| Static files | WhiteNoise | 6 |
| Frontend (mapas) | Leaflet | 1.9 |
| Frontend (UI) | Bootstrap | 5 (CDN) |
| Tiles del mapa | CARTO basemaps | — |
| Infra | AWS EC2 + Elastic IP | t3.micro / AL2023 |
| Persistencia | tmux + systemd linger | — |
| VCS | Git + GitHub | rama `v2-michoacan` |

**Dependencias Python totales:** 5 paquetes (`django`, `psycopg2-binary`, `python-dotenv`, `whitenoise`, `gunicorn`). Sin `node_modules`, sin build step.

---

## Quick reference

### URLs (en producción)

| URL | Tipo | Devuelve |
|---|---|---|
| `/michoacan/` | HTML | Mapa de Michoacán (113 municipios) |
| `/michoacan/nacional/` | HTML | Mapa nacional (32 entidades) |
| `/michoacan/api/entidades/` | JSON | Las 32 entidades federativas |
| `/michoacan/api/delitos/` | JSON | 17 categorías de delito |
| `/michoacan/api/periodos/` | JSON | 28 strings `YYYY-MM` |
| `/michoacan/api/totales/[?cve_entidad=N\|?cve_municipio=N]` | JSON | Totales por delito (nacional/entidad/municipio) |
| `/michoacan/api/registros/<id_delito>/?periodo=YYYY-MM` | JSON | 113 municipios de Michoacán con `tasa` y `carpetas` |
| `/michoacan/api/nacional/registros/<id_delito>/?periodo=YYYY-MM` | JSON | 32 entidades con `carpetas` |
| `/admin/` | HTML | Admin de Django (inspección de datos) |

### Quick start local (5 minutos)

```bash
git clone https://github.com/TecniEnes/Zona-Segura-.git
cd Zona-Segura- && git checkout v2-michoacan

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

echo "DB_ENGINE=sqlite" > .env       # sin Postgres en local

python manage.py migrate
python manage.py descargar_csvs --desde 2024-01 --hasta 2026-04
python manage.py limpiar_csv
python manage.py importar_csv
python manage.py runserver 0.0.0.0:6285
```

Abre <http://localhost:6285/michoacan/nacional/>.

### Estructura del repositorio

```
Zona-Segura-/  (rama v2-michoacan)
├── manage.py
├── testing/                           PROYECTO Django (config global)
│   ├── settings.py                    Postgres, WhiteNoise, ALLOWED_HOSTS
│   ├── urls.py                        Rutas raíz
│   └── wsgi.py
├── michoacan/                         APP Django (toda la lógica del producto)
│   ├── models.py                      Entidad, Municipio, Delito, RegistroDelito
│   ├── views.py                       2 vistas HTML + 6 APIs JSON
│   ├── urls.py                        Rutas con namespace "michoacan"
│   ├── admin.py                       Registro de modelos para /admin/
│   ├── migrations/0001_initial.py     Migración inicial (escrita a mano)
│   ├── management/commands/
│   │   ├── descargar_csvs.py          ── Workflow A paso 1
│   │   ├── limpiar_csv.py             ── Workflow A paso 2
│   │   └── importar_csv.py            ── Workflow A paso 3 (streaming)
│   ├── static/michoacan/
│   │   ├── js/mapa.js                 Mapa Michoacán
│   │   ├── js/mapa_nacional.js        Mapa nacional
│   │   ├── css/mapa.css               Transiciones, panel detalle
│   │   └── geo/                       GeoJSON estados + municipios
│   └── templates/michoacan/
│       ├── mapa.html
│       └── nacional.html
├── templates/base.html                Layout compartido (navbar + footer)
├── data/                              CSVs (no se sube a Git)
├── docs/                              Guías y reportes
├── scripts/run-gunicorn.sh            Wrapper para tmux en producción
├── .env / .env.example / .gitignore
└── requirements.txt                   5 deps Python
```

### Fuente de datos

| Campo | Descripción |
|---|---|
| Origen | Observatorio Nacional Ciudadano — `delitosmexico.onc.org.mx` |
| Endpoint | `v1.0/export/csv?...` (requiere header `Referer`) |
| Distribución | 28 CSVs mensuales `onc-YYYY-MM.csv` |
| Periodo cargado | 2024-01 a 2026-04 |
| Total de registros | ~1,169,532 filas |
| GeoJSON municipios | [`PhantomInsights/mexico-geojson`](https://github.com/PhantomInsights/mexico-geojson) (CC-BY) |
| GeoJSON estados | [`strotgen/mexico-leaflet`](https://github.com/strotgen/mexico-leaflet) |

---

## Documentación

### Guías técnicas (orden recomendado de lectura)

| Doc | Tema |
|---|---|
| [`docs/guia-tecnica-flujo-completo.md`](docs/guia-tecnica-flujo-completo.md) | **Guía maestra** — el flujo técnico completo en lenguaje sencillo (12 secciones) |
| [`docs/resumen-ejecutivo-arquitectura.md`](docs/resumen-ejecutivo-arquitectura.md) | Documento consolidado de stack y decisiones |
| [`docs/reporte-final-infraestructura-db.md`](docs/reporte-final-infraestructura-db.md) | Reporte final de infraestructura DB en EC2 |

### Resúmenes ejecutivos por capa

| Doc | Tema |
|---|---|
| [`docs/00-arquitectura.md`](docs/00-arquitectura.md) | Diagrama y decisiones generales |
| [`docs/01-limpieza-csv.md`](docs/01-limpieza-csv.md) | Pipeline de descarga + limpieza (Workflow A) |
| [`docs/02-modelo-datos.md`](docs/02-modelo-datos.md) | Esquema de las 4 tablas |
| [`docs/03-api-vistas.md`](docs/03-api-vistas.md) | Contrato de las 6 APIs JSON |
| [`docs/04-frontend-mapa.md`](docs/04-frontend-mapa.md) | Lógica de Leaflet + transiciones (Workflow D) |
| [`docs/05-deploy-ec2.md`](docs/05-deploy-ec2.md) | Procedimiento de despliegue (Workflow B) |
| [`docs/06-vista-nacional.md`](docs/06-vista-nacional.md) | Vista nacional + panel totales |

### Reportes individuales del equipo

[`docs/reportes-equipo/`](docs/reportes-equipo/) — un archivo por integrante con actividades, problemas y retroalimentación cruzada.

---

**Repositorio:** <https://github.com/TecniEnes/Zona-Segura->
**Rama activa:** `v2-michoacan`
**Materia:** Cómputo en la Nube — ENES Morelia, UNAM
