"""PPT del cuadro de materiales: portada, por cada plataforma una tabla con sus formatos y, por cada formato, su lámina con la nomenclatura,
el marco del formato dibujado con formas de PowerPoint (el espacio de la imagen, los textos puestos donde van) y los textos completos al lado.
Todo es editable: no hay imágenes de wireframe. El fondo de las láminas de formato es el de la presentación del equipo."""
from __future__ import annotations
import io
import re
import time
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from . import plan_cm as CM, plan_ia as IA, plan_marca as PM
from .plan_ppt import _lineas, _tamano

RECURSOS = Path(__file__).resolve().parent.parent / "assets" / "jumbo_cm"
ANCHO, ALTO = 10.0, 5.625
FUENTE = "Arial"
VERDE, VERDE_OSC = RGBColor(0x00, 0xA6, 0x51), RGBColor(0x00, 0x7A, 0x3C)
OSCURO, GRIS, GRIS_T = RGBColor(0x1F, 0x29, 0x37), RGBColor(0x6B, 0x72, 0x80), RGBColor(0x59, 0x59, 0x59)
LIENZO, BORDE, BLANCO = RGBColor(0xE9, 0xEB, 0xEE), RGBColor(0xC4, 0xC8, 0xCE), RGBColor(0xFF, 0xFF, 0xFF)
C, M_ = PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE
# Dónde va cada cosa en una lámina de formato: el marco a la izquierda y los textos a la derecha.
MX, MY, MW, MH = 0.45, 1.0, 5.75, 4.1
PX, PW = 6.4, 3.2
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


# ---------------------------------------------------------------------------- piezas sueltas
def _forma(s, x, y, w, h, relleno=None, borde=None, grosor=0.75, forma=MSO_SHAPE.RECTANGLE, redondeo=None):
    f = s.shapes.add_shape(forma, Inches(x), Inches(y), Inches(w), Inches(h))
    if redondeo is not None:
        f.adjustments[0] = redondeo
    if relleno is None:
        f.fill.background()
    else:
        f.fill.solid()
        f.fill.fore_color.rgb = relleno
    if borde is None:
        f.line.fill.background()
    else:
        f.line.color.rgb = borde
        f.line.width = Pt(grosor)
    f.shadow.inherit = False
    return f


def _texto(s, x, y, w, h, parrafos, pt=11, color=OSCURO, negrita=False, alinea=PP_ALIGN.LEFT, ancla=MSO_ANCHOR.TOP, margen=0.02):
    """`parrafos`: un texto o una lista de textos o de (texto, {pt, color, negrita, despues})."""
    caja = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = caja.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = ancla
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margen)
    for i, item in enumerate([parrafos] if isinstance(parrafos, str) else parrafos):
        texto, o = (item, {}) if isinstance(item, str) else item
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = alinea
        p.space_after = Pt(o.get("despues", 0))
        r = p.add_run()
        r.text = texto
        r.font.name = FUENTE
        r.font.size = Pt(o.get("pt", pt))
        r.font.bold = o.get("negrita", negrita)
        r.font.color.rgb = o.get("color", color)
    return caja


def _alto(texto: str, pt: float, ancho: float, factor: float = 0.82) -> float:
    """Lo que ocupa un texto en pulgadas (Arial es un poco más ancha que la Calibri de la medida, y en negrita más)."""
    return _lineas(texto, pt, ancho * factor) * pt * 1.2 / 72


def _lamina(prs, fondo: str):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    if fondo == "verde":
        _forma(s, 0, 0, ANCHO, ALTO, VERDE)
    elif (RECURSOS / "contenido.jpg").exists():
        s.shapes.add_picture(str(RECURSOS / "contenido.jpg"), 0, 0, Inches(ANCHO), Inches(ALTO))
    return s


def _logo(s, x, y, lado):
    if (RECURSOS / "logo.png").exists():
        s.shapes.add_picture(str(RECURSOS / "logo.png"), Inches(x), Inches(y), Inches(lado), Inches(lado))
    else:
        _forma(s, x, y, lado, lado, VERDE, BLANCO, 1, MSO_SHAPE.OVAL)


