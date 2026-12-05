// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// "Medallas": texto arriba y abajo, el número (o una pelota, una estrella) en el centro y una
// lista de centros con su cantidad ("1 x10", "2 x10"…): salen todas las medallas acomodadas en
// las placas de la impresora, en un color o con el relieve de otro color.
import * as THREE from "three";
import { pantallaCarga } from "./cargando.js";
import { tomarWorker } from "./motor-temprano.js";
import { montarCotizador } from "./cotizador.js";
import { montarHistorial } from "./historial.js";
import { botonesPremium } from "./premium.js";
import { exportar } from "./servidor.js";
import { Viewer, SCENES } from "./viewer.js";
import { buildImpresora } from "./impresora3d.js";
import { mountAccount, openLogin } from "./auth-ui.js";
import { onAuth } from "./auth.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, d = 1) => (+v).toFixed(d).replace(".", ",");

// estado visible para los tests e2e (window.__medallas)
const state = { ready: false, busy: false, info: null, summary: null, parts: [], builds: 0, errors: [],
  auth: null, scene: "estudio", modo: "medalla", placa: 0, placaVista: null };
window.__medallas = state;

// ------------------------------------------------------------------ worker
const worker = tomarWorker("medallas-worker.js");      // ya arrancó en el <head>
pantallaCarga({ motor: "medallas", worker, estado: state });
let seq = 0;
const pending = new Map();
worker.onmessage = (ev) => {
  const { id, ok, result, error } = ev.data;
  const p = pending.get(id);
  if (!p) return;
  pending.delete(id);
  ok ? p.resolve(result) : p.reject(new Error(error));
};
function call(type, payload = {}) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, type, ...payload });
  });
}

const viewer = new Viewer($("viewer"));
viewer.viewDist = 1.05;
viewer.viewDir = new THREE.Vector3(-0.15, 1.3, 0.85);      // bastante desde arriba: los textos se leen
// PLA "seda" dorado: un poco de brillo metálico
viewer.mats.MEDALLA = new THREE.MeshStandardMaterial({ color: 0xd4a017, roughness: 0.38, metalness: 0.35, side: THREE.DoubleSide });
viewer.mats.RELIEVE = new THREE.MeshStandardMaterial({ color: 0xd4a017, roughness: 0.32, metalness: 0.4, side: THREE.DoubleSide });
window.__medallasViewer = viewer;
// normales con quiebre (como la chapita): techo, piso y paredes se suavizan por separado
viewer.geom = (p) => {
  const P = new Float32Array(p.positions), I = new Uint32Array(p.indices);
  const nv = P.length / 3, mapa = new Map(), pos = [], idx = [];
  const v = (i, k) => P[3 * i + k];
  for (let t = 0; t < I.length; t += 3) {
    const [a, b, c] = [I[t], I[t + 1], I[t + 2]];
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
  color: "#" + viewer.mats.MEDALLA.color.getHexString(), relieve: "#" + viewer.mats.RELIEVE.color.getHexString(),
}) });

// ------------------------------------------------------------------ opciones
const SL = { diametro: [0, " mm"], borde: [1, " mm"], cinta: [0, " mm"], grosor: [1, " mm"], relieve: [1, " mm"],
  capa_color: [1, " mm"], separacion: [1, " mm"], densidad: [0, ""] };
const TEXTOS = ["arriba", "arriba2", "abajo", "atras", "atras2"];
const CHECKS = ["laureles", "adornos"];
// densidad poligonal: el motor manda los nombres (Baja … Máxima)
const DENSIDAD = { 1: "Baja", 2: "Media", 3: "Alta", 4: "Muy alta", 5: "Máxima" };

function opts() {
  const o = { centros: $("centros").value, ver: +($("ver").value || 0), fuente: $("fuente").value, modelo: $("modelo").value,
    impresora: $("impresora").value, colores: $("colores").value };
  for (const k of Object.keys(SL)) o[k] = +$(k).value;
  for (const k of TEXTOS) o[k] = $(k).value;
  for (const k of CHECKS) o[k] = $(k).checked;
  return o;
}

