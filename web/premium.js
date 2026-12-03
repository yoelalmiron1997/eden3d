// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// Funciones Premium (cuenta Pro): el render (Foto) y el PDF con consideraciones de
// impresión. Con una cuenta gratis el botón muestra "Pro" y al tocarlo explica el plan.
import { onAuth } from "./auth.js";
import { openLogin } from "./auth-ui.js";

const INSTAGRAM = "https://www.instagram.com/tecnobearr/";
let dlg = null;

function dialogo() {
  if (dlg) return dlg;
  dlg = document.createElement("dialog");
  dlg.className = "modal";
  dlg.dataset.testid = "premium";
  dlg.innerHTML = `
    <div class="modal-box">
      <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
      <h2>Premium <span class="badge-pro">Pro</span></h2>
      <p id="premium-que"></p>
      <ul class="tm-list">
        <li>Descargas sin límite (gratis: 5 archivos por día en cada herramienta)</li>
        <li>Tu colección: guardás hasta 5 diseños por herramienta y los volvés a abrir cuando quieras</li>
        <li>Render de tus piezas y PDF con las consideraciones de impresión</li>
        <li>Sin marca de agua y actualizaciones más directas</li>
      </ul>
      <div class="tm-actions">
        <a class="btn primary" href="${INSTAGRAM}" target="_blank" rel="noopener noreferrer" data-testid="premium-quiero">Quiero Premium</a>
        <a class="btn" href="./#planes" data-testid="premium-planes">Ver planes</a>
      </div>
      <p class="muted small" id="premium-login" hidden>¿Ya tenés Premium? <button type="button" class="link" data-testid="premium-ingresar">Ingresá con tu cuenta</button></p>
    </div>`;
  document.body.appendChild(dlg);
  dlg.querySelector("[data-close]").addEventListener("click", () => dlg.close());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.querySelector("[data-testid=premium-ingresar]").addEventListener("click", () => { dlg.close(); openLogin("Ingresá con tu cuenta Premium."); });
  return dlg;
}

export function pedirPremium(que, auth, texto = null) {
  const d = dialogo();
  d.querySelector("#premium-que").textContent = texto || `${que} es parte del plan Premium para la comunidad.`;
  d.querySelector("#premium-login").hidden = !!(auth && auth.user);
  d.showModal();
}

// botones: [{ el, que, accion }] — con Premium hace la acción; sin Premium, explica el plan
export function botonesPremium(estado, botones) {
  for (const b of botones) {
    if (!b.el) continue;
    const marca = document.createElement("span");
    marca.className = "badge-pro";
    marca.textContent = "Pro";
    marca.hidden = true;
    b.el.append(" ", marca);
    b.el.addEventListener("click", () => {
      if (estado.auth && !estado.auth.perms.premium) pedirPremium(b.que, estado.auth);
      else b.accion();
    });
  }
  onAuth((a) => {
    for (const b of botones) if (b.el) b.el.querySelector(".badge-pro").hidden = !!a.perms.premium;
  });
}

// la cuenta gratis llegó a las descargas del día en esta herramienta
export function avisarLimite(auth) {
  pedirPremium("", auth, "Llegaste a las 5 descargas de hoy en esta herramienta. Con la cuenta gratis se renuevan a las 00:00; con Premium descargás sin límite.");
}