def _imagen(s, x, y, w, h, etiqueta="Imagen o video"):
    """El espacio de la imagen: un rectángulo gris con una equis, como en un wireframe."""
    _forma(s, x, y, w, h, LIENZO, BORDE)
    for x1, y1, x2, y2 in ((x, y, x + w, y + h), (x, y + h, x + w, y)):
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        ln.line.color.rgb = BORDE
        ln.line.width = Pt(0.5)
    if etiqueta and w >= 0.9 and h >= 0.5:
        _texto(s, x, y + h - 0.2, w, 0.16, etiqueta, 6, GRIS, alinea=C)


def _sobre(s, x, y, w, texto: str, maximo=12.0, minimo=6.0, alto_max=1.2, relleno=BLANCO, color=OSCURO) -> float:
    """Un texto puesto sobre la imagen, en su cajita para que se lea. Devuelve el alto que ocupó."""
    texto = (texto or "").strip()
    if not texto:
        return 0.0
    pt = _tamano([texto], (w - 0.1) * 0.74, alto_max - 0.1, maximo, minimo)
    larga = max(len(x) for x in texto.split())        # una palabra larga (una dirección web) no se parte: la letra baja hasta que quepa
    pt = max(minimo, min(pt, (w - 0.16) * 72 / (larga * 0.64)))
    h = min(alto_max, _alto(texto, pt, w - 0.1, 0.74) + 0.1)
    _forma(s, x, y, w, h, relleno, None if relleno != BLANCO else BORDE, 0.5, MSO_SHAPE.ROUNDED_RECTANGLE, 0.18)
    _texto(s, x + 0.05, y, w - 0.1, h, texto, pt, color, True, C, M_)
    return h


def _perfil(s, x, y, w, oscuro=False):
    """La cabecera de un anuncio: el logo de la marca, su nombre y «Publicidad»."""
    _logo(s, x, y, 0.22)
    _texto(s, x + 0.27, y - 0.01, w - 0.3, 0.13, "Jumbo Colombia", 6.5, BLANCO if oscuro else OSCURO, True)
    _texto(s, x + 0.27, y + 0.1, w - 0.3, 0.12, "Publicidad", 5.5, BLANCO if oscuro else GRIS)


def _boton(s, x, y, w, h, texto):
    _forma(s, x, y, w, h, VERDE, None, forma=MSO_SHAPE.ROUNDED_RECTANGLE, redondeo=0.5)
    _texto(s, x, y, w, h, texto or "Más información", min(8, _tamano([texto or "Más información"], w * 0.85, h, 8, 5)), BLANCO, True, C, M_)


# ---------------------------------------------------------------------------- el marco de cada formato
def _anuncio(s, x, y, w, h, copy: dict) -> bool:
    """La tarjeta del anuncio junto al video (como la muestra YouTube o el feed): titular, texto, descripción y botón. False si no hay qué mostrar."""
    tit = copy.get("p_headline") or copy.get("p_titulo") or ""
    sub = copy.get("p_long_headline") or copy.get("p_texto") or ""
    desc = copy.get("p_descripcion") or ""
    # es una muestra de cómo se ve: si no cabe, el texto se corta aquí (completo va en «Textos», a la derecha)
    cabe = int((w - 0.24) * (h - 0.95) * 60)
    sub = sub if len(sub) <= cabe else sub[:max(cabe - 1, 20)].rsplit(" ", 1)[0] + "…"
    if not (tit or sub or desc or copy.get("p_cta")):
        return False
    _forma(s, x, y, w, h, BLANCO, BORDE, 0.75, MSO_SHAPE.ROUNDED_RECTANGLE, 0.06)
    _perfil(s, x + 0.1, y + 0.1, w - 0.2)
    lineas = [(t, d, n, col) for t, d, n, col in ((tit, 1, True, OSCURO), (sub, 0, False, OSCURO), (desc, -1, False, GRIS)) if t]
    pt = _tamano([t for t, *_ in lineas], (w - 0.24) * 0.82, h - 0.9, 10, 6)
    _texto(s, x + 0.12, y + 0.4, w - 0.24, h - 0.85, [(t, {"pt": pt + d, "negrita": n, "color": col, "despues": 3}) for t, d, n, col in lineas])
    _boton(s, x + w - 1.05, y + h - 0.4, 0.95, 0.28, copy.get("p_cta", ""))
    return True


def _locucion(s, x, y, w, h, texto: str):
    if not (texto or "").strip():
        return
    _forma(s, x, y, w, h, BLANCO, BORDE, 0.75, MSO_SHAPE.ROUNDED_RECTANGLE, 0.06)
    _texto(s, x + 0.12, y + 0.08, w - 0.24, 0.2, "Locución", 9, VERDE_OSC, True)
    _texto(s, x + 0.12, y + 0.32, w - 0.24, h - 0.4, texto, _tamano([texto], (w - 0.24) * 0.9, h - 0.42, 12, 7))