function setStatus(text, kind = "") {
  const s = document.querySelector("[data-testid=estado]");
  s.textContent = text;
  s.className = "status " + kind;
}

function setBusy(on, text = "Calculando…") {
  state.busy = on;
  $("busy").hidden = !on;
  $("busy-text").textContent = text;
  const ok = !on && state.ready && !!state.summary?.valid;
  $("build").disabled = on || !state.ready;
  for (const id of ["dl3mf", "dlstl", "photo"]) $(id).disabled = !ok;
}

// la lista de "Ver en 3D": un renglón por medalla distinta, con su cantidad
function pintarVer(s) {
  const sel = $("ver");
  const antes = sel.value;
  sel.innerHTML = (s.nombres || []).map((n, k) =>
    `<option value="${k}">${esc(n.nombre)}${n.cantidad > 1 ? ` (×${n.cantidad})` : ""}</option>`).join("");
  sel.value = String(Math.min(+antes || 0, Math.max(0, (s.nombres || []).length - 1)));
  if (s.ver !== undefined) sel.value = String(s.ver);
  sel.disabled = !(s.nombres || []).length;
}

// dibujo de las placas: cada medalla en su lugar de la cama
function placasSvg(s) {
  const P = s.placas || [], L = s.cama_mm || 180, lado = 150;
  if (!P.length) return "";
  const k = lado / L;
  const dib = (placa, n) => `<figure class="placa${state.modo === "placa" && n === state.placa ? " vista" : ""}" data-testid="placa-${n + 1}"
      data-placa="${n}" tabindex="0" role="button" title="Ver la placa ${n + 1} en la impresora"><svg viewBox="0 0 ${lado} ${lado}" width="${lado}" height="${lado}" role="img"
      aria-label="Placa ${n + 1}: ${placa.length} medallas"><rect x="0.5" y="0.5" width="${lado - 1}" height="${lado - 1}" rx="6" class="cama"/>
      ${placa.map((e) => `<rect x="${((e.x - e.w / 2) * k).toFixed(1)}" y="${((L - e.y - e.h / 2) * k).toFixed(1)}" width="${(e.w * k).toFixed(1)}"
        height="${(e.h * k).toFixed(1)}" rx="${(e.w * k / 2).toFixed(1)}" class="${e.k === s.ver ? "ll actual" : "ll"}"><title>${esc(e.nombre)}</title></rect>`).join("")}</svg>
      <figcaption>Placa ${n + 1} · ${placa.length}</figcaption></figure>`;
  const max = 4;
  return P.slice(0, max).map(dib).join("") + (P.length > max ? `<p class="hint small">y ${P.length - max} placa(s) más</p>` : "");
}

// cuántas se hacen de cada medalla (centro) y en qué placa va cada copia; − / + cambia la cantidad
function disenosHtml(s) {
  const P = s.placas.length;
  const filas = (s.por_nombre || []).map((d, k) => {
    const dist = P > 1 ? d.placas.map((c, i) => c ? `<span class="pl">P${i + 1}: ${c}</span>` : "").join("") : "";
    return `<tr data-k="${k}" class="${k === s.ver ? "actual" : ""}">
      <td><button type="button" class="link ver-diseno" data-k="${k}" title="Ver «${esc(d.nombre)}» en 3D">${esc(d.nombre)}</button></td>
      <td class="cant"><span class="stepper"><button type="button" data-k="${k}" data-d="-1" aria-label="Uno menos de ${esc(d.nombre)}"
        data-testid="menos-${k}" ${d.cantidad <= 1 ? "disabled" : ""}>−</button><output data-testid="cant-${k}">${d.cantidad}</output><button
        type="button" data-k="${k}" data-d="1" aria-label="Uno más de ${esc(d.nombre)}" data-testid="mas-${k}">+</button></span></td>
      <td class="dist">${dist}</td></tr>`;
  }).join("");
  return `<table><caption>Por diseño · ${s.total} medalla${s.total === 1 ? "" : "s"} en ${P} placa${P === 1 ? "" : "s"}</caption>
    <thead><tr><th>Centro</th><th>Cantidad</th><th>${P > 1 ? "Placas" : ""}</th></tr></thead><tbody>${filas}</tbody></table>`;
}

