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
