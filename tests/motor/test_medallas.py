# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""Medallas (MED-001..004)."""
import io
import math
import re
import time
import zipfile

import pytest

import eden_web as ew
import medalla_core as mc
import medalla_web as mw


def z(V):
    return [v[2] for v in V]


# ----------------------------------------------------------------- MED-001
@pytest.mark.spec("MED-001")
def test_lista_de_centros_con_cantidad():
    o = mc.opciones({"centros": "1 x10\n2 x 8\n3, 5\nMVP (2)\n1 x2"})
    assert o["lista"] == [("1", 12), ("2", 8), ("3", 5), ("MVP", 2)]
    assert mw._sku(mc.opciones({"centros": "1 x10"})) == "Medalla-1-x10"
    assert mw._sku(mc.opciones({})) == "Medallas-3-modelos-x30"


@pytest.mark.spec("MED-001")
@pytest.mark.parametrize("o,msg", [({"centros": " "}, "al menos un centro"), ({"centros": "A" * 13}, "hasta 12"),
                                   ({"centros": "1 x0"}, "entre 1 y 99"), ({"centros": "☃"}, "no trae"),
                                   ({"arriba": "X" * 29}, "hasta 28"), ({"abajo": "año ☃"}, "no trae")])
def test_rechazos_en_espanol(o, msg):
    with pytest.raises(ValueError) as e:
        mc.opciones(o)
    assert msg in str(e.value)
    assert not mw.build(o)["summary"]["valid"]


# ----------------------------------------------------------------- MED-002
@pytest.mark.spec("MED-002")
@pytest.mark.parametrize("modelo,centro", [("numero", "1"), ("numero", "10"), ("numero", "MVP"), ("pelota", "CAMPEÓN"),
                                           ("estrella", "GOLEADOR"), ("liso", "x")])
def test_cada_modelo_arma_una_medalla_cerrada(modelo, centro):
    o = mc.opciones({"modelo": modelo, "centros": centro, "colores": "relieve"})
    t = time.time()
    h = mc.medalla(centro, o)
    assert time.time() - t < 2.0
    (n1, Vb, Fb), (n2, Vr, Fr) = h["piezas"]
    assert (n1, n2) == ("MEDALLA", "RELIEVE")
    assert ew.mesh_check(Fb)["closed"] and ew.mesh_check(Fr)["closed"]
    m = mc.medidas(o)
    R = m["R"]
    # el relieve arriba de la base y adentro del disco
    assert min(z(Vb)) == pytest.approx(0) and max(z(Vb)) == pytest.approx(o["grosor"])
    assert min(z(Vr)) == pytest.approx(o["grosor"]) and max(z(Vr)) == pytest.approx(o["grosor"] + o["relieve"])
    assert max(math.hypot(x, y) for x, y, _ in Vr) <= R + 1e-6
    # el centro: el número o el texto está en el medio (o no hay nada, liso)
    adentro = [v for v in Vr if math.hypot(v[0], v[1]) < m["ri"] - 1.0]
    assert (len(adentro) == 0) == (modelo == "liso")
    # la oreja con el agujero de la cinta abierto
    assert max(y for _, y, _ in Vb) == pytest.approx(m["y_top"], abs=0.01)
    hueco = (m["y_ag0"] + m["y_ag1"]) / 2.0
    cerca = [v for v in Vb if abs(v[0]) < o["cinta"] / 2.0 - 2 and abs(v[1] - hueco) < m["sh"] / 2.0 - 0.1]
    assert not cerca                      # ningún vértice adentro del agujero (sólo su borde)


@pytest.mark.spec("MED-002")
def test_textos_se_achican_y_avisan():
    largo = mc.medalla("1", mc.opciones({"arriba": "CAMPEONATO INTERCOLEGIAL DE", "arriba2": "", "diametro": 40}))
    corto = mc.medalla("1", mc.opciones({"arriba": "CLUB", "arriba2": "", "diametro": 40}))
    assert largo["info"]["letra_textos_mm"] < corto["info"]["letra_textos_mm"]
    chico = mc.medalla("1", mc.opciones({"arriba": "CAMPEONATO INTERCOLEGIAL DE", "arriba2": "FÚTBOL INFANTIL 2026",
                                         "abajo": "FIN DE AÑO DE LA ESCUELA", "diametro": 40}))
    assert any("muy" in a or "acortalos" in a for a in chico["info"]["avisos"])


