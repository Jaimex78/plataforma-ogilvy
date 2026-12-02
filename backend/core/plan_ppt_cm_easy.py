"""PPT del cuadro de materiales de Easy, en el formato que entrega el equipo («EASY - CM NAVIDAD NOV 2»).

Se arma sobre la plantilla de esa presentación (assets/easy_cm/plantilla.pptx): portada roja con el logo, separadores amarillos por medio y
láminas grises con el logo de Easy y el de Ogilvy. Lleva los llamados del Excel, un separador por medio (RADIO, TV, OOH, DIGITAL, MAILING) y,
por cada formato, su título en rojo («YOUTUBE | NON-SKIPPABLE AWARENESS»), la fila del Excel, los textos a la izquierda con su rótulo en rojo
(GUION, EN PANTALLA, FRAME, COPY y los de la plataforma, con sus caracteres) y a la derecha el wireframe del formato, el mismo boceto que muestra
la plataforma (plan_wire_easy): la estructura de las piezas finales del equipo con los copys y los productos de los llamados."""
from __future__ import annotations
import io
import math
import re
import time
from pathlib import Path

from PIL import Image

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from . import plan_cm as CM, plan_ia as IA, plan_wire_easy as WE
from . import plan_ppt_cm as J
from .plan_ppt import _tamano

RECURSOS = Path(__file__).resolve().parent.parent / "assets" / "easy_cm"
FUENTE = "Montserrat"
ROJO, ROJO_OSC, AMARILLO = RGBColor(0xE3, 0x06, 0x13), RGBColor(0xB1, 0x04, 0x0F), RGBColor(0xFF, 0xED, 0x00)
NEGRO, GRIS, BLANCO = RGBColor(0, 0, 0), RGBColor(0x6B, 0x72, 0x80), RGBColor(0xFF, 0xFF, 0xFF)
L_PORTADA, L_SEPARADOR, L_CONTENIDO = "Diapositiva de título", "Título y objetos", "Encabezado de sección"
# El marco del formato va a la derecha de la lámina; los textos, a la izquierda.
CAJA = (6.95, 1.7, 5.95, 5.05)
TX, TY, TW, TH = 0.4, 1.75, 6.25, 5.0
MESES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
# Cómo agrupa el equipo los textos de cada formato en la lámina (el rótulo en rojo y lo que va debajo)
GRUPOS_TEXTO = {"locucion": "GUION", "r_presentacion": "PRESENTACIÓN", "r_mencion": "MENCIÓN", "s1": "EN PANTALLA", "s2": "EN PANTALLA", "s3": "EN PANTALLA",
                "o_titular": "COPY", "o_cierre": "COPY"}


# ---------------------------------------------------------------------------- piezas sueltas
def _texto(s, x, y, w, h, parrafos, ancla=MSO_ANCHOR.TOP, alinea=PP_ALIGN.LEFT):
    """`parrafos`: lista de párrafos; cada uno, una lista de tramos (texto, {pt, color, negrita}) o un (texto, {...}) solo."""
    caja = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = caja.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = ancla
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, par in enumerate(parrafos):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = alinea
        tramos = [par] if isinstance(par, tuple) else par
        for texto, o in tramos:
            r = p.add_run()
            r.text = texto
            r.font.name = FUENTE
            r.font.size = Pt(o.get("pt", 12))
            r.font.bold = o.get("negrita", False)
            r.font.color.rgb = o.get("color", NEGRO)
            if o.get("despues") is not None:
                p.space_after = Pt(o["despues"])
    return caja


def _lamina(prs, layout: str):
    return prs.slides.add_slide(next(l for l in prs.slide_layouts if l.name == layout))


def _anio(prs):
    """La plantilla trae «2026» escrito en el pie: va el año en curso."""
    anio = str(time.localtime().tm_year)
    for l in prs.slide_layouts:
        for sh in l.shapes:
            if sh.has_text_frame and re.fullmatch(r"20\d\d", sh.text_frame.text.strip()):
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        r.text = re.sub(r"20\d\d", anio, r.text)


def _forma(s, x, y, w, h, relleno=None, borde=None, forma=MSO_SHAPE.RECTANGLE, redondeo=None):
    return J._forma(s, x, y, w, h, relleno, borde, 0.75, forma, redondeo)


# ---------------------------------------------------------------------------- láminas fijas
def _portada(prs, titulo: str, fecha: str, cierre: bool = False, prefijo: str = "CM"):
    s = _lamina(prs, L_PORTADA)
    ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(6.0), Inches(2.7), Inches(6.0), Inches(4.8))
    ln.line.color.rgb = BLANCO
    ln.line.width = Pt(1.5)
    lineas = [("GRACIAS", {})] if cierre else [(prefijo, {}), (titulo.upper(), {}), (fecha, {})]
    pt = _tamano([t for t, _ in lineas], 6.3 * 0.8, 2.1, 34, 18)
    _texto(s, 6.5, 2.7, 6.5, 2.1, [(t, {"pt": pt, "negrita": True, "color": BLANCO}) for t, _ in lineas], MSO_ANCHOR.MIDDLE)


