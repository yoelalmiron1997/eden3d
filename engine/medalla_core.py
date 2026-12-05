# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""
MEDALLAS — Motor (Python puro: corre igual en el navegador con Pyodide)
=======================================================================
Una medalla redonda con la oreja para la cinta arriba, el borde en relieve, un texto curvo
arriba (una o dos líneas), otro abajo, laureles a los costados, estrellitas, y en el centro
el número (o un texto), una pelota o una estrella con su texto. Se arma una tanda por
cantidad: "1 x10", "2 x10", "3 x10" → 30 medallas acomodadas en la cama.

Todo es vectorial (los contornos de la tipografía se curvan sobre el arco y se extruyen tal
cual): no hay grilla, así que es rápido y las curvas salen lisas.

    opciones(o)        -> opciones validadas (o["lista"] = [(centro, cantidad)])
    medalla(centro, o) -> {"piezas": [(nombre, V, F)], "info": {...}}
    plan_rapido(o)     -> placas con el lugar de cada copia
    construir(opts)    -> todas las medallas distintas + reporte
"""
import math

import llavero_core as lc
import mate_fuentes
import topper_core as tc

VERSION = "1.0.0"

FUENTES = [("alfa_slab_one", "Alfa Slab One (slab)"), ("ultra", "Ultra (serif gruesa)"),
           ("archivo_black", "Archivo Black (bloque)"), ("russo_one", "Russo One (deportiva)"),
           ("lilita_one", "Lilita One (gruesa)"), ("bungee", "Bungee (cartel)"), ("anton", "Anton (condensada)"),
           ("luckiest_guy", "Luckiest Guy (cómic)"), ("fredoka", "Fredoka (redondeada)")]
IDS = [f for f, _ in FUENTES]
MODELOS = [("numero", "Número o texto al centro"), ("pelota", "Pelota de fútbol + texto"),
           ("estrella", "Estrella + texto"), ("liso", "Centro liso (para un sticker)")]
COLORES = [("uno", "Un color, con relieve"), ("relieve", "Dos colores: el relieve de otro color"),
           ("ams", "Dos colores en la misma capa (AMS)")]
IMPRESORAS = lc.IMPRESORAS
MARGEN_CAMA = lc.MARGEN_CAMA
# densidad: el largo máximo (mm) de cada tramo de los arcos y las letras curvadas
DENSIDADES = {1: (1.2, "Baja"), 2: (0.8, "Media"), 3: (0.5, "Alta"), 4: (0.35, "Muy alta"), 5: (0.25, "Máxima")}

DEFECTO = {"centros": "1 x10\n2 x10\n3 x10", "arriba": "ESCUELA DE FÚTBOL", "arriba2": "LA GLORIA",
           "abajo": "FIN DE AÑO 2026", "modelo": "numero", "fuente": "alfa_slab_one", "diametro": 60.0,
           "grosor": 3.0, "relieve": 1.0, "borde": 1.8, "cinta": 22.0, "laureles": True, "adornos": True,
           "colores": "uno", "capa_color": 0.6, "atras": "", "atras2": "", "impresora": "a1mini",
           "separacion": 4.0, "densidad": 3}
LIMITES = {"diametro": (40.0, 90.0), "grosor": (2.0, 6.0), "relieve": (0.4, 2.5), "borde": (1.0, 4.0),
           "cinta": (10.0, 30.0), "separacion": (2.0, 10.0), "densidad": (1, 5), "capa_color": (0.2, 1.2),
           "centros": 30, "caracteres_centro": 12, "texto": 28, "cantidad": 99}


def _f(v, d, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = d
    if x != x:
        x = d
    return max(lo, min(hi, x))


def _si(v, d):
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "no")
    return d if v is None else bool(v)


def _texto_ok(t, fid, que):
    t = " ".join(str(t or "").split())
    if len(t) > LIMITES["texto"]:
        raise ValueError("%s puede tener hasta %d caracteres." % (que, LIMITES["texto"]))
    g = mate_fuentes.cargar(fid)["glifos"]
    malos = sorted({c for c in t if c != " " and c not in g})
    if malos:
        raise ValueError("%s tiene caracteres que la tipografía no trae: %s" % (que, " ".join(malos)))
    return t


def opciones(o):
    o = dict(DEFECTO, **(o or {}))
    if o.get("fuente") not in IDS:
        o["fuente"] = DEFECTO["fuente"]
    if o.get("modelo") not in [k for k, _ in MODELOS]:
        o["modelo"] = DEFECTO["modelo"]
    if o.get("colores") not in [k for k, _ in COLORES]:
        o["colores"] = DEFECTO["colores"]
    if o.get("impresora") not in [k for k, _, _ in IMPRESORAS]:
        o["impresora"] = DEFECTO["impresora"]
    for k in ("diametro", "grosor", "relieve", "borde", "cinta", "separacion", "capa_color"):
        o[k] = _f(o.get(k), DEFECTO[k], *LIMITES[k])
    o["densidad"] = int(round(_f(o.get("densidad"), DEFECTO["densidad"], *LIMITES["densidad"])))
    o["laureles"] = _si(o.get("laureles"), DEFECTO["laureles"])
    o["adornos"] = _si(o.get("adornos"), DEFECTO["adornos"])
    # la cinta tiene que entrar en la oreja sin pasarse del ancho de la medalla
    o["cinta"] = min(o["cinta"], o["diametro"] * 0.62)
    o["capa_color"] = min(o["capa_color"], o["grosor"] / 2.0)
    fid = o["fuente"]
    o["arriba"] = _texto_ok(o.get("arriba"), fid, "El texto de arriba")
    o["arriba2"] = _texto_ok(o.get("arriba2"), fid, "La segunda línea de arriba")
    o["abajo"] = _texto_ok(o.get("abajo"), fid, "El texto de abajo")
    o["atras"] = _texto_ok(o.get("atras"), fid, "El texto de atrás")
    o["atras2"] = _texto_ok(o.get("atras2"), fid, "La segunda línea de atrás")
    lista = lc.leer_nombres(o.get("centros"))
    if not lista:
        raise ValueError("Escribí al menos un centro: el número o el texto de cada medalla (p. ej. 1 x10).")
    if len(lista) > LIMITES["centros"]:
        raise ValueError("Hasta %d medallas distintas por tanda." % LIMITES["centros"])
    g = mate_fuentes.cargar(fid)["glifos"]
    vistos, limpia = {}, []
    for n, c in lista:
        if len(n) > LIMITES["caracteres_centro"]:
            raise ValueError("«%s»: el centro puede tener hasta %d caracteres." % (n, LIMITES["caracteres_centro"]))
        if not 1 <= c <= LIMITES["cantidad"]:
            raise ValueError("«%s»: la cantidad va entre 1 y %d." % (n, LIMITES["cantidad"]))
        malos = sorted({ch for ch in n if ch != " " and ch not in g})
        if malos and o["modelo"] != "liso":
            raise ValueError("«%s» tiene caracteres que la tipografía no trae: %s" % (n, " ".join(malos)))
        if n in vistos:                          # el mismo centro dos veces: se suman
            limpia[vistos[n]] = (n, limpia[vistos[n]][1] + c)
        else:
            vistos[n] = len(limpia)
            limpia.append((n, c))
    o["lista"] = limpia
    return o


# ------------------------------------------------------------------ geometría 2D
def _area(P):
    return tc._area(P)


def _dentro(p, P):
    return tc._dentro(p, P)


def _orientar(polys):
    """Afuera antihorario, agujeros horario (por cuántos contornos lo rodean)."""
    out = []
    cajas = [(min(x for x, _ in Q), min(y for _, y in Q), max(x for x, _ in Q), max(y for _, y in Q)) if len(Q) >= 3
             else None for Q in polys]
    for i, P in enumerate(polys):
        if len(P) < 3:
            continue
        x, y = P[0]
        prof = sum(1 for j, Q in enumerate(polys) if j != i and cajas[j] and cajas[j][0] <= x <= cajas[j][2]
                   and cajas[j][1] <= y <= cajas[j][3] and _dentro(P[0], Q))
        a = _area(P)
        if (prof % 2 == 0) != (a > 0):
            P = P[::-1]
        out.append(P)
    return out


def _circulo(cx, cy, r, paso, a0=0.0):
    n = max(24, int(math.ceil(2 * math.pi * r / paso)))
    return [(cx + r * math.cos(a0 + 2 * math.pi * k / n), cy + r * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]


def _anillo(r_afuera, r_adentro, paso):
    return [_circulo(0, 0, r_afuera, paso), _circulo(0, 0, r_adentro, paso)[::-1]]


def _subdividir(P, paso):
    out = []
    for a, b in zip(P, P[1:] + P[:1]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(d / paso)))
        for k in range(n):
            t = k / float(n)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _ancho_em(txt, fid):
    f = mate_fuentes.cargar(fid)
    g, kern = f["glifos"], f.get("kern", {})
    x, prev = 0.0, None
    for ch in txt:
        if prev is not None:
            x += kern.get(prev + ch, 0)
        x += g[ch]["a"]
        prev = ch
    return x


def _texto(txt, fid):
    """Contornos (em) del texto y su ancho de avance (em)."""
    if not txt:
        return [], 0.0
    return mate_fuentes.contornos(txt, fid), _ancho_em(txt, fid)


def texto_arco(txt, fid, r_lo, r_hi, arriba, span_max, paso):
    """El texto curvado en la franja r_lo..r_hi, centrado arriba (lectura de izquierda a
    derecha, con los pies hacia afuera) o abajo (con la cabeza hacia el centro). Ocupa el alto
    de la franja contando los acentos; si no entra en span_max (radianes) se achica y queda
    centrado en la franja. Devuelve (polígonos, alto de mayúscula en mm, span usado)."""
    polys, W = _texto(txt, fid)
    if not polys:
        return [], 0.0, 0.0
    fcap = mate_fuentes.cargar(fid)["cap"]
    ys = [y for P in polys for _, y in P]
    y0, y1 = min(ys), max(ys)
    s = (r_hi - r_lo) / (y1 - y0)
    rm = (r_lo + r_hi) / 2.0
    if W * s / rm > span_max:
        s = span_max * rm / W
    alto = (y1 - y0) * s
    pie = (r_lo + r_hi) / 2.0 - alto / 2.0           # el radio de la parte de abajo de las letras
    out = []
    for P in polys:
        Q = _subdividir([((x - W / 2.0) * s, (y - y0) * s) for x, y in P], paso)
        R = []
        for x, y in Q:
            if arriba:
                th, r = math.pi / 2 - x / rm, pie + y
            else:
                th, r = -math.pi / 2 + x / rm, (r_lo + r_hi) - (pie + y)
            R.append((r * math.cos(th), r * math.sin(th)))
        out.append(R)
    return _orientar(out), fcap * s, W * s / rm


def texto_plano(txt, fid, cap, cx, cy, ancho_max):
    """Texto recto centrado en (cx, cy) (centro de la altura de mayúscula); se achica al ancho."""
    polys, W = _texto(txt, fid)
    if not polys:
        return [], cap
    fcap = mate_fuentes.cargar(fid)["cap"]
    s = cap / fcap
    if W * s > ancho_max:
        s = ancho_max / W
        cap = s * fcap
    out = [[(cx + (x - W / 2.0) * s, cy + (y - fcap / 2.0) * s) for x, y in P] for P in polys]
    return _orientar(out), cap


def _hoja(bx, by, ang, L, W, n=10):
    """Una hoja de laurel con la base en (bx, by) apuntando hacia `ang`."""
    ca, sa = math.cos(ang), math.sin(ang)
    lado = []
    for k in range(1, n):
        t = k / float(n)
        lado.append((t * L, W / 2.0 * math.sin(math.pi * t) ** 0.85 * (1 - 0.25 * t)))
    pts = [(0.0, 0.0)] + lado + [(L, 0.0)] + [(x, -y) for x, y in reversed(lado)]
    return [(bx + x * ca - y * sa, by + x * sa + y * ca) for x, y in pts]


def laurel(r_mid, a0, a1, banda, paso, espejo=False):
    """Una rama de laurel sobre el arco r_mid, de a0 (abajo) hacia a1 (la punta)."""
    sentido = 1 if a1 > a0 else -1
    largo_arco = abs(a1 - a0) * r_mid
    ts = max(0.5, banda * 0.07)
    # el tallo: una franja curva con la punta y la base redondeadas
    n = max(8, int(math.ceil(largo_arco / paso)))
    afuera = [((r_mid + ts / 2) * math.cos(a0 + (a1 - a0) * k / n), (r_mid + ts / 2) * math.sin(a0 + (a1 - a0) * k / n))
              for k in range(n + 1)]
    adentro = [((r_mid - ts / 2) * math.cos(a0 + (a1 - a0) * k / n), (r_mid - ts / 2) * math.sin(a0 + (a1 - a0) * k / n))
               for k in range(n + 1)]
    polys = [afuera + adentro[::-1]]
    L = banda * 0.52
    W = L * 0.42
    abre = math.radians(38)
    pasoa = (L * 0.62) / r_mid
    k = 0
    a = a0 + sentido * pasoa * 0.6
    while (a1 - a) * sentido > pasoa * 0.4:
        bx, by = r_mid * math.cos(a), r_mid * math.sin(a)
        tang = a + sentido * math.pi / 2                # hacia la punta
        for lado in (1, -1):
            # hacia afuera (lado 1) o hacia adentro (lado -1) del arco, inclinada hacia la punta
            giro = -lado * abre * sentido
            polys.append(_hoja(bx, by, tang + giro, L * (0.92 if lado < 0 else 1.0), W))
        a += sentido * pasoa
        k += 1
    # la hoja de la punta
    polys.append(_hoja(r_mid * math.cos(a1), r_mid * math.sin(a1), a1 + sentido * math.pi / 2, L * 0.8, W * 0.9))
    if espejo:
        polys = [[(-x, y) for x, y in P] for P in polys]
    return [P if _area(P) > 0 else P[::-1] for P in polys]


def _recortar(P, C):
    """Sutherland–Hodgman: el polígono P recortado por el convexo C (antihorario)."""
    out = P
    for a, b in zip(C, C[1:] + C[:1]):
        if not out:
            break
        ent, out = out, []
        lado = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        for p, q in zip(ent, ent[1:] + ent[:1]):
            sp, sq = lado(p), lado(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def _poligono(cx, cy, r, n, giro):
    return [(cx + r * math.cos(giro + 2 * math.pi * k / n), cy + r * math.sin(giro + 2 * math.pi * k / n)) for k in range(n)]


def pelota(cx, cy, rb, paso):
    """Pelota de fútbol en relieve: el contorno, el pentágono del medio y los cinco de alrededor
    (cortados por el círculo)."""
    aro = max(0.6, rb * 0.09)
    polys = [_circulo(cx, cy, rb, paso), _circulo(cx, cy, rb - aro, paso)[::-1]]
    p = rb * 0.34
    polys.append(_poligono(cx, cy, p, 5, math.pi / 2))
    C = _circulo(cx, cy, rb - aro - 0.45, paso)
    for k in range(5):
        a = math.pi / 2 + math.pi / 5 + 2 * math.pi * k / 5
        d = rb * 0.95
        Q = _recortar(_poligono(cx + d * math.cos(a), cy + d * math.sin(a), p * 1.05, 5, a + math.pi), C)
        if len(Q) >= 3 and abs(_area(Q)) > 0.3:
            polys.append(Q if _area(Q) > 0 else Q[::-1])
    # las costuras: del pentágono del medio a los de afuera
    for k in range(5):
        a = math.pi / 2 + 2 * math.pi * k / 5
        x0, y0 = cx + p * math.cos(a), cy + p * math.sin(a)
        x1, y1 = cx + (rb - aro) * math.cos(a), cy + (rb - aro) * math.sin(a)
        w = max(0.35, rb * 0.045)
        nx, ny = -math.sin(a) * w, math.cos(a) * w
        polys.append([(x0 - nx, y0 - ny), (x1 - nx, y1 - ny), (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)])
    return polys


def _estrella(cx, cy, R):
    P = tc.estrella(cx, cy, R, 5, 0.45)
    return P if _area(P) > 0 else P[::-1]


# ------------------------------------------------------------------ la medalla
def medidas(o):
    """Radio, banda de textos, oreja y caja (ancho, alto) de una medalla."""
    R = o["diametro"] / 2.0
    ri = R * 0.64                              # el aro de adentro
    banda = R - o["borde"] - ri
    wt = o["cinta"] + 2 * 3.2                  # la oreja
    sh = 3.6                                   # alto del agujero de la cinta
    y_ag0 = R + 0.8
    y_ag1 = y_ag0 + sh
    y_top = y_ag1 + 2.6
    return {"R": R, "ri": ri, "banda": banda, "wt": wt, "sh": sh, "y_ag0": y_ag0, "y_ag1": y_ag1, "y_top": y_top,
            "ancho": o["diametro"], "alto": y_top + R}


def _contorno(o, m, paso):
    """El disco con la oreja (antihorario) y el agujero de la cinta (horario)."""
    R, wt, y_top = m["R"], m["wt"], m["y_top"]
    hx = wt / 2.0
    ya = math.sqrt(max(0.0, R * R - hx * hx))
    a_der = math.atan2(ya, hx)
    a_izq = math.pi - a_der
    n = max(48, int(math.ceil((2 * math.pi - (a_izq - a_der)) * R / paso)))
    P = []
    for k in range(n + 1):                      # de la izquierda, por abajo, hasta la derecha
        a = a_izq + (2 * math.pi - (a_izq - a_der)) * k / n
        P.append((R * math.cos(a), R * math.sin(a)))
    rc = 2.5                                    # esquinas de la oreja
    for k in range(9):
        a = 0 + math.pi / 2 * k / 8
        P.append((hx - rc + rc * math.cos(a), y_top - rc + rc * math.sin(a)))
    for k in range(9):
        a = math.pi / 2 + math.pi / 2 * k / 8
        P.append((-hx + rc + rc * math.cos(a), y_top - rc + rc * math.sin(a)))
    # el agujero de la cinta: un rectángulo con las puntas redondas
    cw, r2 = o["cinta"] / 2.0, m["sh"] / 2.0
    yc = (m["y_ag0"] + m["y_ag1"]) / 2.0
    H = []
    for k in range(13):
        a = -math.pi / 2 + math.pi * k / 12
        H.append((cw - r2 + r2 * math.cos(a), yc + r2 * math.sin(a)))
    for k in range(13):
        a = math.pi / 2 + math.pi * k / 12
        H.append((-cw + r2 + r2 * math.cos(a), yc + r2 * math.sin(a)))
    return [P, H[::-1]]


def _centro(centro, o, m, paso):
    """El relieve del medio según el modelo."""
    fid = o["fuente"]
    rc = m["ri"] - 0.7                            # adentro del aro
    if o["modelo"] == "liso":
        return [], None, []
    if o["modelo"] == "numero":
        cap = rc * (1.05 if len(centro) <= 2 else 0.62 if len(centro) <= 4 else 0.42)
        polys, cap = texto_plano(centro, fid, cap, 0.0, -rc * 0.08, rc * 1.42)
        if len(centro) <= 4 and o["adornos"]:
            top = -rc * 0.08 + cap / 2.0
            if top < rc * 0.56:
                polys.append(_estrella(0.0, rc * 0.72, rc * 0.15))
        return polys, cap, []
    # pelota o estrella arriba, el texto abajo
    unir = []
    if o["modelo"] == "pelota":
        polys = pelota(0.0, rc * 0.2, rc * 0.52, paso)
        unir = polys[2:]                               # los pentágonos y las costuras se pisan
    else:
        polys = [_estrella(0.0, rc * 0.2, rc * 0.58)]
    y = -rc * 0.6
    ancho = 2 * math.sqrt(max(0.0, rc * rc - (y - rc * 0.16) ** 2)) * 0.9
    t, cap = texto_plano(centro, fid, rc * 0.27, 0.0, y, ancho)
    return polys + t, cap, unir


def medalla(centro, o):
    """Una medalla: {"piezas": [(nombre, V, F)], "info": {...}} con la base apoyada en z = 0."""
    paso = DENSIDADES[o["densidad"]][0]
    m = medidas(o)
    R, ri, banda = m["R"], m["ri"], m["banda"]
    fid = o["fuente"]
    rel = []
    avisos = []
    # borde y aro de adentro
    rel += _anillo(R, R - o["borde"], paso)
    rel += _anillo(ri, ri - 0.7, paso)
    afuera = R - o["borde"]
    margen = max(0.5, banda * 0.07)
    # textos de arriba (una o dos líneas) y de abajo
    span_arriba = math.radians(118 if o["laureles"] else 150)
    span_abajo = math.radians(84 if o["laureles"] else 120)
    l1, l2 = o["arriba"], o["arriba2"]
    caps = []
    textos = []
    medio_arriba = 0.0
    lo, hi = ri + 0.7 + margen, afuera - margen          # la franja útil de la banda
    if l1 and l2:
        gap = max(0.5, banda * 0.06)
        mitad = (hi - lo - gap) / 2.0
        t1, c1, s1 = texto_arco(l1, fid, hi - mitad, hi, True, span_arriba, paso)
        t2, c2, s2 = texto_arco(l2, fid, lo, lo + mitad, True, span_arriba * 0.9, paso)
        rel += t1 + t2
        textos = t1 + t2
        caps += [c1, c2]
        medio_arriba = max(s1, s2) / 2.0
    elif l1 or l2:
        alto = (hi - lo) * 0.78
        t, c, s_ = texto_arco(l1 or l2, fid, lo + (hi - lo - alto) / 2.0, hi - (hi - lo - alto) / 2.0, True,
                              span_arriba, paso)
        rel += t
        textos += t
        caps.append(c)
        medio_arriba = s_ / 2.0
    medio_abajo = 0.0
    if o["abajo"]:
        alto = (hi - lo) * 0.62
        t, c, s_ = texto_arco(o["abajo"], fid, lo + (hi - lo - alto) / 2.0, hi - (hi - lo - alto) / 2.0, False,
                              span_abajo, paso)
        rel += t
        textos += t
        caps.append(c)
        medio_abajo = s_ / 2.0
    if caps and min(caps) < 1.6:
        avisos.append("Los textos de arriba o abajo quedan de %.1f mm: acortalos o agrandá la medalla" % min(caps))
    # laureles a los costados, entre el texto de abajo y el de arriba; las estrellitas en el
    # medio, con aire de los dos lados (3 mm hasta el texto)
    r_mid = ri + banda / 2.0
    est = banda * 0.16
    aire = 3.0 + est                                   # del final del texto al centro de la estrellita
    a_abajo = -math.pi / 2 + (medio_abajo + aire / r_mid if medio_abajo else math.radians(28))
    a_arriba = math.pi / 2 - (medio_arriba + aire / r_mid if medio_arriba else math.radians(28))
    estrellas = []
    if o["adornos"] and o["laureles"]:
        for a in (a_abajo, a_arriba):
            for sx in (1, -1):
                estrellas.append(_estrella(sx * r_mid * math.cos(a), r_mid * math.sin(a), est))
        rel += estrellas
        # la hoja de la punta del laurel (0,8 del largo de una hoja) no llega a la estrellita
        aire_hoja = est + 1.0 + banda * 0.52 * 0.8
        a_abajo += aire_hoja / r_mid
        a_arriba -= aire_hoja / r_mid
    laureles = []
    if o["laureles"] and a_arriba - a_abajo > math.radians(25):
        laureles = [laurel(r_mid, a_abajo, a_arriba, banda, paso), laurel(r_mid, a_abajo, a_arriba, banda, paso, espejo=True)]
    elif o["adornos"] and not o["laureles"]:
        for a in (0.0, math.pi):
            rel.append(_estrella(r_mid * math.cos(a), r_mid * math.sin(a), banda * 0.2))
    c_polys, c_cap, c_unir = _centro(centro, o, m, paso)
    h, r = o["grosor"], o["relieve"]
    if o["colores"] == "ams":
        # misma capa: el relieve no sobresale; los dos colores comparten las últimas capas.
        # El borde deja 0,45 mm del color de la medalla afuera (si no, los contornos se tocan).
        rel[0] = _circulo(0, 0, R - 0.45, paso)
        # lo que se pisa (las hojas con el tallo, la pelota) se une antes, para restarlo limpio
        for grupo in laureles:
            rel += _unir(grupo)
        rel += _unir(c_unir) if c_unir else []
        rel += [P for P in c_polys if P not in c_unir]
    else:
        for grupo in laureles:
            rel += grupo
        rel += c_polys
    # sólidos
    base = _contorno(o, m, paso)
    pie, avisos_atras = _atras(o, m, base, paso)
    avisos += avisos_atras
    if o["colores"] == "ams":
        zc = h - o["capa_color"]
        Vr, Fr = _extruir_relieve(rel, zc, h)
        # la capa de arriba de la medalla: el contorno con el relieve como agujeros
        Vt, Ft = _extruir_relieve(base + [P[::-1] for P in rel if len(P) >= 3], zc, h, agrupar=True)
        Vb, Fb = _juntar([_base(base, pie, 0.0, zc), (Vt, Ft)])
        piezas = [("MEDALLA", Vb, Fb), ("RELIEVE", Vr, Fr)]
        alto_total = h
    else:
        Vb, Fb = _base(base, pie, 0.0, h)
        Vr, Fr = _extruir_relieve(rel, h, h + r)
        if o["colores"] == "uno":
            piezas = [("MEDALLA",) + _juntar([(Vb, Fb), (Vr, Fr)])]
        else:
            piezas = [("MEDALLA", Vb, Fb), ("RELIEVE", Vr, Fr)]
        alto_total = h + r
    info = {"centro": centro, "diametro_mm": o["diametro"], "alto_mm": round(m["alto"], 1),
            "grosor_mm": round(alto_total, 2), "letra_centro_mm": round(c_cap, 1) if c_cap else None,
            "letra_textos_mm": round(min(caps), 1) if caps else None, "avisos": avisos,
            "atras": bool(pie)}
    return {"piezas": piezas, "info": info,
            "formas": {"textos": textos, "estrellas": estrellas, "laureles": [P for g in laureles for P in g]}}


def _juntar(mallas):
    V, F = [], []
    for v, f in mallas:
        n = len(V)
        V += v
        F += [(a + n, b + n, c + n) for a, b, c in f]
    return V, F


def _atras(o, m, base, paso):
    """El texto de atrás, grabado (bajo relieve) en la cara que apoya en la cama y espejado
    para que se lea al dar vuelta la medalla. Devuelve los contornos del grabado (o [])."""
    l1, l2 = o["atras"], o["atras2"]
    if not (l1 or l2):
        return [], []
    fid = o["fuente"]
    rc = m["ri"] * 0.98
    lineas = [t for t in (l1, l2) if t]
    alto = rc * (0.30 if len(lineas) == 1 else 0.22)
    polys, caps = [], []
    for k, t in enumerate(lineas):
        y = 0.0 if len(lineas) == 1 else (alto * 0.75 if k == 0 else -alto * 0.75)
        ancho = 2 * math.sqrt(max(0.0, rc * rc - (abs(y) + alto / 2) ** 2)) * 0.92
        p, c = texto_plano(t, fid, alto, 0.0, y, ancho)
        polys += p
        caps.append(c)
    # espejado (se ve desde abajo) y del revés, así queda horario/antihorario al derecho
    polys = _orientar([[(-x, y) for x, y in P] for P in polys])
    avisos = []
    if min(caps) < 2.5:
        avisos.append("El texto de atrás queda de %.1f mm: acortalo para que se lea bien" % min(caps))
    return polys, avisos


def _base(contorno, grabado, z0, z1):
    """La medalla de z0 a z1; con texto atrás, la primera parte lleva las letras caladas."""
    if not grabado:
        return tc.extruir(contorno, z0, z1)
    prof = min(0.6, (z1 - z0) * 0.4)
    Va, Fa = _extruir_relieve(contorno + [P[::-1] for P in grabado], z0, z0 + prof, agrupar=True)
    Vb, Fb = _extruir_seguro(contorno, z0 + prof, z1)
    return _juntar([(Va, Fa), (Vb, Fb)])


def _unir(polys, res=0.05):
    """La unión de contornos que se pisan (hojas y tallo, la pelota), en una grilla fina."""
    xs = [x for P in polys for x, _ in P]
    ys = [y for P in polys for _, y in P]
    g = tc.Grilla(min(xs) - 0.3, min(ys) - 0.3, max(xs) + 0.3, max(ys) + 0.3, res)
    M = g.llenar([P if _area(P) > 0 else P[::-1] for P in polys if len(P) >= 3])
    f = tc.campo(M, g)
    return [L for L in (tc._simplificar(L, res * 0.3) for L in tc.lazos(f, g)) if len(L) >= 3 and abs(_area(L)) > 1e-3]


def _extruir_relieve(polys, z0, z1, agrupar=False):
    """Extruye el relieve. Los contornos se agrupan por quién está adentro de quién (las letras
    con sus agujeros, los anillos); cada grupo es un sólido cerrado. Con agrupar, la orientación
    se corrige por profundidad (afuera, agujero, isla…) antes de agrupar."""
    V, F = [], []
    polys = [P for P in polys if len(P) >= 3 and abs(_area(P)) > 1e-3]
    if agrupar:
        polys = _orientar(polys)
    # agujeros (horario) con el contorno antihorario más chico que los contiene
    afuera = sorted([P for P in polys if _area(P) > 0], key=_area)
    agujeros = [P for P in polys if _area(P) < 0]
    grupos = [[P] for P in afuera]
    for H in agujeros:
        for G in grupos:
            if _dentro(H[0], G[0]) and abs(_area(G[0])) > abs(_area(H)):
                G.append(H)
                break
    for G in grupos:
        v, f = _extruir_seguro(G, z0, z1)
        n = len(V)
        V += v
        F += [(a + n, b + n, c + n) for a, b, c in f]
    return V, F


def _extruir_seguro(G, z0, z1):
    """Extruye un contorno con sus agujeros. Si la triangulación no cierra (vértices alineados
    justo, como las bases planas de las letras), se reintenta con un corrimiento de una
    millonésima de mm; si tampoco, en una grilla fina."""
    v, f = tc.extruir(G, z0, z1)
    if _cerrada(f):
        return v, f
    k = [0]

    def mover(x, y):
        k[0] += 1
        return (x + 1e-6 * math.sin(k[0] * 12.9898), y + 1e-6 * math.cos(k[0] * 78.233))
    v, f = tc.extruir([[mover(x, y) for x, y in P] for P in G], z0, z1)
    if _cerrada(f):
        return v, f
    return _por_grilla(G, z0, z1)


def _cerrada(F):
    """¿Cada arista la comparten exactamente dos triángulos?"""
    aristas = {}
    for a, b, c in F:
        for e in ((a, b), (b, c), (c, a)):
            k = (e[0], e[1]) if e[0] < e[1] else (e[1], e[0])
            aristas[k] = aristas.get(k, 0) + 1
    return bool(F) and all(n == 2 for n in aristas.values())


def _por_grilla(G, z0, z1, res=0.04):
    """Plan B para un contorno que no se triangula limpio (algunas letras traen vértices que se
    tocan): se rellena en una grilla fina, se saca el borde y se extruye eso."""
    xs = [x for P in G for x, _ in P]
    ys = [y for P in G for _, y in P]
    g = tc.Grilla(min(xs) - 0.3, min(ys) - 0.3, max(xs) + 0.3, max(ys) + 0.3, res)
    M = g.llenar(G)
    f = tc.campo(M, g)
    loops = [tc._simplificar(L, res * 0.25) for L in tc.lazos(f, g)]
    return tc.extruir([L for L in loops if len(L) >= 3 and abs(_area(L)) > 1e-3], z0, z1)


# ------------------------------------------------------------------ la tanda
def plan_rapido(o):
    """Dónde va cada copia: placas [[{k, nombre, x, y, w, h}]] (todas miden lo mismo)."""
    m = medidas(o)
    cama = dict((k, c) for k, _, c in IMPRESORAS)[o["impresora"]]
    w, h = m["ancho"], m["alto"]
    cajas, quien = [], []
    for k, (n, c) in enumerate(o["lista"]):
        for _ in range(c):
            cajas.append((w, h))
            quien.append((k, n))
    try:
        pos = lc.acomodar(cajas, cama, o["separacion"])
    except ValueError:
        raise ValueError("La medalla mide %.0f × %.0f mm y no entra en la cama de %.0f mm." % (w, h, cama))
    n_placas = max(p for p, _, _ in pos) + 1
    placas = [[] for _ in range(n_placas)]
    for (k, n), (p, x, y) in zip(quien, pos):
        placas[p].append({"k": k, "nombre": n, "x": round(x, 2), "y": round(y, 2), "w": round(w, 2), "h": round(h, 2)})
    avisos = []
    if n_placas > 1:
        avisos.append("La tanda ocupa %d placas de %.0f mm: el 3MF baja en un ZIP con una placa por archivo"
                      % (n_placas, cama))
    return {"placas": placas, "cama": cama, "avisos": avisos}


def construir(opts, solo=None):
    o = opciones(opts)
    cama = dict((k, c) for k, _, c in IMPRESORAS)[o["impresora"]]
    hechas = []
    for k, (n, c) in enumerate(o["lista"]):
        if solo is not None and k != solo:
            hechas.append(None)
            continue
        hechas.append(medalla(n, o))
    avisos = []
    for h in hechas:
        if h:
            for a in h["info"]["avisos"]:
                if a not in avisos:
                    avisos.append(a)
    m = medidas(o)
    rep = {"modelo": o["modelo"], "fuente": o["fuente"], "colores": o["colores"], "impresora": o["impresora"],
           "cama_mm": cama, "total": sum(c for _, c in o["lista"]), "distintos": len(o["lista"]),
           "nombres": [{"nombre": n, "cantidad": c} for n, c in o["lista"]],
           "diametro_mm": o["diametro"], "alto_mm": round(m["alto"], 1), "grosor_mm": o["grosor"],
           "relieve_mm": o["relieve"] if o["colores"] != "ams" else 0, "cambio_mm": o["grosor"] if o["colores"] == "relieve" else None,
           "capa_color_mm": o["capa_color"] if o["colores"] == "ams" else None,
           "capas_color": int(round(o["capa_color"] / 0.2)) if o["colores"] == "ams" else None,
           "atras": " / ".join(t for t in (o["atras"], o["atras2"]) if t),
           "cinta_mm": o["cinta"], "densidad": o["densidad"], "densidad_nombre": DENSIDADES[o["densidad"]][1],
           "avisos": avisos}
    return {"medallas": hechas, "reporte": rep, "opciones": o, "cama": cama}


def placas(r):
    """[[ (k, copia, x, y) ]] por placa, con el mismo acomodo que plan_rapido."""
    plan = plan_rapido(r["opciones"])
    out, copia = [], {}
    for placa in plan["placas"]:
        fila = []
        for e in placa:
            c = copia.get(e["k"], 0)
            copia[e["k"]] = c + 1
            fila.append((e["k"], c, e["x"], e["y"]))
        out.append(fila)
    return out
