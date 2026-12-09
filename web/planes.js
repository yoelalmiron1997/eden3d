// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// Lo que cambia entre el plan gratis y Premium en cada generador:
//   · Gratis: hasta 5 archivos (3MF / STL) por día en cada herramienta; se renueva a las 00:00.
//   · Premium: descargas sin límite y una colección de hasta 5 diseños guardados por herramienta.
// La cuenta del día y los diseños viven en Supabase (supabase/esquema.sql): la base sabe quién
// pide (auth.uid()) y corta la sexta descarga o el sexto diseño, así que no depende de esta página.
// Con el servidor (VPS) es el servidor el que pide el cupo antes de armar el archivo.
import { conexion, onAuth, snapshot } from "./auth.js";

export const LIMITE_DIARIO = 5;
export const MAX_DISENOS = 5;
export const HERRAMIENTAS = ["macetas", "mate", "sopa", "topper", "chapita", "trofeo", "banda", "llaveros", "medallas", "logo"];
export const MSG_LIMITE = `Llegaste a las ${LIMITE_DIARIO} descargas de hoy en esta herramienta. Con Premium descargás sin límite; con la cuenta gratis se renuevan a las 00:00.`;
export const MSG_DISENOS = `Ya tenés ${MAX_DISENOS} diseños guardados en esta herramienta: borrá uno para guardar otro.`;

export class LimiteError extends Error {
  constructor(msg = MSG_LIMITE) { super(msg); this.limite = true; }
}

// herramienta de la página (macetas.html → "macetas")
export const herramientaDeLaPagina = () => {
  const h = location.pathname.split("/").pop().replace(/\.html$/, "");
  return HERRAMIENTAS.includes(h) ? h : null;
};

// ---------------------------------------------------------------- modo de prueba (tests e2e)
// window.__EDEN_AUTH_MOCK = { role, descargas: { llaveros: 4 }, disenos: [...] }
const mock = () => window.__EDEN_AUTH_MOCK || {};
const hoyMock = () => (mock().descargas || (mock().descargas = {}));
const disenosMock = () => (mock().disenos || (mock().disenos = []));

function errorDe(error) {
  const m = (error && error.message) || "";
  if (/limite_descargas/.test(m)) return new LimiteError();
  if (/limite_disenos/.test(m)) return new Error(MSG_DISENOS);
  if (/row-level security/i.test(m)) return new Error("Guardar diseños es parte del plan Premium.");
  return new Error("No se pudo comprobar tu cuenta. Probá de nuevo en un rato.");
}

// ¿esta cuenta tiene que respetar el cupo? (sin cuentas configuradas, todo libre)
export function conCupo() {
  const a = snapshot();
  return a.configured && !!a.user;
}

// ---------------------------------------------------------------- descargas del día
export async function cupo(h) {
  const c = conexion();
  if (c.mock) {
    const lim = snapshot().perms.premium ? null : LIMITE_DIARIO;
    return { usadas: hoyMock()[h] || 0, limite: lim };
  }
  const { data, error } = await c.client.rpc("cupo_descarga", { h });
  if (error) throw errorDe(error);
  return data;
}

export async function registrarDescarga(h) {
  const c = conexion();
  if (c.mock) {
    const lim = snapshot().perms.premium ? null : LIMITE_DIARIO;
    const n = hoyMock()[h] || 0;
    if (lim !== null && n >= lim) throw new LimiteError();
    hoyMock()[h] = n + 1;
    return { usadas: n + 1, limite: lim };
  }
  const { data, error } = await c.client.rpc("registrar_descarga", { h });
  if (error) throw errorDe(error);
  return data;
}

// avisa a los contadores de la página
export function avisarCupo(h, c) {
  window.dispatchEvent(new CustomEvent("tb-cupo", { detail: { h, ...c } }));
}