// la lista del texto con una cantidad cambiada (se reescribe un centro por renglón)
function cambiarCantidad(k, delta) {
  if (!state.summary?.valid) return;
  // se parte de lo que ya se tocó (varios clics antes de que el motor termine suman todos)
  const lista = state.cantidades || (state.cantidades = state.summary.nombres.map((n) => ({ ...n })));
  lista[k].cantidad = Math.max(1, Math.min(99, lista[k].cantidad + delta));
  $("centros").value = lista.map((n) => n.cantidad > 1 ? `${n.nombre} x${n.cantidad}` : n.nombre).join("\n");
  // se ve al instante; el motor recalcula un momento después (varios toques seguidos, un solo cálculo)
  const out = document.querySelector(`[data-testid=cant-${k}]`);
  if (out) out.textContent = lista[k].cantidad;
  clearTimeout(tTexto);
  tTexto = setTimeout(build, 450);
}

function colores(s) {
  const atras = s.atras ? [["Atrás", `«${esc(s.atras)}» grabado`, "f-atras", "minor"]] : [];
  if (s.capa_color_mm) return [["Misma capa", `dos colores al ras en las últimas ${s.capas_color} capas (${num(s.capa_color_mm)} mm) · el relieve en el filamento 2`, "f-colores"], ...atras];
  if (s.cambio_mm) return [["Dos colores", `relieve ${num(s.relieve_mm)} mm · cambio de filamento a los ${num(s.cambio_mm)} mm (en el 3MF ya va en el filamento 2)`, "f-colores"], ...atras];
  return [["Un color", `relieve ${num(s.relieve_mm)} mm`, "f-colores"], ...atras];
}

function showReport(s) {
  $("sku").textContent = s.sku || "—";
  const a = s.actual || {};
  const facts = s.valid ? [
    ["Tanda", `${s.total} medalla${s.total === 1 ? "" : "s"} · ${s.distintos} modelo${s.distintos === 1 ? "" : "s"}`, "f-tanda"],
    ["Placas", `${s.placas.length} de ${Math.round(s.cama_mm)} mm`, "f-placas"],
    ["Esta", `«${esc(a.nombre)}» · Ø ${Math.round(a.medidas_mm[0])} mm · ${num(a.medidas_mm[1])} × ${num(a.medidas_mm[2])} mm de alto y grosor`, "f-medidas"],
    ["Letras", [a.letra_centro_mm ? `centro ${num(a.letra_centro_mm)} mm` : "", a.letra_textos_mm ? `textos ${num(a.letra_textos_mm)} mm` : ""].filter(Boolean).join(" · ") || "—", "f-letra"],
    ...colores(s),
    ["Cinta", `hasta ${Math.round(s.cinta_mm)} mm de ancho`, "f-cinta", "minor"],
    ["Densidad", `${esc(s.densidad_nombre)} · ${Number(s.triangulos).toLocaleString("es-AR")} triángulos`, "f-densidad", "minor"],
    ["Cálculo", `${s.seconds} s`, "f-tiempo", "minor"],
  ] : [];
  $("facts").innerHTML = facts.map(([k, v, t, c]) => `<div class="${c || ""}"><dt>${k}</dt><dd data-testid="${t}">${v}</dd></div>`).join("");
  $("placas").innerHTML = s.valid ? placasSvg(s) : "";
  $("disenos").innerHTML = s.valid ? disenosHtml(s) : "";
  state.cantidades = null;
  $("warnings").innerHTML = [...(s.errors || []).map((e) => `<li class="err">${esc(e)}</li>`),
    ...(s.warnings || []).map((w) => `<li>${esc(w)}</li>`)].join("");
  $("conteo").textContent = s.valid
    ? `${s.total} medalla${s.total === 1 ? "" : "s"} en ${s.placas.length} placa${s.placas.length === 1 ? "" : "s"} de la ${$("impresora").selectedOptions[0]?.textContent || "impresora"}`
    : (s.errors || [""])[0];
}

