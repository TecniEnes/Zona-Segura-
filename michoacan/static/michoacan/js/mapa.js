/* =====================================================================
 * mapa.js — orquestador del mapa coroplético de Michoacán.
 *
 * Flujo:
 *   1) Inicializa Leaflet centrado en Michoacán.
 *   2) Carga en paralelo el GeoJSON de municipios y la lista de delitos.
 *   3) Llena el <select> con los delitos y al cambiar dispara render().
 *   4) render() pide a la API los registros del delito seleccionado y
 *      colorea cada polígono según la tasa por 100k habitantes.
 *
 * Convención del GeoJSON:
 *   Cada feature debe tener properties.CVEGEO (string de 5 dígitos)
 *   con la clave INEGI del municipio (ej. "16001" = Acuitzio). Es el
 *   campo estándar del Marco Geoestadístico INEGI 2020.
 * ===================================================================== */

// Coordenadas aproximadas del centro de Michoacán para el zoom inicial.
const CENTRO_MICHOACAN = [19.2, -101.8];
const ZOOM_INICIAL = 7;

// Paleta de 5 cubetas (verde -> rojo). Se aplica sobre la tasa.
const PALETA = ["#1a9850", "#a6d96a", "#fee08b", "#fdae61", "#d73027"];

// Variables globales del módulo (referenciadas por varias funciones).
let mapa;            // instancia de L.Map
let capaMunicipios;  // L.GeoJSON con los polígonos
let geojsonCache;    // GeoJSON parseado (no se vuelve a descargar)


/* ---------------------------------------------------------------------
 * 1) Inicialización del mapa Leaflet
 * ------------------------------------------------------------------- */
function iniciarMapa() {
    mapa = L.map("mapa").setView(CENTRO_MICHOACAN, ZOOM_INICIAL);

    // Capa base: OpenStreetMap. Atribución obligatoria por su licencia.
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
        maxZoom: 18,
    }).addTo(mapa);
}


/* ---------------------------------------------------------------------
 * 2) Carga inicial: GeoJSON + lista de delitos (en paralelo)
 * ------------------------------------------------------------------- */
async function cargarInicial() {
    try {
        const [geojson, delitos] = await Promise.all([
            fetch(window.URL_GEOJSON).then(r => r.json()),
            fetch(window.URL_API_DELITOS).then(r => r.json()),
        ]);
        geojsonCache = geojson;
        llenarSelectorDelitos(delitos.delitos);
    } catch (e) {
        document.getElementById("resumen").textContent =
            "Error cargando datos: " + e.message;
    }
}


/* ---------------------------------------------------------------------
 * 3) Llenar el <select> con los delitos disponibles
 * ------------------------------------------------------------------- */
function llenarSelectorDelitos(delitos) {
    const sel = document.getElementById("selector-delito");
    sel.innerHTML = "";  // limpiar el placeholder

    // Ponemos primero los delitos individuales y al final el total agregado.
    delitos.sort((a, b) => {
        if (a.es_total_agregado !== b.es_total_agregado) {
            return a.es_total_agregado ? 1 : -1;
        }
        return a.nombre.localeCompare(b.nombre);
    });

    for (const d of delitos) {
        const opt = document.createElement("option");
        opt.value = d.id_delito;
        opt.textContent = d.es_total_agregado
            ? `${d.nombre} (agregado)`
            : d.nombre;
        sel.appendChild(opt);
    }

    // Al cambiar el selector, vuelve a pintar el mapa.
    sel.addEventListener("change", () => render(parseInt(sel.value, 10)));

    // Render inicial: el primer delito de la lista (suele ser "Extorsión").
    // Mejor: arrancar con "Homicidio doloso" si existe.
    const homicidio = delitos.find(d => d.nombre === "Homicidio doloso");
    const inicial = homicidio ? homicidio.id_delito : parseInt(sel.value, 10);
    sel.value = inicial;
    render(inicial);
}


/* ---------------------------------------------------------------------
 * 4) Render principal: pinta los polígonos según la tasa del delito
 * ------------------------------------------------------------------- */
