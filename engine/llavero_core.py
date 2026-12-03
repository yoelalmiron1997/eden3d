# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""
LLAVEROS CON NOMBRE (por cantidad)
==================================
El nombre en letras gruesas y, abajo, una placa que sigue el contorno de las letras (con
los huecos de adentro rellenos) y un ojal a la izquierda para la argolla. Se arman muchos
de una: una lista de nombres, cada uno con su cantidad, y se acomodan en las placas de la
impresora.

Colores:
  relieve : las letras más altas que la placa (cambio de filamento a mano en esa capa, o
            un color solo)
  ams     : todo plano, las letras al ras en las últimas capas de arriba: el laminador le
            asigna otro filamento a esa parte (AMS lite de la Bambu Lab A1 mini)
  uno     : un solo color (letras en relieve)

Mismas herramientas que la chapita: texto → grilla → distancia (EDT) → contornos → prismas.
"""
import math
import re

import mate_fuentes
import topper_core as tc

TAU = 2.0 * math.pi
FUENTES = [("ultra", "Ultra (serif gruesa)"), ("alfa_slab_one", "Alfa Slab One (slab)"), ("bree_serif", "Bree Serif"),
           ("lilita_one", "Lilita One (gruesa)"), ("archivo_black", "Archivo Black (bloque)"),
           ("fredoka", "Fredoka (redondeada)"), ("luckiest_guy", "Luckiest Guy (cómic)"), ("bungee", "Bungee (cartel)"),
           ("russo_one", "Russo One (deportiva)"), ("pacifico", "Pacifico (cursiva)"), ("lobster", "Lobster (cursiva)")]
IDS = [f for f, _ in FUENTES]
COLORES = [("relieve", "Dos colores · letras en relieve (cambio de filamento a mano)"),
           ("ams", "Dos colores · todo plano, misma capa (AMS lite / A1 mini)"),
           ("uno", "Un color · letras en relieve")]
# impresora: tamaño de la cama (para acomodar las placas)
IMPRESORAS = [("a1mini", "Bambu Lab A1 mini", 180.0), ("bambu", "Bambu Lab A1 / P1 / X1", 256.0),
              ("otra", "Otra impresora (220 mm)", 220.0)]
DEFECTO = {"nombres": "Lucas\nSofia", "fuente": "ultra", "alto": 14.0, "largo_max": 85.0, "contorno": 3.0,
           "grosor": 3.0, "relieve": 1.4, "capa_color": 0.6, "agujero": 4.5, "colores": "relieve",
           "impresora": "a1mini", "separacion": 4.0, "densidad": 3, "calidad": "normal"}
# densidad poligonal: (grilla en mm, tolerancia de simplificación en mm, nombre). Más densidad,
# curvas más lisas (menos facetas en la o, la s…) pero más triángulos y más tiempo por nombre.
DENSIDADES = {1: (0.14, 0.05, "Baja"), 2: (0.10, 0.035, "Media"), 3: (0.075, 0.022, "Alta"),
              4: (0.055, 0.014, "Muy alta"), 5: (0.042, 0.009, "Máxima")}
LIMITES = {"alto": (8.0, 30.0), "largo_max": (40.0, 160.0), "contorno": (1.5, 6.0), "grosor": (2.0, 5.0),
           "relieve": (0.6, 3.0), "capa_color": (0.4, 1.2), "agujero": (3.0, 8.0), "separacion": (2.0, 10.0),
           "densidad": (1, 5),
           "nombres": 200, "caracteres": 16, "cantidad": 99}
MARGEN_CAMA = 6.0       # mm libres en el borde de la cama
LETRA_MIN = 6.0         # mm: más chica, la letra fina no se imprime bien


def _f(v, d, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return d
    return max(lo, min(hi, v))


# "Lucas x3", "Lucas ×3", "Lucas *3", "3 x Lucas", "Lucas, 3", "Lucas (3)"
_CANT = [re.compile(r"^(?P<n>.+?)\s*[x×*]\s*(?P<c>\d{1,3})$", re.I),
         re.compile(r"^(?P<c>\d{1,3})\s*[x×*]\s*(?P<n>.+)$", re.I),
         re.compile(r"^(?P<n>.+?)\s*[,;:]\s*(?P<c>\d{1,3})$"),
         re.compile(r"^(?P<n>.+?)\s*\(\s*(?P<c>\d{1,3})\s*\)$")]


def leer_nombres(texto):
    """[(nombre, cantidad)] de una lista: un nombre por renglón (o separados por coma),
    con la cantidad opcional: "Lucas x3", "3 x Lucas", "Lucas, 3" o "Lucas (3)"."""
    if isinstance(texto, (list, tuple)):
        renglones = [str(x) for x in texto]
    else:
        renglones = str(texto or "").replace("\r", "").split("\n")
    out = []
    for r in renglones:
        r = " ".join(r.split())
        if not r:
            continue
        # varios nombres en un renglón, separados por coma (sin cantidad numérica después)
        partes = [r]
        if "," in r and not re.search(r",\s*\d{1,3}$", r):
            partes = [p.strip() for p in r.split(",") if p.strip()]
        for p in partes:
            n, c = p, 1
            for rx in _CANT:
                m = rx.match(p)
                if m:
                    n, c = m.group("n").strip(), int(m.group("c"))
                    break
            if n:
                out.append((n, c))
    return out


def opciones(o):
    o = dict(DEFECTO, **(o or {}))
    if o.get("fuente") not in IDS:
        raise ValueError("Tipografía desconocida: %s" % o.get("fuente"))
    if o.get("colores") not in [k for k, _ in COLORES]:
        raise ValueError("Colores desconocidos: %s" % o.get("colores"))
    if o.get("impresora") not in [k for k, _, _ in IMPRESORAS]:
        raise ValueError("Impresora desconocida: %s" % o.get("impresora"))
    for k in ("alto", "largo_max", "contorno", "grosor", "relieve", "capa_color", "agujero", "separacion"):
        o[k] = _f(o.get(k), DEFECTO[k], *LIMITES[k])
    lista = leer_nombres(o.get("nombres"))
    if not lista:
        raise ValueError("Escribí al menos un nombre")
    if len(lista) > LIMITES["nombres"]:
        raise ValueError("Hasta %d nombres distintos por tanda" % LIMITES["nombres"])
    for n, c in lista:
        if len(n) > LIMITES["caracteres"]:
            raise ValueError("«%s» es muy largo: hasta %d letras por llavero" % (n, LIMITES["caracteres"]))
        if not 1 <= c <= LIMITES["cantidad"]:
            raise ValueError("La cantidad de «%s» tiene que ser entre 1 y %d" % (n, LIMITES["cantidad"]))
        _, err = mate_fuentes.limpiar(n, o["fuente"])
        if err:
            raise ValueError("«%s»: %s" % (n, err))
    o["lista"] = lista
    # en "misma capa" las letras ocupan las últimas capas: nunca más que la mitad del grosor
    o["capa_color"] = min(o["capa_color"], o["grosor"] / 2.0)
    o["densidad"] = int(round(_f(o.get("densidad"), DEFECTO["densidad"], *LIMITES["densidad"])))
    # "borrador" (o el "preview" de antes): la grilla más gruesa, para cotizar rápido
    o["calidad"] = "borrador" if o.get("calidad") in ("borrador", "preview") else "normal"
    return o


def _circ(cx, cy, r, n=72):
    return [(cx + r * math.cos(TAU * k / n), cy + r * math.sin(TAU * k / n)) for k in range(n)]


def _texto(txt, fid):
    t, err = mate_fuentes.limpiar(txt, fid)
    if err:
        raise ValueError(err)
    P = mate_fuentes.contornos(t, fid)
    pts = [p for Q in P for p in Q]
    return P, (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _suavizar(f, pasadas=2):
    ny, nx = len(f), len(f[0])
    for _ in range(pasadas):
        f = [[(r[max(i - 1, 0)] + 2 * r[i] + r[min(i + 1, nx - 1)]) * 0.25 for i in range(nx)] for r in f]
        f = [[(f[max(j - 1, 0)][i] + 2 * f[j][i] + f[min(j + 1, ny - 1)][i]) * 0.25 for i in range(nx)]
             for j in range(ny)]
    return f


def _rellenar_huecos(M, nx, ny):
    """Rellena lo vacío que no toca el borde de la grilla (el adentro de la o, la a…)."""
    afuera = [bytearray(nx) for _ in range(ny)]
    pila = [(i, j) for i in range(nx) for j in (0, ny - 1)] + [(i, j) for j in range(ny) for i in (0, nx - 1)]
    while pila:
        i, j = pila.pop()
        if afuera[j][i] or M[j][i]:
            continue
        afuera[j][i] = 1
        if i > 0:
            pila.append((i - 1, j))
        if i < nx - 1:
            pila.append((i + 1, j))
        if j > 0:
            pila.append((i, j - 1))
        if j < ny - 1:
            pila.append((i, j + 1))
    for j in range(ny):
        Mj, Aj = M[j], afuera[j]
        for i in range(nx):
            if not Aj[i]:
                Mj[i] = 1


def _escala(nombre, o):
    """(contornos, caja del texto, caja de la H, escala, radio agujero, radio ojal): la altura
    de las mayúsculas manda (la "L" de Lucas); si el nombre pasa el largo máximo, se achica."""
    P, bb = _texto(nombre, o["fuente"])
    _, bbh = _texto("H", o["fuente"])
    s = o["alto"] / (bbh[3] - bbh[1])
    w = (bb[2] - bb[0]) * s
    ra = o["agujero"] / 2.0
    re_ = ra + 2.6                                   # pared del ojal
    c = o["contorno"]
    largo_txt_max = o["largo_max"] - 2 * c - 2 * re_ + 1.5
    if w > largo_txt_max:
        s *= largo_txt_max / w
    return P, bb, bbh, s, ra, re_


def medida(nombre, o):
    """Medida aproximada (±1 mm) de un llavero sin armarlo: (ancho, alto, letra)."""
    P, bb, bbh, s, ra, re_ = _escala(nombre, o)
    c = o["contorno"]
    # (calibrado contra los llaveros armados: ±1,2 mm; la separación absorbe la diferencia)
    w = (bb[2] - bb[0]) * s + 2 * c + 1.45 * re_ - 1.5
    h = max((bb[3] - bb[1]) * s + 2 * c, 2 * re_)
    return w, h, (bbh[3] - bbh[1]) * s


def plan_rapido(o):
    """Cuántas placas lleva la tanda y dónde va cada copia (con medidas aproximadas)."""
    cama = dict((k, c) for k, _, c in IMPRESORAS)[o["impresora"]]
    cajas, ref = [], []
    for k, (n, c) in enumerate(o["lista"]):
        w, h, _ = medida(n, o)
        for _ in range(c):
            cajas.append((w, h))
            ref.append(k)
    pos = acomodar(cajas, cama, o["separacion"])
    n = max(p[0] for p in pos) + 1
    placas = [[] for _ in range(n)]
    for k, (w, h), (pl, x, y) in zip(ref, cajas, pos):
        placas[pl].append({"k": k, "nombre": o["lista"][k][0], "x": round(x, 1), "y": round(y, 1),
                           "w": round(w, 1), "h": round(h, 1)})
    avisos = []
    if n > 1:
        avisos.append("La tanda ocupa %d placas de %d mm: el 3MF baja como un ZIP con un archivo por placa" % (n, cama))
    return {"placas": placas, "cama": cama, "avisos": avisos}


def llavero(nombre, o):
    """Un llavero: {"piezas": [(nombre, V, F)], "info": {...}} con la placa apoyada en z = 0,
    el ojal a la izquierda y el texto centrado en el origen."""
    P, bb, bbh, s, ra, re_ = _escala(nombre, o)
    c = o["contorno"]
    alto_letra = (bbh[3] - bbh[1]) * s
    T_polys = [[((x - (bb[0] + bb[2]) / 2.0) * s, (y - (bbh[1] + bbh[3]) / 2.0) * s) for x, y in Q] for Q in P]
    pts = [p for Q in T_polys for p in Q]
    tx0, ty0 = min(p[0] for p in pts), min(p[1] for p in pts)
    tx1, ty1 = max(p[0] for p in pts), max(p[1] for p in pts)
    res, eps, _ = DENSIDADES[1 if o["calidad"] == "borrador" else o["densidad"]]
    pad = c + 2 * re_ + 2.0
    g = tc.Grilla(tx0 - pad, ty0 - c - 2.0, tx1 + c + 2.0, ty1 + c + 2.0, res)
    T = g.llenar(T_polys)
    # la placa: todo lo que está a menos de "contorno" de las letras, sin huecos adentro
    D = tc.edt(T, g.nx, g.ny, 1)
    lim = (c / res) ** 2
    B = [bytearray(1 if d <= lim else 0 for d in fila) for fila in D]
    _rellenar_huecos(B, g.nx, g.ny)
    # el ojal: a la izquierda, a media altura de las mayúsculas, encimado con la placa
    ay = 0.0
    j_ay = min(g.ny - 1, max(0, int((ay - g.y0) / res)))
    fila = B[j_ay]
    i_izq = next((i for i in range(g.nx) if fila[i]), int((tx0 - c - g.x0) / res))
    x_izq = g.x0 + i_izq * res
    ax = x_izq - re_ + 0.55 * re_
    ojal = g.llenar([_circ(ax, ay, re_)])
    for j in range(g.ny):
        Bj, Oj = B[j], ojal[j]
        for i in range(g.nx):
            if Oj[i]:
                Bj[i] = 1
    # unión suave entre el ojal y la placa: un cierre (dilatar y erosionar 1,2 mm)
    r_c = 1.2
    Dout = tc.edt(B, g.nx, g.ny, 1)
    lim_c = (r_c / res) ** 2
    Bd = [bytearray(1 if d <= lim_c else 0 for d in fila) for fila in Dout]
    Din = tc.edt(Bd, g.nx, g.ny, 0)
    B = [bytearray(1 if d > lim_c else 0 for d in fila) for fila in Din]
    agujero = g.llenar([_circ(ax, ay, ra, 48)])
    for j in range(g.ny):
        Bj, Hj, Tj = B[j], agujero[j], T[j]
        for i in range(g.nx):
            if Hj[i]:
                Bj[i] = 0
                Tj[i] = 0
            elif Tj[i] and not Bj[i]:
                Tj[i] = 0
    fB = _suavizar(tc.campo(B, g))
    fT = _suavizar(tc.campo(T, g), 1)
    lazos = lambda f, amin: [Q for Q in (tc._simplificar(L, eps) for L in tc.lazos(f, g)) if abs(tc._area(Q)) > amin]
    lB, lT = lazos(fB, 0.1), lazos(fT, 0.04)
    h, r = o["grosor"], o["relieve"]
    if o["colores"] in ("relieve", "uno"):
        Vb, Fb = tc.extruir(lB, 0.0, h)
        Vt, Ft = tc.extruir(lT, h - 0.01, h + r)
        if o["colores"] == "uno":
            off = len(Vb)
            piezas = [("LLAVERO", Vb + Vt, Fb + [(a + off, b + off, cc + off) for a, b, cc in Ft])]
        else:
            piezas = [("LLAVERO", Vb, Fb), ("LETRAS", Vt, Ft)]
        alto_total = h + r
    else:
        # misma capa: la placa hasta h - capa y, arriba, la placa sin las letras; las letras
        # llenan ese hueco al ras (otra parte del mismo objeto, otro filamento)
        zc = h - o["capa_color"]
        fr = [[min(a, -b) for a, b in zip(fa, fb)] for fa, fb in zip(fB, fT)]
        lR = lazos(fr, 0.04)
        Vb, Fb = tc.extruir(lB, 0.0, zc)
        Vr, Fr = tc.extruir(lR, zc - 0.01, h)
        off = len(Vb)
        Vt, Ft = tc.extruir(lT, zc, h)
        piezas = [("LLAVERO", Vb + Vr, Fb + [(a + off, b + off, cc + off) for a, b, cc in Fr]), ("LETRAS", Vt, Ft)]
        alto_total = h
    allv = [v for _, V, _ in piezas for v in V]
    x0, x1 = min(v[0] for v in allv), max(v[0] for v in allv)
    y0, y1 = min(v[1] for v in allv), max(v[1] for v in allv)
    info = {"nombre": nombre, "letra_mm": round(alto_letra, 1), "ancho_mm": round(x1 - x0, 1),
            "alto_mm": round(y1 - y0, 1), "grosor_mm": round(alto_total, 2),
            "achicado": alto_letra < o["alto"] - 0.05, "caja": (x0, y0, x1, y1),
            "ojal": {"x": round(ax, 2), "y": round(ay, 2), "r_agujero": ra, "r_ojal": re_}}
    return {"piezas": piezas, "info": info, "grilla": g, "placa": B, "letras": T}


def acomodar(cajas, cama, sep):
    """Acomoda rectángulos (ancho, alto) en placas de cama × cama, en filas (los más
    largos primero). Devuelve [(placa, x, y)] por rectángulo: el centro del rectángulo
    en coordenadas de la cama (0..cama)."""
    util = cama - 2 * MARGEN_CAMA
    orden = sorted(range(len(cajas)), key=lambda k: (-cajas[k][1], -cajas[k][0]))
    pos = [None] * len(cajas)
    placa, x, y, alto_fila = 0, 0.0, 0.0, 0.0
    for k in orden:
        w, h = cajas[k]
        if w > util or h > util:
            raise ValueError("Un llavero mide %.0f × %.0f mm y no entra en la cama de %.0f mm: achicá el largo máximo"
                             % (w, h, cama))
        if x + w > util + 1e-6:                     # fila nueva
            x, y = 0.0, y + alto_fila + sep
            alto_fila = 0.0
        if y + h > util + 1e-6:                     # placa nueva
            placa, x, y, alto_fila = placa + 1, 0.0, 0.0, 0.0
        pos[k] = (placa, MARGEN_CAMA + x + w / 2.0, cama - MARGEN_CAMA - y - h / 2.0)
        x += w + sep
        alto_fila = max(alto_fila, h)
    return pos


def construir(opts, solo=None):
    """Todos los llaveros de la lista (uno por nombre distinto; las copias se repiten al
    acomodar). solo: índice de un nombre para armar sólo ese (vista previa)."""
    o = opciones(opts)
    lista = o["lista"]
    cama = dict((k, c) for k, _, c in IMPRESORAS)[o["impresora"]]
    hechos = []
    for k, (n, c) in enumerate(lista):
        if solo is not None and k != solo:
            hechos.append(None)
            continue
        hechos.append(llavero(n, o))
    total = sum(c for _, c in lista)
    avisos = []
    chicos = [h["info"]["nombre"] for h in hechos if h and h["info"]["letra_mm"] < LETRA_MIN]
    if chicos:
        avisos.append("Con el largo máximo, la letra de %s queda de menos de %d mm: subí el largo o usá una "
                      "tipografía más angosta" % (", ".join("«%s»" % n for n in chicos[:4]), LETRA_MIN))
    achicados = [h["info"]["nombre"] for h in hechos if h and h["info"]["achicado"]]
    if achicados:
        avisos.append("Se achicaron para no pasar el largo máximo: %s" % ", ".join("«%s»" % n for n in achicados[:6])
                      + ("…" if len(achicados) > 6 else ""))
    if o["densidad"] >= 4 and len(lista) > 8 and o["calidad"] != "borrador":
        avisos.append("Densidad %s con %d nombres distintos: la descarga va a tardar más (cada nombre se "
                      "calcula más fino)" % (DENSIDADES[o["densidad"]][2].lower(), len(lista)))
    rep = {"nombres": [{"nombre": n, "cantidad": c} for n, c in lista], "total": total, "distintos": len(lista),
           "fuente": o["fuente"], "colores": o["colores"], "impresora": o["impresora"], "cama_mm": cama,
           "alto_mm": o["alto"], "grosor_mm": o["grosor"], "relieve_mm": o["relieve"] if o["colores"] != "ams" else 0,
           "capa_color_mm": round(o["capa_color"], 2) if o["colores"] == "ams" else None,
           "capas_color": int(round(o["capa_color"] / 0.2)) if o["colores"] == "ams" else None,
           "cambio_mm": round(o["grosor"], 2) if o["colores"] == "relieve" else None,
           "agujero_mm": o["agujero"], "contorno_mm": o["contorno"], "densidad": o["densidad"],
           "densidad_nombre": DENSIDADES[o["densidad"]][2], "grilla_mm": DENSIDADES[o["densidad"]][0],
           "avisos": avisos}
    return {"opciones": o, "llaveros": hechos, "reporte": rep, "cama": cama}


def placas(r):
    """Reparte todas las copias en placas: [[(k_llavero, copia, x, y)]] por placa. Usa el
    mismo acomodo que plan_rapido (lo que la página muestra es lo que se descarga): cada
    llavero va centrado en su lugar."""
    plan = plan_rapido(r["opciones"])
    out = []
    for placa in plan["placas"]:
        vistos = {}
        fila = []
        for e in placa:
            copia = vistos.get(e["k"], 0)
            vistos[e["k"]] = copia + 1
            fila.append((e["k"], copia, e["x"], e["y"]))
        out.append(fila)
    return out
