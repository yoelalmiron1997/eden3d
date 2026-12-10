// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// "Makes de la comunidad": abajo de cada generador, las fotos de lo que la gente imprimió con
// esa herramienta. Las ve cualquiera; para subir una hay que tener cuenta. La foto se achica en
// el navegador (1600 px + una miniatura de 480 px) y se vuelve a guardar como JPG, así sale sin
// los datos EXIF (la ubicación del celular, por ejemplo). Vive en Supabase: la tabla makes y el
// bucket público "makes" (supabase/esquema.sql); quién sube, borra y denuncia lo decide la base.
import { onAuth, snapshot, conexion, perfil, nombrePublico } from "./auth.js";
import { openLogin } from "./auth-ui.js";
import { caraHTML } from "./avatares.js";

const LARGO_TEXTO = 300;
const MAX_LADO = 1600, MAX_MINI = 480;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const iniciales = (n) => String(n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";
const NOMBRES = { macetas: "las macetas", mate: "los mates", sopa: "la sopa de letras", topper: "los toppers", chapita: "las chapitas",
  trofeo: "los trofeos", banda: "las bandas", llaveros: "los llaveros", medallas: "las medallas", logo: "el llavero desde tu logo" };

function hace(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "recién";
  if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
  if (s < 86400 * 30) { const d = Math.floor(s / 86400); return `hace ${d} día${d === 1 ? "" : "s"}`; }
  return new Date(iso).toLocaleDateString("es-AR", { day: "numeric", month: "short", year: "numeric" });
}

// ---------------------------------------------------------------- la foto: achicar y sin EXIF
async function leerImagen(file) {
  if (!file || !/^image\//.test(file.type)) throw new Error("Elegí una foto (JPG, PNG, WebP o HEIC del celular).");
  if (file.size > 25 * 1024 * 1024) throw new Error("La foto pesa más de 25 MB: probá con otra.");
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });    // respeta la rotación del celular
  } catch {
    return await new Promise((res, rej) => {
      const img = new Image();
      img.onload = () => res(img);
      img.onerror = () => rej(new Error("No se pudo leer la foto. Probá sacándole una captura o pasándola a JPG."));
      img.src = URL.createObjectURL(file);
    });
  }
}
function aJpg(img, lado, calidad) {
  const w = img.width, h = img.height, k = Math.min(1, lado / Math.max(w, h));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * k));
  c.height = Math.max(1, Math.round(h * k));
  const g = c.getContext("2d");
  g.fillStyle = "#fff";                                         // las transparencias van sobre blanco
  g.fillRect(0, 0, c.width, c.height);
  g.drawImage(img, 0, 0, c.width, c.height);
  return new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", calidad));
}
export async function prepararFoto(file) {
  const img = await leerImagen(file);
  let foto = await aJpg(img, MAX_LADO, 0.85);
  for (const q of [0.75, 0.65]) if (foto.size > 1.9 * 1024 * 1024) foto = await aJpg(img, MAX_LADO, q);
  const mini = await aJpg(img, MAX_MINI, 0.8);
  return { foto, mini, ancho: img.width, alto: img.height };
}
const comoDataURL = (blob) => new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(blob); });
const idAzar = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : String(Date.now()) + Math.random().toString(36).slice(2)).slice(0, 24);

// ---------------------------------------------------------------- datos (Supabase o modo de prueba)
const mock = { lista: null, seq: 500, denuncias: new Set() };
function mockLista() {
  if (!mock.lista) {
    mock.lista = (window.__EDEN_MAKES_MOCK || []).map((m, i) => ({ id: i + 1, autor: "otro", nombre: "Alguien", avatar: "",
      texto: "", impresora: "", denuncias: 0, oculto: false, creado: new Date(Date.now() - (i + 1) * 3600e3).toISOString(), ...m }));
  }
  return mock.lista;
}
function falla(error) {
  if (!error) return;
  const m = error.message || "";
  if (/limite_makes/.test(m)) throw new Error("Ya subiste 5 fotos hoy. ¡Gracias! Mañana podés subir más.");
  if (/row-level security/i.test(m)) throw new Error("No tenés permiso para hacer eso.");
  if (/duplicate|unique/i.test(m)) throw new Error("Ya denunciaste esta foto.");
  if (/does not exist|schema cache|bucket not found/i.test(m) || ["42P01", "PGRST205"].includes(error.code))
    throw new Error("Los makes todavía no están activados: falta correr supabase/esquema.sql en Supabase.");
  if (/exceeded the maximum|too large|payload/i.test(m)) throw new Error("La foto es muy pesada: probá con otra.");
  throw new Error(m || "No se pudo conectar. Probá de nuevo en un rato.");
}
const url = (c, path) => (c.mock ? path : c.client.storage.from("makes").getPublicUrl(path).data.publicUrl);