def _separador(prs, medio: str):
    s = _lamina(prs, L_SEPARADOR)
    _texto(s, 1.0, 2.6, 11.33, 2.2, [(medio.upper(), {"pt": _tamano([medio.upper()], 11.0 * 0.75, 1.8, 66, 28), "negrita": True, "color": ROJO})],
           MSO_ANCHOR.MIDDLE, PP_ALIGN.CENTER)


def _titulo(s, texto: str, sub: str = ""):
    _texto(s, 0.3, 0.38, 11.0, 0.42, [(texto.upper(), {"pt": 16, "negrita": True, "color": ROJO})])
    if sub:
        _texto(s, 0.3, 0.8, 11.0, 0.3, [(sub, {"pt": 9, "color": GRIS})])


def _llamados(prs, ll: dict, titulo: str = "LLAMADOS"):
    """Lo que el cliente pide comunicar: el llamado general y cada producto con su llamado y sus precios (el SKU en rojo, como lo marca el equipo)."""
    productos = ll.get("productos") or []
    for desde in range(0, max(len(productos), 1), 12):
        s = _lamina(prs, L_CONTENIDO)
        _titulo(s, titulo)
        pars = []
        if ll.get("general") and desde == 0:
            pars.append([("Llamado general: ", {"pt": 13, "negrita": True}), (ll["general"], {"pt": 13, "despues": 10})])
        for p in productos[desde:desde + 12]:
            precios = " · ".join(x for x in (f"Antes {CM.pesos(p['antes'])}" if p.get("antes") else "",
                                              f"Ahora {CM.pesos(p['ahora_omp'])} cualquier medio de pago" if p.get("ahora_omp") else "",
                                              f"{CM.pesos(p['ahora_tcm'])} con Tarjeta Cencosud" if p.get("ahora_tcm") else "") if x)
            pars.append([("•  " + (p.get("nombre") or ""), {"pt": 11, "negrita": True}),
                         (f" ({p['sku']})" if p.get("sku") else "", {"pt": 11, "negrita": True, "color": ROJO}),
                         (f"  {p['llamado']}" if p.get("llamado") else "", {"pt": 11, "color": ROJO})])
            pars.append([("    " + precios, {"pt": 10, "color": GRIS, "despues": 6})])
        _texto(s, 0.6, 1.0, 11.6, 6.0, pars)


# ---------------------------------------------------------------------------- textos de un formato
def _textos(s, tipo: str, fila: dict, copy: dict, opciones: dict):
    """Los textos a la izquierda, como los pone el equipo: el rótulo en rojo («GUION:», «FRAME 1:», «Texto principal:») y el texto debajo.
    Los de la plataforma llevan cuántos caracteres usan del máximo del Excel; los de radio, cuántas palabras."""
    bloques: list[tuple[str, list[str]]] = []
    for c in sorted(CM.campos_pieza(tipo, fila), key=lambda c: 0 if c["clave"] in ("locucion", "r_presentacion", "r_mencion") else 1):
        v = (copy.get(c["clave"]) or "").strip()
        if not v:
            continue
        k = c["clave"]
        if c.get("palabras"):
            cuenta = f"{IA._contar(v)} de {c['palabras']} palabras"
        elif k == "locucion":
            seg = CM.segundos(fila, opciones, tipo)
            cuenta = f"{IA._contar(v)} palabras · {seg} s"
        elif c.get("limite"):
            cuenta = f"{len(v)}/{c['max']}"
        else:
            cuenta = ""
        if re.fullmatch(r"m_p\d+", k):      # los nombres de los productos del mailing van juntos, numerados
            if not bloques or bloques[-1][0] != "PRODUCTOS":
                bloques.append(("PRODUCTOS", []))
            bloques[-1][1].append(f"{k[3:]}. {v}")
            continue
        multi = re.match(r"(p_titulos|p_largos|p_descs)_\d+$", k)
        if multi:       # los títulos y descripciones de Google van juntos, numerados
            rot = {"p_titulos": "TÍTULOS", "p_largos": "TÍTULOS LARGOS", "p_descs": "DESCRIPCIONES"}[multi.group(1)] + f" (máx. {c['max']})"
            if not bloques or bloques[-1][0] != rot:
                bloques.append((rot, []))
            bloques[-1][1].append(f"{len(bloques[-1][1]) + 1}. {v}")
            continue
        rot = GRUPOS_TEXTO.get(k) or re.sub(r"\s*\(\d+ palabras\)$", "", c["etiqueta"]).upper()
        linea = f"{v}" + (f"   ({cuenta})" if cuenta else "")
        if rot in ("EN PANTALLA", "COPY") and bloques and bloques[-1][0] == rot:
            bloques[-1][1].append(linea)
        else:
            bloques.append((rot, [linea]))
    if not bloques:
        return
    todo = [b for _, ls in bloques for b in ls] + [r for r, _ in bloques]
    pt = _tamano(todo, TW * 0.78, TH - 0.12 * len(bloques), 13, 7.5)
    pars = []
    for rot, lineas in bloques:
        pars.append([(rot + ":", {"pt": pt, "negrita": True, "color": ROJO})])
        for i, l in enumerate(lineas):
            m = re.match(r"(.*?)(   \(.*\))?$", l, re.S)
            pars.append([(m.group(1), {"pt": pt, "despues": 8 if i == len(lineas) - 1 else 2}), (m.group(2) or "", {"pt": max(pt - 3, 6), "color": GRIS})])
    _texto(s, TX, TY, TW, TH, pars)


