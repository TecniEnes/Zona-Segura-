/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
 * =====================================================================
 * mapa.js — mapa coroplético de los 113 municipios de Michoacán.
 *
 * Estructura idéntica a mapa_nacional.js pero:
 *   - Métrica = tasa /100k (no carpetas absolutas).
 *   - Match por CVEGEO (5 dígitos) en lugar de state_code.
 *   - Acotado al estado, no al país.
 *   - Click en municipio: pide /api/totales/?cve_municipio=N.
 * ===================================================================== */

const BOUNDS_MICHOACAN = [[17.85, -103.85], [20.45, -100.0]];
const PALETA = ["#1a9850", "#a6d96a", "#fee08b", "#fdae61", "#d73027"];

let mapa;
let capaMunicipios;
let geojsonCache;
let controlLeyenda;
let dataActual;

/* --------------------------------------------------------------- */
function iniciarMapa() {
    mapa = L.map("mapa", {
        maxBounds: BOUNDS_MICHOACAN,
        maxBoundsViscosity: 1.0,
        minZoom: 7,
        worldCopyJump: false,
    });
    mapa.fitBounds(BOUNDS_MICHOACAN);
    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png", {
        attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors © <a href="https://carto.com/attributions">CARTO</a>',
        subdomains: "abcd",
        maxZoom: 12,
        minZoom: 7,
        bounds: BOUNDS_MICHOACAN,
    }).addTo(mapa);
}

/* --------------------------------------------------------------- */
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
        dispararRender();
    } catch (e) {
        document.getElementById("resumen").textContent =
            "Error cargando datos: " + e.message;
    }
}

/* --------------------------------------------------------------- */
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
        opt.textContent = formatearPeriodo(p);
        sel.appendChild(opt);
    }
    sel.value = window.PERIODO_INICIAL || periodos[0];
    sel.addEventListener("change", () => {
        dispararRender();
        cargarPanelTotales();
    });
}

function formatearPeriodo(p) {
    const meses = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                   "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
    const [y, m] = p.split("-").map(Number);
    return `${meses[m] || p} ${y}`;
}

function dispararRender() {
    const idDelito = parseInt(document.getElementById("selector-delito").value, 10);
    const periodo  = document.getElementById("selector-periodo").value;
    if (!isNaN(idDelito) && periodo) render(idDelito, periodo);
}

/* --------------------------------------------------------------- */
async function render(idDelito, periodo) {
    const url = window.URL_API_REGS
        .replace("__ID__", idDelito)
        .replace("__PERIODO__", encodeURIComponent(periodo));
    const data = await fetch(url).then(r => r.json());
    dataActual = data;

    const tasas = Object.values(data.registros)
        .map(r => r.tasa)
        .sort((a, b) => a - b);
    const cortes = calcularCortes(tasas);
    const colorDe = t => {
        for (let i = 0; i < cortes.length; i++) {
            if (t <= cortes[i]) return PALETA[i];
        }
        return PALETA[PALETA.length - 1];
    };

    if (capaMunicipios) {
        capaMunicipios.eachLayer(layer => {
            const cve = obtenerCveMunicipio(layer.feature);
            const reg = data.registros[String(cve)];
            layer.setStyle({
                fillColor: reg ? colorDe(reg.tasa) : "#cccccc",
            });
            actualizarTooltip(layer, cve, reg);
        });
    } else {
        capaMunicipios = L.geoJSON(geojsonCache, {
            style: feature => estiloBase(feature, data, colorDe),
            onEachFeature: (feature, layer) => ligarEventos(feature, layer, data),
        }).addTo(mapa);
    }

    actualizarResumen(data, tasas);
    pintarLeyenda(cortes, "Tasa /100k");
    cargarPanelTotales();
}

function obtenerCveMunicipio(feature) {
    return parseInt(
        feature.properties.CVEGEO
        || feature.properties.cvegeo
        || feature.properties.CVE_MUN,
        10
    );
}

function estiloBase(feature, data, colorDe) {
    const cve = obtenerCveMunicipio(feature);
    const reg = data.registros[String(cve)];
    return {
        fillColor: reg ? colorDe(reg.tasa) : "#cccccc",
        weight: 0.6,
        color: "#444",
        fillOpacity: 0.85,
    };
}

