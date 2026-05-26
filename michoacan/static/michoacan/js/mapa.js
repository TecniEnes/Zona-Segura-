/* =====================================================================
 * mapa.js — mapa coroplético de los municipios de Michoacán.
 *
 * Flujo:
 *   1) Inicializa Leaflet acotado a Michoacán (maxBounds del estado).
 *   2) Carga GeoJSON de municipios + catálogos (delitos, periodos).
 *   3) Llena selectores; cambios disparan render().
 *   4) render() colorea por TASA usando cuantiles adaptados al delito.
 *
 * El GeoJSON espera properties.CVEGEO (string "16001" = Acuitzio).
 * ===================================================================== */

// Bounding box de Michoacán: south-west y north-east aproximados.
// Acota visualmente para que no se navegue fuera del estado.
const BOUNDS_MICHOACAN = [[17.85, -103.85], [20.45, -100.0]];
const PALETA = ["#1a9850", "#a6d96a", "#fee08b", "#fdae61", "#d73027"];

let mapa;
let capaMunicipios;
let geojsonCache;
let controlLeyenda;

/* ------------------------------------------------------------------ */
function iniciarMapa() {
    mapa = L.map("mapa", {
        maxBounds: BOUNDS_MICHOACAN,
        maxBoundsViscosity: 1.0,   // resistencia total al arrastre fuera
        minZoom: 7,
        worldCopyJump: false,
    });
    mapa.fitBounds(BOUNDS_MICHOACAN);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
        maxZoom: 12,
        minZoom: 7,
        bounds: BOUNDS_MICHOACAN,
    }).addTo(mapa);
}

/* ------------------------------------------------------------------ */
async function cargarInicial() {
    try {
        const [geojson, delitos, periodos] = await Promise.all([
            fetch(window.URL_GEOJSON).then(r => r.json()),
            fetch(window.URL_API_DELITOS).then(r => r.json()),
            fetch(window.URL_API_PERIODOS).then(r => r.json()),
        ]);
        geojsonCache = geojson;
        llenarSelectorDelitos(delitos.delitos);
        llenarSelectorPeriodos(periodos.periodos);
        // Trigger inicial: render con los valores ya en los selectores.
        dispararRender();
    } catch (e) {
        document.getElementById("resumen").textContent =
            "Error cargando datos: " + e.message;
    }
}

/* ------------------------------------------------------------------ */
function llenarSelectorDelitos(delitos) {
    const sel = document.getElementById("selector-delito");
    sel.innerHTML = "";
    // Delitos individuales primero, agregados al final.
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
    const homicidio = delitos.find(d => d.nombre === "Homicidio doloso");
    sel.value = homicidio ? homicidio.id_delito : sel.options[0].value;
    sel.addEventListener("change", dispararRender);
}

function llenarSelectorPeriodos(periodos) {
    const sel = document.getElementById("selector-periodo");
    sel.innerHTML = "";
    if (!periodos.length) {
        sel.innerHTML = "<option>(sin datos)</option>";
        sel.disabled = true;
        return;
    }
    for (const p of periodos) {
        const opt = document.createElement("option");
        opt.value = p;
        opt.textContent = p;   // YYYY-MM legible directamente
        sel.appendChild(opt);
    }
    sel.value = window.PERIODO_INICIAL || periodos[0];
    sel.addEventListener("change", dispararRender);
}

function dispararRender() {
    const idDelito = parseInt(document.getElementById("selector-delito").value, 10);
    const periodo  = document.getElementById("selector-periodo").value;
    if (!isNaN(idDelito) && periodo) render(idDelito, periodo);
}

