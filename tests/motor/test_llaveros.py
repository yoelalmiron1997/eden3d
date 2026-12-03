# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Llaveros con nombre (LLA-001..005)."""
import io
import re
import zipfile

import pytest

import eden_web as ew
import llavero_core as lc
import llavero_web as lw
import topper_core as tc

_CACHE = {}


def uno(nombre="Lucas", **o):
    k = (nombre,) + tuple(sorted(o.items()))
    if k not in _CACHE:
        _CACHE[k] = lc.llavero(nombre, lc.opciones(dict(o, nombres=nombre)))
    return _CACHE[k]


def _celda(g, x, y):
    return int((y - g.y0) / g.res), int((x - g.x0) / g.res)


# ----------------------------------------------------------------- LLA-001
@pytest.mark.spec("LLA-001")
def test_lista_de_nombres_con_cantidad():
    texto = "Lucas x3\n\n3 x Sofia\nMía, 2\nJuan (4)\nAna\n  Leo ×2  \nTomi, Bauti"
    assert lc.leer_nombres(texto) == [("Lucas", 3), ("Sofia", 3), ("Mía", 2), ("Juan", 4), ("Ana", 1),
                                      ("Leo", 2), ("Tomi", 1), ("Bauti", 1)]
    assert lc.leer_nombres(["Lucas x2", "Sofia"]) == [("Lucas", 2), ("Sofia", 1)]
    assert lw._sku(lc.opciones({"nombres": "Lucas x3"})) == "Llavero-Lucas-x3"
    assert lw._sku(lc.opciones({"nombres": "Lucas"})) == "Llavero-Lucas"
    assert lw._sku(lc.opciones({"nombres": "Lucas x3\nSofia x2"})) == "Llaveros-2-nombres-x5"


@pytest.mark.spec("LLA-001")
@pytest.mark.parametrize("nombres,msg", [("  \n ", "al menos un nombre"), ("A" * 17, "hasta 16"),
                                         ("Lucas x0", "entre 1 y 99"), ("Lucas ☃", "«Lucas ☃»")])
def test_rechazos_en_espanol(nombres, msg):
    with pytest.raises(ValueError) as e:
        lc.opciones({"nombres": nombres})
    assert msg in str(e.value)
    s = lw.build({"nombres": nombres})["summary"]
    assert not s["valid"] and s["errors"]


# ----------------------------------------------------------------- LLA-002
@pytest.mark.spec("LLA-002")
@pytest.mark.parametrize("fuente", ["ultra", "alfa_slab_one", "bree_serif", "pacifico"])
def test_base_con_contorno_y_ojal(fuente):
    h = uno("Sofia", fuente=fuente)
    g, B, T, inf = h["grilla"], h["placa"], h["letras"], h["info"]
    _, n, _ = tc.componentes(B, g.nx, g.ny)
    assert n == 1
    # el único hueco de la base es el agujero: el resto del fondo toca el borde de la grilla
    vacio = [[not v for v in fila] for fila in B]
    _, nh, _ = tc.componentes(vacio, g.nx, g.ny)
    assert nh == 2, nh                                       # afuera + el agujero
    oj = inf["ojal"]
    j, i = _celda(g, oj["x"], oj["y"])
    assert not B[j][i]
    assert oj["r_ojal"] - oj["r_agujero"] >= 1.5
    assert oj["x"] < min(x for x, _ in [(g.x0 + i * g.res, 0) for fila in T for i, v in enumerate(fila) if v])
    for j in range(g.ny):
        for i in range(g.nx):
            if T[j][i]:
                assert B[j][i]
    for nombre, V, F in h["piezas"]:
        assert ew.mesh_check(F)["closed"], (fuente, nombre)
    assert inf["ancho_mm"] <= lc.DEFECTO["largo_max"] + 1.0


