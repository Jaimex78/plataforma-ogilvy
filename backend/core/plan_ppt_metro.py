"""PPT de las dinámicas digitales de Metro, en la estructura que el equipo le entrega al cliente («Dinámicas FDS»), con wireframes en vez de arte.

Portada con la fecha; y por cada dinámica: su lámina separadora, «META», el VIDEO POST (3 imágenes cuadradas y la tabla con título, texto principal,
descripción y locución), el STORY/REEL (4 escenas verticales y su locución), «TIK TOK» y el IN FEED (4 escenas y su locución). Al final, «¡Gracias!».

Los fondos son los de la presentación del equipo (backend/assets/metro, recomprimidos). Las escenas son bocetos en grises: muestran dónde va cada
texto y qué se ve; el arte lo hace el equipo creativo. Lo que no tiene dato no se pone: no quedan filas ni cajas vacías."""
from __future__ import annotations
import io
import re
import time
from datetime import date
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import plan_ia as IA, plan_wire as W, plan_word as WD

FONDOS = Path(__file__).resolve().parent.parent / "assets" / "metro"
FUENTE = "Century Gothic"
ANCHO, ALTO = 13.333, 7.5
NEGRO = RGBColor(0, 0, 0)
ROJO_FECHA = RGBColor(0xFF, 0x00, 0x00)
ROJO_TABLA = RGBColor(0xC0, 0x00, 0x00)
GRIS_ETIQUETA = RGBColor(0x76, 0x71, 0x71)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
CLARO_A, CLARO_B = RGBColor(0xE7, 0xE7, 0xE7), RGBColor(0xF5, 0xF5, 0xF5)
TEXTO = RGBColor(0x26, 0x26, 0x26)


# ---------------------------------------------------------------------------- utilidades
def _lamina(prs, fondo: str):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(str(FONDOS / f"{fondo}.jpg"), 0, 0, prs.slide_width, prs.slide_height)
    return s