def _fila_excel(s, fila: dict, tipo: str, opciones: dict):
    """La fila del Excel del cliente, como la pega el equipo arriba de cada lámina."""
    dur = f"{CM.segundos(fila, opciones, tipo)} s" if tipo in ("cm_spot", "cm_radio") and not fila.get("palabras") else ""
    cols = [("PROVEEDOR", fila.get("proveedor") or fila.get("medio", "")), ("MEDIO", fila.get("medio_hoja", "")),
            ("FORMATO", " ".join(x for x in (fila.get("formato", ""), fila.get("objetivo", "")) if x)),
            ("PROPORCIÓN" if not dur else "DURACIÓN", dur or fila.get("ratio", "")), ("ENTREGA", fila.get("entrega", ""))]
    if fila.get("pauta"):
        cols.append(("PAUTA", fila["pauta"]))
    anchos = [1.6, 1.0, 2.1, 0.95, 0.95, 0.95][:len(cols)]
    t = s.shapes.add_table(2, len(cols), Inches(0.3), Inches(1.12), Inches(sum(anchos)), Inches(0.46)).table
    for j, ((cab, val), w) in enumerate(zip(cols, anchos)):
        t.columns[j].width = Inches(w)
        for i, texto in enumerate((cab, val)):
            celda = t.cell(i, j)
            celda.fill.solid()
            celda.fill.fore_color.rgb = ROJO if i == 0 else BLANCO
            celda.margin_left = celda.margin_right = Inches(0.05)
            celda.margin_top = celda.margin_bottom = Inches(0.02)
            celda.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = celda.text_frame
            tf.word_wrap = True
            tf.paragraphs[0].alignment = PP_ALIGN.CENTER
            r = tf.paragraphs[0].add_run()
            r.text = str(texto)
            r.font.name = FUENTE
            r.font.size = Pt(7 if i == 0 else 7.5)
            r.font.bold = i == 0
            r.font.color.rgb = BLANCO if i == 0 else NEGRO


# ---------------------------------------------------------------------------- wireframes propios de Easy
def _radio(s, fila: dict, copy: dict, opciones: dict):
    """La radio no tiene imagen: una tarjeta con la emisora, la duración y la onda del audio."""
    x, y, w, h = CAJA[0] + 0.4, CAJA[1] + 0.6, CAJA[2] - 0.8, 2.4
    _forma(s, x, y, w, h, BLANCO, J.BORDE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.08)
    _forma(s, x + 0.35, y + 0.35, 0.9, 0.9, ROJO, None, MSO_SHAPE.OVAL)
    _forma(s, x + 0.62, y + 0.6, 0.36, 0.4, BLANCO, None, MSO_SHAPE.ISOSCELES_TRIANGLE).rotation = 90
    que = "Señal horaria" if fila.get("palabras") else f"Cuña de {CM.segundos(fila, opciones, 'cm_radio')} segundos"
    J._texto(s, x + 1.45, y + 0.38, w - 1.7, 0.35, que, 14, J.OSCURO, True)
    J._texto(s, x + 1.45, y + 0.78, w - 1.7, 0.5, " · ".join(v for v in (fila.get("proveedor", ""), f"Pauta: {fila['pauta']}" if fila.get("pauta") else "") if v), 9, GRIS)
    n = 46
    for i in range(n):       # la onda: barras de alto variable
        a = 0.12 + 0.55 * abs(math.sin(i * 0.55) * math.cos(i * 0.21))
        _forma(s, x + 0.35 + i * (w - 0.7) / n, y + 1.85 - a / 2, (w - 0.7) / n * 0.55, a, J.BORDE)


