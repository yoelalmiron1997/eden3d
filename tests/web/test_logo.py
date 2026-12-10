# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Llavero desde tu logo en la web (LOG-001..004)."""
import io
import json
import re
import zipfile

import pytest

from web_helpers import READY_MS

T = "[data-testid=%s]"
W = "window.__logo"


def esperar(pg, n):
    pg.wait_for_function("(n) => window.__logo.builds > n && !window.__logo.busy", arg=n, timeout=READY_MS)


def abrir(browser, base_url, descargas=False):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=descargas)
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps({"role": "sin-cuentas"}))
    pg = ctx.new_page()
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + "logo.html")
    pg.wait_for_function(W + " && " + W + ".ready", timeout=READY_MS)
    pg.locator(T % "btn-ejemplo").click()
    esperar(pg, 0)
    return ctx, pg, errores


def partes_3mf(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    cfg = z.read("Metadata/model_settings.config").decode()
    nombres = re.findall(r'<part id="\d+" subtype="normal_part">\s*<metadata key="name" value="([^"]+)"/>', cfg)
    ext = re.findall(r'<part id="\d+"[\s\S]*?key="extruder" value="(\d)"', cfg)
    modelo = z.read("3D/Objects/object_1.model").decode()
    zs = []
    for o in re.finditer(r"<object id=\"\d+\".*?</object>", modelo):
        z_ = [float(v) for v in re.findall(r' z="([-\d.]+)"', o.group(0))]
        zs.append((min(z_), max(z_)))
    return nombres, ext, zs


@pytest.mark.spec("LOG-001", "LOG-002", "LOG-004")
def test_llavero_desde_el_ejemplo(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, descargas=True)
    s = pg.evaluate(W + ".summary")
    assert s["valid"] and s["dos"] and len(s["filamentos"]) == 4
    assert s["filamentos"][0]["rol"] == "fondo" and s["filamentos"][1]["rol"] == "contorno y núcleo"
    assert pg.evaluate(W + ".viewer.meshes") == ["COLOR1", "COLOR2", "COLOR3", "COLOR4"]
    # el agujero no toca el dibujo: el frente se achica, el dorso no
    assert 0.6 < s["escalas"][0] < 1 and s["escalas"][1] == 1
    assert not s["warnings"]
    # bajar el agujero agranda el dibujo del frente
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "sl-bajar").fill("2")
    esperar(pg, b)
    assert pg.evaluate(W + ".summary.escalas[0]") <= s["escalas"][0]
    # descargas (sin cuentas configuradas, libres)
    with pg.expect_download(timeout=READY_MS) as dl:
        pg.locator(T % "btn-3mf").click()
    assert dl.value.suggested_filename == "llavero_logo_60mm_plano.3mf"
    nombres, ext, zs = partes_3mf(open(dl.value.path(), "rb").read())
    assert nombres[0] == "nucleo" and ext[0] == "2"
    assert {n.split("_")[0] for n in nombres[1:]} == {"dorso", "frente"}
    assert max(z[1] for z in zs) == pytest.approx(3.0, abs=1e-3)
    with pg.expect_download(timeout=READY_MS) as dl:
        pg.locator(T % "btn-stl").click()
    z = zipfile.ZipFile(dl.value.path())
    assert len(z.namelist()) == 4 and all(n.endswith(".stl") for n in z.namelist())
    # la ayuda de ChatGPT con sus ejemplos
    pg.locator(T % "ayuda-chatgpt" + " summary").click()
    assert "ChatGPT" in pg.locator(T % "ayuda-chatgpt").inner_text()
    assert "aro negro" in pg.locator(T % "prompt-frente").input_value()
    assert "dorso" in pg.locator(T % "prompt-dorso").input_value()
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("LOG-003")
def test_misma_capa_o_relieve(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url)
    plano = pg.evaluate(W + ".summary.alto")
    assert not pg.locator("#relieve-row").is_visible()
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "modo-relieve").click()
    esperar(pg, b)
    assert pg.locator("#relieve-row").is_visible()
    assert pg.evaluate(W + ".summary.alto") == pytest.approx(plano + 0.8, abs=1e-6)
    assert "relieve" in pg.locator(T % "f-estilo").inner_text().lower()
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "sl-relieve").fill("1.4")
    esperar(pg, b)
    assert pg.evaluate(W + ".summary.alto") == pytest.approx(plano + 1.4, abs=1e-6)
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("LOG-001")
def test_solo_frente(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url)
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "quitar-dorso").click()
    esperar(pg, b)
    s = pg.evaluate(W + ".summary")
    assert not s["dos"] and len(s["escalas"]) == 1
    assert "Solo frente" in pg.locator(T % "f-caras").inner_text()
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("LOG-004")
def test_tarjeta_logo_en_el_inicio(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.add_init_script("try { localStorage.setItem('tb-popup-macetas', '1') } catch (e) {}")
    pg.goto(base_url)
    card = pg.locator(T % "tool-logo")
    assert card.is_visible() and "Llavero desde tu logo" in card.inner_text()
    pg.wait_for_function("document.querySelector('[data-testid=tool-imagen-logo]').naturalWidth > 0")
    card.click()
    assert pg.locator(T % "popup-logo").is_visible()
    assert pg.locator(T % "abrir-logo").get_attribute("href") == "logo.html"
    ctx.close()


MEDIR = """async () => {
  const M = await import('./logo-motor.js');
  const st = window.__logo;
  const r = M.generate(st.prep, { ...st.builtOpts, cell: 0.1 });
  const out = [];
  for (const pt of r.parts) {
    const v = pt.mesh.v, t = pt.mesh.t;
    const E = new Map();
    for (let i = 0; i < t.length; i += 3) for (let e = 0; e < 3; e++) {
      const a = t[i + e], b = t[i + (e + 1) % 3]; const k = a < b ? a + '_' + b : b + '_' + a; E.set(k, (E.get(k) || 0) + 1);
    }
    let cerrada = true; for (const n of E.values()) if (n !== 2) { cerrada = false; break; }
    let zmax = -1e9, zmin = 1e9; for (let i = 2; i < v.length; i += 3) { zmax = Math.max(zmax, v[i]); zmin = Math.min(zmin, v[i]); }
    // bordes de la cara de arriba (contornos), quiebres > 20° y área de la cara de abajo
    const B = new Map();
    let area = 0;
    for (let i = 0; i < t.length; i += 3) {
      const tri = [t[i], t[i + 1], t[i + 2]];
      if (tri.every(k => Math.abs(v[k * 3 + 2] - zmin) < 1e-6)) {
        const [a, b, c] = tri.map(k => k * 3);
        area += Math.abs((v[b] - v[a]) * (v[c + 1] - v[a + 1]) - (v[b + 1] - v[a + 1]) * (v[c] - v[a])) / 2;
      }
      if (!tri.every(k => Math.abs(v[k * 3 + 2] - zmax) < 1e-6)) continue;
      for (let e = 0; e < 3; e++) { const a = tri[e], b = tri[(e + 1) % 3]; const k = a < b ? a + '_' + b : b + '_' + a; B.set(k, (B.get(k) || 0) + 1); }
    }
    const adj = new Map();
    for (const [k, n] of B) if (n === 1) { const [a, b] = k.split('_').map(Number); (adj.get(a) || adj.set(a, []).get(a)).push(b); (adj.get(b) || adj.set(b, []).get(b)).push(a); }
    // recorrer cada lazo en orden y medir el giro con signo en cada vértice. Un escalón de la
    // grilla es un zigzag: un quiebre de más de 20° y enseguida (a menos de 0,4 mm) otro de más
    // de 20° para el otro lado. Una curva lisa gira siempre para el mismo lado.
    const visto = new Set();
    let quiebres = 0, escalones = 0, total = 0, largo = 0;
    for (const s0 of adj.keys()) {
      if (visto.has(s0)) continue;
      const L = []; let prev = -1, cur = s0;
      while (!visto.has(cur)) { visto.add(cur); L.push(cur); const nx = adj.get(cur).find(x => x !== prev && !visto.has(x)); if (nx === undefined) break; prev = cur; cur = nx; }
      const n = L.length; if (n < 3) continue;
      const giro = [], tramo = [];
      for (let q = 0; q < n; q++) {
        const a = L[(q - 1 + n) % n], b = L[q], c = L[(q + 1) % n];
        const ux = v[b * 3] - v[a * 3], uy = v[b * 3 + 1] - v[a * 3 + 1], wx = v[c * 3] - v[b * 3], wy = v[c * 3 + 1] - v[b * 3 + 1];
        giro.push(Math.atan2(ux * wy - uy * wx, ux * wx + uy * wy));
        tramo.push(Math.hypot(wx, wy));
      }
      for (let q = 0; q < n; q++) {
        total++; largo += tramo[q];
        const g0 = giro[q], g1 = giro[(q + 1) % n];
        if (Math.abs(g0) > 0.35) quiebres++;
        if (Math.abs(g0) > 0.35 && Math.abs(g1) > 0.35 && g0 * g1 < 0 && tramo[q] < 0.4) escalones++;
      }
    }
    out.push({ name: pt.name, cerrada, quiebres, escalones, total, area, tramo: largo / Math.max(1, total) });
  }
  return { out, disco: Math.PI * r.G.R ** 2 - Math.PI * r.G.ro ** 2 };
}"""


@pytest.mark.spec("LOG-005")
def test_bordes_lisos_sin_escalones(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url)
    r = pg.evaluate(MEDIR)
    caras = {}
    for p in r["out"]:
        assert p["cerrada"], p["name"]
        if p["name"] == "nucleo":
            assert p["quiebres"] == 0 and p["total"] > 500
            continue
        # antes: entre el 66 % y el 88 % de los vértices eran zigzag de la grilla (ahora ~1 %)
        assert p["escalones"] < 0.05 * p["total"], p
        assert p["tramo"] > 0.3, p                          # antes 0,23 mm de promedio
        cara = p["name"].split("_")[0]
        caras[cara] = caras.get(cara, 0) + p["area"]
    assert set(caras) == {"frente", "dorso"}
    for cara, a in caras.items():
        assert abs(a - r["disco"]) < 0.001 * r["disco"], (cara, a, r["disco"])
    assert not errores, errores
    ctx.close()
