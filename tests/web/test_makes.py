# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Makes de la comunidad en cada generador (MAK-001..003). La base está simulada con el modo de
prueba (window.__EDEN_AUTH_MOCK / __EDEN_MAKES_MOCK), que sigue las reglas de supabase/esquema.sql."""
import base64
import io
import json

import pytest
from PIL import Image

from web_helpers import READY_MS

T = "[data-testid=%s]"
PIXEL = "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw=="


def foto_con_gps(ancho=3000, alto=2000):
    """Una foto JPG grande con datos EXIF (incluida una ubicación GPS), como la de un celular."""
    im = Image.new("RGB", (ancho, alto), (40, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "MarcaDeCelular"                     # Make
    exif[0x8825] = {1: "S", 2: (34.0, 36.0, 0.0), 3: "W", 4: (58.0, 22.0, 0.0)}   # GPS (Buenos Aires)
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif, quality=90)
    return buf.getvalue()


def abrir(browser, base_url, mock, makes=(), pagina="medallas.html"):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = %s; window.__EDEN_MAKES_MOCK = %s;" % (json.dumps(mock), json.dumps(list(makes))))
    pg = ctx.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(base_url + pagina)
    pg.wait_for_selector("[data-testid=makes]:not([hidden])", timeout=READY_MS)
    return ctx, pg, errores


AJENAS = [{"herramienta": "medallas", "nombre": "Sofía Pérez", "foto": PIXEL, "miniatura": PIXEL, "texto": "Para el club, en PLA seda",
           "impresora": "Bambu Lab A1 mini"},
          {"herramienta": "medallas", "nombre": "Juan", "foto": PIXEL, "miniatura": PIXEL},
          {"herramienta": "llaveros", "nombre": "Otra herramienta", "foto": PIXEL, "miniatura": PIXEL}]


@pytest.mark.spec("MAK-001", "MAK-003")
def test_galeria_sin_cuenta_y_subir_pide_ingresar(browser, base_url):
    ctx, pg, errores = abrir(browser, base_url, {"role": "visitante"}, AJENAS)
    sec = pg.locator(T % "makes")
    assert "Makes de la comunidad" in sec.text_content() and "las medallas" in sec.text_content()
    pg.wait_for_selector("[data-testid=make-1]")
    assert pg.locator(".make").count() == 2                       # sólo las de esta herramienta
    pg.locator(T % "make-0").click()
    ver = pg.locator(T % "makes-ver")
    assert ver.is_visible() and "Sofía Pérez" in ver.inner_text() and "PLA seda" in ver.inner_text()
    assert "Bambu Lab A1 mini" in ver.inner_text()
    assert not pg.locator(T % "makes-denunciar").count() and not pg.locator(T % "makes-borrar").count()
    pg.keyboard.press("Escape")
    pg.locator(T % "makes-subir").click()
    pg.wait_for_selector("[data-testid=login][open]")
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("MAK-001", "MAK-003")
def test_subir_borrar_y_denunciar(browser, base_url, tmp_path):
    ctx, pg, errores = abrir(browser, base_url, {"role": "usuario"}, AJENAS[:1])
    pg.wait_for_selector("[data-testid=make-0]")
    archivo = tmp_path / "pieza.jpg"
    archivo.write_bytes(foto_con_gps())
    pg.locator(T % "makes-subir").click()
    assert pg.locator(T % "makes-publicar").is_disabled()
    pg.locator(T % "makes-archivo").set_input_files(str(archivo))
    pg.wait_for_selector("[data-testid=makes-previa] img")
    pg.locator(T % "makes-texto").fill("Me salió perfecta en PETG")
    pg.locator(T % "makes-impresora").fill("Bambu Lab P1S")
    pg.locator(T % "makes-publicar").click()
    pg.wait_for_function("!document.querySelector('[data-testid=makes-dialogo]').open", timeout=READY_MS)
    pg.wait_for_function("document.querySelectorAll('.make').length === 2")
    # la nueva va primera, con el nombre de la cuenta y la impresora
    assert "Bambu Lab P1S" in pg.locator(T % "make-0").inner_text()
    datos = pg.evaluate("""async () => { const m = await import('./makes.js'); return (await m.datos.listar('medallas'))[0]; }""")
    assert datos["autor"] == "mock" and datos["texto"] == "Me salió perfecta en PETG"
    jpg = base64.b64decode(datos["foto"].split(",")[1])
    im = Image.open(io.BytesIO(jpg))
    assert im.format == "JPEG" and max(im.size) == 1600 and im.size == (1600, 1067)
    assert not im.getexif() and b"Exif" not in jpg[:2000] and b"MarcaDeCelular" not in jpg   # sin EXIF ni GPS
    mini = Image.open(io.BytesIO(base64.b64decode(datos["miniatura"].split(",")[1])))
    assert max(mini.size) == 480
    # la propia se borra (dos toques); la ajena se denuncia
    pg.locator(T % "make-0").click()
    assert not pg.locator(T % "makes-denunciar").count()
    pg.locator(T % "makes-borrar").click()
    assert "Seguro" in pg.locator(T % "makes-borrar").inner_text()
    pg.locator(T % "makes-borrar").click()
    pg.wait_for_function("document.querySelectorAll('.make').length === 1")
    pg.locator(T % "make-0").click()
    assert not pg.locator(T % "makes-borrar").count()
    pg.locator(T % "makes-denunciar").click()
    pg.locator(T % "makes-denunciar").click()
    pg.wait_for_selector("text=Gracias, la vamos a revisar.")
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("MAK-001")
def test_seis_por_dia_avisa(browser, base_url, tmp_path):
    mias = [{"herramienta": "mate", "autor": "mock", "nombre": "Yo", "foto": PIXEL, "miniatura": PIXEL,
             "creado": "2999-01-01T00:00:00Z"} for _ in range(5)]
    ctx, pg, errores = abrir(browser, base_url, {"role": "usuario"}, mias)
    archivo = tmp_path / "otra.jpg"
    archivo.write_bytes(foto_con_gps(800, 600))
    pg.locator(T % "makes-subir").click()
    pg.locator(T % "makes-archivo").set_input_files(str(archivo))
    pg.wait_for_selector("[data-testid=makes-previa] img")
    pg.locator(T % "makes-publicar").click()
    pg.wait_for_selector("[data-testid=makes-error]:not([hidden])")
    assert "5 fotos hoy" in pg.locator(T % "makes-error").inner_text()
    ctx.close()


@pytest.mark.spec("MAK-002", "MAK-003")
def test_ocultas_las_ve_el_admin_y_las_vuelve_a_mostrar(browser, base_url):
    oculta = [{"herramienta": "medallas", "nombre": "Denunciada", "foto": PIXEL, "miniatura": PIXEL, "oculto": True, "denuncias": 3},
              {"herramienta": "medallas", "nombre": "Normal", "foto": PIXEL, "miniatura": PIXEL}]
    ctx, pg, _ = abrir(browser, base_url, {"role": "usuario"}, oculta)
    pg.wait_for_selector("[data-testid=make-0]")
    assert pg.locator(".make").count() == 1 and "Normal" in pg.locator(T % "makes-lista").inner_text()
    ctx.close()
    ctx, pg, errores = abrir(browser, base_url, {"role": "admin"}, oculta)
    pg.wait_for_selector("[data-testid=make-1]")
    assert pg.locator(".make.oculto").count() == 1
    pg.locator(".make.oculto button").click()
    assert pg.locator(T % "makes-oculto").is_visible()
    pg.locator(T % "makes-mostrar").click()
    pg.wait_for_function("document.querySelectorAll('.make.oculto').length === 0")
    assert pg.locator(".make").count() == 2
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("MAK-003")
@pytest.mark.parametrize("pagina", ["macetas.html", "llaveros.html", "logo.html", "trofeo.html"])
def test_makes_en_cada_generador(browser, base_url, pagina):
    ctx, pg, errores = abrir(browser, base_url, {"role": "visitante"}, [], pagina)
    assert pg.locator(T % "makes-vacia").is_visible()
    # va abajo, antes del pie de página
    assert pg.evaluate("document.querySelector('[data-testid=makes]').nextElementSibling.matches('footer.foot')")
    assert not errores, errores
    ctx.close()


@pytest.mark.spec("MAK-003")
def test_sin_cuentas_no_aparece(browser, base_url):
    ctx = browser.new_context()
    ctx.add_init_script("window.__EDEN_AUTH_MOCK = {role: 'sin-cuentas'};")
    pg = ctx.new_page()
    pg.goto(base_url + "chapita.html")
    pg.wait_for_function("window.__chapita && window.__chapita.builds >= 1", timeout=READY_MS)
    assert pg.locator(T % "makes").is_hidden()
    ctx.close()