export const datos = {
  async listar(h) {
    const c = conexion();
    let filas;
    if (c.mock) {
      const yo = c.user && c.user.id, admin = c.role === "admin";
      filas = mockLista().filter((m) => m.herramienta === h && (!m.oculto || m.autor === yo || admin))
        .sort((a, b) => b.creado.localeCompare(a.creado));
    } else {
      const r = await c.client.from("makes").select("id,autor,nombre,avatar,herramienta,foto,miniatura,texto,impresora,denuncias,oculto,creado")
        .eq("herramienta", h).order("creado", { ascending: false }).limit(60);
      falla(r.error);
      filas = r.data;
    }
    return filas.map((m) => ({ ...m, fotoUrl: url(c, m.foto), miniUrl: url(c, m.miniatura) }));
  },
  async subir(h, archivo, texto, impresora) {
    const c = conexion();
    const { foto, mini } = await prepararFoto(archivo);
    const p = perfil();
    const fila = { nombre: (nombrePublico() || "Alguien").slice(0, 60), avatar: (p.foto || "").slice(0, 40000), herramienta: h,
      texto: String(texto || "").trim().slice(0, LARGO_TEXTO), impresora: String(impresora || "").trim().slice(0, 60) };
    if (c.mock) {
      const hoy = mockLista().filter((m) => m.autor === c.user.id && Date.now() - new Date(m.creado) < 864e5).length;
      if (hoy >= 5 && c.role !== "admin") throw new Error("Ya subiste 5 fotos hoy. ¡Gracias! Mañana podés subir más.");
      const m = { ...fila, id: ++mock.seq, autor: c.user.id, foto: await comoDataURL(foto), miniatura: await comoDataURL(mini),
        denuncias: 0, oculto: false, creado: new Date().toISOString(), bytes: foto.size };
      mockLista().push(m);
      return m;
    }
    const base = `${c.user.id}/${idAzar()}`;
    const st = c.client.storage.from("makes");
    for (const [path, blob] of [[base + ".jpg", foto], [base + "_t.jpg", mini]]) {
      const { error } = await st.upload(path, blob, { contentType: "image/jpeg", cacheControl: "31536000", upsert: false });
      falla(error);
    }
    const r = await c.client.from("makes").insert({ ...fila, foto: base + ".jpg", miniatura: base + "_t.jpg" }).select().single();
    if (r.error) { await st.remove([base + ".jpg", base + "_t.jpg"]); falla(r.error); }
    return r.data;
  },
  async borrar(m) {
    const c = conexion();
    if (c.mock) { const l = mockLista(); const i = l.findIndex((x) => x.id === m.id); if (i >= 0) l.splice(i, 1); return; }
    const r = await c.client.from("makes").delete().eq("id", m.id);
    falla(r.error);
    await c.client.storage.from("makes").remove([m.foto, m.miniatura]);
  },
  async denunciar(m) {
    const c = conexion();
    if (c.mock) {
      const k = m.id + ":" + c.user.id;
      if (mock.denuncias.has(k)) throw new Error("Ya denunciaste esta foto.");
      mock.denuncias.add(k);
      const x = mockLista().find((y) => y.id === m.id);
      x.denuncias++;
      if (x.denuncias >= 3) x.oculto = true;
      return;
    }
    falla((await c.client.from("makes_denuncias").insert({ make_id: m.id })).error);
  },
  async mostrar(m) {                                   // el admin vuelve a mostrar una oculta
    const c = conexion();
    if (c.mock) { const x = mockLista().find((y) => y.id === m.id); x.oculto = false; return; }
    falla((await c.client.from("makes").update({ oculto: false }).eq("id", m.id)).error);
  },
};