let pendingBuild = false;
async function build() {
  if (!state.ready) return;
  if (state.busy) { pendingBuild = true; return; }
  const o = opts();
  setBusy(true, "Armando la medalla…");
  try {
    const r = await call("build", { opts: o });
    state.summary = r.summary;
    state.parts = r.parts.map((p) => ({ name: p.name, bytes: p.positions.byteLength }));
    showReport(r.summary);
    if (r.summary.valid) {
      pintarVer(r.summary);
      state.placa = Math.min(state.placa, r.summary.placas.length - 1);
      if (state.modo === "placa") await mostrarPlaca(o);
      else viewer.showModel(r.parts, null, false);
      pintarColores();
      const marco = o.diametro + "|" + o.cinta;
      if (state.modo === "medalla" && marco !== state.marco) { viewer.fit(); state.marco = marco; }
      state.builtOpts = o;
    }
    state.builds++;
    setStatus(r.summary.valid ? `Listo · ${r.summary.seconds} s` : (r.summary.errors || ["No se pudo armar la medalla"])[0],
      r.summary.valid ? "ok" : "err");
  } catch (e) {
    state.errors.push(String(e));
    setStatus("Error: " + e.message, "err");
  } finally {
    setBusy(false);
  }
  if (pendingBuild) { pendingBuild = false; build(); }
}

// ------------------------------------------------------------------ la placa en la impresora
const impresoras = {};
async function mostrarPlaca(o) {
  setBusy(true, `Armando la placa ${state.placa + 1}…`);
  const r = await call("placa", { opts: { ...(o || opts()), placa: state.placa } });
  const s = r.summary;
  if (!s.valid) return;
  const cama = s.cama_mm;
  viewer.model.clear();
  const imp = impresoras[cama] || (impresoras[cama] = buildImpresora(cama));
  viewer.model.add(imp);
  const geoms = {};
  for (const p of r.parts) (geoms[p.k] || (geoms[p.k] = [])).push(p);
  const m = new THREE.Matrix4();
  let tris = 0;
  for (const [k, partes] of Object.entries(geoms)) {
    const copias = s.instancias.filter((e) => e.k === +k);
    for (const p of partes) {
      const mesh = new THREE.InstancedMesh(viewer.geom(p), viewer.mats[p.name], copias.length);
      mesh.name = p.name;
      copias.forEach((e, i) => mesh.setMatrixAt(i, m.makeTranslation(e.x - cama / 2, e.y - cama / 2, 0)));
      mesh.instanceMatrix.needsUpdate = true;
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.userData.k = +k;
      viewer.model.add(mesh);
      tris += (mesh.geometry.index.count / 3) * copias.length;
    }
  }
  viewer.triangles = tris;
  const caja = new THREE.Box3().setFromObject(viewer.model);
  const sz = caja.getSize(new THREE.Vector3());
  viewer.center = caja.getCenter(new THREE.Vector3());
  viewer.contact.scale.set(sz.x * 1.2, sz.z * 1.2, 1);
  viewer.contact.position.set(viewer.center.x, caja.min.y + 0.3, viewer.center.z);
  viewer.placeSun();
  viewer.fitScene();
  if (state.placaVista !== cama) {
    encuadrarPlaca();
    state.placaVista = cama;
  }
  state.placaInfo = { placa: s.placa, placas: s.placas, total: s.total, conteo: s.conteo, instancias: s.instancias.length,
    meshes: viewer.model.children.filter((c) => c.isInstancedMesh).map((c) => c.name) };
  $("placa-txt").textContent = `Placa ${s.placa + 1} de ${s.placas} · ${s.total} medalla${s.total === 1 ? "" : "s"}`;
  $("placa-ant").disabled = s.placa <= 0;
  $("placa-sig").disabled = s.placa >= s.placas - 1;
  if (state.summary?.valid) $("placas").innerHTML = placasSvg(state.summary);
}

