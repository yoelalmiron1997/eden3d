# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Registro con datos de perfil e ingreso con Google / Facebook (CUE-014)."""
import json

import pytest

T = "[data-testid=%s]"


def pagina(browser, base_url, mock):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s;" % json.dumps(mock))
    pg = ctx.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url)
    return ctx, pg, errores


@pytest.mark.spec("CUE-014")
def test_crear_cuenta_con_datos_de_perfil(browser, base_url):
    ctx, pg, errores = pagina(browser, base_url, {"role": "visitante", "confirmar": True})
    pg.locator(T % "btn-ingresar").click()
    assert not pg.locator(T % "login-nombre").is_visible()            # ingresar: sólo email y contraseña
    assert not pg.locator(T % "login-google").is_visible()             # Google apagado en Supabase: no aparece
    pg.locator(T % "login-toggle").click()
    for k in ("nombre", "apellido", "email", "pass", "nacimiento", "impresora"):
        assert pg.locator(T % ("login-" + k)).is_visible(), k
    ok, aviso = pg.locator(T % "login-ok"), pg.locator(T % "login-msg")
    ok.click()
    assert aviso.inner_text() == "Escribí tu nombre."
    pg.locator(T % "login-nombre").fill("Sofía")
    pg.locator(T % "login-apellido").fill("Pérez")
    pg.locator(T % "login-email").fill("sofia@")
    ok.click()
    assert aviso.inner_text() == "Escribí un email válido."
    pg.locator(T % "login-email").fill("sofia@gmail.com")
    pg.locator(T % "login-pass").fill("123")
    ok.click()
    assert "al menos 6" in aviso.inner_text()
    pg.locator(T % "login-pass").fill("secreto123")
    pg.locator(T % "login-nacimiento").fill("2999-01-01")
    ok.click()
    assert "cumpleaños" in aviso.inner_text()
    pg.locator(T % "login-nacimiento").fill("1997-05-14")
    pg.locator(T % "login-impresora").fill("Bambu Lab A1 mini")
    assert pg.locator("#login-impresoras option[value='Bambu Lab A1 mini']").count() == 1
    ok.click()
    pg.wait_for_function("document.querySelector('[data-testid=login-msg]').textContent.includes('sofia@gmail.com')")
    assert "Sofía" in aviso.inner_text() and "confirmar" in aviso.inner_text()
    assert pg.locator("#login-title").text_content() == "Ingresar"
    # el perfil ya tiene los datos del registro
    pg.keyboard.press("Escape")
    pg.locator(T % "btn-cuenta").click()
    pg.locator(T % "btn-perfil").click()
    assert pg.locator(T % "perfil-nombre").input_value() == "Sofía"
    assert pg.locator(T % "perfil-apellido").input_value() == "Pérez"
    assert pg.locator(T % "perfil-nacimiento").input_value() == "1997-05-14"
    assert pg.locator(T % "perfil-impresora").input_value() == "Bambu Lab A1 mini"
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("CUE-014")
def test_entrar_con_google_o_facebook(browser, base_url):
    ctx, pg, errores = pagina(browser, base_url, {"role": "visitante", "proveedores": {"google": True, "facebook": True}})
    pg.locator(T % "btn-ingresar").click()
    assert pg.locator(T % "login-google").is_visible() and pg.locator(T % "login-facebook").is_visible()
    assert "Continuar con Google" in pg.locator(T % "login-google").inner_text()
    pg.locator(T % "login-google").click()
    pg.wait_for_selector("[data-testid=btn-cuenta]")
    # primera vez: se pide completar el perfil, con el nombre de la cuenta de Google
    pg.wait_for_selector("[data-testid=perfil][open]")
    assert "Bienvenido, Persona" in pg.locator(T % "perfil-aviso").inner_text()
    assert pg.locator(T % "perfil-nombre").input_value() == "Persona"
    assert pg.locator(T % "perfil-apellido").input_value() == "de Prueba"
    assert not errores, errores
    ctx.close()