async function render(idDelito) {
    const url = window.URL_API_REGS.replace("__ID__", idDelito);
    const data = await fetch(url).then(r => r.json());

    // Calculamos los cortes de la escala usando cuantiles de las tasas.
    // 5 cubetas = 4 cortes en p20, p40, p60, p80.
    const tasas = Object.values(data.registros)
        .map(r => r.tasa)
        .sort((a, b) => a - b);
    const cortes = [0.2, 0.4, 0.6, 0.8].map(p =>
        tasas[Math.floor(tasas.length * p)]
    );

    // Función que devuelve el color de una tasa según los cortes.
    const colorDe = tasa => {
        for (let i = 0; i < cortes.length; i++) {
            if (tasa <= cortes[i]) return PALETA[i];
        }
        return PALETA[PALETA.length - 1];
    };

    // Quitamos la capa anterior si existía (para no acumular).
    if (capaMunicipios) {
        mapa.removeLayer(capaMunicipios);
    }

    // Creamos la nueva capa GeoJSON aplicando el coloreado.
    capaMunicipios = L.geoJSON(geojsonCache, {
        style: feature => {
            // CVEGEO es el código de 5 dígitos: estado(2) + municipio(3).
            const cveStr = feature.properties.CVEGEO
                || feature.properties.cvegeo
                || feature.properties.CVE_MUN;
            const reg = data.registros[parseInt(cveStr, 10)];
            return {
                fillColor: reg ? colorDe(reg.tasa) : "#cccccc",
                weight: 0.6,
                color: "#444",
                fillOpacity: 0.85,
            };
        },
        onEachFeature: (feature, layer) => {
            const cveStr = feature.properties.CVEGEO
                || feature.properties.cvegeo
                || feature.properties.CVE_MUN;
            const reg = data.registros[parseInt(cveStr, 10)];
            const nombre = (feature.properties.NOMGEO
                || feature.properties.nomgeo
                || (reg && reg.municipio)
                || "Municipio");

            const html = reg
                ? `<b>${nombre}</b><br>Carpetas: ${reg.carpetas}<br>Tasa: ${reg.tasa.toFixed(2)}/100k`
                : `<b>${nombre}</b><br><i>sin datos</i>`;
            layer.bindTooltip(html, { className: "tooltip-municipio", sticky: true });
        },
    }).addTo(mapa);

    // Actualizamos el cuadro de resumen y la leyenda.
    actualizarResumen(data, tasas);
    pintarLeyenda(cortes);
}


/* ---------------------------------------------------------------------
 * Resumen rápido del delito (min / max / promedio / municipio top)
 * ------------------------------------------------------------------- */
function actualizarResumen(data, tasas) {
    if (tasas.length === 0) {
        document.getElementById("resumen").innerHTML = "Sin datos.";
        return;
    }
    const max = Math.max(...tasas);
    const min = Math.min(...tasas);
    const promedio = tasas.reduce((a, b) => a + b, 0) / tasas.length;
    const topMun = Object.entries(data.registros)
        .sort((a, b) => b[1].tasa - a[1].tasa)[0][1];

    document.getElementById("resumen").innerHTML =
        `<b>${data.delito.nombre}</b> · ` +
        `tasa máx: ${max.toFixed(2)} (${topMun.municipio}) · ` +
        `mín: ${min.toFixed(2)} · ` +
        `promedio: ${promedio.toFixed(2)}`;
}


/* ---------------------------------------------------------------------
 * Leyenda Leaflet (esquina inferior derecha)
 * ------------------------------------------------------------------- */
let controlLeyenda;
function pintarLeyenda(cortes) {
    if (controlLeyenda) mapa.removeControl(controlLeyenda);

    controlLeyenda = L.control({ position: "bottomright" });
    controlLeyenda.onAdd = () => {
        const div = L.DomUtil.create("div", "leyenda");
        div.innerHTML = "<strong>Tasa /100k</strong><br>";
        for (let i = 0; i < PALETA.length; i++) {
            const desde = i === 0 ? 0 : cortes[i - 1].toFixed(1);
            const hasta = i < cortes.length ? cortes[i].toFixed(1) : "+";
            div.innerHTML += `<span class="barra" style="background:${PALETA[i]}"></span> ${desde}–${hasta}<br>`;
        }
        return div;
    };
    controlLeyenda.addTo(mapa);
}


/* ---------------------------------------------------------------------
 * Arranque al cargar el DOM
 * ------------------------------------------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
    iniciarMapa();
    cargarInicial();
});
