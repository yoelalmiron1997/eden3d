# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Planes en la web: 5 descargas por día con la cuenta gratis, Premium sin límite y la
colección de diseños (PLN-001, PLN-002). La base está simulada con el modo de prueba
(window.__EDEN_AUTH_MOCK), que cuenta igual que las funciones de supabase/esquema.sql."""
import json

import pytest

from web_helpers import READY_MS

T = "[data-testid=%s]"


def abrir(browser, base_url, mock, pagina="llaveros.html"):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps(mock))
    pg = ctx.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + pagina)
    return ctx, pg, errores


def listo(pg, estado="__llaveros"):
    pg.wait_for_function("(e) => window[e] && window[e].builds >= 1 && !window[e].busy", arg=estado, timeout=READY_MS)


@pytest.mark.spec("PLN-001")
def test_cinco_descargas_por_dia_con_la_cuenta_gratis(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, {"role": "usuario", "descargas": {"llaveros": 3, "mate": 5}})
    listo(pg)
    cupo = pg.locator(T % "cupo")
    pg.wait_for_function("document.querySelector('[data-testid=cupo]').textContent.includes('2 de 5')")
    for nombre in ("btn-3mf", "btn-stl"):                       # la 4.ª y la 5.ª
        with pg.expect_download(timeout=READY_MS):
            pg.locator(T % nombre).click()
    pg.wait_for_function("document.querySelector('[data-testid=cupo]').textContent.includes('Usaste las 5')")
    assert "agotado" in cupo.get_attribute("class")
    # la sexta no baja: aviso de Premium
    pg.locator(T % "btn-3mf").click()
    pg.wait_for_selector("[data-testid=premium][open]")
    assert "5 descargas de hoy" in pg.locator(T % "premium").inner_text()
    assert pg.evaluate("window.__EDEN_AUTH_MOCK.descargas.llaveros") == 5
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("PLN-001")
def test_premium_descarga_sin_limite(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, {"role": "pro", "descargas": {"llaveros": 9}})
    listo(pg)
    pg.wait_for_function("document.querySelector('[data-testid=cupo]').textContent.includes('sin límite')")
    with pg.expect_download(timeout=READY_MS) as dl:
        pg.locator(T % "btn-3mf").click()
    assert dl.value.suggested_filename.endswith(".3mf")
    assert pg.evaluate("window.__EDEN_AUTH_MOCK.descargas.llaveros") == 10
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("PLN-001")
def test_cupo_en_todas_las_herramientas(browser, base_url):
    estados = {"macetas.html": "__eden", "mate.html": "__mate", "sopa.html": "__sopa", "topper.html": "__topper",
               "chapita.html": "__chapita", "trofeo.html": "__trofeo", "banda.html": "__banda",
               "medallas.html": "__medallas"}
    for pagina, estado in estados.items():
        h = pagina[:-5]
        ctx, pg, errores = abrir(browser, base_url, {"role": "usuario", "descargas": {h: 1}}, pagina)
        listo(pg, estado)
        pg.wait_for_function("document.querySelector('[data-testid=cupo]')?.textContent.includes('4 de 5')")
        assert pg.locator(T % "btn-coleccion").is_visible(), pagina
        assert not errores, (pagina, errores)
        ctx.close()


@pytest.mark.spec("PLN-002")
def test_coleccion_es_premium(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, {"role": "usuario"})
    listo(pg)
    b = pg.locator(T % "btn-coleccion")
    assert b.locator(".badge-pro").is_visible()
    b.click()
    pg.wait_for_selector("[data-testid=premium][open]")
    assert "hasta 5 diseños por herramienta" in pg.locator(T % "premium").inner_text()
    assert not pg.locator("[data-testid=coleccion][open]").count()
    ctx.close()


@pytest.mark.spec("PLN-002")
def test_coleccion_guardar_abrir_y_borrar(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, {"role": "pro"})
    listo(pg)
    W = "window.__llaveros"

    def nombres(txt):
        n = pg.evaluate(W + ".builds")
        pg.locator(T % "inp-nombres").fill(txt)
        pg.wait_for_function("(n) => window.__llaveros.builds > n && !window.__llaveros.busy", arg=n, timeout=READY_MS)

    nombres("Lucas x3\nSofia x2")
    assert not pg.locator(T % "btn-coleccion" + " .badge-pro").is_visible()
    pg.locator(T % "btn-coleccion").click()
    pg.wait_for_selector("[data-testid=coleccion][open]")
    assert "0 de 5" in pg.locator(T % "col-conteo").inner_text()
    pg.locator(T % "col-nombre").fill("Pedido Lucas y Sofía")
    pg.locator(T % "col-guardar").click()
    pg.wait_for_function("document.querySelector('[data-testid=col-conteo]').textContent.includes('1 de 5')")
    assert "Pedido Lucas y Sofía" in pg.locator(T % "col-item-0").inner_text()
    assert pg.locator(T % "col-item-0" + " img").get_attribute("src").startswith("data:image/jpeg")
    # 4 más: llega a 5 y no deja guardar otro
    for i in range(4):
        pg.locator(T % "col-nombre").fill("Diseño %d" % i)
        pg.locator(T % "col-guardar").click()
        pg.wait_for_function("(n) => document.querySelector('[data-testid=col-conteo]').textContent.includes(n + ' de 5')", arg=i + 2)
    assert pg.locator(T % "col-guardar").is_disabled()
    pg.keyboard.press("Escape")
    # otro diseño en la página; abrir el guardado lo vuelve a poner (y se puede deshacer)
    nombres("Mateo")
    pg.locator(T % "btn-coleccion").click()
    pg.wait_for_selector("[data-testid=coleccion][open]")
    i = [pg.locator(T % ("col-item-%d" % k)).inner_text() for k in range(5)].index(
        next(t for t in [pg.locator(T % ("col-item-%d" % k)).inner_text() for k in range(5)] if "Pedido" in t))
    n = pg.evaluate(W + ".builds")
    pg.locator(T % ("col-abrir-%d" % i)).click()
    pg.wait_for_function("(n) => window.__llaveros.builds > n && !window.__llaveros.busy", arg=n, timeout=READY_MS)
    assert pg.locator(T % "inp-nombres").input_value() == "Lucas x3\nSofia x2"
    assert pg.evaluate(W + ".summary.total") == 5
    # el historial anota el paso al terminar el armado (cada 250 ms)
    pg.wait_for_function("window.__historial.posicion === window.__historial.pasos - 1 && "
                         "JSON.parse(window.__historial.claves.at(-2))[0].nombres === 'Mateo'")
    pg.wait_for_timeout(400)
    n = pg.evaluate(W + ".builds")
    pg.keyboard.press("Control+z")
    pg.wait_for_function("(n) => window.__llaveros.builds > n && !window.__llaveros.busy", arg=n, timeout=READY_MS)
    assert pg.locator(T % "inp-nombres").input_value() == "Mateo"
    # borrar libera lugar
    pg.locator(T % "btn-coleccion").click()
    pg.wait_for_selector("[data-testid=coleccion][open]")
    pg.locator(T % "col-borrar-0").click()
    pg.wait_for_function("document.querySelector('[data-testid=col-conteo]').textContent.includes('4 de 5')")
    assert pg.locator(T % "col-guardar").is_enabled()
    assert not errores, errores
    ctx.close()