@pytest.mark.spec("LLA-002")
def test_nombre_largo_se_achica_y_avisa():
    largo = uno("Maximiliano", largo_max=60)
    corto = uno("Leo", largo_max=60)
    assert largo["info"]["achicado"] and not corto["info"]["achicado"]
    assert largo["info"]["ancho_mm"] <= 61.0
    assert largo["info"]["letra_mm"] < corto["info"]["letra_mm"]
    r = lc.construir({"nombres": "Maximiliano\nLeo", "largo_max": 60}, solo=0)
    assert any("achicaron" in a and "Maximiliano" in a for a in r["reporte"]["avisos"])


# ----------------------------------------------------------------- LLA-003
@pytest.mark.spec("LLA-003")
def test_relieve_misma_capa_y_un_color():
    d = lc.DEFECTO
    h, rel = d["grosor"], d["relieve"]
    rv = uno(colores="relieve")
    assert [p[0] for p in rv["piezas"]] == ["LLAVERO", "LETRAS"]
    zb = [v[2] for v in rv["piezas"][0][1]]
    zl = [v[2] for v in rv["piezas"][1][1]]
    assert min(zb) == pytest.approx(0) and max(zb) == pytest.approx(h)
    assert max(zl) == pytest.approx(h + rel) and min(zl) == pytest.approx(h, abs=0.02)
    rep = lc.construir({"nombres": "Lucas", "colores": "relieve"})["reporte"]
    assert rep["cambio_mm"] == pytest.approx(h) and rep["capa_color_mm"] is None

    ams = uno(colores="ams")
    assert [p[0] for p in ams["piezas"]] == ["LLAVERO", "LETRAS"]
    zb = [v[2] for v in ams["piezas"][0][1]]
    zl = [v[2] for v in ams["piezas"][1][1]]
    assert max(zb) == pytest.approx(h) and max(zl) == pytest.approx(h)        # al ras, misma capa
    assert min(zl) == pytest.approx(h - d["capa_color"])
    rep = lc.construir({"nombres": "Lucas", "colores": "ams"})["reporte"]
    assert rep["capa_color_mm"] == pytest.approx(d["capa_color"]) and rep["capas_color"] == 3
    assert rep["cambio_mm"] is None and rep["relieve_mm"] == 0
    assert lc.opciones({"colores": "ams", "grosor": 2, "capa_color": 1.5})["capa_color"] == pytest.approx(1.0)

    u = uno(colores="uno")
    assert [p[0] for p in u["piezas"]] == ["LLAVERO"]
    assert max(v[2] for v in u["piezas"][0][1]) == pytest.approx(h + rel)
    assert ew.mesh_check(u["piezas"][0][2])["closed"]


# ----------------------------------------------------------------- LLA-004
def _rectangulos(o):
    plan = lc.plan_rapido(lc.opciones(o))
    return plan, [[(e["x"] - e["w"] / 2, e["y"] - e["h"] / 2, e["x"] + e["w"] / 2, e["y"] + e["h"] / 2) for e in p]
                  for p in plan["placas"]]


@pytest.mark.spec("LLA-004")
@pytest.mark.parametrize("impresora,cama", [("a1mini", 180.0), ("bambu", 256.0), ("otra", 220.0)])
def test_acomodo_en_la_cama(impresora, cama):
    o = {"nombres": "Lucas x10\nSofia x10\nMaximiliano x6\nAna x4", "impresora": impresora}
    plan, placas = _rectangulos(o)
    assert plan["cama"] == cama
    assert sum(len(p) for p in placas) == 30
    for p in placas:
        for (x0, y0, x1, y1) in p:
            assert x0 >= lc.MARGEN_CAMA - 0.01 and y0 >= lc.MARGEN_CAMA - 0.01
            assert x1 <= cama - lc.MARGEN_CAMA + 0.01 and y1 <= cama - lc.MARGEN_CAMA + 0.01
        for a in range(len(p)):
            for b in range(a + 1, len(p)):
                A, B = p[a], p[b]
                sep = max(B[0] - A[2], A[0] - B[2], B[1] - A[3], A[1] - B[3])
                assert sep >= 3.0, (a, b, sep)
    if len(placas) > 1:
        assert any("placas" in a for a in plan["avisos"])