@pytest.mark.spec("MED-002")
def test_sin_laureles_ni_adornos_y_otro_tamano():
    a = mc.medalla("1", mc.opciones({}))
    b = mc.medalla("1", mc.opciones({"laureles": False, "adornos": False}))
    assert len(b["piezas"][0][2]) < len(a["piezas"][0][2])
    c = mc.medalla("1", mc.opciones({"diametro": 80, "cinta": 25}))
    xs = [v[0] for v in c["piezas"][0][1]]
    assert max(xs) - min(xs) == pytest.approx(80, abs=0.05)
    assert mc.opciones({"diametro": 40, "cinta": 30})["cinta"] == pytest.approx(40 * 0.62)


# ----------------------------------------------------------------- MED-003
@pytest.mark.spec("MED-003")
def test_un_color_o_relieve_de_otro():
    u = mc.medalla("1", mc.opciones({"colores": "uno"}))
    assert [p[0] for p in u["piezas"]] == ["MEDALLA"] and ew.mesh_check(u["piezas"][0][2])["closed"]
    rep = mc.construir({"colores": "relieve", "centros": "1"})["reporte"]
    assert rep["cambio_mm"] == pytest.approx(3.0)
    assert mc.construir({"colores": "uno", "centros": "1"})["reporte"]["cambio_mm"] is None
    name, data = mw.export_3mf({"colores": "relieve", "centros": "1 x2"})
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        cfg = zf.read("Metadata/model_settings.config").decode()
    partes = re.findall(r'<part id="\d+" subtype="normal_part"><metadata key="name" value="(\w+)"/>.*?key="extruder" value="(\d)"', cfg)
    assert sorted(set(partes)) == [("MEDALLA", "1"), ("RELIEVE", "2")]


# ----------------------------------------------------------------- MED-004
@pytest.mark.spec("MED-004")
@pytest.mark.parametrize("impresora,cama", [("a1mini", 180.0), ("bambu", 256.0)])
def test_acomodo_en_la_cama(impresora, cama):
    o = mc.opciones({"impresora": impresora, "diametro": 50})
    plan = mc.plan_rapido(o)
    assert plan["cama"] == cama and sum(len(p) for p in plan["placas"]) == 30
    for p in plan["placas"]:
        cajas = [(e["x"] - e["w"] / 2, e["y"] - e["h"] / 2, e["x"] + e["w"] / 2, e["y"] + e["h"] / 2) for e in p]
        for x0, y0, x1, y1 in cajas:
            assert x0 >= mc.MARGEN_CAMA - 0.01 and y0 >= mc.MARGEN_CAMA - 0.01
            assert x1 <= cama - mc.MARGEN_CAMA + 0.01 and y1 <= cama - mc.MARGEN_CAMA + 0.01
        for i in range(len(cajas)):
            for j in range(i + 1, len(cajas)):
                A, B = cajas[i], cajas[j]
                assert max(B[0] - A[2], A[0] - B[2], B[1] - A[3], A[1] - B[3]) >= 2.0
    if cama == 180.0:
        assert len(plan["placas"][0]) == 6                    # 50 mm: 3 × 2 en la A1 mini


@pytest.mark.spec("MED-004")
def test_descargas_y_cotizador():
    o = {"centros": "1 x5\n2 x5\n3 x5", "colores": "relieve", "diametro": 50}
    s = mw.build(o)["summary"]
    name, data = mw.export_3mf(o)
    assert name == "Medallas-3-modelos-x15_%d-placas.zip" % len(s["placas"])
    total = 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for n in zf.namelist():
            with zipfile.ZipFile(io.BytesIO(zf.read(n))) as z3:
                total += z3.read("3D/3dmodel.model").decode().count("<item ")
    assert total == 15
    name, data = mw.export_stl(o)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert sorted(zf.namelist()) == sorted("Medalla-%d%s_x5.stl" % (k, suf) for k in (1, 2, 3) for suf in ("", "_relieve"))
    assert mw.export_stl({"centros": "1"})[0] == "Medalla-1.stl"
    c = mw.cotizar(o)
    assert {p["nombre"]: p["cantidad"] for p in c["piezas"]} == {
        "Medalla %d" % k + suf: 5 for k in (1, 2, 3) for suf in ("", " · relieve")}
    p = mw.build_placa(dict(o, placa=0))["summary"]
    assert p["valid"] and p["total"] == len(s["placas"][0])
    assert mw.info()["modelos"][0]["id"] == "numero"