function actualizarTooltip(layer, cve, reg) {
    const nombre = layer.feature.properties.NOMGEO
        || layer.feature.properties.nomgeo
        || (reg && reg.municipio)
        || "Municipio";
    const html = reg
        ? `<b>${nombre}</b><br>Carpetas: ${reg.carpetas}<br>Tasa: ${reg.tasa.toFixed(2)}/100k`
        : `<b>${nombre}</b><br><i>sin datos</i>`;
    if (layer.getTooltip()) layer.setTooltipContent(html);
    else layer.bindTooltip(html, { className: "tooltip-municipio", sticky: true });
}

function ligarEventos(feature, layer, data) {
    const cve = obtenerCveMunicipio(feature);
    const reg = data.registros[String(cve)];
    actualizarTooltip(layer, cve, reg);

    layer.on({
        mouseover: e => e.target._path && e.target._path.classList.add("activo"),
        mouseout:  e => e.target._path && e.target._path.classList.remove("activo"),
        click:     () => mostrarDetalle("municipio", cve),
    });
}

/* --------------------------------------------------------------- */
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
    while (limpios.length < 4) limpios.push(limpios[limpios.length - 1] + 0.01);
    return limpios;
}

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

/* --------------------------------------------------------------- */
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
            const key = `${desde.toFixed(1)}-${hasta === null ? "+" : hasta.toFixed(1)}`;
            if (mostrados.has(key)) continue;
            mostrados.add(key);
            div.innerHTML += `<span class="barra" style="background:${PALETA[i]}"></span> ${desde.toFixed(1)}–${hasta === null ? "+" : hasta.toFixed(1)}<br>`;
        }
        return div;
    };
    controlLeyenda.addTo(mapa);
}

/* --------------------------------------------------------------- */
/* Panel "Total por clasificación" — agregado de Michoacán */
async function cargarPanelTotales() {
    const periodo = document.getElementById("selector-periodo").value;
    const url = window.URL_API_TOTALES.replace("__PERIODO__", encodeURIComponent(periodo));
    try {
        const data = await fetch(url).then(r => r.json());
        renderTabla(document.getElementById("tabla-totales"), data.totales);
        document.getElementById("titulo-panel").textContent =
            `${data.ambito.nombre} · ${formatearPeriodo(periodo)}`;
    } catch (e) {
        document.getElementById("tabla-totales").textContent = "Error: " + e.message;
    }
}

function renderTabla(contenedor, totales) {
    if (!totales || totales.length === 0) {
        contenedor.innerHTML = "<em class='text-muted'>Sin datos.</em>";
        return;
    }
    const max = Math.max(...totales.map(t => t.carpetas));
    const ul = document.createElement("ul");
    ul.className = "tabla-totales";

    for (const t of totales) {
        const li = document.createElement("li");
        if (t.es_total_agregado) li.classList.add("agregado");
        const pct = max > 0 ? (t.carpetas / max) : 0;
        li.innerHTML = `
            <span class="nombre">${t.nombre}</span>
            <span class="valor">${t.carpetas.toLocaleString()}</span>
            <div class="barra-prop" style="transform: scaleX(${pct.toFixed(3)})"></div>
        `;
        ul.appendChild(li);
    }
    contenedor.innerHTML = "";
    contenedor.appendChild(ul);
}

/* --------------------------------------------------------------- */
async function mostrarDetalle(tipo, cve) {
    const periodo = document.getElementById("selector-periodo").value;
    const param = tipo === "municipio" ? "cve_municipio" : "cve_entidad";
    const url = `/michoacan/api/totales/?periodo=${encodeURIComponent(periodo)}&${param}=${cve}`;
    const det = document.getElementById("detalle-click");
    det.classList.add("cargado");
    det.innerHTML = "Cargando…";
    try {
        const data = await fetch(url).then(r => r.json());
        const total = data.totales.find(t => t.es_total_agregado);
        const top3 = data.totales
            .filter(t => !t.es_total_agregado)
            .slice(0, 3);
        det.innerHTML = `
            <div class="titulo">${data.ambito.nombre}</div>
            <div class="meta">${formatearPeriodo(periodo)} · ${data.totales.length} clasificaciones</div>
            ${total ? `<div><b>Total de delitos:</b> ${total.carpetas.toLocaleString()} carpetas</div>` : ""}
            <hr class="my-2">
            <div class="text-muted small mb-1">Top 3 delitos individuales:</div>
            <ol class="ps-3 mb-2">
                ${top3.map(t => `<li>${t.nombre}: <b>${t.carpetas.toLocaleString()}</b></li>`).join("")}
            </ol>
        `;
    } catch (e) {
        det.innerHTML = `<em class="text-danger">Error: ${e.message}</em>`;
    }
}

/* --------------------------------------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
    iniciarMapa();
    cargarInicial();
});
