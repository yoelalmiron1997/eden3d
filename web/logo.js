// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// "Llavero desde tu logo": el logo redondo de una marca (frente) y, si se quiere, otro para el
// dorso (Instagram, WhatsApp…). Sale un llavero de dos caras para la A1 mini con AMS lite:
// en "Misma capa" los colores quedan al ras; "En relieve" el dibujo del frente sobresale.
// El motor es JavaScript puro (logo-motor.js): no usa Pyodide ni el servidor, y las imágenes
// nunca salen del navegador.
import * as THREE from "three";
import * as M from "./logo-motor.js";
import { montarMakes } from "./makes.js";
import { Viewer, SCENES } from "./viewer.js";
import { mountAccount, openLogin } from "./auth-ui.js";
import { onAuth, snapshot } from "./auth.js";
import { botonesPremium, avisarLimite } from "./premium.js";
import { conCupo, cupo, registrarDescarga, avisarCupo, montarCupo, LimiteError, LIMITE_DIARIO } from "./planes.js";

const HERRAMIENTA = "logo";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, d = 1) => (+v).toFixed(d).replace(".", ",");
const DENSIDAD_PLA = 1.24;       // g/cm³
const CELDA_VISTA = 0.15;        // mm (vista); el archivo sale a 0,1 mm
const CELDA_ARCHIVO = 0.1;

// estado visible para los tests e2e (window.__logo)
const state = { ready: true, busy: false, prep: null, imgs: [null, null], summary: null, builds: 0, errors: [],
  auth: null, scene: "estudio", modo: "plano", colores: {}, lastDownload: null };
window.__logo = state;

// ------------------------------------------------------------------ visor
const viewer = new Viewer($("viewer"));
viewer.viewDist = 1.1;
viewer.viewDir = new THREE.Vector3(-0.2, 1.25, 0.9);
for (let f = 1; f <= 4; f++)
  viewer.mats["COLOR" + f] = new THREE.MeshStandardMaterial({ color: 0x888888, roughness: 0.55, metalness: 0, side: THREE.DoubleSide });
