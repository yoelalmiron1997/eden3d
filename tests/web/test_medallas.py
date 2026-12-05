# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Medallas en la web (MED-005)."""
import json

import pytest

from web_helpers import READY_MS

T = "[data-testid=%s]"
W = "window.__medallas"


def esperar(pg, n):
    pg.wait_for_function("(n) => window.__medallas.builds > n && !window.__medallas.busy", arg=n, timeout=READY_MS)


@pytest.mark.spec("MED-005")
def test_medallas_en_la_web(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps({"role": "sin-cuentas"}))
    pg = ctx.new_page()
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + "medallas.html")
    pg.wait_for_function(W + " && " + W + ".builds >= 1 && !" + W + ".busy", timeout=READY_MS)
    s = pg.evaluate(W + ".summary")
    assert s["valid"] and s["sku"] == "Medallas-3-modelos-x30" and s["actual"]["nombre"] == "1"
    assert pg.locator(T % "sel-impresora").input_value() == "a1mini"
    assert pg.evaluate(W + ".viewer.meshes") == ["MEDALLA"]
    assert pg.locator(T % "sel-ver" + " option").count() == 3
    assert pg.locator(T % "por-diseno" + " tbody tr").count() == 3
    # textos y modelo
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "inp-abajo").fill("TORNEO 2026")
    esperar(pg, b)
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "sel-modelo").select_option("pelota")
    esperar(pg, b)
    assert pg.evaluate(W + ".summary.modelo") == "pelota"
    # − / + cambian la cantidad
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "mas-1").click()
    esperar(pg, b)
    assert pg.locator(T % "inp-centros").input_value() == "1 x10\n2 x11\n3 x10"
    assert pg.evaluate(W + ".summary.total") == 31
    # dos colores: el relieve aparte y su color
    assert not pg.locator(T % "sel-color-letras").is_visible()
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "sel-colores").select_option("relieve")
    esperar(pg, b)
    assert pg.evaluate(W + ".viewer.meshes") == ["MEDALLA", "RELIEVE"]
    assert pg.locator(T % "sel-color-letras").is_visible()
    pg.locator(T % "sel-color-letras").select_option("#b9bdc4")
    assert pg.evaluate(W + ".viewer.relieve") == "#b9bdc4"
    # descargas de una tanda chica
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "inp-centros").fill("1 x2")
    esperar(pg, b)
    assert pg.locator(T % "sku").inner_text() == "Medalla-1-x2"
    with pg.expect_download(timeout=READY_MS) as dl:
        pg.locator(T % "btn-3mf").click()
    assert dl.value.suggested_filename == "Medalla-1-x2.3mf"
    with pg.expect_download(timeout=READY_MS) as dl:
        pg.locator(T % "btn-stl").click()
    assert dl.value.suggested_filename == "Medallas-1-modelos-x2_stl.zip" or dl.value.suggested_filename.endswith("_stl.zip")
    # en la impresora
    b = pg.evaluate(W + ".builds")
    pg.locator(T % "modo-placa").click()
    esperar(pg, b)
    assert pg.evaluate(W + ".placaInfo.instancias") == 2
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("MED-005")
def test_tarjeta_medallas_en_el_inicio(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.add_init_script("try { localStorage.setItem('tb-popup-macetas', '1') } catch (e) {}")
    pg.goto(base_url)
    card = pg.locator(T % "tool-medallas")
    assert card.is_visible() and "Medallas" in card.inner_text()
    pg.wait_for_function("document.querySelector('[data-testid=tool-imagen-medallas]').naturalWidth > 0")
    card.click()
    assert pg.locator(T % "popup-medallas").is_visible()
    assert pg.locator(T % "abrir-medallas").get_attribute("href") == "medallas.html"
    ctx.close()
