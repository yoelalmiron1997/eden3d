// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// "Mi colección" (Premium): guardar hasta 5 diseños por herramienta (los valores del
// generador, con un nombre y una miniatura) y volver a abrirlos. El botón vive en la barra
// del historial, sobre el visor. Con la cuenta gratis el botón muestra "Pro" y explica el plan.
import { onAuth, snapshot } from "./auth.js";
import { openLogin } from "./auth-ui.js";
import { pedirPremium } from "./premium.js";
import { MAX_DISENOS, listarDisenos, guardarDiseno, borrarDiseno } from "./planes.js";

const NOMBRES = { macetas: "Macetas", mate: "Mates", sopa: "Sopa de letras", topper: "Toppers", chapita: "Chapitas",
  trofeo: "Trofeos", banda: "Bandas", llaveros: "Llaveros", medallas: "Medallas" };
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/**
 * herramienta: id ("llaveros"); capturar(): {c, x} del generador; abrir(datos): los vuelve a poner
 * (y arma el modelo); viewer: para la miniatura; barra: dónde va el botón.
 */
export function montarColecciones({ herramienta, capturar, abrir, viewer, barra }) {
  if (!herramienta || !barra) return null;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn-coleccion";
  btn.dataset.testid = "btn-coleccion";
  btn.title = `Tu colección: guardá hasta ${MAX_DISENOS} diseños de esta herramienta (Premium)`;
  btn.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15"><path d="M6 3h12v18l-6-4-6 4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>
    Colección <span class="badge-pro" hidden>Pro</span>`;
  barra.appendChild(btn);

  let lista = [];
  const dlg = document.createElement("dialog");
  dlg.className = "modal coleccion";
  dlg.dataset.testid = "coleccion";
  dlg.setAttribute("aria-labelledby", "col-titulo");
  dlg.innerHTML = `
    <div class="modal-box">
      <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
      <h2 id="col-titulo">Tu colección · ${esc(NOMBRES[herramienta] || herramienta)} <span class="badge-pro">Pro</span></h2>
      <p class="muted" data-testid="col-conteo"></p>
      <form class="col-guardar" data-testid="col-form">
        <label class="visually-hidden" for="col-nombre">Nombre del diseño</label>
        <input id="col-nombre" data-testid="col-nombre" maxlength="60" placeholder="Nombre (p. ej. Pedido de Sofía)" autocomplete="off">
        <button type="submit" class="primary" data-testid="col-guardar">Guardar el diseño actual</button>
      </form>
      <p class="col-error" data-testid="col-error" role="alert" hidden></p>
      <ul class="col-grilla" data-testid="col-lista"></ul>
    </div>`;
  document.body.appendChild(dlg);
  const $ = (s) => dlg.querySelector(s);
  dlg.querySelector("[data-close]").addEventListener("click", () => dlg.close());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });

  const error = (m) => { $("[data-testid=col-error]").hidden = !m; $("[data-testid=col-error]").textContent = m || ""; };

  function pintar() {
    const n = lista.length;
    $("[data-testid=col-conteo]").textContent = `${n} de ${MAX_DISENOS} diseños guardados en esta herramienta.`;
    const lleno = n >= MAX_DISENOS;
    $("[data-testid=col-guardar]").disabled = lleno;
    $("#col-nombre").disabled = lleno;
    $("#col-nombre").placeholder = lleno ? "Borrá uno para guardar otro" : "Nombre (p. ej. Pedido de Sofía)";
    const fecha = (t) => new Date(t).toLocaleDateString("es-AR", { day: "numeric", month: "short" });
    $("[data-testid=col-lista]").innerHTML = n ? lista.map((d, i) => `
      <li class="col-item" data-testid="col-item-${i}">
        ${d.miniatura ? `<img src="${esc(d.miniatura)}" alt="" width="160" height="90">` : `<span class="col-sin-foto" aria-hidden="true"></span>`}
        <div class="col-txt"><strong>${esc(d.nombre)}</strong><span class="muted small">${fecha(d.creado)}</span></div>
        <div class="col-acc">
          <button type="button" class="primary" data-abrir="${i}" data-testid="col-abrir-${i}">Abrir</button>
          <button type="button" data-borrar="${i}" data-testid="col-borrar-${i}" aria-label="Borrar ${esc(d.nombre)}">Borrar</button>
        </div>
      </li>`).join("") : `<li class="col-vacia muted">Todavía no guardaste diseños. Armá uno y guardalo para volver a abrirlo cuando quieras.</li>`;
  }

  async function cargar() {
    error("");
    try { lista = await listarDisenos(herramienta); } catch (e) { lista = []; error(e.message); }
    pintar();
  }

  function miniatura() {
    try {
      const r = viewer && viewer.photo ? viewer.photo(320, 180, "image/jpeg") : null;
      return r && r.url ? r.url : "";
    } catch { return ""; }
  }

  $("[data-testid=col-form]").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    error("");
    const b = $("[data-testid=col-guardar]");
    b.disabled = true;
    try {
      await guardarDiseno(herramienta, $("#col-nombre").value, capturar(), miniatura());
      $("#col-nombre").value = "";
      await cargar();
    } catch (e) {
      error(e.message);
      b.disabled = lista.length >= MAX_DISENOS;
    }
  });
  $("[data-testid=col-lista]").addEventListener("click", async (ev) => {
    const a = ev.target.closest("[data-abrir]");
    const x = ev.target.closest("[data-borrar]");
    if (a) {
      dlg.close();
      abrir(lista[+a.dataset.abrir].datos);
    } else if (x) {
      const d = lista[+x.dataset.borrar];
      if (!d) return;
      error("");
      try { await borrarDiseno(d.id); } catch (e) { error(e.message); }
      await cargar();
    }
  });

  btn.addEventListener("click", async () => {
    const a = snapshot();
    if (a.configured && !a.user) { openLogin("Ingresá con tu cuenta Premium para ver tu colección."); return; }
    if (!a.perms.premium) {
      pedirPremium("", a, `Con Premium guardás hasta ${MAX_DISENOS} diseños por herramienta en tu colección y los volvés a abrir cuando quieras.`);
      return;
    }
    await cargar();
    dlg.showModal();
    if (lista.length < MAX_DISENOS) $("#col-nombre").focus();
  });
  onAuth((a) => {
    btn.hidden = !a.configured;                          // sin cuentas no hay dónde guardar
    btn.querySelector(".badge-pro").hidden = !!a.perms.premium;
  });

  return { abrirDialogo: () => btn.click(), get lista() { return lista; } };
}
