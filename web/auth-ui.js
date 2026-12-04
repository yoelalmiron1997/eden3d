// © 2026 Eden3D — Yoel Almirón. Todos los derechos reservados.
// Botón de cuenta del encabezado y ventana de ingreso / registro.
import { initAuth, onAuth, signIn, signUp, signOut, resetPassword, ROLES, perfil, guardarPerfil, CAMPOS_PERFIL,
  proveedores, ingresarCon, proveedorDeLaCuenta } from "./auth.js";
import { mountTheme } from "./theme.js";
import { AVATARES, srcCara, caraHTML, esAvatar } from "./avatares.js";
import { mountFeedback, abrirFeedback } from "./feedback.js";
import { widgetCaptcha } from "./captcha.js";

const RAIZ = new URL("./", import.meta.url).href;

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

let dialog;

// impresoras para sugerir (se puede escribir cualquier otra)
const IMPRESORAS = ["Bambu Lab A1 mini", "Bambu Lab A1", "Bambu Lab P1S", "Bambu Lab P1P", "Bambu Lab X1 Carbon", "Bambu Lab H2D",
  "Creality Ender 3 V3", "Creality Ender 3", "Creality K1", "Creality K1C", "Creality K2 Plus", "Prusa MK4S", "Prusa Mini+",
  "Prusa Core One", "Elegoo Neptune 4", "Anycubic Kobra 3", "Sovol SV06", "Flashforge Adventurer 5M", "Otra"];

const G_LOGO = `<svg viewBox="0 0 48 48" width="18" height="18" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>`;
const F_LOGO = `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="#1877F2" d="M24 12a12 12 0 1 0-13.9 11.9v-8.4H7.1V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12z"/><path fill="#fff" d="M16.7 15.5l.5-3.5h-3.4V9.8c0-1 .5-1.9 2-1.9h1.5v-3s-1.4-.2-2.7-.2c-2.7 0-4.5 1.7-4.5 4.7V12h-3v3.5h3v8.4a12 12 0 0 0 3.7 0v-8.4h2.9z"/></svg>`;

