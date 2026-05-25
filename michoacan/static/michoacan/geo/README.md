# GeoJSON de municipios de Michoacán

El archivo `michoacan.geojson` debe colocarse en este directorio. El frontend
(`mapa.js`) espera que cada `feature` tenga:

- `properties.CVEGEO` (string de 5 dígitos: estado + municipio, ej. `"16001"`).
- `properties.NOMGEO` (nombre legible del municipio).

Estos son los nombres estándar del **Marco Geoestadístico INEGI 2020**.

## Fuentes recomendadas

### Opción A — INEGI (oficial)

1. Descargar el Marco Geoestadístico:
   <https://www.inegi.org.mx/temas/mg/>
2. Tomar la capa municipal (`mun.shp`).
3. Filtrar `CVE_ENT = '16'` (Michoacán) y exportar a GeoJSON con QGIS o:
   ```bash
   ogr2ogr -f GeoJSON michoacan.geojson mun.shp -where "CVE_ENT='16'"
   ```

### Opción B — PhantomInsights/mexico-geojson (más simple, CC-BY)

```bash
cd michoacan/static/michoacan/geo
curl -L -o mexico.json \
  https://raw.githubusercontent.com/PhantomInsights/mexico-geojson/main/2022/states/16.json
mv mexico.json michoacan.geojson
```

Si los nombres de propiedades difieren (`cvegeo` minúscula, `CVE_MUN`, etc.),
el JS ya los maneja como fallback — revisar `mapa.js` líneas 100-120.

## Verificación

Después de colocar el archivo:

```bash
python -c "import json; g=json.load(open('michoacan.geojson')); print('Features:', len(g['features'])); print('Primera prop:', list(g['features'][0]['properties'].keys()))"
```

Debe imprimir ~114 features y mostrar `CVEGEO` (o equivalente) entre las propiedades.
