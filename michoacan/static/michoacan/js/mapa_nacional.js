/* =====================================================================
 * mapa_nacional.js — mapa coroplético nacional (32 entidades).
 *
 * Idéntico en estructura a mapa.js pero:
 *   - Métrica: TOTAL DE CARPETAS por entidad (no tasa).
 *   - GeoJSON: states.geojson con properties.state_code (1..32).
 *   - Acotado al territorio mexicano con maxBounds.
 * ===================================================================== */

// Bounding box continental + insular de México (south-west, north-east).
const BOUNDS_MEXICO = [[14.3, -118.6], [32.8, -86.5]];
const PALETA = ["#1a9850", "#a6d96a", "#fee08b", "#fdae61", "#d73027"];

let mapa;
let capaEstados;
let geojsonCache;
let controlLeyenda;

/* ------------------------------------------------------------------ */
function iniciarMapa() {
    mapa = L.map("mapa", {
        maxBounds: BOUNDS_MEXICO,
        maxBoundsViscosity: 1.0,
        minZoom: 5,
        worldCopyJump: false,
    });
    mapa.fitBounds(BOUNDS_MEXICO);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
        maxZoom: 10,
        minZoom: 5,
        bounds: BOUNDS_MEXICO,
    }).addTo(mapa);
}

/* ------------------------------------------------------------------ */
async function cargarInicial() {
    try {
        const [geojson, delitos, periodos] = await Promise.all([
            fetch(window.URL_GEOJSON_NAC).then(r => r.json()),
            fetch(window.URL_API_DELITOS).then(r => r.json()),
            fetch(window.URL_API_PERIODOS).then(r => r.json()),
        ]);
        geojsonCache = geojson;
        llenarSelectorDelitos(delitos.delitos);
        llenarSelectorPeriodos(periodos.periodos);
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
        opt.textContent = p;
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
    const url = window.URL_API_REGS_NAC
        .replace("__ID__", idDelito)
        .replace("__PERIODO__", encodeURIComponent(periodo));
    const data = await fetch(url).then(r => r.json());

    const carpetas = Object.values(data.registros)
        .map(r => r.carpetas)
        .sort((a, b) => a - b);
    const cortes = calcularCortes(carpetas);

    const colorDe = n => {
        for (let i = 0; i < cortes.length; i++) {
            if (n <= cortes[i]) return PALETA[i];
        }
        return PALETA[PALETA.length - 1];
    };

    if (capaEstados) mapa.removeLayer(capaEstados);

    capaEstados = L.geoJSON(geojsonCache, {
        style: feature => {
            // El GeoJSON usa "state_code" (entero 1..32).
            const cve = parseInt(
                feature.properties.state_code
                || feature.properties.CVE_ENT
                || feature.properties.cve_ent,
                10
            );
            const reg = data.registros[String(cve)];
            return {
                fillColor: reg ? colorDe(reg.carpetas) : "#cccccc",
                weight: 0.8,
                color: "#333",
                fillOpacity: 0.85,
            };
        },
        onEachFeature: (feature, layer) => {
            const cve = parseInt(
                feature.properties.state_code
                || feature.properties.CVE_ENT
                || feature.properties.cve_ent,
                10
            );
            const reg = data.registros[String(cve)];
            const nombre = (reg && reg.entidad)
                || feature.properties.state_name
                || feature.properties.NOM_ENT
                || "Entidad";
            const html = reg
                ? `<b>${nombre}</b><br>Carpetas: ${reg.carpetas.toLocaleString()}`
                : `<b>${nombre}</b><br><i>sin datos</i>`;
            layer.bindTooltip(html, { className: "tooltip-municipio", sticky: true });
        },
    }).addTo(mapa);

    actualizarResumen(data, carpetas);
    pintarLeyenda(cortes, "Carpetas totales");
}

/* ------------------------------------------------------------------ */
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
    while (limpios.length < 4) limpios.push(limpios[limpios.length - 1] + 1);
    return limpios;
}

/* ------------------------------------------------------------------ */
function actualizarResumen(data, carpetas) {
    if (!carpetas.length) {
        document.getElementById("resumen").innerHTML = "Sin datos para este periodo.";
        return;
    }
    const total = carpetas.reduce((a, b) => a + b, 0);
    const max = Math.max(...carpetas);
    const top = Object.entries(data.registros)
        .sort((a, b) => b[1].carpetas - a[1].carpetas)[0][1];
    document.getElementById("resumen").innerHTML =
        `<b>${data.delito.nombre}</b> · total nacional: ${total.toLocaleString()} carpetas · ` +
        `máx en ${top.entidad} (${top.carpetas.toLocaleString()})`;
}

/* ------------------------------------------------------------------ */
function pintarLeyenda(cortes, titulo) {
    if (controlLeyenda) mapa.removeControl(controlLeyenda);
    controlLeyenda = L.control({ position: "bottomright" });
    controlLeyenda.onAdd = () => {
        const div = L.DomUtil.create("div", "leyenda");
        div.innerHTML = `<strong>${titulo}</strong><br>`;
        const mostrados = new Set();
        for (let i = 0; i < PALETA.length; i++) {
            const desde = i === 0 ? 0 : cortes[i - 1];
            const hasta = i < cortes.length ? cortes[i] : null;
            const key = `${desde}-${hasta === null ? "+" : hasta}`;
            if (mostrados.has(key)) continue;
            mostrados.add(key);
            const dt = Math.round(desde).toLocaleString();
            const ht = hasta === null ? "+" : Math.round(hasta).toLocaleString();
            div.innerHTML += `<span class="barra" style="background:${PALETA[i]}"></span> ${dt}–${ht}<br>`;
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
