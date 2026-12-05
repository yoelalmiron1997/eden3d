# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""
LLAVEROS CON NOMBRE — Puente entre el motor y la página web (llaveros.html)
==========================================================================
    info()                  -> tipografías, colores, impresoras y límites
    build(opts)             -> el llavero de opts["ver"] para el visor + el plan de la tanda
    export_3mf(opts)        -> (nombre, bytes)  todas las copias acomodadas en la cama; si no
                               entran en una, un ZIP con un 3MF por placa
    export_stl(opts)        -> (nombre, bytes)  ZIP con un STL por nombre (y las letras aparte)
    cotizar(opts)           -> piezas medidas para el cotizador
"""
import array
import io
import re
import time
import unicodedata
import zipfile

import cotizador
import llavero_core as lc

VERSION = "1.0.0"
LICENSE_NOTE = ("© TecnoBear — Yoel Almirón. Diseño protegido: uso personal y no comercial. "
                "Prohibida la venta o redistribución del archivo.")


def info():
    return {"motor": VERSION,
            "fuentes": [{"id": f, "nombre": n} for f, n in lc.FUENTES],
            "colores": [{"id": k, "nombre": n} for k, n in lc.COLORES],
            "impresoras": [{"id": k, "nombre": n, "cama": c} for k, n, c in lc.IMPRESORAS],
            "densidades": [{"id": k, "nombre": v[2], "grilla_mm": v[0]} for k, v in sorted(lc.DENSIDADES.items())],
            "defecto": dict(lc.DEFECTO),
            "limites": {k: (list(v) if isinstance(v, tuple) else v) for k, v in lc.LIMITES.items()},
            "license": LICENSE_NOTE}


def _pack(V, F):
    return array.array("f", [c for v in V for c in v]).tobytes(), array.array("I", [i for f in F for i in f]).tobytes()


def _limpio(txt, n=24):
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:n] or "Nombre"


def _sku(o):
    lista = o["lista"]
    total = sum(c for _, c in lista)
    if len(lista) == 1:
        return "Llavero-%s%s" % (_limpio(lista[0][0]), "-x%d" % total if total > 1 else "")
    return "Llaveros-%d-nombres-x%d" % (len(lista), total)


def _ver(opts, lista):
    try:
        k = int((opts or {}).get("ver") or 0)
    except (TypeError, ValueError):
        k = 0
    return max(0, min(len(lista) - 1, k))


def build(opts):
    t0 = time.time()
    try:
        o = lc.opciones(opts)
        k = _ver(opts, o["lista"])
        r = lc.construir(opts, solo=k)
        plan = lc.plan_rapido(o)
    except ValueError as e:
        return {"summary": {"valid": False, "errors": [str(e)], "warnings": [], "sku": "—",
                            "seconds": round(time.time() - t0, 2)}, "parts": []}
    h = r["llaveros"][k]
    parts = []
    for nombre, V, F in h["piezas"]:
        pos, idx = _pack(V, F)
        parts.append({"name": nombre, "positions": pos, "indices": idx, "vertices": len(V), "triangles": len(F)})
    rep = dict(r["reporte"])
    inf = h["info"]
    rep.update({"valid": True, "errors": [], "warnings": rep.pop("avisos") + plan["avisos"], "sku": _sku(o),
                "seconds": round(time.time() - t0, 2), "motor": VERSION, "ver": k,
                "actual": {"nombre": inf["nombre"], "cantidad": o["lista"][k][1], "letra_mm": inf["letra_mm"],
                           "medidas_mm": [inf["ancho_mm"], inf["alto_mm"], inf["grosor_mm"]], "achicado": inf["achicado"]},
                "ojal": inf["ojal"], "placas": plan["placas"], "cama_mm": plan["cama"],
                "por_nombre": _por_nombre(o["lista"], plan["placas"]),
                "triangulos": sum(len(F) for _, _, F in h["piezas"])})
    return {"summary": rep, "parts": parts}


def _por_nombre(lista, placas):
    """Cuántas copias de cada nombre van y en qué placa: [{nombre, cantidad, placas: [n por placa]}]."""
    out = [{"nombre": n, "cantidad": c, "placas": [0] * len(placas)} for n, c in lista]
    for i, placa in enumerate(placas):
        for e in placa:
            out[e["k"]]["placas"][i] += 1
    return out


_MEMO = {}          # llaveros ya calculados para la vista de placa (el worker vive entre pedidos)


def _llavero_memo(nombre, o):
    claves = ("fuente", "alto", "largo_max", "contorno", "grosor", "relieve", "capa_color", "agujero", "colores", "calidad",
              "densidad")
    k = (nombre,) + tuple(o[c] for c in claves)
    if k not in _MEMO:
        if len(_MEMO) > 80:
            _MEMO.clear()
        _MEMO[k] = lc.llavero(nombre, o)
    return _MEMO[k]


def build_placa(opts):
    """La placa n (opts.placa) como queda en la impresora: cada nombre distinto una vez (en
    densidad baja: a esa distancia no se notan las facetas) y dónde va cada copia."""
    t0 = time.time()
    try:
        o = lc.opciones(dict(opts or {}, calidad="borrador"))
    except ValueError as e:
        return {"summary": {"valid": False, "errors": [str(e)]}, "parts": []}
    plan = lc.plan_rapido(o)
    try:
        n = int((opts or {}).get("placa") or 0)
    except (TypeError, ValueError):
        n = 0
    n = max(0, min(len(plan["placas"]) - 1, n))
    placa = plan["placas"][n]
    parts, instancias, centros = [], [], {}
    for e in placa:
        k = e["k"]
        if k not in centros:
            h = _llavero_memo(o["lista"][k][0], o)
            allv = [v for _, V, _ in h["piezas"] for v in V]
            cx = (min(v[0] for v in allv) + max(v[0] for v in allv)) / 2.0
            cy = (min(v[1] for v in allv) + max(v[1] for v in allv)) / 2.0
            centros[k] = True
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


def _normal(opts):
    o = dict(opts or {})
    o["calidad"] = "normal"
    return o


def _xml(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _stl(V, F, nombre):
    import struct
    out = io.BytesIO()
    out.write(("TecnoBear " + nombre)[:80].ljust(80).encode("ascii", "replace"))
    out.write(struct.pack("<I", len(F)))
    for a, b, c in F:
        A, B, C = V[a], V[b], V[c]
        u = (B[0] - A[0], B[1] - A[1], B[2] - A[2])
        w = (C[0] - A[0], C[1] - A[1], C[2] - A[2])
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        out.write(struct.pack("<12fH", *n, *A, *B, *C, 0))
    return out.getvalue()


def _3mf(objetos, meta, cama):
    """objetos = [(nombre, [(parte, V, F)], x, y)]: cada llavero es UN objeto con sus partes
    (la placa en el filamento 1 y las letras en el 2), ubicado en (x, y) de la cama."""
    res, items, ajustes = [], [], []
    oid = 0
    for nombre, partes, x, y in objetos:
        comps, cfg = [], []
        allv = [v for _, V, _ in partes for v in V]
        cx = (min(v[0] for v in allv) + max(v[0] for v in allv)) / 2.0
        cy = (min(v[1] for v in allv) + max(v[1] for v in allv)) / 2.0
        for parte, V, F in partes:
            oid += 1
            verts = "".join('<vertex x="%.3f" y="%.3f" z="%.3f"/>' % (a - cx, b - cy, c) for a, b, c in V)
            tris = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in F)
            res.append('<object id="%d" type="model" name="%s"><mesh><vertices>%s</vertices><triangles>%s</triangles></mesh></object>'
                       % (oid, _xml("%s · %s" % (nombre, parte.lower())), verts, tris))
            comps.append('<component objectid="%d"/>' % oid)
            cfg.append('<part id="%d" subtype="normal_part"><metadata key="name" value="%s"/>'
                       '<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>'
                       '<metadata key="extruder" value="%d"/></part>' % (oid, _xml(parte), 2 if parte in ("LETRAS", "RELIEVE") else 1))
        oid += 1
        res.append('<object id="%d" type="model" name="%s"><components>%s</components></object>'
                   % (oid, _xml(nombre), "".join(comps)))
        items.append('<item objectid="%d" transform="1 0 0 0 1 0 0 0 1 %.3f %.3f 0"/>' % (oid, x, y))
        ajustes.append('<object id="%d"><metadata key="name" value="%s"/><metadata key="extruder" value="1"/>%s</object>'
                       % (oid, _xml(nombre), "".join(cfg)))
    md = "".join('<metadata name="%s">%s</metadata>' % (k, _xml(v)) for k, v in meta.items())
    model = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="es-AR" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">%s<resources>%s</resources>'
             '<build>%s</build></model>') % (md, "".join(res), "".join(items))
    config = '<?xml version="1.0" encoding="UTF-8"?>\n<config>%s</config>\n' % "".join(ajustes)
    ctypes = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            '</Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/model_settings.config", config)
    return buf.getvalue()


def export_3mf(opts):
    o = _normal(opts)
    r = lc.construir(o)
    oo = r["opciones"]
    lista = oo["lista"]
    pl = lc.placas(r)
    sku = _sku(oo)
    archivos = []
    for n, placa in enumerate(pl):
        objetos = []
        for k, copia, x, y in placa:
            nombre = lista[k][0] + (" %d" % (copia + 1) if lista[k][1] > 1 else "")
            objetos.append((nombre, r["llaveros"][k]["piezas"], x, y))
        meta = {"Title": sku + (" · placa %d de %d" % (n + 1, len(pl)) if len(pl) > 1 else ""),
                "Designer": "TecnoBear", "Copyright": "© TecnoBear — Yoel Almirón.", "LicenseTerms": LICENSE_NOTE,
                "Application": "TecnoBear Llaveros %s" % VERSION, "CreationDate": time.strftime("%Y-%m-%d")}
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
    """Un STL por nombre distinto (la placa y, en dos colores, las letras aparte). Con un
    solo nombre y una sola parte, el STL suelto; si no, un ZIP."""
    o = _normal(opts)
    r = lc.construir(o)
    oo = r["opciones"]
    archivos = []
    for (nombre, cant), h in zip(oo["lista"], r["llaveros"]):
        base = "Llavero-%s" % _limpio(nombre)
        for parte, V, F in h["piezas"]:
            sufijo = "" if parte == "LLAVERO" else "_letras"
            archivos.append(("%s%s%s.stl" % (base, sufijo, "_x%d" % cant if cant > 1 else ""), _stl(V, F, nombre)))
    if len(archivos) == 1:
        return archivos[0]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, data in archivos:
            z.writestr(nombre, data)
    return _sku(oo) + "_stl.zip", buf.getvalue()


def cotizar(opts):
    """Cada nombre distinto (con su cantidad) medido para el cotizador."""
    o = dict(opts or {})
    o["calidad"] = o.get("cotizar_calidad", "borrador")
    r = lc.construir(o)
    oo = r["opciones"]
    piezas = []
    for (nombre, cant), h in zip(oo["lista"], r["llaveros"]):
        for parte, V, F in h["piezas"]:
            piezas.append(cotizador.pieza(nombre if parte == "LLAVERO" else nombre + " · letras", V, F, cantidad=cant,
                                          color=2 if parte == "LETRAS" else 1, grupo=nombre))
    return cotizador.resultado(piezas, _sku(oo), ["La argollita y la cadenita no se imprimen."])