def _guion(s, tipo: str, fila: dict, copy: dict):
    """Video o spot: tres escenas (o frames) del formato con su texto en pantalla, y debajo la locución o la tarjeta del anuncio."""
    """Video o spot: tres escenas (o frames) con su texto en pantalla. Verticales, en fila como celulares. Horizontales o cuadradas, en una grilla
    de 2 x 2 donde el cuarto lugar es la locución (spot) o la tarjeta del anuncio (los textos de la plataforma)."""
    claves = ["s1", "s2", "s3"] if tipo == "cm_spot" else ["v1", "v2", "v3"]
    nombre = "Frame" if tipo == "cm_spot" else "Escena"
    r = CM.proporcion(fila.get("ratio", "16:9"))
    vertical = r < 0.95
    gap, etiqueta = 0.2, 0.3
    if vertical:
        w = min((MW - 2 * gap) / 3, (MH - etiqueta) * r)
        h = w / r
        x0 = MX + (MW - 3 * w - 2 * gap) / 2
        lugares = [(x0 + i * (w + gap), MY) for i in range(3)]
    else:
        w = min((MW - gap) / 2, ((MH - gap - 2 * etiqueta) / 2) * r)
        h = w / r
        x0 = MX + (MW - 2 * w - gap) / 2
        lugares = [(x0 + (i % 2) * (w + gap), MY + (i // 2) * (h + etiqueta + gap)) for i in range(4)]
    for i, k in enumerate(claves):
        x, y = lugares[i]
        if vertical:       # un celular: el marco y la pantalla
            _forma(s, x - 0.05, y - 0.05, w + 0.1, h + 0.1, OSCURO, None, forma=MSO_SHAPE.ROUNDED_RECTANGLE, redondeo=0.07)
        _imagen(s, x, y, w, h)
        if vertical and tipo != "cm_spot":
            _perfil(s, x + 0.07, y + 0.08, w - 0.1)
        _sobre(s, x + w * 0.08, y + h * (0.36 if vertical else 0.42), w * 0.84, copy.get(k, ""), 11, 6, h * (0.4 if vertical else 0.42))
        _texto(s, x, y + h + 0.07, w, 0.18, f"{nombre} {i + 1}", 8, GRIS, True, C)
    if not vertical:
        x, y = lugares[3]
        if tipo == "cm_spot":
            _locucion(s, x, y, w, h + etiqueta, copy.get("locucion", ""))
        else:
            _anuncio(s, x, y, w, h + etiqueta, copy)


def _post(s, fila: dict, copy: dict, cuerpo):
    """Un anuncio de feed: cabecera, texto principal arriba, la pieza (lo que dibuja `cuerpo` en el alto que queda) y la barra del título con su botón.
    Si el Excel no pide textos de plataforma, solo la pieza."""
    lim = fila.get("limites") or {}
    con_marco = bool(lim)
    texto = copy.get("p_texto", "") if "p_texto" in lim else ""
    barra = any(k in lim for k in ("p_titulo", "p_descripcion"))
    w = 3.6 if con_marco else MW - 0.6
    pt_texto = 7.5
    alto_texto = min(0.62, _alto(texto, pt_texto, w - 0.2) + 0.06) if texto else 0.0
    arriba = (0.36 + alto_texto) if con_marco else 0.0
    abajo = 0.5 if barra else 0.0
    alto_cuerpo = MH - arriba - abajo - (0.12 if con_marco else 0.0)
    x = MX + (MW - w) / 2
    if con_marco:
        _forma(s, x - 0.08, MY - 0.06, w + 0.16, MH + 0.04, BLANCO, BORDE, 0.75, MSO_SHAPE.ROUNDED_RECTANGLE, 0.03)
        _perfil(s, x + 0.02, MY + 0.04, w)
        if texto:
            _texto(s, x + 0.02, MY + 0.32, w - 0.04, alto_texto, texto, pt_texto)
    usado = cuerpo(x, MY + arriba, w, alto_cuerpo)
    if barra:
        yb = MY + arriba + usado + 0.06
        _forma(s, x, yb, w, 0.46, RGBColor(0xF3, 0xF4, 0xF6))
        _texto(s, x + 0.08, yb + 0.03, w - 1.25, 0.42, [(t, {"pt": pt, "negrita": n, "color": col})
                                                         for t, pt, n, col in ((copy.get("p_titulo", ""), 8.5, True, OSCURO), (copy.get("p_descripcion", ""), 7, False, GRIS)) if t], ancla=M_)
        _boton(s, x + w - 1.08, yb + 0.1, 1.0, 0.26, "Más información")


def _fija(s, fila: dict, copy: dict):
    r = CM.proporcion(fila.get("ratio", "1:1"))

    def cuerpo(x, y, w, h):
        pw = min(w, h * r)
        ph = pw / r
        px = x + (w - pw) / 2
        cierre = (copy.get("i_cierre") or "").strip()
        _imagen(s, px, y, pw, ph, "" if cierre else "Imagen o video")
        yy = y + ph * 0.08
        yy += _sobre(s, px + pw * 0.1, yy, pw * 0.8, copy.get("i_titular", ""), 16, 8, ph * 0.3) + 0.06
        _sobre(s, px + pw * 0.15, yy, pw * 0.7, copy.get("i_apoyo", ""), 10, 6, ph * 0.25)
        if cierre:
            _sobre(s, px + pw * 0.15, y + ph * 0.8, pw * 0.7, cierre, 9, 6, ph * 0.16, VERDE, BLANCO)
        return ph
    _post(s, fila, copy, cuerpo)


def _coleccion(s, fila: dict, copy: dict):
    def cuerpo(x, y, w, h):
        lado = (w - 0.24) / 4
        portada = max(0.8, h - lado - 0.1)
        _imagen(s, x, y, w, portada, "Imagen o video de portada")
        _sobre(s, x + w * 0.12, y + portada * 0.3, w * 0.76, copy.get("c_portada", ""), 14, 7, portada * 0.4)
        for i in range(4):
            tx = x + i * (lado + 0.08)
            _imagen(s, tx, y + portada + 0.08, lado, lado, "")
            _sobre(s, tx + 0.03, y + portada + 0.08 + lado * 0.55, lado - 0.06, copy.get(f"c{i + 1}", ""), 7, 5, lado * 0.42)
        return portada + 0.08 + lado
    _post(s, fila, copy, cuerpo)


def _textos(s, tipo: str, fila: dict, copy: dict, opciones: dict):
    """Los textos completos del formato a la derecha, para copiarlos tal cual: cada uno con su nombre y, si el Excel lo limita, cuántos caracteres lleva."""
    items = []
    for c in CM.campos_pieza(tipo, fila):
        v = (copy.get(c["clave"]) or "").strip()
        if not v:
            continue
        if c["clave"] == "locucion":
            extra = f" · {IA._contar(v)} palabras para {CM.segundos(fila, opciones)} s"
        elif c.get("limite"):
            extra = f" · {len(v)} de {c['max']}"
        else:
            extra = ""
        items.append((c["etiqueta"].upper() + extra, v))
    if not items:
        return
    alto = MH - 0.4
    pt = 10.0
    while pt > 6.5 and sum(0.2 + _alto(v, pt, PW - 0.3) + 0.06 for _, v in items) > alto:
        pt -= 0.5
    _forma(s, PX, MY - 0.06, PW, MH + 0.04, BLANCO, BORDE, 0.75, MSO_SHAPE.ROUNDED_RECTANGLE, 0.03)
    _texto(s, PX + 0.15, MY + 0.04, PW - 0.3, 0.25, "Textos", 11, VERDE_OSC, True)
    parrafos = []
    for et, v in items:
        parrafos += [(et, {"pt": 6.5, "negrita": True, "color": GRIS, "despues": 1}), (v, {"pt": pt, "despues": 7})]
    _texto(s, PX + 0.15, MY + 0.34, PW - 0.3, alto, parrafos)


# ---------------------------------------------------------------------------- láminas
def _portada(prs, titulo: str):
    s = _lamina(prs, "verde")
    _logo(s, ANCHO / 2 - 0.6, 0.7, 1.2)
    _texto(s, 0.8, 2.15, ANCHO - 1.6, 1.0, titulo, _tamano([titulo], (ANCHO - 1.6) * 0.85, 1.0, 40, 22), BLANCO, True, C, M_)
    _texto(s, 0.8, 3.2, ANCHO - 1.6, 0.4, "Cuadro de materiales", 18, BLANCO, False, C)
    hoy = time.localtime()
    _texto(s, 0.8, 3.7, ANCHO - 1.6, 0.3, f"{MESES[hoy.tm_mon - 1].capitalize()} de {hoy.tm_year}", 11, BLANCO, False, C)


def _que_pide(tipo: str, fila: dict, opciones: dict) -> str:
    lim = fila.get("limites") or {}
    partes = [f"{v['etiqueta']}: {v['max']}" for v in lim.values()]
    if tipo == "cm_spot":
        partes.insert(0, f"Locución de {CM.segundos(fila, opciones)} s")
    return " · ".join(partes) or "Textos en la pieza"


def _tabla(prs, medio: str, piezas: list[dict], opciones: dict):
    """La tabla de una plataforma: qué formatos pide el cliente, en qué proporción, qué textos y cuándo se entregan."""
    s = _lamina(prs, "verde")
    _texto(s, 0.6, 0.4, ANCHO - 1.2, 0.6, medio.upper(), 28, BLANCO, True)
    con_entrega = any(p["dinamicas"][0][0].get("entrega") for p in piezas)
    cols = [("Formato", 2.2), ("Proporción", 1.1), ("Textos y caracteres que pide", 5.5 - (1.6 if con_entrega else 0))] + ([("Entrega", 1.6)] if con_entrega else [])
    alto_fila = min(0.42, 3.6 / max(len(piezas), 1))
    t = s.shapes.add_table(len(piezas) + 1, len(cols), Inches(0.6), Inches(1.25), Inches(sum(w for _, w in cols)), Inches(alto_fila * (len(piezas) + 1))).table
    for j, (nombre, w) in enumerate(cols):
        t.columns[j].width = Inches(w)
    filas = [[n for n, _ in cols]] + [[f["formato"], f.get("ratio", ""), _que_pide(p["tipo"], f, opciones)] + ([f.get("entrega", "")] if con_entrega else [])
                                     for p in piezas for f in [p["dinamicas"][0][0]]]
    for i, fila in enumerate(filas):
        for j, v in enumerate(fila):
            celda = t.cell(i, j)
            celda.fill.solid()
            celda.fill.fore_color.rgb = VERDE_OSC if i == 0 else BLANCO
            celda.margin_left = celda.margin_right = Inches(0.08)
            celda.vertical_anchor = M_
            tf = celda.text_frame
            tf.word_wrap = True
            tf.paragraphs[0].text = ""
            r = tf.paragraphs[0].add_run()
            r.text = str(v)
            r.font.name = FUENTE
            r.font.size = Pt(9 if i == 0 else 8.5)
            r.font.bold = i == 0 or j == 0
            r.font.color.rgb = BLANCO if i == 0 else OSCURO


def _separador_dinamica(prs, g: dict, n: int):
    """La lámina que abre cada dinámica de la compaginada: su página del folleto, la dinámica y los productos de la página."""
    s = _lamina(prs, "verde")
    _texto(s, 0.8, 0.9, ANCHO - 1.6, 0.3, f"Página {g['pagina']} del folleto · {g['id']} · {n} formatos", 12, BLANCO, False, C)
    titulo = g.get("texto") or "Productos de la página"
    _texto(s, 0.8, 1.35, ANCHO - 1.6, 1.6, titulo, _tamano([titulo], (ANCHO - 1.6) * 0.85, 1.6, 34, 18), BLANCO, True, C, M_)
    prods = g.get("productos") or []
    if prods:
        lista = " · ".join(prods)
        _texto(s, 0.8, 3.2, ANCHO - 1.6, 1.8, [("Productos de la página", {"pt": 10, "negrita": True, "despues": 4}),
                                              (lista, {"pt": _tamano([lista], (ANCHO - 1.6) * 0.85, 1.4, 12, 7)})], 11, BLANCO, False, C)


def _notas(p: dict, fila: dict) -> str:
    otras = []
    for i, a in enumerate(p.get("alternativas") or []):
        if i != p.get("slot", 0) and a.get("copy"):
            otras.append(f"Opción {i + 1}: " + " | ".join(f"{c['etiqueta']}: {a['copy'][c['clave']]}" for c in CM.campos_pieza(p["tipo"], fila) if a["copy"].get(c["clave"])))
    partes = [f"{fila.get('medio', '')} · {fila.get('formato', '')}"]
    if fila.get("dinamica"):
        partes.append(f"Dinámica de la compaginada ({fila['dinamica']['id']}, página {fila['dinamica']['pagina']}): {fila['dinamica'].get('texto') or 'productos de la página'}")
    if otras:
        partes.append("Otras opciones de copy:\n" + "\n".join(otras))
    if p.get("avisos"):
        partes.append("Revisar: " + " ".join(p["avisos"]))
    if fila.get("especificaciones"):
        partes.append("Especificaciones del cliente:\n" + fila["especificaciones"])
    return "\n\n".join(partes)


def _formato(prs, p: dict, opciones: dict):
    fila = p["dinamicas"][0][0]
    copy = p.get("copy") or {}
    s = _lamina(prs, "contenido")
    _texto(s, MX, 0.3, ANCHO - 1.0, 0.35, fila.get("nomenclatura", ""), _tamano([fila.get("nomenclatura", "")], (ANCHO - 1.0) * 0.85, 0.35, 15, 9), GRIS_T, True)
    sub = " · ".join(x for x in (fila.get("medio", ""), fila.get("formato", ""), fila.get("ratio", ""),
                                 f"{CM.segundos(fila, opciones)} segundos" if p["tipo"] == "cm_spot" else "",
                                 f"Entrega: {fila['entrega']}" if fila.get("entrega") else "") if x)
    _texto(s, MX, 0.64, ANCHO - 1.0, 0.22, sub, 8.5, GRIS)
    if p["tipo"] in ("cm_spot", "cm_video"):
        _guion(s, p["tipo"], fila, copy)
    elif p["tipo"] == "cm_coleccion":
        _coleccion(s, fila, copy)
    else:
        _fija(s, fila, copy)
    _textos(s, p["tipo"], fila, copy, opciones)
    s.notes_slide.notes_text_frame.text = _notas(p, fila)


def construir(plan: dict, piezas: list[dict]) -> bytes:
    """plan: {nombre, marca, campana (el nombre público, si lo dieron), campana_excel, duracion_spot}. piezas: las del plan, en su orden."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
    opciones = {"duracion_spot": plan.get("duracion_spot") or 10}
    titulo = (plan.get("campana") or "").strip() or (plan.get("campana_excel") or "").strip().title() or Path(plan.get("nombre", "")).stem
    _portada(prs, titulo)
    piezas = [p for p in piezas if p["tipo"] in CM.TIPOS]
    por_medio = lambda ps: [(m, [p for p in ps if (p["dinamicas"][0][0].get("medio", "") or p["hoja"]) == m])
                            for m in dict.fromkeys(p["dinamicas"][0][0].get("medio", "") or p["hoja"] for p in ps)]
    dinamicas = list(dict.fromkeys(p["dinamicas"][0][0]["dinamica"]["id"] for p in piezas if p["dinamicas"][0][0].get("dinamica")))
    if dinamicas:
        # con la compaginada: las tablas de las plataformas una sola vez (son los mismos formatos para todas las dinámicas) y después,
        # por cada dinámica, su separador y sus formatos
        de = lambda i: [p for p in piezas if (p["dinamicas"][0][0].get("dinamica") or {}).get("id") == i]
        for medio, ps in por_medio(de(dinamicas[0])):
            _tabla(prs, medio, ps, opciones)
        for i in dinamicas:
            ps = de(i)
            _separador_dinamica(prs, ps[0]["dinamicas"][0][0]["dinamica"], len(ps))
            for p in ps:
                _formato(prs, p, opciones)
    else:
        for medio, ps in por_medio(piezas):
            _tabla(prs, medio, ps, opciones)
            for p in ps:
                _formato(prs, p, opciones)
    s = _lamina(prs, "verde")
    _logo(s, ANCHO / 2 - 0.5, 1.4, 1.0)
    _texto(s, 0.8, 2.6, ANCHO - 1.6, 0.8, "¡Gracias!", 40, BLANCO, True, C, M_)
    prs.core_properties.title = f"{PM.de(plan.get('marca'))['nombre']} · Cuadro de materiales · {titulo}"
    prs.core_properties.author = "Ogilvy · Plataforma Ogilvy"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def nombre_descarga(campana: str, marca: str) -> str:
    base = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", f"CM {campana}".upper(), flags=re.U)).strip()
    return f"{base} - {PM.de(marca)['nombre'].upper()}.pptx"
