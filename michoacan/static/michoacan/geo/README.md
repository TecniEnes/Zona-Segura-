# GeoJSON para los mapas coropléticos

Coloca dos archivos en este directorio. Ninguno está versionado en el repo
(son grandes); se descargan durante el deploy.

## 1) `michoacan.geojson` (113 municipios de Michoacán)

Usado por `mapa.js`. El frontend espera `properties.CVEGEO` con la clave
INEGI de 5 dígitos (`16001` … `16113`).

### Fuente (recomendada): PhantomInsights

```bash
curl -L -sS -o michoacan.geojson \
  "https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/Michoac%C3%A1n%20de%20Ocampo.json"
```

### Verificación

```bash
python -c "import json; g=json.load(open('michoacan.geojson')); \
  print('features:', len(g['features'])); \
  print('primera prop:', g['features'][0]['properties'])"
# → features: 113
# → properties incluye CVEGEO, NOMGEO, CVE_ENT, CVE_MUN, ...
```

## 2) `mexico-estados.geojson` (32 entidades federativas)

Usado por `mapa_nacional.js`. El frontend espera `properties.state_code`
(entero 1..32, formato INEGI).

### Fuente (recomendada): strotgen/mexico-leaflet

```bash
curl -L -sS -o mexico-estados.geojson \
  "https://raw.githubusercontent.com/strotgen/mexico-leaflet/master/states.geojson"
```

### Verificación

```bash
python -c "import json; g=json.load(open('mexico-estados.geojson')); \
  print('features:', len(g['features'])); \
  print('primera prop:', g['features'][0]['properties'])"
# → features: 32
# → properties: {'id': None, 'state_code': 9, 'state_name': 'Distrito Federal'}
```

El JS también acepta `CVE_ENT`/`cve_ent` como fallback si en el futuro se
sustituye el archivo por uno del Marco Geoestadístico INEGI.
