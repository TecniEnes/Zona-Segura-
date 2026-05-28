/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
 * =====================================================================
 * mapa_nacional.js — mapa coroplético nacional (32 entidades).
 *
 * Flujo:
 *   1) Inicializa Leaflet con tiles CARTO (sin issue de Referer/OSM).
 *   2) Carga GeoJSON de estados + catálogos (delitos, periodos).
 *   3) Render dispara recoloreo + panel "totales" + leyenda.
 *   4) Hover: realza el polígono (clase .activo).
 *   5) Click: pide /api/totales/?cve_entidad=N y llena #detalle-click.
 * ===================================================================== */

const BOUNDS_MEXICO = [[14.3, -118.6], [32.8, -86.5]];
const PALETA = ["#1a9850", "#a6d96a", "#fee08b", "#fdae61", "#d73027"];

let mapa;
let capaEstados;
let geojsonCache;
let controlLeyenda;
let dataActual;          // último payload de api_registros_nacional

/* --------------------------------------------------------------- */
function iniciarMapa() {
    mapa = L.map("mapa", {
        maxBounds: BOUNDS_MEXICO,
        maxBoundsViscosity: 1.0,
        minZoom: 5,
        worldCopyJump: false,
    });
    mapa.fitBounds(BOUNDS_MEXICO);
    // CARTO light_all: tolera ausencia de Referer (OSM standard la
    // bloquea desde HTTP/orígenes sin política definida).
    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png", {
        attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors © <a href="https://carto.com/attributions">CARTO</a>',
        subdomains: "abcd",
        maxZoom: 10,
        minZoom: 5,
        bounds: BOUNDS_MEXICO,
    }).addTo(mapa);
}

/* --------------------------------------------------------------- */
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

/* Formatea "2026-04" -> "Abril 2026" */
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
    const url = window.URL_API_REGS_NAC
        .replace("__ID__", idDelito)
        .replace("__PERIODO__", encodeURIComponent(periodo));
    const data = await fetch(url).then(r => r.json());
    dataActual = data;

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

    // Si ya hay capa, NO la borramos: actualizamos su estilo para que
    // la transición CSS anime el cambio de color suavemente.
    if (capaEstados) {
        capaEstados.eachLayer(layer => {
            const cve = obtenerCveEntidad(layer.feature);
            const reg = data.registros[String(cve)];
            layer.setStyle({
                fillColor: reg ? colorDe(reg.carpetas) : "#cccccc",
            });
            actualizarTooltip(layer, cve, reg);
        });
    } else {
        capaEstados = L.geoJSON(geojsonCache, {
            style: feature => estiloBase(feature, data, colorDe),
            onEachFeature: (feature, layer) =>
                ligarEventos(feature, layer, data, "entidad"),
        }).addTo(mapa);
    }

    actualizarResumen(data, carpetas);
    pintarLeyenda(cortes, "Carpetas totales");
    cargarPanelTotales();
}

function obtenerCveEntidad(feature) {
    return parseInt(
        feature.properties.state_code
        || feature.properties.CVE_ENT
        || feature.properties.cve_ent,
        10
    );
}

function estiloBase(feature, data, colorDe) {
    const cve = obtenerCveEntidad(feature);
    const reg = data.registros[String(cve)];
    return {
        fillColor: reg ? colorDe(reg.carpetas) : "#cccccc",
        weight: 0.8,
        color: "#333",
        fillOpacity: 0.85,
    };
}

function actualizarTooltip(layer, cve, reg) {
    const nombre = (reg && reg.entidad)
        || layer.feature.properties.state_name
        || "Entidad";
    const html = reg
        ? `<b>${nombre}</b><br>Carpetas: ${reg.carpetas.toLocaleString()}`
        : `<b>${nombre}</b><br><i>sin datos</i>`;
    if (layer.getTooltip()) layer.setTooltipContent(html);
    else layer.bindTooltip(html, { className: "tooltip-municipio", sticky: true });
}

function ligarEventos(feature, layer, data, tipo) {
    const cve = obtenerCveEntidad(feature);
    const reg = data.registros[String(cve)];
    actualizarTooltip(layer, cve, reg);

    layer.on({
        mouseover: e => e.target._path && e.target._path.classList.add("activo"),
        mouseout:  e => e.target._path && e.target._path.classList.remove("activo"),
        click:     () => mostrarDetalle(tipo, cve, reg ? reg.entidad : "(sin datos)"),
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
    while (limpios.length < 4) limpios.push(limpios[limpios.length - 1] + 1);
    return limpios;
}

function actualizarResumen(data, carpetas) {
    if (!carpetas.length) {
        document.getElementById("resumen").innerHTML = "Sin datos para este periodo.";
        return;
    }
    const total = carpetas.reduce((a, b) => a + b, 0);
    const top = Object.entries(data.registros)
        .sort((a, b) => b[1].carpetas - a[1].carpetas)[0][1];
    document.getElementById("resumen").innerHTML =
        `<b>${data.delito.nombre}</b> · total nacional: ${total.toLocaleString()} carpetas · ` +
        `máx en ${top.entidad} (${top.carpetas.toLocaleString()})`;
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

/* --------------------------------------------------------------- */
/* Panel "Total por clasificación" — agregado nacional del periodo */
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
/* Click en una entidad: pide su desglose y lo muestra */
async function mostrarDetalle(tipo, cve, nombreFallback) {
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