// ---------------------------------------------------------------- la sección
export function montarMakes(herramienta, antesDe = document.querySelector("footer.foot")) {
  if (!herramienta || !antesDe || document.querySelector("[data-testid=makes]")) return null;
  const sec = document.createElement("section");
  sec.className = "makes";
  sec.dataset.testid = "makes";
  sec.setAttribute("aria-labelledby", "makes-titulo");
  sec.hidden = true;
  sec.innerHTML = `
    <div class="makes-cab">
      <div>
        <h2 id="makes-titulo">Makes de la comunidad</h2>
        <p class="muted">Cómo les salió impreso a otros con ${esc(NOMBRES[herramienta] || "esta herramienta")}. ¿Imprimiste uno? Mostralo.</p>
      </div>
      <button type="button" class="primary" data-testid="makes-subir">Subir mi impresión</button>
    </div>
    <p class="makes-msg muted" data-testid="makes-msg" hidden></p>
    <ul class="makes-grilla" data-testid="makes-lista"></ul>`;
  antesDe.parentNode.insertBefore(sec, antesDe);
  const $ = (s) => sec.querySelector(s);
  let lista = [];

  // ----- subir
  const dlg = document.createElement("dialog");
  dlg.className = "modal makes-dlg";
  dlg.dataset.testid = "makes-dialogo";
  dlg.innerHTML = `
    <form method="dialog" class="modal-box">
      <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
      <h2>Mostrá cómo te salió</h2>
      <label class="makes-elegir">
        <input type="file" accept="image/*" data-testid="makes-archivo">
        <span class="makes-previa" data-testid="makes-previa">Elegí una foto de tu pieza impresa</span>
      </label>
      <label>Contá algo <span class="hint">(opcional: filamento, ajustes, para quién era…)</span>
        <textarea rows="3" maxlength="${LARGO_TEXTO}" data-testid="makes-texto"></textarea></label>
      <label>Impresora <span class="hint">(opcional)</span>
        <input type="text" maxlength="60" data-testid="makes-impresora" autocomplete="off"></label>
      <p class="hint small">Se ve con tu nombre del perfil. Antes de subirla la achicamos y le sacamos los datos ocultos de la foto (como la ubicación).</p>
      <p class="makes-error" role="alert" data-testid="makes-error" hidden></p>
      <button type="submit" class="primary" data-testid="makes-publicar" disabled>Publicar</button>
    </form>`;
  document.body.appendChild(dlg);
  const d = (s) => dlg.querySelector(s);
  let archivo = null;
  const errorSubir = (m) => { d("[data-testid=makes-error]").hidden = !m; d("[data-testid=makes-error]").textContent = m || ""; };
  d("[data-close]").addEventListener("click", () => dlg.close());
  d("[data-testid=makes-archivo]").addEventListener("change", async (e) => {
    archivo = e.target.files[0] || null;
    errorSubir("");
    const previa = d("[data-testid=makes-previa]");
    d("[data-testid=makes-publicar]").disabled = !archivo;
    if (!archivo) { previa.textContent = "Elegí una foto de tu pieza impresa"; return; }
    try {
      const { mini } = await prepararFoto(archivo);
      previa.innerHTML = `<img src="${URL.createObjectURL(mini)}" alt="Tu foto">`;
    } catch (err) { archivo = null; d("[data-testid=makes-publicar]").disabled = true; errorSubir(err.message); }
  });
  dlg.querySelector("form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!archivo) return;
    const b = d("[data-testid=makes-publicar]");
    b.disabled = true;
    b.textContent = "Subiendo…";
    errorSubir("");
    try {
      await datos.subir(herramienta, archivo, d("[data-testid=makes-texto]").value, d("[data-testid=makes-impresora]").value);
      dlg.close();
      await cargar();
    } catch (err) { errorSubir(err.message); }
    finally { b.textContent = "Publicar"; b.disabled = !archivo; }
  });
  $("[data-testid=makes-subir]").addEventListener("click", () => {
    const a = snapshot();
    if (!a.user) { openLogin("Ingresá para mostrar cómo te salió tu impresión."); return; }
    archivo = null;
    dlg.querySelector("form").reset();
    d("[data-testid=makes-previa]").textContent = "Elegí una foto de tu pieza impresa";
    d("[data-testid=makes-publicar]").disabled = true;
    d("[data-testid=makes-impresora]").value = perfil().impresora || "";
    errorSubir("");
    dlg.showModal();
  });

  // ----- ver en grande
  const vis = document.createElement("dialog");
  vis.className = "modal makes-ver";
  vis.dataset.testid = "makes-ver";
  document.body.appendChild(vis);
  vis.addEventListener("click", (e) => { if (e.target === vis) vis.close(); });
  function abrir(i) {
    const m = lista[i];
    if (!m) return;
    const a = snapshot(), mio = a.user && a.user.id === m.autor, admin = a.role === "admin";
    vis.innerHTML = `
      <div class="modal-box">
        <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
        <img class="makes-grande" src="${esc(m.fotoUrl)}" alt="${esc(m.texto || "Pieza impresa por " + m.nombre)}" data-testid="makes-foto">
        <div class="makes-pie">
          <span class="makes-cara">${caraHTML(m.avatar, iniciales(m.nombre))}</span>
          <div><strong>${esc(m.nombre)}</strong><span class="muted small">${esc(hace(m.creado))}${m.impresora ? " · " + esc(m.impresora) : ""}</span></div>
        </div>
        ${m.texto ? `<p class="makes-texto">${esc(m.texto)}</p>` : ""}
        ${m.oculto ? `<p class="makes-oculto" data-testid="makes-oculto">Oculta por denuncias: no la ven los demás${admin ? "" : " hasta que la revise un administrador"}.</p>` : ""}
        <p class="makes-error" role="alert" hidden></p>
        <div class="makes-acc">
          ${a.user && !mio ? `<button type="button" class="link" data-acc="denunciar" data-testid="makes-denunciar">Denunciar</button>` : ""}
          ${admin && m.oculto ? `<button type="button" data-acc="mostrar" data-testid="makes-mostrar">Volver a mostrar</button>` : ""}
          ${mio || admin ? `<button type="button" data-acc="borrar" data-testid="makes-borrar">Borrar</button>` : ""}
        </div>
      </div>`;
    vis.querySelector("[data-close]").addEventListener("click", () => vis.close());
    const err = vis.querySelector(".makes-error");
    vis.querySelectorAll("[data-acc]").forEach((b) => b.addEventListener("click", async () => {
      const acc = b.dataset.acc;
      if (acc === "borrar" && !confirmar(b)) return;
      if (acc === "denunciar" && !confirmar(b, "¿Seguro? Tocá de nuevo para denunciar")) return;
      err.hidden = true;
      try {
        await datos[acc](m);
        if (acc === "denunciar") { b.replaceWith(Object.assign(document.createElement("span"), { className: "muted small", textContent: "Gracias, la vamos a revisar." })); }
        else vis.close();
        await cargar();
      } catch (e) { err.hidden = false; err.textContent = e.message; }
    }));
    vis.showModal();
  }
  // un segundo toque confirma (sin diálogos del navegador)
  function confirmar(b, texto = "¿Seguro? Tocá de nuevo para borrar") {
    if (b.dataset.ok) return true;
    b.dataset.ok = "1";
    b.dataset.antes = b.textContent;
    b.textContent = texto;
    setTimeout(() => { delete b.dataset.ok; b.textContent = b.dataset.antes; }, 4000);
    return false;
  }

  // ----- la grilla
  function pintar() {
    const ul = $("[data-testid=makes-lista]");
    ul.innerHTML = lista.length ? lista.map((m, i) => `
      <li class="make${m.oculto ? " oculto" : ""}">
        <button type="button" data-i="${i}" data-testid="make-${i}" aria-label="Ver la foto de ${esc(m.nombre)}">
          <img src="${esc(m.miniUrl)}" alt="${esc(m.texto || "Pieza impresa por " + m.nombre)}" loading="lazy">
          <span class="make-pie"><strong>${esc(m.nombre)}</strong>${m.impresora ? `<span>${esc(m.impresora)}</span>` : ""}</span>
          ${m.oculto ? `<span class="make-marca">Oculta</span>` : ""}
        </button>
      </li>`).join("")
      : `<li class="makes-vacia muted" data-testid="makes-vacia">Todavía nadie subió una foto. ¡Sé la primera persona en mostrar cómo te salió!</li>`;
  }
  $("[data-testid=makes-lista]").addEventListener("click", (e) => {
    const b = e.target.closest("[data-i]");
    if (b) abrir(+b.dataset.i);
  });
  async function cargar() {
    const msg = $("[data-testid=makes-msg]");
    try { lista = await datos.listar(herramienta); msg.hidden = true; }
    catch (e) { lista = []; msg.hidden = false; msg.textContent = e.message; }
    pintar();
  }
  // sin cuentas (Supabase sin configurar) no hay dónde guardarlas; al entrar o salir se recarga
  // (el autor y el admin ven además sus fotos ocultas)
  onAuth((a) => {
    sec.hidden = !a.configured;
    if (a.configured) cargar();
  });
  return { recargar: cargar, get lista() { return lista; } };
}