// la cámara mira la placa (y se ve la impresora alrededor), un poco desde arriba y de frente
function encuadrarPlaca() {
  const p = viewer.model.getObjectByName("PLACA");
  if (!p) return;
  const caja = new THREE.Box3().setFromObject(p);
  caja.expandByScalar(caja.getSize(new THREE.Vector3()).x * 0.16);
  // el teclado del escritorio queda detrás de la impresora y confunde: en esta vista no va
  const tec = viewer.sceneGroup?.getObjectByName("teclado");
  if (tec) tec.visible = false;
  viewer.fit(caja, new THREE.Vector3(-0.3, 0.95, 1));
}

async function cambiarModo(modo, placa) {
  if (placa !== undefined) state.placa = placa;
  const cambia = modo !== state.modo;
  state.modo = modo;
  for (const b of document.querySelectorAll("[data-modo]")) b.setAttribute("aria-pressed", String(b.dataset.modo === modo));
  $("placa-nav").hidden = modo !== "placa";
  if (cambia) { state.marco = null; state.placaVista = null; }
  await build();
}

function save(name, buffer, mime) {
  const url = URL.createObjectURL(new Blob([buffer], { type: mime }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

async function download(kind) {
  if (!state.ready || state.busy || !state.summary?.valid) return;
  if (!state.auth?.perms.download) {
    openLogin("Ingresá o creá tu cuenta gratis para descargar los archivos para imprimir.");
    return;
  }
  const n = state.summary.total;
  setBusy(true, kind === "3mf" ? `Armando ${n} medalla${n === 1 ? "" : "s"} para la impresora…` : "Armando los STL…");
  try {
    const r = await exportar("medallas", kind, { opts: state.builtOpts || opts() }, call);
    state.lastDownload = { name: r.name, bytes: r.data.byteLength };
    save(r.name, r.data, r.name.endsWith(".zip") ? "application/zip" : (kind === "3mf" ? "model/3mf" : "model/stl"));
    setStatus(`Descargado ${r.name}`, "ok");
  } catch (e) {
    state.errors.push(String(e));
    setStatus("Error: " + e.message, "err");
  } finally {
    setBusy(false);
  }
}

function takePhoto() {
  const r = viewer.photo(1080, 1350);
  const a = Object.assign(document.createElement("a"), { href: r.url, download: `${state.summary?.sku || "medalla"}.png` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  state.lastPhoto = { width: r.width, height: r.height };
  setStatus("Foto descargada (1080×1350)", "ok");
}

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

// colores de la vista: en un color, el relieve va del color de la medalla
function pintarColores() {
  viewer.mats.MEDALLA.color.set($("color").value);
  viewer.mats.RELIEVE.color.set($("colores").value === "uno" ? $("color").value : $("color-letras").value);
}

// qué controles se ven y la explicación de los colores
function ui() {
  const c = $("colores").value;
  $("color-letras").closest("label").hidden = c === "uno";
  $("relieve-row").hidden = c === "ams";
  $("capa-row").hidden = c !== "ams";
  $("colores-hint").textContent = c === "relieve"
    ? "La medalla de un color y el relieve (borde, textos, laureles y centro) de otro. En el 3MF el relieve ya viene en el filamento 2: con AMS sale solo; sin AMS, pausá en esa capa y cambiá el filamento."
    : c === "ams"
      ? "Todo plano: los textos, los laureles y el centro van al ras, de otro color, en las últimas capas. Para la A1 mini con AMS lite: el 3MF ya trae el relieve en el filamento 2."
      : "Todo de un color (por ejemplo PLA seda dorado, plateado o bronce), con el relieve arriba.";
  pintarColores();
}

function sliderText(k) {
  const [d, u] = SL[k];
  if (k === "densidad") return DENSIDAD[$(k).value] || $(k).value;
  return num($(k).value, d) + u;
}

// ------------------------------------------------------------------ arranque
async function main() {
  sections();
  sceneButtons();
  try {
    const boot = await call("init");
    state.info = boot.info;
    const I = boot.info;
    const opcion = (l) => l.map((e) => `<option value="${e.id}">${esc(e.nombre)}</option>`).join("");
    $("fuente").innerHTML = opcion(I.fuentes);
    $("fuente").value = I.defecto.fuente;
    $("colores").innerHTML = opcion(I.colores);
    $("colores").value = I.defecto.colores;
    $("impresora").innerHTML = opcion(I.impresoras);
    $("impresora").value = I.defecto.impresora;
    $("modelo").innerHTML = opcion(I.modelos);
    $("modelo").value = I.defecto.modelo;
    for (const d of I.densidades || []) DENSIDAD[d.id] = d.nombre;
    for (const id of ["fuente", "colores", "impresora", "modelo"]) $(id).disabled = false;
    ui();
    $("engine-v").textContent = I.motor;
    $("build-id").textContent = "web " + boot.version;
    state.ready = true;
    state.bootSeconds = boot.seconds;
    setStatus(`Motor listo en ${boot.seconds.toFixed(1)} s`, "ok");
    await build();
  } catch (e) {
    state.errors.push(String(e));
    setStatus("No se pudo cargar el motor: " + e.message, "err");
  }
}

let tTexto = null;
$("centros").addEventListener("input", () => { state.cantidades = null; clearTimeout(tTexto); tTexto = setTimeout(build, 800); });
for (const k of TEXTOS) $(k).addEventListener("input", () => { clearTimeout(tTexto); tTexto = setTimeout(build, 800); });
for (const k of CHECKS) $(k).addEventListener("change", () => build());
$("ver").addEventListener("change", () => build());
for (const id of ["fuente", "colores", "impresora", "modelo"]) $(id).addEventListener("change", () => { ui(); build(); });
for (const k of Object.keys(SL)) {
  $(k).addEventListener("input", () => { $("o-" + k).textContent = sliderText(k); });
  $(k).addEventListener("change", () => build());
}
$("build").addEventListener("click", () => build());
for (const b of document.querySelectorAll("[data-modo]")) b.addEventListener("click", () => cambiarModo(b.dataset.modo));
$("placa-ant").addEventListener("click", () => cambiarModo("placa", Math.max(0, state.placa - 1)));
$("placa-sig").addEventListener("click", () => cambiarModo("placa", state.placa + 1));
const abrirPlaca = (ev) => {
  const f = ev.target.closest("[data-placa]");
  if (f && (ev.type === "click" || ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); cambiarModo("placa", +f.dataset.placa); }
};
$("placas").addEventListener("click", abrirPlaca);
$("placas").addEventListener("keydown", abrirPlaca);
$("disenos").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-k]");
  if (!b) return;
  if (b.dataset.d) cambiarCantidad(+b.dataset.k, +b.dataset.d);
  else { $("ver").value = b.dataset.k; cambiarModo("medalla"); }
});
$("dl3mf").addEventListener("click", () => download("3mf"));
$("dlstl").addEventListener("click", () => download("stl"));
botonesPremium(state, [{ el: $("photo"), que: "El render (foto)", accion: () => takePhoto() }]);
$("color").addEventListener("change", pintarColores);
$("color-letras").addEventListener("change", pintarColores);
$("scenes").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-k]");
  if (!b) return;
  state.scene = b.dataset.k;
  viewer.setScene(state.scene);         // (arma el escenario de nuevo: el teclado vuelve a estar)
  if (state.modo === "placa") encuadrarPlaca();       // el escenario encuadra toda la impresora: volver a la placa
  sceneButtons();
});

mountAccount($("account"));
onAuth((a) => { state.auth = a; });
window.addEventListener("error", (e) => state.errors.push(String(e.message)));
main();

// cotizador: gramos de filamento y costo de toda la tanda
window.__cotizador = montarCotizador({
  dentro: document.getElementById("dl3mf").closest(".actions"),
  pedir: () => call("cotizar", { opts: state.builtOpts || opts() }),
  version: () => state.builds,
  nombre: "las medallas",
});

// historial: deshacer / rehacer (Ctrl+Z), vista inicial y "Default"
window.__historial = montarHistorial({
  controles: () => ["centros", "modelo", ...TEXTOS, ...CHECKS, "fuente", "impresora", "colores", ...Object.keys(SL)],
  refrescar: () => ui(),
  generar: () => build(),
  version: () => state.builds,
  ocupado: () => state.busy,
  viewer,
});
