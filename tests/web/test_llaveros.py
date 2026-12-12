# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Llaveros con nombre en la web (LLA-006)."""
import json

import pytest

from web_helpers import READY_MS

T = "[data-testid=%s]"


def esperar(pg, n):
    pg.wait_for_function("(n) => window.__llaveros.builds > n && !window.__llaveros.busy", arg=n, timeout=READY_MS)


@pytest.mark.spec("LLA-006")
def test_llaveros_en_la_web(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps({"role": "sin-cuentas"}))
    pg = ctx.new_page()
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + "llaveros.html")
    pg.wait_for_function("window.__llaveros && window.__llaveros.builds >= 1 && !window.__llaveros.busy", timeout=READY_MS)
    s = pg.evaluate("window.__llaveros.summary")
    assert s["valid"] and s["sku"] == "Llaveros-2-nombres-x2" and s["actual"]["nombre"] == "Lucas"
    assert pg.locator(T % "sel-impresora").input_value() == "a1mini"
    assert pg.evaluate("window.__llaveros.viewer.meshes") == ["LLAVERO", "LETRAS"]
    assert pg.locator(T % "sel-ver" + " option").count() == 2
    # la lista con cantidades: recalcula el conteo y las placas
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "inp-nombres").fill("Lucas x14\nSofia x14\nMaximiliano x2")
    esperar(pg, b)
    s = pg.evaluate("window.__llaveros.summary")
    assert s["total"] == 30 and len(s["placas"]) >= 2 and s["sku"] == "Llaveros-3-nombres-x30"
    assert "30 llaveros" in pg.locator(T % "conteo").inner_text()
    assert pg.locator(T % "placas" + " svg").count() == len(s["placas"])
    assert any("placas" in w for w in s["warnings"])
    # ver otro nombre de la lista
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "sel-ver").select_option("1")
    esperar(pg, b)
    assert pg.evaluate("window.__llaveros.summary.actual.nombre") == "Sofia"
    # misma capa: aparece la capa de color y se oculta el relieve
    assert pg.locator("#relieve-row").is_visible() and not pg.locator("#capa-row").is_visible()
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "sel-colores").select_option("ams")
    esperar(pg, b)
    assert pg.locator("#capa-row").is_visible() and not pg.locator("#relieve-row").is_visible()
    assert pg.evaluate("window.__llaveros.summary.capa_color_mm") > 0
    assert pg.evaluate("window.__llaveros.viewer.meshes") == ["LLAVERO", "LETRAS"]
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "sel-colores").select_option("uno")
    esperar(pg, b)
    assert pg.evaluate("window.__llaveros.viewer.meshes") == ["LLAVERO"]
    # densidad poligonal: más triángulos y el reporte la nombra
    tri = pg.evaluate("window.__llaveros.summary.triangulos")
    assert pg.locator("#o-densidad").inner_text() == "Alta"
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "sl-densidad").fill("5")
    esperar(pg, b)
    assert pg.locator("#o-densidad").inner_text() == "Máxima"
    assert pg.evaluate("window.__llaveros.summary.triangulos") > tri
    assert "Máxima" in pg.locator(T % "f-densidad").inner_text()
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "sl-densidad").fill("3")
    esperar(pg, b)
    # descargas de una tanda chica
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "inp-nombres").fill("Lucas x2")
    esperar(pg, b)
    assert pg.locator(T % "sku").inner_text() == "Llavero-Lucas-x2"
    for btn, nombre in (("btn-3mf", "Llavero-Lucas-x2.3mf"), ("btn-stl", "Llavero-Lucas_x2.stl")):
        with pg.expect_download(timeout=READY_MS) as dl:
            pg.locator(T % btn).click()
        assert dl.value.suggested_filename == nombre
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("LLA-006")
def test_tarjeta_llaveros_en_el_inicio(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.add_init_script("try { localStorage.setItem('tb-popup-macetas', '1') } catch (e) {}")
    pg.goto(base_url)
    card = pg.locator(T % "tool-llaveros")
    assert card.is_visible() and "Llaveros con nombre" in card.inner_text()
    pg.wait_for_function("document.querySelector('[data-testid=tool-imagen-llaveros]').naturalWidth > 0")
    card.click()
    assert pg.locator(T % "popup-llaveros").is_visible()
    assert pg.locator(T % "abrir-llaveros").get_attribute("href") == "llaveros.html"
    ctx.close()


@pytest.mark.spec("LLA-008")
def test_placa_en_la_impresora_y_cantidades(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    # sin cuentas: la prueba no depende del Supabase real (si no, la galería de makes lo consulta)
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps({"role": "sin-cuentas"}))
    pg = ctx.new_page()
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + "llaveros.html")
    pg.wait_for_function("window.__llaveros && window.__llaveros.builds >= 1 && !window.__llaveros.busy", timeout=READY_MS)
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "inp-nombres").fill("Lucas x10\nSofia x12\nMateo x6\nValentina x4")
    esperar(pg, b)
    s = pg.evaluate("window.__llaveros.summary")
    # tabla por diseño: cantidades y reparto por placa
    assert pg.locator(T % "por-diseno" + " tbody tr").count() == 4
    assert pg.locator(T % "cant-1").inner_text() == "12"
    assert "32 llaveros" in pg.locator(T % "por-diseno" + " caption").inner_text()
    # − / + reescriben la lista y recalculan
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "mas-3").click()
    pg.locator(T % "mas-3").click()
    esperar(pg, b)
    assert pg.locator(T % "inp-nombres").input_value() == "Lucas x10\nSofia x12\nMateo x6\nValentina x6"
    assert pg.evaluate("window.__llaveros.summary.total") == 34
    assert pg.locator(T % "menos-0").is_enabled()
    # en la impresora: la placa 1 con sus copias
    assert not pg.locator(T % "placa-ant").is_visible()
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "modo-placa").click()
    esperar(pg, b)
    s = pg.evaluate("window.__llaveros.summary")
    info = pg.evaluate("window.__llaveros.placaInfo")
    assert info["placa"] == 0 and info["placas"] == len(s["placas"]) and info["instancias"] == len(s["placas"][0])
    assert sorted(set(info["meshes"])) == ["LETRAS", "LLAVERO"]
    assert "IMPRESORA" in pg.evaluate("window.__llaverosViewer.model.children.map((c) => c.name)")
    assert pg.locator(T % "placa-actual").inner_text().startswith("Placa 1 de %d" % len(s["placas"]))
    # siguiente placa, y tocando el dibujo de la última
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "placa-sig").click()
    esperar(pg, b)
    assert pg.evaluate("window.__llaveros.placaInfo.placa") == 1
    assert pg.evaluate("window.__llaveros.placaInfo.instancias") == len(s["placas"][1])
    ult = len(s["placas"])
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % ("placa-%d" % ult)).click()
    esperar(pg, b)
    assert pg.evaluate("window.__llaveros.placaInfo.placa") == ult - 1
    assert pg.locator(T % "placa-sig").is_disabled()
    # el escenario no saca la impresora
    pg.locator(T % "escena-oficina").click()
    assert "IMPRESORA" in pg.evaluate("window.__llaverosViewer.model.children.map((c) => c.name)")
    # volver a un llavero (tocando el nombre en la tabla)
    b = pg.evaluate("window.__llaveros.builds")
    pg.locator(T % "por-diseno" + " .ver-diseno").nth(2).click()
    esperar(pg, b)
    assert pg.evaluate("window.__llaveros.summary.actual.nombre") == "Mateo"
    assert pg.evaluate("window.__llaveros.viewer.meshes") == ["LLAVERO", "LETRAS"]
    assert not errores, errores
    ctx.close()