@pytest.mark.spec("LLA-004")
def test_lo_que_se_ve_es_lo_que_se_baja():
    o = {"nombres": "Lucas x14\nSofia x14\nMaximiliano x2", "calidad": "preview"}
    plan = lc.plan_rapido(lc.opciones(o))
    r = lc.construir(o)
    pl = lc.placas(r)
    assert [len(p) for p in pl] == [len(p) for p in plan["placas"]] and len(pl) >= 2
    # las mallas reales caben en el lugar que el plan les dio
    for p in pl:
        for k, _, x, y in p:
            V = r["llaveros"][k]["piezas"][0][1]
            xs = [v[0] for v in V]
            ys = [v[1] for v in V]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            assert x - cx + min(xs) >= lc.MARGEN_CAMA - 1.0 and x - cx + max(xs) <= r["cama"] - lc.MARGEN_CAMA + 1.0
            assert y - cy + min(ys) >= lc.MARGEN_CAMA - 1.0 and y - cy + max(ys) <= r["cama"] - lc.MARGEN_CAMA + 1.0
    s = lw.build(o)["summary"]
    assert len(s["placas"]) == len(pl) and s["total"] == 30 and s["distintos"] == 3


# ----------------------------------------------------------------- LLA-005
@pytest.mark.spec("LLA-005")
def test_3mf_una_placa_con_filamentos():
    name, data = lw.export_3mf({"nombres": "Lucas x2\nSofia", "colores": "ams"})
    assert name == "Llaveros-2-nombres-x3.3mf"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        m = z.read("3D/3dmodel.model").decode()
        cfg = z.read("Metadata/model_settings.config").decode()
    assert m.count("<item ") == 3 and m.count("<component ") == 6
    assert "TecnoBear" in m and "LicenseTerms" in m
    partes = re.findall(r'key="name" value="(\w+)".*?key="extruder" value="(\d)"', cfg, re.S)
    assert partes and all(e == ("1" if n == "LLAVERO" else "2") for n, e in partes if n in ("LLAVERO", "LETRAS"))
    assert {n for n, _ in partes} >= {"LLAVERO", "LETRAS"}


@pytest.mark.spec("LLA-005")
def test_varias_placas_en_zip_y_stl():
    o = {"nombres": "Lucas x16\nSofia x16", "colores": "relieve"}
    name, data = lw.export_3mf(o)
    assert re.fullmatch(r"Llaveros-2-nombres-x32_\d-placas\.zip", name)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        nombres = z.namelist()
        assert len(nombres) >= 2 and all(n.endswith(".3mf") for n in nombres)
        total = 0
        for n in nombres:
            with zipfile.ZipFile(io.BytesIO(z.read(n))) as z3:
                total += z3.read("3D/3dmodel.model").decode().count("<item ")
    assert total == 32
    name, data = lw.export_stl({"nombres": "Lucas x3\nSofia", "colores": "relieve"})
    assert name == "Llaveros-2-nombres-x4_stl.zip"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert sorted(z.namelist()) == ["Llavero-Lucas_letras_x3.stl", "Llavero-Lucas_x3.stl",
                                        "Llavero-Sofia.stl", "Llavero-Sofia_letras.stl"]
        b = z.read("Llavero-Sofia.stl")
    n = int.from_bytes(b[80:84], "little")
    assert n > 0 and len(b) == 84 + 50 * n
    name, data = lw.export_stl({"nombres": "Lucas", "colores": "uno"})
    assert name == "Llavero-Lucas.stl"


@pytest.mark.spec("LLA-005")
def test_cotizar_con_cantidades():
    c = lw.cotizar({"nombres": "Lucas x3\nSofia x2", "colores": "relieve"})
    cant = {p["nombre"]: p["cantidad"] for p in c["piezas"]}
    assert cant == {"Lucas": 3, "Lucas · letras": 3, "Sofia": 2, "Sofia · letras": 2}
    assert lw.info()["fuentes"] and len(lw.info()["impresoras"]) == 3