@pytest.mark.spec("MED-003")
def test_misma_capa_al_ras_y_sin_pisarse():
    o = mc.opciones({"colores": "ams", "centros": "1", "capa_color": 0.6})
    t = time.time()
    h = mc.medalla("1", o)
    assert time.time() - t < 3.0
    (n1, Vb, Fb), (n2, Vr, Fr) = h["piezas"]
    assert ew.mesh_check(Fb)["closed"] and ew.mesh_check(Fr)["closed"]
    assert max(z(Vb)) == pytest.approx(3.0) and max(z(Vr)) == pytest.approx(3.0)
    assert min(z(Vr)) == pytest.approx(2.4)
    # la medalla está calada donde va el relieve: arriba, medalla + relieve = el disco entero
    def vol(V, F, z0):
        tot = 0.0
        for a, b, c in F:
            A, B, C = V[a], V[b], V[c]
            if min(A[2], B[2], C[2]) < z0 - 1e-6:
                continue
            tot += (A[0] * (B[1] * C[2] - C[1] * B[2]) - A[1] * (B[0] * C[2] - C[0] * B[2]) + A[2] * (B[0] * C[1] - C[0] * B[1])) / 6.0
        return tot
    Vl, Fl = mc._base(mc._contorno(o, mc.medidas(o), 0.5), [], 0.0, 3.0)
    assert vol(Vb, Fb, -1) + vol(Vr, Fr, -1) == pytest.approx(vol(Vl, Fl, -1), rel=0.005)
    rep = mc.construir({"colores": "ams", "centros": "1"})["reporte"]
    assert rep["capas_color"] == 3 and rep["relieve_mm"] == 0
    assert mc.opciones({"colores": "ams", "grosor": 2, "capa_color": 1.2})["capa_color"] == pytest.approx(1.0)


@pytest.mark.spec("MED-003")
@pytest.mark.parametrize("arriba2", ["LA GLORIA", ""])
def test_estrellitas_separadas_de_los_textos(arriba2):
    h = mc.medalla("1", mc.opciones({"centros": "1", "arriba2": arriba2}))
    f = h["formas"]
    assert len(f["estrellas"]) == 4

    def lejos(A, B):
        return min(math.hypot(a[0] - b[0], a[1] - b[1]) for P in A for a in P[::2] for Q in B for b in Q[::2])
    for E in f["estrellas"]:
        assert lejos([E], f["textos"]) >= 2.5
        assert lejos([E], f["laureles"]) >= 0.8


@pytest.mark.spec("MED-006")
def test_texto_atras_grabado_y_espejado():
    o = mc.opciones({"centros": "1", "atras": "JUAN", "atras2": "2026"})
    t = time.time()
    h = mc.medalla("1", o)
    assert time.time() - t < 1.5
    V, F = h["piezas"][0][1], h["piezas"][0][2]
    assert ew.mesh_check(F)["closed"] and h["info"]["atras"]
    # hay caras en z = 0.6 (el fondo de las letras caladas) y la base sigue en z = 0
    zs = {round(v[2], 3) for v in V}
    assert 0.0 in zs and 0.6 in zs
    # espejado: la "J" (primera letra) queda a la derecha vista desde arriba
    polys, _ = mc._atras(o, mc.medidas(o), None, 0.5)
    xs_j = [x for x, _ in polys[0]]
    assert min(xs_j) > 0
    sin = mc.medalla("1", mc.opciones({"centros": "1"}))
    assert not sin["info"]["atras"]
    assert mc.construir({"centros": "1", "atras": "JUAN"})["reporte"]["atras"] == "JUAN"
