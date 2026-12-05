# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""
MEDALLAS — Puente entre el motor y la página web (medallas.html)
================================================================
    info()                  -> tipografías, modelos, colores, impresoras y límites
    build(opts)             -> la medalla de opts["ver"] para el visor + el plan de la tanda
    build_placa(opts)       -> la placa opts["placa"] entera, para verla en la impresora
    export_3mf(opts)        -> (nombre, bytes)  todas las copias acomodadas; varias placas → ZIP
    export_stl(opts)        -> (nombre, bytes)  un STL por medalla distinta (y el relieve aparte)
    cotizar(opts)           -> piezas medidas para el cotizador
"""
import io
import time
import zipfile

import cotizador
import llavero_web as lw
import medalla_core as mc

VERSION = mc.VERSION
LICENSE_NOTE = lw.LICENSE_NOTE
_pack, _stl, _3mf, _limpio = lw._pack, lw._stl, lw._3mf, lw._limpio


def info():
    return {"motor": VERSION,
            "fuentes": [{"id": f, "nombre": n} for f, n in mc.FUENTES],
            "modelos": [{"id": k, "nombre": n} for k, n in mc.MODELOS],
            "colores": [{"id": k, "nombre": n} for k, n in mc.COLORES],
            "impresoras": [{"id": k, "nombre": n, "cama": c} for k, n, c in mc.IMPRESORAS],
            "densidades": [{"id": k, "nombre": v[1]} for k, v in sorted(mc.DENSIDADES.items())],
            "defecto": dict(mc.DEFECTO),
            "limites": {k: (list(v) if isinstance(v, tuple) else v) for k, v in mc.LIMITES.items()},
            "license": LICENSE_NOTE}


def _sku(o):
    lista = o["lista"]
    total = sum(c for _, c in lista)
    if len(lista) == 1:
        return "Medalla-%s%s" % (_limpio(lista[0][0]), "-x%d" % total if total > 1 else "")
    return "Medallas-%d-modelos-x%d" % (len(lista), total)


def _ver(opts, lista):
    try:
        k = int((opts or {}).get("ver") or 0)
    except (TypeError, ValueError):
        k = 0
    return max(0, min(len(lista) - 1, k))


def _por_nombre(lista, placas):
    out = [{"nombre": n, "cantidad": c, "placas": [0] * len(placas)} for n, c in lista]
    for i, placa in enumerate(placas):
        for e in placa:
            out[e["k"]]["placas"][i] += 1
    return out


def build(opts):
    t0 = time.time()
    try:
        o = mc.opciones(opts)
        k = _ver(opts, o["lista"])
        r = mc.construir(opts, solo=k)
        plan = mc.plan_rapido(o)
    except ValueError as e:
        return {"summary": {"valid": False, "errors": [str(e)], "warnings": [], "sku": "—",
                            "seconds": round(time.time() - t0, 2)}, "parts": []}
    h = r["medallas"][k]
    parts = []
    for nombre, V, F in h["piezas"]:
        pos, idx = _pack(V, F)
        parts.append({"name": nombre, "positions": pos, "indices": idx, "vertices": len(V), "triangles": len(F)})
    rep = dict(r["reporte"])
    inf = h["info"]
    rep.update({"valid": True, "errors": [], "warnings": rep.pop("avisos") + plan["avisos"], "sku": _sku(o),
                "seconds": round(time.time() - t0, 2), "motor": VERSION, "ver": k,
                "actual": {"nombre": inf["centro"], "cantidad": o["lista"][k][1],
                           "letra_centro_mm": inf["letra_centro_mm"], "letra_textos_mm": inf["letra_textos_mm"],
                           "medidas_mm": [inf["diametro_mm"], inf["alto_mm"], inf["grosor_mm"]]},
                "placas": plan["placas"], "cama_mm": plan["cama"], "por_nombre": _por_nombre(o["lista"], plan["placas"]),
                "triangulos": sum(len(F) for _, _, F in h["piezas"])})
    return {"summary": rep, "parts": parts}


_MEMO = {}


def _medalla_memo(centro, o):
    claves = ("fuente", "modelo", "arriba", "arriba2", "abajo", "diametro", "grosor", "relieve", "borde", "cinta",
              "laureles", "adornos", "colores", "densidad", "capa_color", "atras", "atras2")
    k = (centro,) + tuple(o[c] for c in claves)
    if k not in _MEMO:
        if len(_MEMO) > 60:
            _MEMO.clear()
        _MEMO[k] = mc.medalla(centro, o)
    return _MEMO[k]


def build_placa(opts):
    """La placa n (opts.placa) como queda en la impresora: cada medalla distinta una vez (en
    densidad media) y dónde va cada copia."""
    t0 = time.time()
    try:
        o = mc.opciones(dict(opts or {}, densidad=min(2, int((opts or {}).get("densidad") or 2))))
    except ValueError as e:
        return {"summary": {"valid": False, "errors": [str(e)]}, "parts": []}
    plan = mc.plan_rapido(o)
    try:
        n = int((opts or {}).get("placa") or 0)
    except (TypeError, ValueError):
        n = 0
    n = max(0, min(len(plan["placas"]) - 1, n))
    placa = plan["placas"][n]
    parts, instancias, hechos = [], [], set()
    for e in placa:
        k = e["k"]
        if k not in hechos:
            hechos.add(k)
            h = _medalla_memo(o["lista"][k][0], o)
            allv = [v for _, V, _ in h["piezas"] for v in V]
            cx = (min(v[0] for v in allv) + max(v[0] for v in allv)) / 2.0
            cy = (min(v[1] for v in allv) + max(v[1] for v in allv)) / 2.0
            for nombre, V, F in h["piezas"]:
                pos, idx = _pack([(a - cx, b - cy, c) for a, b, c in V], F)
                parts.append({"k": k, "name": nombre, "positions": pos, "indices": idx, "triangles": len(F)})
        instancias.append({"k": k, "nombre": e["nombre"], "x": e["x"], "y": e["y"]})
    conteo = {}
    for e in placa:
        conteo[e["nombre"]] = conteo.get(e["nombre"], 0) + 1
    return {"summary": {"valid": True, "errors": [], "placa": n, "placas": len(plan["placas"]), "cama_mm": plan["cama"],
                        "impresora": o["impresora"], "instancias": instancias, "total": len(placa),
                        "conteo": [{"nombre": k, "cantidad": v} for k, v in conteo.items()],
                        "seconds": round(time.time() - t0, 2)},
            "parts": parts}


def _nombre_copia(lista, k, copia):
    n, c = lista[k]
    return "Medalla %s" % n + (" %d" % (copia + 1) if c > 1 else "")


def export_3mf(opts):
    r = mc.construir(opts)
    oo = r["opciones"]
    lista = oo["lista"]
    pl = mc.placas(r)
    sku = _sku(oo)
    archivos = []
    for n, placa in enumerate(pl):
        objetos = [(_nombre_copia(lista, k, copia), r["medallas"][k]["piezas"], x, y) for k, copia, x, y in placa]
        meta = {"Title": sku + (" · placa %d de %d" % (n + 1, len(pl)) if len(pl) > 1 else ""),
                "Designer": "TecnoBear", "Copyright": "© TecnoBear — Yoel Almirón.", "LicenseTerms": LICENSE_NOTE,
                "Application": "TecnoBear Medallas %s" % VERSION, "CreationDate": time.strftime("%Y-%m-%d")}
        nombre = sku + ("_placa-%d-de-%d" % (n + 1, len(pl)) if len(pl) > 1 else "") + ".3mf"
        archivos.append((nombre, _3mf(objetos, meta, r["cama"])))
    if len(archivos) == 1:
        return archivos[0]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for nombre, data in archivos:
            z.writestr(nombre, data)
    return sku + "_%d-placas.zip" % len(archivos), buf.getvalue()


def export_stl(opts, pieza=None):
    """Un STL por medalla distinta (en dos colores, el relieve aparte)."""
    r = mc.construir(opts)
    oo = r["opciones"]
    archivos = []
    for (centro, cant), h in zip(oo["lista"], r["medallas"]):
        base = "Medalla-%s" % _limpio(centro)
        for parte, V, F in h["piezas"]:
            sufijo = "" if parte == "MEDALLA" else "_relieve"
            archivos.append(("%s%s%s.stl" % (base, sufijo, "_x%d" % cant if cant > 1 else ""), _stl(V, F, centro)))
    if len(archivos) == 1:
        return archivos[0]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, data in archivos:
            z.writestr(nombre, data)
    return _sku(oo) + "_stl.zip", buf.getvalue()


def cotizar(opts):
    """Cada medalla distinta (con su cantidad) medida para el cotizador."""
    o = dict(opts or {})
    o["densidad"] = 1
    r = mc.construir(o)
    oo = r["opciones"]
    piezas = []
    for (centro, cant), h in zip(oo["lista"], r["medallas"]):
        nombre = "Medalla %s" % centro
        for parte, V, F in h["piezas"]:
            piezas.append(cotizador.pieza(nombre if parte == "MEDALLA" else nombre + " · relieve", V, F, cantidad=cant,
                                          color=2 if parte == "RELIEVE" else 1, grupo=nombre))
    return cotizador.resultado(piezas, _sku(oo), ["La cinta no se imprime: va aparte."])