window.__logoViewer = viewer;
// normales con quiebre: techo, piso y paredes por separado (bordes nítidos, como la medalla)
viewer.geom = (p) => {
  const P = p.positions, I = p.indices;
  const nv = P.length / 3, mapa = new Map(), pos = [], idx = [];
  const v = (i, k) => P[3 * i + k];
  for (let t = 0; t < I.length; t += 3) {
    const a = I[t], b = I[t + 1], c = I[t + 2];
    const ux = v(b, 0) - v(a, 0), uy = v(b, 1) - v(a, 1), uz = v(b, 2) - v(a, 2);
    const wx = v(c, 0) - v(a, 0), wy = v(c, 1) - v(a, 1), wz = v(c, 2) - v(a, 2);
    const nz = ux * wy - uy * wx, nn = Math.hypot(uy * wz - uz * wy, uz * wx - ux * wz, nz) || 1;
    const grupo = Math.abs(nz / nn) > 0.7 ? (nz > 0 ? 1 : 2) : 0;
    for (const i of [a, b, c]) {
      const key = grupo * nv + i;
      let j = mapa.get(key);
      if (j === undefined) { j = pos.length / 3; mapa.set(key, j); pos.push(v(i, 0), v(i, 1), v(i, 2)); }
      idx.push(j);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(new THREE.BufferAttribute(new Uint32Array(idx), 1));
  g.computeVertexNormals();
  return g;
};
Object.defineProperty(state, "viewer", { get: () => ({
  meshes: viewer.model.children.filter((m) => m.isMesh).map((m) => m.name), triangles: viewer.triangles,
}) });

// ------------------------------------------------------------------ utilidades de la página
function setStatus(text, kind = "") {
  const s = document.querySelector("[data-testid=estado]");
  s.textContent = text;
  s.className = "status " + kind;
}
function setBusy(on, text = "Calculando…") {
  state.busy = on;
  $("busy").hidden = !on;
  $("busy-text").textContent = text;
  const ok = !on && !!state.summary?.valid;
  for (const id of ["dl3mf", "dlstl", "photo"]) $(id).disabled = !ok;
}
const espera = () => new Promise((r) => setTimeout(r, 20));

// ------------------------------------------------------------------ imágenes
async function cargarImagen(i, src, nombre) {
  const im = new Image();
  im.decoding = "async";
  im.src = src;
  try { await im.decode(); } catch { throw new Error("No pude leer esa imagen. Probá con un PNG o JPG."); }
  const max = 1600, k = Math.min(1, max / Math.max(im.naturalWidth, im.naturalHeight));
  const cv = document.createElement("canvas");
  cv.width = Math.round(im.naturalWidth * k);
  cv.height = Math.round(im.naturalHeight * k);
  const cx = cv.getContext("2d", { willReadFrequently: true });
  cx.fillStyle = "#fff";
  cx.fillRect(0, 0, cv.width, cv.height);
  cx.drawImage(im, 0, 0, cv.width, cv.height);
  state.imgs[i] = { canvas: cv, data: cx.getImageData(0, 0, cv.width, cv.height), nombre };
  const d = $("drop" + i);
  d.querySelector(".lg-ph").hidden = true;
  let p = d.querySelector("img");
  if (!p) { p = document.createElement("img"); d.appendChild(p); }
  p.src = src;
  p.alt = i ? "Dorso" : "Frente";
  if (!d.querySelector(".lg-x")) {
    const x = Object.assign(document.createElement("button"), { type: "button", className: "lg-x", textContent: "×", title: "Quitar" });
    x.dataset.testid = i ? "quitar-dorso" : "quitar-frente";
    x.addEventListener("click", (ev) => { ev.preventDefault(); ev.stopPropagation(); quitar(i); });
    d.appendChild(x);
  }
}
function quitar(i) {
  state.imgs[i] = null;
  const d = $("drop" + i);
  d.querySelectorAll("img,.lg-x").forEach((n) => n.remove());
  d.querySelector(".lg-ph").hidden = false;
  $("file" + i).value = "";
  analizar();
}
async function desdeArchivo(i, file) {
  if (!file) return;
  if (!/^image\//.test(file.type)) { setStatus("Ese archivo no es una imagen.", "err"); return; }
  try {
    await cargarImagen(i, URL.createObjectURL(file), file.name);
    await analizar();
  } catch (e) { setStatus(e.message, "err"); }
}
for (const i of [0, 1]) {
  $("file" + i).addEventListener("change", (e) => desdeArchivo(i, e.target.files[0]));
  const d = $("drop" + i);
  d.addEventListener("dragover", (e) => { e.preventDefault(); d.classList.add("over"); });
  d.addEventListener("dragleave", () => d.classList.remove("over"));
  d.addEventListener("drop", (e) => { e.preventDefault(); d.classList.remove("over"); desdeArchivo(i, e.dataTransfer.files[0]); });
}
$("ejemplo").addEventListener("click", async () => {
  setBusy(true, "Cargando el ejemplo…");
  try {
    await cargarImagen(0, "assets/herramientas/logo/ejemplo-frente.webp", "ejemplo-frente");
    await cargarImagen(1, "assets/herramientas/logo/ejemplo-dorso.webp", "ejemplo-dorso");
  } catch (e) { setStatus(e.message, "err"); }
  setBusy(false);
  await analizar();
});
for (const b of document.querySelectorAll("[data-copiar]")) {
  b.addEventListener("click", async () => {
    const t = $(b.dataset.copiar);
    try { await navigator.clipboard.writeText(t.value); } catch { t.select(); document.execCommand("copy"); }
    const antes = b.textContent;
    b.textContent = "Copiado ✓";
    setTimeout(() => { b.textContent = antes; }, 1600);
  });
}

// lo que el motor necesita de cada imagen: el recorte cuadrado del círculo, con suavizado
function recortador(cv) {
  return (box) => {
    const c = document.createElement("canvas");
    c.width = c.height = M.SRC;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.imageSmoothingQuality = "high";
    x.drawImage(cv, box.x0, box.y0, box.x1 - box.x0 + 1, box.y1 - box.y0 + 1, 0, 0, M.SRC, M.SRC);
    return x.getImageData(0, 0, M.SRC, M.SRC).data;
  };
}

async function analizar() {
  if (!state.imgs[0]) {
    state.prep = null; state.summary = null;
    viewer.model.clear();
    $("pal").innerHTML = "";
    $("facts").innerHTML = ""; $("warnings").innerHTML = ""; $("sku").textContent = "—";
    pintarCaras(null);
    setBusy(false);
    setStatus(state.imgs[1] ? "Falta el logo del frente." : "Subí el logo del frente o probá con el ejemplo.");
    return;
  }
  setBusy(true, "Buscando los colores…");
  await espera();
  try {
    const lista = state.imgs.filter(Boolean);
    state.prep = M.prepare(lista.map((x) => x.data), +$("k").value, lista.map((x) => recortador(x.canvas)));
    state.colores = {};
    pintarPaleta();
  } catch (e) {
    state.errors.push(String(e));
    setStatus("No pude analizar la imagen: " + e.message, "err");
    setBusy(false);
    return;
  }
  setBusy(false);
  await build(true);
}
$("k").addEventListener("change", () => state.imgs[0] && analizar());

// ------------------------------------------------------------------ paleta
const hex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const colorDe = (ci) => state.colores[ci] || hex(state.prep.pal[ci]);
function rolDe(ci) {
  const P = state.prep;
  return ci === P.dark ? "contorno y núcleo" : ci === P.sides[0].info.bg ? "fondo" : "detalle";
}
function pintarPaleta() {
  const P = state.prep;
  const orden = P.pal.map((_, i) => i).sort((a, b) => P.ext[a] - P.ext[b]);
  $("pal").innerHTML = orden.map((ci) => `<div class="lg-sw" data-testid="filamento-${P.ext[ci]}">
      <input type="color" value="${colorDe(ci)}" data-ci="${ci}" title="Color de la vista (no cambia el archivo)" aria-label="Color del filamento ${P.ext[ci]}">
      <span><b>Filamento ${P.ext[ci]}</b> · ${rolDe(ci)}</span><code>${hex(P.pal[ci]).toUpperCase()}</code></div>`).join("");
  pintarMateriales();
}
$("pal").addEventListener("input", (ev) => {
  const t = ev.target.closest("input[type=color]");
  if (!t) return;
  state.colores[+t.dataset.ci] = t.value;
  pintarMateriales();
  if (state.vista) pintarCaras(state.vista);
});
function pintarMateriales() {
  const P = state.prep;
  if (!P) return;
  P.pal.forEach((_, ci) => viewer.mats["COLOR" + P.ext[ci]].color.set(colorDe(ci)));
}

// ------------------------------------------------------------------ opciones
const SL = { diam: [0, " mm"], outline: [1, " mm"], tColor: [1, " mm"], tCore: [1, " mm"], relieve: [1, " mm"],
  holeD: [1, " mm"], holeRim: [1, " mm"], holeGap: [1, " mm"], holeDown: [1, " mm"], s0: [1, " %"], s1: [1, " %"] };
function opts(cell) {
  const p = {
    cell, modo: state.modo, relieve: +$("relieve").value, escalonado: $("escalonado").checked,
    diam: +$("diam").value, outline: +$("outline").value, tColor: +$("tColor").value, tCore: +$("tCore").value,
    hole: { on: $("holeOn").checked, d: +$("holeD").value, rim: +$("holeRim").value, gap: +$("holeGap").value, down: +$("holeDown").value },
  };
  const sides = state.prep.sides;
  if ($("auto").checked) {
    p.scales = sides.map((s) => M.autoScale(p, s));
    p.scales.forEach((s, i) => { $("s" + i).value = s * 100; $("o-s" + i).textContent = sliderText("s" + i); });
  } else p.scales = sides.map((_, i) => +$("s" + i).value / 100);
  return p;
}
function sliderText(k) {
  const [d, u] = SL[k];
  return num($(k).value, d) + u;
}

function ui() {
  for (const b of document.querySelectorAll("[data-modo]")) b.setAttribute("aria-pressed", String(b.dataset.modo === state.modo));
  const rel = state.modo === "relieve";
  $("relieve-row").hidden = !rel;
  $("escalonado-row").hidden = !rel;
  $("modo-hint").textContent = rel
    ? "El fondo del frente queda abajo y los textos, el dibujo y el contorno sobresalen. El dorso va contra la cama: queda plano y liso."
    : "Todo al ras: los colores van en las últimas capas de cada cara, como un sticker. Es la opción más prolija para textos chicos.";
  $("s0").disabled = $("s1").disabled = $("auto").checked;
}

// ------------------------------------------------------------------ armar
let pendiente = false;
async function build(refit = false) {
  if (!state.prep) return;
  if (state.busy) { pendiente = true; return; }
  setBusy(true, "Armando el llavero…");
  await espera();
  const t0 = performance.now();
  try {
    const p = opts(CELDA_VISTA);
    const r = M.generate(state.prep, p);
    const mallas = M.porFilamento(r.parts);
    viewer.showModel(mallas.map((m) => ({ name: "COLOR" + m.ext, positions: m.v, indices: m.t })), null, refit);
    pintarMateriales();
    state.vista = r.G;
    pintarCaras(r.G);
    state.summary = resumen(p, r, mallas, performance.now() - t0);
    state.builtOpts = p;
    mostrarReporte(state.summary);
    state.builds++;
    setStatus(`Listo · ${num(state.summary.seconds, 2)} s`, "ok");
  } catch (e) {
    state.errors.push(String(e));
    state.summary = null;
    setStatus("Error: " + e.message, "err");
  } finally {
    setBusy(false);
  }
  if (pendiente) { pendiente = false; build(); }
}

function resumen(p, r, mallas, ms) {
  const P = state.prep, dos = P.sides.length > 1;
  const fil = mallas.map((m) => ({ ext: m.ext, ci: m.ci, color: hex(P.pal[m.ci]), rol: rolDe(m.ci),
    gramos: M.volumen(m) / 1000 * DENSIDAD_PLA }));
  const avisos = [];
  if (p.hole.on && M.collides(p, P.sides, p.scales)) avisos.push("El agujero toca el dibujo: achicá el dibujo o activá el tamaño automático.");
  if (p.hole.on && p.scales[0] <= 0.6) avisos.push("El dibujo quedó muy chico para que entre el agujero: probá un agujero más chico o bajalo.");
  if (p.hole.on && p.hole.d < 3) avisos.push("Agujero chico: entra una anilla fina, no una argolla gruesa.");
  if (p.outline < 0.6) avisos.push("Contorno muy fino: con boquilla 0,4 puede salir cortado.");
  if (p.diam < 50) avisos.push("A este tamaño los textos chicos pueden quedar empastados: mejor 55 mm o más.");
  if (P.pal.length > 4) avisos.push("Más de 4 colores: el AMS lite lleva 4.");
  return {
    valid: true, sku: `LLAVERO-LOGO-${p.diam}-${p.modo === "relieve" ? "REL" : "PLANO"}`,
    modo: p.modo, diam: p.diam, alto: r.total, dos, escalas: p.scales, agujero: p.hole.on ? p.hole.d : 0,
    filamentos: fil, gramos: fil.reduce((s, f) => s + f.gramos, 0), warnings: avisos,
    triangulos: mallas.reduce((s, m) => s + m.t.length / 3, 0), seconds: ms / 1000,
  };
}

function mostrarReporte(s) {
  $("sku").textContent = s.sku;
  const facts = [
    ["Medidas", `Ø ${s.diam} mm · ${num(s.alto)} mm de espesor`, "f-medidas"],
    ["Estilo", s.modo === "relieve" ? `En relieve · ${num($("relieve").value)} mm` : "Misma capa (al ras)", "f-estilo"],
    ["Caras", s.dos ? "Frente y dorso" : "Solo frente", "f-caras"],
    ["Agujero", s.agujero ? `Ø ${num(s.agujero)} mm` : "Sin agujero", "f-agujero"],
    ["Dibujo", s.escalas.map((x, i) => `${i ? "dorso" : "frente"} ${Math.round(x * 100)} %`).join(" · "), "f-dibujo"],
    ["Filamento", `${num(s.gramos)} g en total`, "f-gramos"],
  ];
  $("facts").innerHTML = facts.map(([k, v, t]) => `<div><dt>${k}</dt><dd data-testid="${t}">${v}</dd></div>`).join("")
    + s.filamentos.map((f) => `<div class="minor"><dt>Filamento ${f.ext}</dt><dd data-testid="f-fil-${f.ext}">
      <span class="lg-dot" style="background:${f.color}"></span>${esc(f.rol)} · ${num(f.gramos)} g</dd></div>`).join("");
  $("warnings").innerHTML = s.warnings.map((w) => `<li>${esc(w)}</li>`).join("");
}

// las dos caras vistas de frente (el dorso, como se ve al darlo vuelta)
function pintarCaras(G) {
  for (const i of [0, 1]) {
    const cv = $("cv" + i), cx = cv.getContext("2d");
    cx.clearRect(0, 0, cv.width, cv.height);
    if (!G || i >= G.grids.length) {
      cx.fillStyle = "rgba(128,128,128,.8)";
      cx.font = "600 20px system-ui, sans-serif";
      cx.textAlign = "center";
      cx.fillText(!G ? "Esperando el logo" : "Sin dorso: del color del núcleo", cv.width / 2, cv.height / 2);
      continue;
    }
    const { N } = G, g = G.grids[i], P = state.prep;
    const rgb = P.pal.map((_, ci) => { const h = colorDe(ci); return [1, 3, 5].map((o) => parseInt(h.substr(o, 2), 16)); });
    const id = new ImageData(N, N);
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const v = g[(N - 1 - y) * N + (i ? N - 1 - x : x)];
      if (v < 0) continue;
      const o = (y * N + x) * 4, c = rgb[v];
      id.data[o] = c[0]; id.data[o + 1] = c[1]; id.data[o + 2] = c[2]; id.data[o + 3] = 255;
    }
    const tmp = document.createElement("canvas");
    tmp.width = tmp.height = N;
    tmp.getContext("2d").putImageData(id, 0, 0);
    cx.imageSmoothingEnabled = true;
    cx.imageSmoothingQuality = "high";
    cx.drawImage(tmp, 0, 0, cv.width, cv.height);
  }
}

// ------------------------------------------------------------------ descargas
function save(name, data, mime) {
  const url = URL.createObjectURL(data instanceof Blob ? data : new Blob([data], { type: mime }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

async function download(kind) {
  if (state.busy || !state.summary?.valid) return;
  if (!state.auth?.perms.download) {
    openLogin("Ingresá o creá tu cuenta gratis para descargar los archivos para imprimir.");
    return;
  }
  setBusy(true, kind === "3mf" ? "Armando el 3MF para la impresora…" : "Armando los STL…");
  await espera();
  try {
    // plan gratis: 5 archivos por día por herramienta (Premium sin límite); lo anota la base
    if (conCupo() && !snapshot().perms.premium) {
      const c = await cupo(HERRAMIENTA);
      if (c.limite !== null && c.usadas >= c.limite) throw new LimiteError();
    }
    const p = { ...state.builtOpts, cell: CELDA_ARCHIVO };
    const r = M.generate(state.prep, p);
    const base = `llavero_logo_${p.diam}mm_${p.modo}`;
    let name, data;
    if (kind === "3mf") {
      name = base + ".3mf";
      data = await M.zip(M.threeMF(r.parts, 90));
    } else {
      name = base + "_STL.zip";
      data = await M.zip(M.porFilamento(r.parts).map((m) => [`${base}_filamento${m.ext}.stl`, M.stl(m)]));
    }
    if (conCupo()) avisarCupo(HERRAMIENTA, await registrarDescarga(HERRAMIENTA));
    state.lastDownload = { name, bytes: data.size };
    save(name, data, kind === "3mf" ? "model/3mf" : "application/zip");
    setStatus(`Descargado ${name}`, "ok");
  } catch (e) {
    if (e && e.limite) {
      avisarCupo(HERRAMIENTA, { usadas: LIMITE_DIARIO, limite: LIMITE_DIARIO });
      avisarLimite(snapshot());
    }
    state.errors.push(String(e));
    setStatus("Error: " + e.message, "err");
  } finally {
    setBusy(false);
  }
}

function takePhoto() {
  const r = viewer.photo(1080, 1350);
  const a = Object.assign(document.createElement("a"), { href: r.url, download: `${state.summary?.sku || "llavero"}.png` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  state.lastPhoto = { width: r.width, height: r.height };
  setStatus("Foto descargada (1080×1350)", "ok");
}

// ------------------------------------------------------------------ armado de la página
function sceneButtons() {
  $("scenes").innerHTML = Object.entries(SCENES).map(([k, S]) => `
    <button type="button" role="radio" data-k="${k}" data-testid="escena-${k}" aria-pressed="${k === state.scene}">${S.label}</button>`).join("");
}
function sections() {
  const mobile = window.matchMedia("(max-width: 860px)").matches;
  for (const f of document.querySelectorAll("fieldset.sec")) {
    if (mobile && f.hasAttribute("data-closed-mobile")) f.classList.add("closed");
    const lg = f.querySelector("legend");
    lg.setAttribute("role", "button");
    lg.tabIndex = 0;
    lg.dataset.testid = "sec-" + f.dataset.sec;
    const toggle = () => { f.classList.toggle("closed"); lg.setAttribute("aria-expanded", String(!f.classList.contains("closed"))); };
    lg.setAttribute("aria-expanded", String(!f.classList.contains("closed")));
    lg.addEventListener("click", toggle);
    lg.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
  }
}

let tSlider = null;
for (const k of Object.keys(SL)) {
  $(k).addEventListener("input", () => {
    $("o-" + k).textContent = sliderText(k);
    clearTimeout(tSlider);
    tSlider = setTimeout(() => build(k === "diam"), 180);
  });
}
for (const id of ["holeOn", "escalonado"]) $(id).addEventListener("change", () => build());
$("auto").addEventListener("change", () => { ui(); build(); });
for (const b of document.querySelectorAll("[data-modo]")) {
  b.addEventListener("click", () => { state.modo = b.dataset.modo; ui(); build(); });
}
$("dl3mf").addEventListener("click", () => download("3mf"));
$("dlstl").addEventListener("click", () => download("stl"));
botonesPremium(state, [{ el: $("photo"), que: "El render (foto)", accion: () => takePhoto() }]);
$("scenes").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-k]");
  if (!b) return;
  state.scene = b.dataset.k;
  viewer.setScene(state.scene);
  sceneButtons();
});

sections();
sceneButtons();
ui();
pintarCaras(null);
for (const k of Object.keys(SL)) $("o-" + k).textContent = sliderText(k);
mountAccount($("account"));
onAuth((a) => { state.auth = a; });
montarCupo(HERRAMIENTA);
window.addEventListener("error", (e) => state.errors.push(String(e.message)));
setBusy(false);

montarMakes("logo");                             // las fotos de la comunidad, abajo de todo