# ---------------------------------------------------------------------------- láminas de formato
def _boceto(s, png: bytes):
    """El wireframe del formato (el mismo que se ve en la plataforma), centrado en la caja de la derecha."""
    with Image.open(io.BytesIO(png)) as im:
        r = im.width / im.height
    x, y, w, h = CAJA
    bw, bh = (w, w / r) if w / r <= h else (h * r, h)
    s.shapes.add_picture(io.BytesIO(png), Inches(x + (w - bw) / 2), Inches(y), Inches(bw), Inches(bh))


def _nombre_lamina(p: dict) -> str:
    f = p["dinamicas"][0][0]
    if p["tipo"] == "cm_ooh":       # el equipo titula las vallas «VALLA | PROVEEDOR»
        return " | ".join(x for x in (f.get("formato", ""), f.get("proveedor") or f.get("medio", "")) if x)
    if p["tipo"] == "cm_mail":
        return " | ".join(x for x in ("MAILING", f.get("formato", "") if f.get("formato", "").upper() != "MAIL" else "") if x)
    return f"{f.get('medio', '')} | " + " ".join(x for x in (f.get("formato", ""), f.get("objetivo", "")) if x)


def _formato(prs, p: dict, opciones: dict):
    fila = p["dinamicas"][0][0]
    copy = p.get("copy") or {}
    s = _lamina(prs, L_CONTENIDO)
    _titulo(s, _nombre_lamina(p), fila.get("nomenclatura", ""))
    _fila_excel(s, fila, p["tipo"], opciones)
    _textos(s, p["tipo"], fila, copy, opciones)
    if p["tipo"] == "cm_radio":
        _radio(s, fila, copy, opciones)
    elif WE.tiene(p["tipo"]):
        _boceto(s, WE.png(p["tipo"], fila, copy, opciones, completo=False))
    s.notes_slide.notes_text_frame.text = J._notas(p, fila)


def _medio(p: dict) -> str:
    """El separador al que va el formato, como los nombra el equipo."""
    f, t = p["dinamicas"][0][0], p["tipo"]
    if t == "cm_radio":
        return "RADIO"
    if t == "cm_ooh":
        return "OOH"
    if t == "cm_mail":
        return "MAILING"
    if t == "cm_spot" and re.search(r"\b(tv|television|comercial)\b", CM.norm(f"{f.get('medio_hoja', '')} {f.get('medio', '')} {f.get('formato', '')}")):
        return "TV"
    return (f.get("medio_hoja") or p["hoja"] or "DIGITAL").upper()


def construir(plan: dict, piezas: list[dict]) -> bytes:
    """plan: {nombre, campana (el nombre público), campana_excel, duracion_spot, duracion_cuna}. piezas: las del plan, en su orden."""
    prs = Presentation(str(RECURSOS / "plantilla.pptx"))
    _anio(prs)
    opciones = {"duracion_spot": plan.get("duracion_spot") or 10, "duracion_cuna": plan.get("duracion_cuna") or 20,
                "campana": plan.get("campana") or "", "instrucciones": plan.get("instrucciones") or ""}      # el boceto toma de ahí la campaña y la vigencia
    titulo = (plan.get("campana") or "").strip() or (plan.get("campana_excel") or "").strip() or Path(plan.get("nombre", "")).stem
    hoy = time.localtime()
    mail = bool(plan.get("mailing"))          # el mailing de Easy (plan_mailing) sale con su propia portada
    _portada(prs, titulo, f"{MESES[hoy.tm_mon - 1]} {hoy.tm_year}", prefijo="MAILING" if mail else "CM")
    piezas = [p for p in piezas if p["tipo"] in CM.TIPOS]
    ll = next((p["dinamicas"][0][0].get("llamados") for p in piezas if p["dinamicas"][0][0].get("llamados")), None)
    if ll:
        _llamados(prs, ll, "PRODUCTOS DEL MAILING" if mail else "LLAMADOS")
    # un separador por medio, en el orden en que el equipo los presenta; dentro de cada medio, el orden del Excel
    orden = {"RADIO": 0, "TV": 1, "OOH": 2, "DIGITAL": 3, "MAILING": 5}
    grupos: dict[str, list[dict]] = {}
    for p in piezas:
        grupos.setdefault(_medio(p), []).append(p)
    for medio in sorted(grupos, key=lambda m: orden.get(m, 4)):
        _separador(prs, medio)
        for p in grupos[medio]:
            _formato(prs, p, opciones)
    _portada(prs, "", "", cierre=True)
    prs.core_properties.title = f"Easy · Cuadro de materiales · {titulo}"
    prs.core_properties.author = "Ogilvy · Plataforma Ogilvy"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def nombre_descarga(campana: str, mailing: bool = False) -> str:
    base = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", f"EASY - {'MAILING' if mailing else 'CM'} {campana}".upper(), flags=re.U)).strip()
    return f"{base}.pptx"