function buildDialog() {
  dialog = document.createElement("dialog");
  dialog.className = "modal";
  dialog.dataset.testid = "login";
  dialog.innerHTML = `
    <form method="dialog" class="modal-box login-box" id="login-form" novalidate>
      <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
      <h2 id="login-title">Ingresar</h2>
      <p class="muted small" id="login-why"></p>
      <div class="login-social" id="login-social" hidden>
        <button type="button" class="btn-social" data-prov="google" data-testid="login-google" hidden>${G_LOGO}<span>Continuar con Google</span></button>
        <button type="button" class="btn-social" data-prov="facebook" data-testid="login-facebook" hidden>${F_LOGO}<span>Continuar con Facebook</span></button>
        <p class="login-o"><span>o con tu email</span></p>
      </div>
      <div class="login-registro" data-solo="up">
        <label>Nombre <input type="text" name="nombre" autocomplete="given-name" maxlength="${CAMPOS_PERFIL.nombre}" data-testid="login-nombre"></label>
        <label>Apellido <input type="text" name="apellido" autocomplete="family-name" maxlength="${CAMPOS_PERFIL.apellido}" data-testid="login-apellido"></label>
      </div>
      <label>Email <input type="email" name="email" autocomplete="email" required data-testid="login-email"></label>
      <label>Contraseña <span class="hint" data-solo="up">(6 caracteres o más)</span>
        <input type="password" name="pass" autocomplete="current-password" minlength="6" required data-testid="login-pass"></label>
      <div class="login-registro" data-solo="up">
        <label>Cumpleaños <span class="hint">(opcional)</span>
          <input type="date" name="nacimiento" autocomplete="bday" min="1900-01-01" data-testid="login-nacimiento"></label>
        <label>Tu impresora 3D <span class="hint">(opcional)</span>
          <input type="text" name="impresora" list="login-impresoras" maxlength="${CAMPOS_PERFIL.impresora}"
            placeholder="Bambu Lab A1 mini, Ender 3…" autocomplete="off" data-testid="login-impresora"></label>
        <datalist id="login-impresoras">${IMPRESORAS.map((i) => `<option value="${esc(i)}">`).join("")}</datalist>
      </div>
      <div class="login-captcha" id="login-captcha" data-testid="login-captcha"></div>
      <p class="login-msg" id="login-msg" role="alert" data-testid="login-msg"></p>
      <button type="submit" class="primary" data-testid="login-ok" id="login-ok">Ingresar</button>
      <div class="login-alt">
        <button type="button" class="link" id="login-toggle" data-testid="login-toggle">Crear cuenta</button>
        <button type="button" class="link" id="login-reset" data-solo="in">Olvidé la contraseña</button>
      </div>
    </form>`;
  document.body.appendChild(dialog);
  let mode = "in";
  const $ = (id) => dialog.querySelector("#" + id);
  const campo = (n) => dialog.querySelector(`[name=${n}]`);
  const msg = (t, ok = false) => { $("login-msg").textContent = t; $("login-msg").classList.toggle("ok", ok); };
  const captcha = widgetCaptcha($("login-captcha"));
  const setMode = (m) => {
    mode = m;
    $("login-title").textContent = m === "in" ? "Ingresar" : "Crear cuenta";
    $("login-ok").textContent = m === "in" ? "Ingresar" : "Crear cuenta";
    $("login-toggle").textContent = m === "in" ? "¿No tenés cuenta? Creá una" : "Ya tengo cuenta";
    for (const el of dialog.querySelectorAll("[data-solo]")) el.hidden = el.dataset.solo !== m;
    campo("pass").autocomplete = m === "in" ? "current-password" : "new-password";
    campo("nacimiento").max = new Date().toISOString().slice(0, 10);
    msg("");
  };
  // Google / Facebook: sólo si están prendidos en Supabase
  proveedores().then((p) => {
    let alguno = false;
    for (const b of dialog.querySelectorAll("[data-prov]")) { b.hidden = !p[b.dataset.prov]; alguno ||= !b.hidden; }
    $("login-social").hidden = !alguno;
  });
  dialog.querySelectorAll("[data-prov]").forEach((b) => b.addEventListener("click", async () => {
    msg("");
    b.disabled = true;
    try { await ingresarCon(b.dataset.prov); if (dialog.open && !window.__EDEN_AUTH_MOCK) msg("Abriendo…", true); else dialog.close(); }
    catch (e) { msg(e.message); }
    finally { b.disabled = false; }
  }));
  $("login-toggle").addEventListener("click", () => setMode(mode === "in" ? "up" : "in"));
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  $("login-reset").addEventListener("click", async () => {
    const email = campo("email").value.trim();
    if (!email) { msg("Escribí tu email primero."); return; }
    try { await resetPassword(email, await captcha.token()); msg("Te mandamos un email para cambiarla.", true); }
    catch (e) { msg(e.message); }
    finally { captcha.reiniciar(); }
  });
  $("login-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const email = campo("email").value.trim();
    const pass = campo("pass").value;
    // los avisos, en español y de a uno (el navegador los da en su idioma)
    const falta = mode === "up" && !campo("nombre").value.trim() ? ["nombre", "Escribí tu nombre."]
      : mode === "up" && !campo("apellido").value.trim() ? ["apellido", "Escribí tu apellido."]
      : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? ["email", "Escribí un email válido."]
      : pass.length < 6 ? ["pass", "La contraseña tiene que tener al menos 6 caracteres."] : null;
    if (falta) { msg(falta[1]); campo(falta[0]).focus(); return; }
    $("login-ok").disabled = true;
    msg("");
    try {
      const token = await captcha.token();
      if (mode === "in") { await signIn(email, pass, token); dialog.close(); }
      else {
        const r = await signUp(email, pass, token, { nombre: campo("nombre").value, apellido: campo("apellido").value,
          nacimiento: campo("nacimiento").value, impresora: campo("impresora").value });
        if (r && r.confirm) {
          const quien = campo("nombre").value.trim();
          setMode("in");                                    // cuando confirme, ingresa desde acá
          msg(`¡Listo, ${quien}! Te mandamos un mail a ${email}: tocá el link para confirmar tu cuenta y después ingresá acá. (Si no llega, mirá en spam.)`, true);
        } else dialog.close();
      }
    } catch (e) {
      msg(e.message);
    } finally {
      $("login-ok").disabled = false;
      captcha.reiniciar();
    }
  });
  dialog.setMode = setMode;
}