/**
 * La línea "Hoy te quedan N de 5 descargas" debajo de los botones de descarga.
 * Se pone sola junto al botón 3MF de la página.
 */
export function montarCupo(h = herramientaDeLaPagina()) {
  const ref = document.querySelector("[data-testid=btn-3mf]");
  if (!h || !ref) return;
  const caja = ref.closest(".actions") || ref.parentElement;
  const p = document.createElement("p");
  p.className = "cupo";
  p.dataset.testid = "cupo";
  p.setAttribute("aria-live", "polite");
  p.hidden = true;
  caja.appendChild(p);
  const pintar = (c) => {
    const a = snapshot();
    if (!a.configured) { p.hidden = true; return; }
    p.hidden = false;
    p.classList.toggle("agotado", false);
    if (!a.user) {
      p.innerHTML = `Cuenta gratis: <strong>${LIMITE_DIARIO} descargas por día</strong> en cada herramienta · Premium: sin límite`;
    } else if (a.perms.premium || (c && c.limite === null)) {
      p.innerHTML = `<span class="badge-pro">Pro</span> Descargas sin límite`;
    } else if (c) {
      const quedan = Math.max(0, c.limite - c.usadas);
      p.classList.toggle("agotado", quedan === 0);
      p.innerHTML = quedan
        ? `Hoy te quedan <strong>${quedan} de ${c.limite}</strong> descargas en esta herramienta · <a href="./#planes">Premium: sin límite</a>`
        : `Usaste las <strong>${c.limite} descargas de hoy</strong> en esta herramienta (se renuevan a las 00:00) · <a href="./#planes">Premium: sin límite</a>`;
    }
  };
  const refrescar = async () => {
    const a = snapshot();
    if (!a.configured || !a.user || a.perms.premium) return pintar(null);
    try { pintar(await cupo(h)); } catch { pintar(null); }
  };
  onAuth(refrescar);
  window.addEventListener("tb-cupo", (e) => { if (e.detail.h === h) pintar(e.detail); });
  return { refrescar };
}

// ---------------------------------------------------------------- colecciones (Premium)
export async function listarDisenos(h) {
  const c = conexion();
  if (c.mock) return disenosMock().filter((d) => d.herramienta === h).sort((a, b) => b.creado.localeCompare(a.creado));
  const { data, error } = await c.client.from("disenos").select("id,nombre,datos,miniatura,creado")
    .eq("herramienta", h).order("creado", { ascending: false });
  if (error) throw errorDe(error);
  return data;
}

export async function guardarDiseno(h, nombre, datos, miniatura) {
  nombre = String(nombre || "").trim().replace(/\s+/g, " ").slice(0, 60);
  if (!nombre) throw new Error("Ponele un nombre al diseño.");
  if (miniatura && miniatura.length > 120000) miniatura = "";
  const c = conexion();
  if (c.mock) {
    if (!snapshot().perms.premium) throw new Error("Guardar diseños es parte del plan Premium.");
    const mios = disenosMock().filter((d) => d.herramienta === h);
    if (mios.length >= MAX_DISENOS) throw new Error(MSG_DISENOS);
    const d = { id: Date.now() + Math.random(), herramienta: h, nombre, datos, miniatura: miniatura || "",
      creado: new Date(Date.now() + disenosMock().length).toISOString() };
    disenosMock().push(d);
    return d;
  }
  const { data, error } = await c.client.from("disenos").insert({ herramienta: h, nombre, datos, miniatura: miniatura || "" })
    .select("id,nombre,datos,miniatura,creado").single();
  if (error) throw errorDe(error);
  return data;
}

export async function borrarDiseno(id) {
  const c = conexion();
  if (c.mock) {
    const l = disenosMock();
    const i = l.findIndex((d) => d.id === id);
    if (i >= 0) l.splice(i, 1);
    return;
  }
  const { error } = await c.client.from("disenos").delete().eq("id", id);
  if (error) throw errorDe(error);
}