def _texto(s, x, y, w, h, parrafos, pt, color=NEGRO, negrita=True, alinea=PP_ALIGN.LEFT, ancla=MSO_ANCHOR.TOP):
    caja = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = caja.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = ancla
    for i, (t, o) in enumerate(parrafos if isinstance(parrafos, list) else [(parrafos, {})]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = alinea
        r = p.add_run()
        r.text = t
        r.font.name = FUENTE
        r.font.size = Pt(o.get("pt", pt))
        r.font.bold = o.get("negrita", negrita)
        r.font.color.rgb = o.get("color", color)
    return caja


def _nota(s, texto: str):
    if texto.strip():
        s.notes_slide.notes_text_frame.text = texto.strip()


def _titulo_corto(texto: str, maximo: int) -> str:
    """Los títulos grandes se achican según el largo para que quepan en una o dos líneas."""
    n = len(texto)
    return str(88 if n <= 10 else 66 if n <= 16 else 54 if n <= 24 else 44 if n <= 34 else 36)


def _separador(prs, fondo: str, texto: str, pt: int | None = None):
    s = _lamina(prs, fondo)
    pt = pt or int(_titulo_corto(texto, 0))
    _texto(s, 1.0, 2.55, ANCHO - 2.0, 2.4, [(texto, {"pt": pt})], pt, alinea=PP_ALIGN.CENTER, ancla=MSO_ANCHOR.MIDDLE)
    return s


def _tabla(s, x, y, w, filas: list[tuple[str, str]], todo_rojo: bool, ancho_col1: float):
    """La tabla del equipo: etiqueta a la izquierda y texto a la derecha. Con un solo renglón (la locución), todo en rojo y letra blanca."""
    alto_fila = 0.36
    t = s.shapes.add_table(len(filas), 2, Inches(x), Inches(y), Inches(w), Inches(alto_fila * len(filas))).table
    t.columns[0].width = Inches(ancho_col1)
    t.columns[1].width = Inches(w - ancho_col1)
    for i, (etq, valor) in enumerate(filas):
        rojo = todo_rojo or i == 0
        t.rows[i].height = Inches(alto_fila)
        for j, texto in enumerate((etq, valor)):
            c = t.cell(i, j)
            c.margin_top = c.margin_bottom = Inches(0.04)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = ROJO_TABLA if rojo else (CLARO_A if i % 2 else CLARO_B)
            p = c.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = texto
            r.font.name = FUENTE
            r.font.size = Pt(11)
            r.font.bold = False
            r.font.color.rgb = BLANCO if rojo else TEXTO
        c0 = t.cell(i, 0).text_frame.paragraphs[0].runs[0].font
        c0.bold = True if rojo else False
    return t


def _nombre_dinamica(p: dict) -> str:
    """El nombre de la lámina separadora, sacado de lo que se vende («Árboles y decoración navideña»). Quien arma la PPT lo cambia a su gusto."""
    b = p["dinamicas"][0][0]
    promo = re.sub(r"\s+", " ", b.get("texto_llamado") if b.get("llamado") else (b.get("desc_folleto") or b.get("desc_sistema") or p["hoja"])).strip()
    ref = WD.referencia_corta(promo, 30).lower()
    return ref[:1].upper() + ref[1:] if ref != "sin referencia" else p["hoja"]


def _fechas(piezas: list[dict], anio: int) -> tuple[date | None, date | None]:
    ini = fin = None
    for p in piezas:
        a, b = WD.fechas_de(p["dinamicas"][0][0].get("vigencia", ""), anio)
        if a:
            ini = a if not ini or a < ini else ini
        if b:
            fin = b if not fin or b > fin else fin
    return ini, fin


def _fecha_portada(ini: date | None, fin: date | None) -> str:
    """«Del 22 al 25 de octubre»."""
    if not ini or not fin:
        return ""
    mes = lambda d: WD.MESES[d.month - 1].lower()
    if ini == fin:
        return f"El {ini.day} de {mes(ini)}"
    if (ini.year, ini.month) == (fin.year, fin.month):
        return f"Del {ini.day} al {fin.day} de {mes(fin)}"
    return f"Del {ini.day} de {mes(ini)} al {fin.day} de {mes(fin)}"


def _nombre_portada(plan: dict, ini: date | None, fin: date | None) -> str:
    """El título de la portada: la campaña si la pusieron; si no, «Dinámicas FDS» cuando es de jueves o viernes a domingo, y «Dinámicas» en el resto."""
    if (plan.get("campana") or "").strip():
        return plan["campana"].strip()
    return "Dinámicas FDS" if ini and fin and ini.weekday() in (3, 4) and fin.weekday() == 6 else "Dinámicas"


def _alternativas(p: dict) -> str:
    alts = p.get("alternativas") or []
    if len(alts) < 2:
        return ""
    out = ["Otras opciones de copy de esta pieza (la de la lámina es la elegida):"]
    for i, a in enumerate(alts):
        if i == p.get("slot", 0):
            continue
        out.append(f"Opción {i + 1}: " + " | ".join(f"{c['etiqueta']}: {a['copy'].get(c['clave'], '')}" for c in IA.campos_de("social") if a["copy"].get(c["clave"])))
    return "\n".join(out)


def _notas(p: dict, extra: str = "") -> str:
    avisos = "Revisar: " + " ".join(p.get("avisos") or []) if p.get("avisos") else ""
    return "\n\n".join(t for t in (extra, _alternativas(p), avisos) if t)


# ---------------------------------------------------------------------------- láminas
def _formato(prs, p: dict, copy: dict, formato: str):
    """Una lámina de formato: el boceto de arriba y la tabla de abajo. Si el texto no existe, su fila no se pone."""
    s = _lamina(prs, "contenido")
    etiqueta = {"video": "VIDEO POST", "story": "STORY/REEL", "feed": "IN FEED"}[formato]
    _texto(s, 0.4, 0.5, 6, 0.45, etiqueta, 18, GRIS_ETIQUETA)
    png = W.social_png(copy, p["dinamicas"][0], formato=formato, con_locucion=False, con_titulo=False, fondo="#FFFFFF")
    if formato == "video":
        filas = [(n, copy.get(k, "").strip()) for n, k in (("Título", "vp_titulo"), ("Texto principal", "vp_texto"), ("Descripción", "vp_descripcion"), ("Locución", "vp_locucion"))]
        y_tabla = 5.35
    else:
        filas = [("Locución", copy.get("sr_locucion" if formato == "story" else "if_locucion", "").strip())]
        y_tabla = 6.25
    filas = [f for f in filas if f[1]]
    with Image.open(io.BytesIO(png)) as im:
        iw, ih = im.size
    esc = min(12.5 / iw, (y_tabla - 0.4 - 0.9) / ih if filas else (6.8 - 0.9) / ih)
    w, h = iw * esc, ih * esc
    s.shapes.add_picture(io.BytesIO(png), Inches((ANCHO - w) / 2), Inches(0.95), Inches(w), Inches(h))
    if filas:
        # las filas largas piden más alto: se reparte según las líneas que ocupa cada texto (unas 150 letras por línea a 11 pt)
        t = _tabla(s, 0.4, min(y_tabla, 0.95 + h + 0.15), ANCHO - 0.8, filas, todo_rojo=len(filas) == 1, ancho_col1=1.9)
        for i, (_, v) in enumerate(filas):
            t.rows[i].height = Inches(max(0.36, 0.2 * -(-len(v) // 150) + 0.14))
    _nota(s, _notas(p))
    return s


def construir(plan: dict, piezas: list[dict]) -> bytes:
    """plan: {nombre, campana, ...}. piezas: las del plan (solo se arman las de tipo «social», las dinámicas digitales de Metro)."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
    sociales = [p for p in piezas if p["tipo"] == "social"]
    anio = time.localtime().tm_year
    ini, fin = _fechas(sociales, anio)

    s = _lamina(prs, "portada")
    titulo = _nombre_portada(plan, ini, fin)
    parrafos = [(titulo, {"pt": 88 if len(titulo) <= 14 else 66 if len(titulo) <= 22 else 48})]
    if _fecha_portada(ini, fin):
        parrafos.append((_fecha_portada(ini, fin), {"pt": 48, "color": ROJO_FECHA}))
    _texto(s, 1.0, 2.0, ANCHO - 2.0, 2.6, parrafos, 88, alinea=PP_ALIGN.CENTER)

    for p in sociales:
        copy = p.get("copy") or IA.vacio("social")
        _separador(prs, "seccion", _nombre_dinamica(p))
        _separador(prs, "formato", "META", 88)
        _formato(prs, p, copy, "video")
        _formato(prs, p, copy, "story")
        _separador(prs, "formato", "TIK TOK", 88)
        _formato(prs, p, copy, "feed")

    _separador(prs, "gracias", "¡Gracias!", 88)
    prs.core_properties.title = f"Metro · {_nombre_portada(plan, ini, fin)}"
    prs.core_properties.author = "Ogilvy · Plataforma de plan de medios"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