// mode: "in" (ingresar) o "up" (crear cuenta)
export function openLogin(why = "", mode = "in") {
  if (!dialog) buildDialog();
  dialog.querySelector("#login-why").textContent = why;
  dialog.setMode(mode === "up" ? "up" : "in");
  dialog.showModal();
}

// ---------------------------------------------------------------- perfil
let dlgPerfil;

// la foto se achica a 96 × 96 (recorte cuadrado al centro) para que pese pocos KB
function achicarFoto(file) {
  return new Promise((res, rej) => {
    if (!file || !/^image\//.test(file.type)) return rej(new Error("Elegí una imagen (JPG, PNG o WebP)."));
    const img = new Image();
    img.onload = () => {
      const c = document.createElement("canvas");
      c.width = c.height = 96;
      const k = Math.min(img.width, img.height);
      c.getContext("2d").drawImage(img, (img.width - k) / 2, (img.height - k) / 2, k, k, 0, 0, 96, 96);
      URL.revokeObjectURL(img.src);
      res(c.toDataURL("image/jpeg", 0.82));
    };
    img.onerror = () => rej(new Error("No se pudo leer la imagen."));
    img.src = URL.createObjectURL(file);
  });
}

const CAMPOS = [
  ["nombre", "Nombre", "given-name"], ["apellido", "Apellido", "family-name"],
  ["oficio", "Oficio", "organization-title", "Diseñador 3D, docente, maker…"], ["ciudad", "Ciudad", "address-level2"],
  ["provincia", "Provincia / país", "address-level1", "Córdoba, Argentina"], ["impresora", "Tu impresora 3D", "off", "Bambu Lab A1, Ender 3…"],
  ["instagram", "Instagram", "off", "@tuusuario"],
];

function abrirPerfil(aviso = "") {
  if (!dlgPerfil) {
    dlgPerfil = document.createElement("dialog");
    dlgPerfil.className = "modal";
    dlgPerfil.dataset.testid = "perfil";
    const campo = ([k, label, ac, ph]) => `<label>${label} <input type="text" name="${k}" maxlength="${CAMPOS_PERFIL[k]}"
      autocomplete="${ac}" ${ph ? `placeholder="${esc(ph)}"` : ""} data-testid="perfil-${k}"></label>`;
    dlgPerfil.innerHTML = `
      <form method="dialog" class="modal-box perfil-form">
        <button type="button" class="modal-x" aria-label="Cerrar" data-close>×</button>
        <h2>Mi perfil</h2>
        <p class="muted small" id="perfil-aviso" data-testid="perfil-aviso" hidden></p>
        <div class="perfil-foto">
          <span class="perfil-cara" id="perfil-cara"></span>
          <div class="perfil-foto-acc">
            <label class="btn">Subir foto <input type="file" accept="image/*" data-testid="perfil-foto" hidden></label>
            <button type="button" class="link" id="perfil-sin-foto" data-testid="perfil-quitar">Quitar</button>
          </div>
        </div>
        <fieldset class="perfil-avatares">
          <legend>O elegí una imagen</legend>
          <div class="avatares" role="radiogroup" aria-label="Imágenes de perfil">
            ${AVATARES.map((a) => `<button type="button" role="radio" aria-checked="false" data-av="${a.id}" data-testid="avatar-${a.id}"
              title="${esc(a.nombre)}" aria-label="${esc(a.nombre)}"><img src="${esc(srcCara("av:" + a.id))}" alt=""></button>`).join("")}
          </div>
        </fieldset>
        <div class="perfil-campos">
          ${campo(CAMPOS[0])}${campo(CAMPOS[1])}
          <label>Fecha de nacimiento <input type="date" name="nacimiento" autocomplete="bday" data-testid="perfil-nacimiento"></label>
          ${CAMPOS.slice(2).map(campo).join("")}
        </div>
        <label class="perfil-bio">Sobre vos <span class="hint" id="perfil-bio-n"></span>
          <textarea name="bio" rows="3" maxlength="${CAMPOS_PERFIL.bio}" placeholder="Qué imprimís, qué te gusta hacer…" data-testid="perfil-bio"></textarea></label>
        <p class="hint small">Tu nombre, tu oficio y tu ciudad se ven en el feedback que dejes. La fecha de nacimiento no se muestra.</p>
        <p class="login-msg" id="perfil-msg" role="alert"></p>
        <button type="submit" class="primary" data-testid="perfil-guardar">Guardar</button>
      </form>`;
    document.body.appendChild(dlgPerfil);
    dlgPerfil.querySelector("[data-close]").addEventListener("click", () => dlgPerfil.close());
    const q = (sel) => dlgPerfil.querySelector(sel);
    q("[data-testid=perfil-foto]").addEventListener("change", async (e) => {
      try { dlgPerfil.foto = await achicarFoto(e.target.files[0]); pintarCara(); q("#perfil-msg").textContent = ""; }
      catch (err) { q("#perfil-msg").textContent = err.message; }
      e.target.value = "";
    });
    q("#perfil-sin-foto").addEventListener("click", () => { dlgPerfil.foto = ""; pintarCara(); });
    q(".avatares").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-av]");
      if (!b) return;
      dlgPerfil.foto = "av:" + b.dataset.av;
      pintarCara();
    });
    const bio = q("[name=bio]");
    const contar = () => { q("#perfil-bio-n").textContent = `${bio.value.length}/${CAMPOS_PERFIL.bio}`; };
    bio.addEventListener("input", contar);
    dlgPerfil.contar = contar;
    q("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const ok = q("[data-testid=perfil-guardar]");
      ok.disabled = true;
      try {
        const datos = { nacimiento: q("[name=nacimiento]").value, foto: dlgPerfil.foto, bio: bio.value };
        for (const [k] of CAMPOS) datos[k] = q(`[name=${k}]`).value;
        await guardarPerfil(datos);
        dlgPerfil.close();
      } catch (err) { q("#perfil-msg").textContent = err.message; }
      finally { ok.disabled = false; }
    });
  }
  const p = perfil();
  const q = (sel) => dlgPerfil.querySelector(sel);
  for (const [k] of CAMPOS) q(`[name=${k}]`).value = k === "instagram" && p[k] ? "@" + p[k] : p[k];
  q("[name=bio]").value = p.bio;
  q("[name=nacimiento]").value = p.nacimiento;
  q("[name=nacimiento]").max = new Date().toISOString().slice(0, 10);
  q("#perfil-msg").textContent = "";
  q("#perfil-aviso").textContent = aviso;
  q("#perfil-aviso").hidden = !aviso;
  dlgPerfil.contar();
  dlgPerfil.foto = p.foto;
  pintarCara();
  dlgPerfil.showModal();
}