/* ------------------------------------------------------------------ */
async function render(idDelito, periodo) {
    const url = window.URL_API_REGS
        .replace("__ID__", idDelito)
        .replace("__PERIODO__", encodeURIComponent(periodo));
    const data = await fetch(url).then(r => r.json());

    // --- Escala adaptativa por cuantiles ---
    const tasas = Object.values(data.registros)
        .map(r => r.tasa)
        .sort((a, b) => a - b);
    const cortes = calcularCortes(tasas);

    const colorDe = tasa => {
        for (let i = 0; i < cortes.length; i++) {
            if (tasa <= cortes[i]) return PALETA[i];
        }
        return PALETA[PALETA.length - 1];
    };

    if (capaMunicipios) mapa.removeLayer(capaMunicipios);

    capaMunicipios = L.geoJSON(geojsonCache, {
        style: feature => {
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
            const nombre = feature.properties.NOMGEO
                || feature.properties.nomgeo
                || (reg && reg.municipio)
                || "Municipio";
            const html = reg
                ? `<b>${nombre}</b><br>Carpetas: ${reg.carpetas}<br>Tasa: ${reg.tasa.toFixed(2)}/100k`
                : `<b>${nombre}</b><br><i>sin datos</i>`;
            layer.bindTooltip(html, { className: "tooltip-municipio", sticky: true });
        },
    }).addTo(mapa);

    actualizarResumen(data, tasas);
    pintarLeyenda(cortes, "Tasa /100k");
}

/* ------------------------------------------------------------------ */
/* Calcula cortes p20/p40/p60/p80; si dos cortes consecutivos son
 * iguales (típico cuando hay muchos ceros), se colapsan para que la
 * leyenda no muestre cubetas redundantes "0–0". */
function calcularCortes(valoresOrdenados) {
    if (!valoresOrdenados.length) return [0, 0, 0, 0];
    const ps = [0.2, 0.4, 0.6, 0.8].map(p =>
        valoresOrdenados[Math.floor(valoresOrdenados.length * p)]
    );
    const limpios = [];
    for (const v of ps) {
        if (limpios.length === 0 || v > limpios[limpios.length - 1]) {
            limpios.push(v);
        }
    }
    // Rellenar para mantener PALETA.length = 5 con 4 cortes.
    while (limpios.length < 4) limpios.push(limpios[limpios.length - 1] + 0.01);
    return limpios;
}

/* ------------------------------------------------------------------ */
function actualizarResumen(data, tasas) {
    if (!tasas.length) {
        document.getElementById("resumen").innerHTML = "Sin datos para este periodo.";
        return;
    }
    const max = Math.max(...tasas);
    const min = Math.min(...tasas);
    const promedio = tasas.reduce((a, b) => a + b, 0) / tasas.length;
    const top = Object.entries(data.registros)
        .sort((a, b) => b[1].tasa - a[1].tasa)[0][1];
    document.getElementById("resumen").innerHTML =
        `<b>${data.delito.nombre}</b> · máx ${max.toFixed(2)} (${top.municipio}) · ` +
        `mín ${min.toFixed(2)} · prom ${promedio.toFixed(2)}`;
}

/* ------------------------------------------------------------------ */
function pintarLeyenda(cortes, titulo) {
    if (controlLeyenda) mapa.removeControl(controlLeyenda);
    controlLeyenda = L.control({ position: "bottomright" });
    controlLeyenda.onAdd = () => {
        const div = L.DomUtil.create("div", "leyenda");
        div.innerHTML = `<strong>${titulo}</strong><br>`;
        // Colapsa cubetas con rango duplicado en la leyenda.
        const mostrados = new Set();
        for (let i = 0; i < PALETA.length; i++) {
            const desde = i === 0 ? 0 : cortes[i - 1];
            const hasta = i < cortes.length ? cortes[i] : null;
            const key = `${desde.toFixed(1)}-${hasta === null ? "+" : hasta.toFixed(1)}`;
            if (mostrados.has(key)) continue;
            mostrados.add(key);
            div.innerHTML += `<span class="barra" style="background:${PALETA[i]}"></span> ${desde.toFixed(1)}–${hasta === null ? "+" : hasta.toFixed(1)}<br>`;
        }
        return div;
    };
    controlLeyenda.addTo(mapa);
}

/* ------------------------------------------------------------------ */
document.addEventListener("DOMContentLoaded", () => {
    iniciarMapa();
    cargarInicial();
});