function pintarCara() {
  const cara = dlgPerfil.querySelector("#perfil-cara");
  const src = srcCara(dlgPerfil.foto);
  cara.innerHTML = src ? `<img src="${esc(src)}" alt="Tu imagen de perfil">` : "<span>Sin foto</span>";
  dlgPerfil.querySelector("#perfil-sin-foto").hidden = !dlgPerfil.foto;
  for (const b of dlgPerfil.querySelectorAll("[data-av]")) {
    b.setAttribute("aria-checked", String(esAvatar(dlgPerfil.foto) && dlgPerfil.foto === "av:" + b.dataset.av));
  }
}

// host: elemento del encabezado donde va el botón de cuenta
export function mountAccount(host) {
  if (!host) return;
  const theme = document.createElement("span");
  host.before(theme);
  mountTheme(theme);
  mountFeedback(openLogin);                          // el botón flotante de feedback, en todas las páginas
  onAuth((a) => {
    // Calidad, specs y cobertura: sólo para administradores
    document.documentElement.classList.toggle("es-admin", !!a.perms.admin);
    if (!a.configured) { host.innerHTML = ""; return; }
    if (!a.user) {
      host.innerHTML = `<button type="button" class="acc-btn" data-testid="btn-ingresar">Ingresar</button>`;
      host.querySelector("button").addEventListener("click", () => openLogin());
      return;
    }
    const p = perfil();
    const nombre = [p.nombre, p.apellido].filter(Boolean).join(" ");
    // entró por primera vez con Google o Facebook: una sola vez, completar cumpleaños e impresora
    const clave = "tb-perfil-pedido-" + a.user.id;
    let pedido = true;
    try { pedido = !!localStorage.getItem(clave); } catch { /* sin almacenamiento */ }
    if (proveedorDeLaCuenta() !== "email" && !pedido && !(a.user.user_metadata || {}).impresora) {
      try { localStorage.setItem(clave, "1"); } catch { /* sin almacenamiento */ }
      setTimeout(() => abrirPerfil(`¡Bienvenido${p.nombre ? ", " + p.nombre : ""}! Completá tu perfil: tu cumpleaños y qué impresora tenés (podés hacerlo más tarde desde "Mi perfil").`), 300);
    }
    // con nombre: sus iniciales; sin nombre: la primera letra del email
    const iniciales = nombre ? nombre.split(/\s+/).slice(0, 2).map((w) => w[0].toUpperCase()).join("") : a.user.email[0].toUpperCase();
    const cara = caraHTML(p.foto, iniciales);
    host.innerHTML = `
      <div class="cuenta">
        <button type="button" class="cuenta-btn" data-testid="btn-cuenta" aria-haspopup="menu" aria-expanded="false"
          aria-label="Tu cuenta: ${esc(nombre || a.user.email)}">${cara}</button>
        <div class="cuenta-menu" role="menu" hidden data-testid="menu-cuenta">
          <div class="cuenta-quien">
            <strong>${esc(nombre || "Tu cuenta")}</strong>
            <span class="acc-mail">${esc(a.user.email)}</span>
            <span class="role role-${a.role}" data-testid="rol">${ROLES[a.role].label}</span>
          </div>
          <button type="button" role="menuitem" data-testid="btn-perfil">Mi perfil</button>
          <button type="button" role="menuitem" data-testid="menu-feedback">Feedback</button>
          ${a.perms.admin ? `<a role="menuitem" href="${RAIZ}admin.html" data-testid="link-admin">Administración</a>` : ""}
          <button type="button" role="menuitem" data-testid="btn-salir">Salir</button>
        </div>
      </div>`;
    const btn = host.querySelector(".cuenta-btn"), menu = host.querySelector(".cuenta-menu");
    const abrir = (on) => { menu.hidden = !on; btn.setAttribute("aria-expanded", String(on)); };
    btn.addEventListener("click", (e) => { e.stopPropagation(); abrir(menu.hidden); });
    if (host._fuera) host._fuera.abort();             // un solo juego de oyentes por encabezado
    host._fuera = new AbortController();
    const signal = host._fuera.signal;
    document.addEventListener("click", (e) => { if (!host.contains(e.target)) abrir(false); }, { signal });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { abrir(false); btn.focus(); } }, { signal });
    host.querySelector("[data-testid=btn-perfil]").addEventListener("click", () => { abrir(false); abrirPerfil(); });
    host.querySelector("[data-testid=menu-feedback]").addEventListener("click", () => { abrir(false); abrirFeedback(); });
    host.querySelector("[data-testid=btn-salir]").addEventListener("click", () => { abrir(false); signOut(); });
  });
  initAuth();
}
