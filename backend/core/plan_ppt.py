"""PPT del plan de medios (Jumbo o Metro, con los colores de la marca), para mostrar al cliente después del «check».

Se arma siempre con lo último que hay en la plataforma: el copy elegido de cada pieza (con los ajustes y las ediciones),
su boceto con la diagramación elegida y los datos de la dinámica. Cada pieza es una lámina; antes de cada medio va una lámina
separadora, y al inicio una portada y un índice. Las otras opciones de copy y los avisos van en las notas de cada lámina.

Las fuentes son Calibri y las formas son nativas: se edita en PowerPoint como cualquier otra presentación."""
from __future__ import annotations
import io
import math
import re
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import plan_excel as X, plan_ia as IA, plan_marca as PM, plan_wire as W

# Los colores de la marca del plan (ver plan_marca). Se fijan al empezar `construir`; en una variable de contexto y no en una global
# para que dos PPT de marcas distintas que se arman al mismo tiempo (cada una en su hilo) no se mezclen los colores.
_TEMA: ContextVar[str] = ContextVar("tema_ppt", default=PM.DEFECTO)


def _C(clave: str) -> RGBColor:
    return RGBColor.from_string(PM.de(_TEMA.get())[clave])


OSCURO = RGBColor(0x1B, 0x1F, 0x23)
GRIS = RGBColor(0x6B, 0x72, 0x80)
GRIS_CLARO = RGBColor(0xF3, 0xF5, 0xF4)
BORDE = RGBColor(0xD5, 0xD8, 0xDD)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
AMBAR = RGBColor(0xB2, 0x6A, 0x00)
FUENTE = "Calibri"
ANCHO, ALTO = 13.333, 7.5            # pulgadas, 16:9
MARGEN = 0.6
BOGOTA = timezone(timedelta(hours=-5))

GRUPOS = [("spot", "TV", "Spots de TV"), ("cuna", "CUÑAS", "Cuñas de radio"), ("digital", "DIGITAL", "Dinámicas digitales"),
          ("whatsapp", "WHATSAPP", "WhatsApp"), ("mail", "MAIL", "Mails"), ("sms", "SMS", "SMS"), ("radio_digital", "RADIO DIGITAL", "Radio digital"), ("otro", "OTROS", "Otras piezas")]
NOMBRE_MEDIO = {"spot": "Spot de TV", "cuna": "Cuña de radio", "digital": "Digital", "mail": "Mail", "whatsapp": "WhatsApp", "sms": "SMS",
                "radio_digital": "Radio digital", "otro": "Otro"}
ETIQUETA_MEDIO = {"spot": "SPOT DE TV", "cuna": "CUÑA DE RADIO", "digital": "DIGITAL", "mail": "MAIL", "whatsapp": "WHATSAPP", "sms": "SMS",
                  "radio_digital": "RADIO DIGITAL", "otro": "OTRO"}


# ---------------------------------------------------------------------------- utilidades de dibujo
def _rgb(c):
    return c


def _forma(slide, x, y, w, h, relleno=None, borde=None, redondeo=0.0, grosor=0.75):
    f = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if redondeo else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if redondeo:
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


def _lineas(texto: str, pt: float, ancho_in: float) -> int:
    """Cuántas líneas ocupa un texto (estimado: Calibri promedia unos 0,49 del tamaño por letra)."""
    por_linea = max(8, int(ancho_in * 72 / (pt * 0.49)))
    return sum(max(1, math.ceil(len(p) / por_linea)) for p in str(texto).split("\n"))


def _tamano(parrafos: list[str], ancho: float, alto: float, maximo: float, minimo: float, interlineado=1.22, espacio=0.0) -> float:
    """El tamaño de letra más grande (entre maximo y minimo) con el que el texto cabe en la caja."""
    pt = maximo
    while pt > minimo:
        total = sum(_lineas(p, pt, ancho) * pt * interlineado / 72 for p in parrafos) + espacio * max(len(parrafos) - 1, 0) / 72
        if total <= alto:
            return pt
        pt -= 0.5
    return minimo


def _texto(slide, x, y, w, h, parrafos, pt=14, color=OSCURO, negrita=False, alinea=PP_ALIGN.LEFT, ancla=MSO_ANCHOR.TOP, cursiva=False,
           espacio_despues=0, interlineado=None, margen=0.0):
    """`parrafos`: un texto, o una lista de textos o de (texto, {pt, color, negrita, cursiva, despues})."""
    caja = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = caja.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = ancla
    tf.margin_left = tf.margin_right = Inches(margen)
    tf.margin_top = tf.margin_bottom = Inches(margen)
    if isinstance(parrafos, str):
        parrafos = [parrafos]
    for i, item in enumerate(parrafos):
        texto, o = (item, {}) if isinstance(item, str) else item
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = o.get("alinea", alinea)
        if interlineado:
            p.line_spacing = interlineado
        p.space_after = Pt(o.get("despues", espacio_despues))
        r = p.add_run()
        r.text = texto
        r.font.name = FUENTE
        r.font.size = Pt(o.get("pt", pt))
        r.font.bold = o.get("negrita", negrita)
        r.font.italic = o.get("cursiva", cursiva)
        r.font.color.rgb = o.get("color", color)
    return caja


def _nota(slide, texto: str):
    if texto.strip():
        slide.notes_slide.notes_text_frame.text = texto.strip()


def _lamina(prs, fondo=BLANCO):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    if fondo != BLANCO:
        _forma(s, 0, 0, ANCHO, ALTO, fondo)
    return s


def _marco(s, prs_n: int, etiqueta: str):
    """Barra verde arriba y pie con el nombre del plan y el número de lámina."""
    _forma(s, 0, 0, ANCHO, 0.14, _C("color"))
    _texto(s, MARGEN, ALTO - 0.45, 9, 0.3, etiqueta, pt=10, color=GRIS)
    _texto(s, ANCHO - MARGEN - 1.0, ALTO - 0.45, 1.0, 0.3, str(prs_n), pt=10, color=GRIS, alinea=PP_ALIGN.RIGHT)


def _etiqueta(s, x, y, texto, relleno=None, color=BLANCO):
    relleno = relleno or _C("color")
    ancho = max(1.0, 0.115 * len(texto) + 0.4)
    _forma(s, x, y, ancho, 0.32, relleno, redondeo=0.5)
    _texto(s, x, y, ancho, 0.32, texto, pt=10.5, color=color, negrita=True, alinea=PP_ALIGN.CENTER, ancla=MSO_ANCHOR.MIDDLE)
    return ancho


def _imagen(s, png: bytes, x, y, w_max, h_max, alinea="centro"):
    with Image.open(io.BytesIO(png)) as im:
        iw, ih = im.size
    esc = min(w_max / iw, h_max / ih)
    w, h = iw * esc, ih * esc
    px = x + (w_max - w) / 2 if alinea == "centro" else x
    py = y + (h_max - h) / 2
    s.shapes.add_picture(io.BytesIO(png), Inches(px), Inches(py), Inches(w), Inches(h))
    return px, py, w, h


# ---------------------------------------------------------------------------- datos de la pieza
_SIGLAS = {"tmc": "TMC", "omp": "OMP", "uht": "UHT", "aval": "Aval", "tv": "TV", "led": "LED", "usb": "USB", "uhd": "UHD", "qled": "QLED", "lg": "LG", "hp": "HP"}


def _bonito(t: str) -> str:
    """Las descripciones del cliente vienen en mayúsculas sostenidas: en la lámina se leen mejor como frase."""
    letras = [c for c in t if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) / len(letras) < 0.7:
        return t
    low = re.sub(r"\b[\wáéíóúñ]+\b", lambda m: _SIGLAS.get(m.group().lower(), m.group().lower()), t.lower())
    return low[:1].upper() + low[1:]


def _titulo(p: dict) -> str:
    din = p["dinamicas"]
    if p["tipo"] == "mail":
        return f"Mail · {len(din)} dinámica{'s' if len(din) != 1 else ''}"
    b = din[0][0]
    t = b.get("texto_llamado") or W._nombre(din[0]) or p["hoja"]
    if b.get("llamado") and not b.get("biblia"):
        t = re.split(r"(?<=[.!?])\s", t)[0]
    t = _bonito(re.sub(r"\s+", " ", t).strip())
    return t[:120] + "…" if len(t) > 120 else t


def _vigencia(p: dict) -> str:
    return next((g[0]["vigencia"] for g in p["dinamicas"] if g[0].get("vigencia")), "")


def _legales(p: dict) -> str:
    return next(((g[0].get("extras") or {}).get("Legales", "") for g in p["dinamicas"] if (g[0].get("extras") or {}).get("Legales")), "")


def _fecha_larga(ts: float | None) -> str:
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts, BOGOTA)
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{d.day} de {meses[d.month - 1]} de {d.year}"


def _ventana(piezas: list[dict]) -> str:
    """La vigencia que más se repite, para el subtítulo de la portada."""
    v = Counter(_vigencia(p) for p in piezas if _vigencia(p))
    if not v:
        return ""
    t = v.most_common(1)[0][0].upper()
    return t if re.match(r"(DEL|DESDE|HASTA)\b", t) else "DEL " + t


def _otras_opciones(p: dict) -> str:
    alts = p.get("alternativas") or []
    if len(alts) < 2:
        return ""
    n_bl = len(p["dinamicas"]) if p["tipo"] == "mail" else 0
    out = ["Otras opciones de copy de esta pieza (la de la lámina es la elegida):"]
    for i, a in enumerate(alts):
        if i == p.get("slot", 0):
            continue
        txt = " | ".join(f"{c['etiqueta']}: {a['copy'].get(c['clave'], '')}" for c in IA.campos_de(p["tipo"], n_bl) if a["copy"].get(c["clave"]))
        out.append(f"Opción {i + 1}: {txt}")
    return "\n".join(out)


# ---------------------------------------------------------------------------- láminas
def _portada(prs, plan: dict, piezas: list[dict]):
    s = _lamina(prs, _C("color"))
    _forma(s, 0, ALTO - 1.35, ANCHO, 1.35, _C("color_osc"))
    _texto(s, 0.9, 0.85, 8, 0.4, PM.de(plan.get("marca"))["nombre"].upper() + "  ·  BIBLIA " + plan["biblia"].upper(), pt=14, color=BLANCO, negrita=True)
    _texto(s, 0.9, 2.1, 11.2, 2.0, "Propuesta de textos\ny bocetos de las dinámicas", pt=48, color=BLANCO, negrita=True, interlineado=0.95)
    sub = _ventana(piezas)
    if sub:
        _texto(s, 0.9, 4.45, 11, 0.5, "BIBLIA " + sub, pt=22, color=BLANCO)
    if plan.get("campana"):
        _texto(s, 0.9, 5.0, 11, 0.4, f"Campaña: {plan['campana']}", pt=16, color=_C("color_suave"))
    ap = plan.get("aprobado") or {}
    pie = "Aprobada en la plataforma" + (f" por {ap['por']}" if ap.get("por") else "") + (f" el {_fecha_larga(ap.get('en'))}" if ap.get("en") else "")
    _texto(s, 0.9, ALTO - 0.95, 11, 0.4, pie, pt=13, color=BLANCO)
    _nota(s, f"Plan: {plan['nombre']}")
    return s


def _indice(prs, plan: dict, filas: list[tuple], n0: int, etiqueta: str):
    """filas: (número, medio, dinámica, vigencia, texto). Paginado: 11 filas por lámina."""
    por = 11
    paginas = [filas[i:i + por] for i in range(0, len(filas), por)] or [[]]
    for k, pag in enumerate(paginas):
        s = _lamina(prs)
        _marco(s, n0 + k, etiqueta)
        _texto(s, MARGEN, 0.5, 9, 0.7, "Qué hay en esta presentación" + (f" ({k + 1} de {len(paginas)})" if len(paginas) > 1 else ""), pt=28, negrita=True)
        _texto(s, MARGEN, 1.15, 11, 0.4, f"{len(filas)} pieza{'s' if len(filas) != 1 else ''}, en el orden en que aparecen.", pt=13, color=GRIS)
        cols = [0.6, 1.9, 6.55, 1.8, 1.28]
        tabla = s.shapes.add_table(len(pag) + 1, 5, Inches(MARGEN), Inches(1.7), Inches(sum(cols)), Inches(0.38 * (len(pag) + 1))).table
        for j, w in enumerate(cols):
            tabla.columns[j].width = Inches(w)
        enc = ("#", "Medio", "Dinámica", "Vigencia", "Texto")
        for i, fila in enumerate([enc] + [list(f) for f in pag]):
            tabla.rows[i].height = Inches(0.4)
            for j, v in enumerate(fila):
                c = tabla.cell(i, j)
                c.fill.solid()
                c.fill.fore_color.rgb = _C("color") if i == 0 else (GRIS_CLARO if i % 2 == 0 else BLANCO)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                c.margin_left = c.margin_right = Inches(0.08)
                c.margin_top = c.margin_bottom = Inches(0.02)
                tf = c.text_frame
                tf.word_wrap = True
                r = tf.paragraphs[0].add_run()
                r.text = str(v)
                r.font.name = FUENTE
                r.font.size = Pt(11 if i else 11.5)
                r.font.bold = i == 0
                r.font.color.rgb = BLANCO if i == 0 else OSCURO


def _separador(prs, n: int, etiqueta: str, titulo: str, cuantas: int):
    s = _lamina(prs, OSCURO)
    _forma(s, 0, 0, 0.35, ALTO, _C("color"))
    _texto(s, 1.2, 2.55, 11, 1.6, titulo, pt=72, color=BLANCO, negrita=True)
    _texto(s, 1.2, 4.2, 11, 0.5, f"{cuantas} pieza{'s' if cuantas != 1 else ''}", pt=22, color=_C("color"))
    _texto(s, ANCHO - MARGEN - 1.0, ALTO - 0.45, 1.0, 0.3, str(n), pt=10, color=GRIS, alinea=PP_ALIGN.RIGHT)


def _cabecera_pieza(s, p: dict, n: int, etiqueta: str, extra: str = "", alto_titulo: float = 1.0):
    _marco(s, n, etiqueta)
    ancho = _etiqueta(s, MARGEN, 0.45, ETIQUETA_MEDIO.get(p["tipo"], p["tipo"].upper()) + (f" · {extra}" if extra else ""))
    alts = p.get("alternativas") or []
    if len(alts) > 1:
        _etiqueta(s, MARGEN + ancho + 0.12, 0.45, f"OPCIÓN {p.get('slot', 0) + 1} DE {len(alts)}", relleno=_C("color_suave"), color=_C("color_osc"))
    titulo = _titulo(p)
    pt = _tamano([titulo], ANCHO - 2 * MARGEN, alto_titulo - 0.02, 26, 15, 1.15)
    _texto(s, MARGEN, 0.88, ANCHO - 2 * MARGEN, alto_titulo, titulo, pt=pt, negrita=True, interlineado=1.0)


def _datos(p: dict) -> list[tuple[str, dict]]:
    out = []
    if _vigencia(p):
        out += [("VIGENCIA", {"pt": 9.5, "color": GRIS, "negrita": True}), (_vigencia(p).capitalize(), {"pt": 13, "despues": 8})]
    b = p["dinamicas"][0][0]
    if b.get("seccion"):
        out += [("SECCIÓN", {"pt": 9.5, "color": GRIS, "negrita": True}), (str(b["seccion"]), {"pt": 13, "despues": 8})]
    return out


def _locucion(prs, p: dict, n: int, plan: dict, etiqueta: str):
    s = _lamina(prs)
    seg = plan["duracion_spot"] if p["tipo"] == "spot" else plan["duracion_cuna"]
    _cabecera_pieza(s, p, n, etiqueta, f"{seg} seg")
    loc = (p.get("copy") or {}).get("locucion", "").strip()
    x, y, w, h = MARGEN, 2.05, 7.9, 4.55
    _forma(s, x, y, w, h, GRIS_CLARO, redondeo=0.03)
    _forma(s, x, y + 0.35, 0.09, h - 0.7, _C("color"))
    _texto(s, x + 0.45, y + 0.3, w - 0.9, 0.3, "LOCUCIÓN", pt=10.5, color=_C("color_osc"), negrita=True)
    texto = f"“{loc}”" if loc else "Sin texto todavía."
    pt = _tamano([texto], w - 0.9, h - 1.8, 28, 14, 1.3)
    _texto(s, x + 0.45, y + 0.75, w - 0.9, h - 1.5, texto, pt=pt, ancla=MSO_ANCHOR.MIDDLE, interlineado=1.2)
    _texto(s, x + 0.45, y + h - 0.6, w - 0.9, 0.35, f"{IA._contar(loc)} palabras · para {seg} segundos caben unas {IA.palabras_objetivo(seg)}", pt=11, color=GRIS)
    # datos y legales
    x2, w2 = x + w + 0.4, ANCHO - MARGEN - (x + w + 0.4)
    _forma(s, x2, y, w2, h, BLANCO, borde=BORDE, redondeo=0.03)
    cuerpo = _datos(p)
    leg = _legales(p)
    if leg:
        pt_l = _tamano([leg], w2 - 0.6, h - 2.3 - 0.4 * (len(cuerpo) // 2), 11, 7.5, 1.2)
        cuerpo += [("LEGALES DEL CLIENTE", {"pt": 9.5, "color": GRIS, "negrita": True}), (leg, {"pt": pt_l, "color": GRIS})]
    if not cuerpo:
        cuerpo = [("Sin datos adicionales.", {"pt": 12, "color": GRIS})]
    _texto(s, x2 + 0.3, y + 0.3, w2 - 0.6, h - 0.5, cuerpo)
    _nota(s, "\n\n".join(t for t in (_otras_opciones(p), "Revisar: " + " ".join(p.get("avisos") or []) if p.get("avisos") else "") if t))


def _panel_copy(s, x, y, w, h, secciones: list[tuple[str, list[tuple[str, str]]]]):
    """Tarjeta con el copy agrupado: secciones = [(título, [(campo, texto), ...])]."""
    _forma(s, x, y, w, h, BLANCO, borde=BORDE, redondeo=0.03)
    pars = [t for _, cs in secciones for _, t in cs if t]
    pt = _tamano(pars + [c for _, cs in secciones for c, _ in cs], w - 0.6, h - 0.5 - 0.3 * len(secciones), 14, 8.5, 1.18, espacio=3)
    cuerpo: list = []
    for titulo, cs in secciones:
        cs = [(c, t) for c, t in cs if t]
        if not cs:
            continue
        cuerpo.append((titulo.upper(), {"pt": 9.5, "color": _C("color_osc"), "negrita": True, "despues": 3}))
        for c, t in cs:
            cuerpo.append((c, {"pt": max(pt - 3, 8), "color": GRIS, "despues": 0}))
            cuerpo.append((t, {"pt": pt, "despues": 6}))
        cuerpo[-1] = (cuerpo[-1][0], {**cuerpo[-1][1], "despues": 12})
    _texto(s, x + 0.3, y + 0.25, w - 0.6, h - 0.4, cuerpo or [("Sin texto todavía.", {"pt": 12, "color": GRIS})])


def _digital(prs, p: dict, n: int, plan: dict, etiqueta: str, png: bytes):
    s = _lamina(prs)
    _cabecera_pieza(s, p, n, etiqueta)
    y, h = 1.9, 4.7
    wi = 8.15
    _forma(s, MARGEN, y, wi, h, GRIS_CLARO, redondeo=0.03)
    _imagen(s, png, MARGEN + 0.12, y + 0.12, wi - 0.24, h - 0.24)
    copy = p.get("copy") or {}
    grupos: dict[str, list] = {}
    for c in IA.campos_de("digital"):
        grupos.setdefault(c["grupo"], []).append((c["etiqueta"].replace(" (opcional)", ""), copy.get(c["clave"], "")))
    x2 = MARGEN + wi + 0.3
    _panel_copy(s, x2, y, ANCHO - MARGEN - x2, h, list(grupos.items()))
    nm = W.nombre_diagramacion("digital", p.get("diag", 0))[0]
    _texto(s, MARGEN, y + h + 0.05, wi, 0.3, f"Boceto en grises, diagramación «{nm}». Muestra dónde va cada texto; el diseño final lo hace el equipo creativo.", pt=10, color=GRIS)
    _nota(s, "\n\n".join(t for t in (_otras_opciones(p), "Revisar: " + " ".join(p.get("avisos") or []) if p.get("avisos") else "") if t))


def _whatsapp(prs, p: dict, n: int, plan: dict, etiqueta: str, png: bytes):
    """El chat de boceto con el arte y el mensaje, y el copy al lado. El arte lo manda el cliente o lo hace el equipo."""
    s = _lamina(prs)
    _cabecera_pieza(s, p, n, etiqueta)
    y, h = 1.9, 4.7
    wi = 6.6
    _forma(s, MARGEN, y, wi, h, GRIS_CLARO, redondeo=0.03)
    _imagen(s, png, MARGEN + 0.12, y + 0.12, wi - 0.24, h - 0.24)
    copy = p.get("copy") or {}
    grupos: dict[str, list] = {}
    for c in IA.campos_de("whatsapp"):
        grupos.setdefault(c["grupo"], []).append((c["etiqueta"].replace(" (opcional)", ""), copy.get(c["clave"], "")))
    x2 = MARGEN + wi + 0.35
    _panel_copy(s, x2, y, ANCHO - MARGEN - x2, h, list(grupos.items()))
    _texto(s, MARGEN, y + h + 0.05, wi, 0.3, "Boceto en grises: el arte lo manda el cliente o lo hace el equipo creativo.", pt=10, color=GRIS)
    _nota(s, "\n\n".join(t for t in (_otras_opciones(p), "Revisar: " + " ".join(p.get("avisos") or []) if p.get("avisos") else "") if t))


def _recorte(png: bytes, mapa: dict, y0: float, y1: float, x0: float | None = None, x1: float | None = None) -> bytes:
    """Un pedazo del boceto del mail (en unidades del lienzo). Por defecto solo la franja del mail, sin las notas de armado."""
    esc = mapa["escala"]
    x0 = mapa["mx"] if x0 is None else x0
    x1 = mapa["mx"] + mapa["mw"] if x1 is None else x1
    with Image.open(io.BytesIO(png)) as im:
        c = im.crop((int(x0 * esc), int(y0 * esc), int(x1 * esc), min(int(y1 * esc), im.size[1])))
        b = io.BytesIO()
        c.save(b, "PNG")
        return b.getvalue()


def _nombre_bloque(g: list[dict]) -> str:
    b = g[0]
    if b.get("llamado"):
        return "Llamado de varias marcas"
    return _bonito(re.sub(r"\s+", " ", W._nombre(g)).strip())[:70]


def _mail(prs, p: dict, n: int, plan: dict, etiqueta: str, png: bytes, mapa: dict) -> int:
    """El mail en varias láminas para que nada se corte: la primera con asunto, portada y cierre junto a la portada del boceto;
    después los bloques de a dos, cada uno con su pedazo del boceto al lado del texto. Devuelve cuántas láminas hizo."""
    copy = p.get("copy") or {}
    din = p["dinamicas"]
    nm = W.nombre_diagramacion("mail", p.get("diag", 0))[0]
    notas = "\n\n".join(t for t in (_otras_opciones(p), "Revisar: " + " ".join(p.get("avisos") or []) if p.get("avisos") else "") if t)
    # ---- 1. asunto, portada y cierre
    s = _lamina(prs)
    _cabecera_pieza(s, p, n, etiqueta, f"{len(din)} bloque{'s' if len(din) != 1 else ''}", alto_titulo=0.6)
    y, h = 1.6, 4.4
    grupos: dict[str, list] = {}
    for c in IA.campos_de("mail", len(din)):
        if c["grupo"].startswith("Bloque"):
            continue
        grupos.setdefault(c["grupo"], []).append((c["etiqueta"].replace(" (opcional)", ""), copy.get(c["clave"], "")))
    wp = 5.6
    _panel_copy(s, MARGEN, y, wp, h, list(grupos.items()))
    x2 = MARGEN + wp + 0.35
    wi = ANCHO - MARGEN - x2
    _forma(s, x2, y, wi, h, GRIS_CLARO, redondeo=0.03)
    cab = _recorte(png, mapa, 60, mapa["portada"][1] + 10, mapa["marg"], mapa["ancho"] - mapa["marg"])
    _imagen(s, cab, x2 + 0.12, y + 0.12, wi - 0.24, h - 0.5)
    _texto(s, x2 + 0.12, y + h - 0.36, wi - 0.24, 0.3, f"Boceto en grises, diagramación «{nm}». La portada va arriba; los bloques, en las láminas que siguen.", pt=10, color=GRIS)
    _nota(s, notas)
    hechas = 1
    # ---- 2. los bloques, de a dos
    for k in range(0, len(din), 2):
        hechas += 1
        s = _lamina(prs)
        _marco(s, n + hechas - 1, etiqueta)
        ini, fin = k + 1, min(k + 2, len(din))
        _texto(s, MARGEN, 0.5, 11, 0.7, f"Bloque {ini}" + (f" y {fin}" if fin > ini else "") + f"  ·  {_titulo(p)}", pt=24, negrita=True)
        alto_fila = 2.65
        for j, i in enumerate(range(k, min(k + 2, len(din)))):
            g = din[i]
            fy = 1.35 + j * (alto_fila + 0.3)
            _forma(s, MARGEN, fy, ANCHO - 2 * MARGEN, alto_fila, BLANCO, borde=BORDE, redondeo=0.03)
            a, b = mapa["bloques"][i]
            _forma(s, MARGEN + 0.15, fy + 0.15, 3.9, alto_fila - 0.3, GRIS_CLARO, redondeo=0.04)
            _imagen(s, _recorte(png, mapa, a, b), MARGEN + 0.2, fy + 0.2, 3.8, alto_fila - 0.4)
            tx = MARGEN + 4.35
            tw = ANCHO - MARGEN - tx - 0.25
            _etiqueta(s, tx, fy + 0.2, f"BLOQUE {i + 1}")
            _texto(s, tx, fy + 0.62, tw, 0.4, _nombre_bloque(g), pt=13, color=GRIS, negrita=True)
            tit, txt = copy.get(f"b{i + 1}_titular", ""), copy.get(f"b{i + 1}_texto", "")
            if tit or txt:
                cuerpo = [(tit, {"pt": 0, "negrita": True}), (txt, {"pt": 0})] if tit else [(txt, {"pt": 0})]
                pt = _tamano([t for t, _ in cuerpo if t], tw, alto_fila - 1.35, 20, 10.5, 1.25, espacio=6)
                par = []
                if tit:
                    par.append((tit, {"pt": pt + 2, "negrita": True, "despues": 6}))
                if txt:
                    par.append((txt, {"pt": pt, "color": OSCURO}))
                _texto(s, tx, fy + 1.05, tw, alto_fila - 1.2, par)
            else:
                _texto(s, tx, fy + 1.05, tw, alto_fila - 1.2, "Sin gancho propuesto: este bloque usa la ficha del Excel (precios, características, unidades y garantía).", pt=13, color=GRIS, cursiva=True)
        _nota(s, notas)
    return hechas


def _sin_texto(prs, grupo: str, ps: list[dict], n: int, etiqueta: str):
    s = _lamina(prs)
    _marco(s, n, etiqueta)
    _texto(s, MARGEN, 0.5, 11, 0.7, f"{grupo}: dinámicas de esta biblia", pt=28, negrita=True)
    _texto(s, MARGEN, 1.15, 11.5, 0.4, "La plataforma no propone texto para este medio: se trabaja a mano con estos datos.", pt=13, color=GRIS)
    y = 1.85
    for p in ps[:9]:
        _forma(s, MARGEN, y, ANCHO - 2 * MARGEN, 0.48, GRIS_CLARO if int((y - 1.85) / 0.52) % 2 == 0 else BLANCO, redondeo=0.1)
        _texto(s, MARGEN + 0.2, y, 9.6, 0.48, _titulo(p), pt=12, ancla=MSO_ANCHOR.MIDDLE)
        _texto(s, ANCHO - MARGEN - 2.6, y, 2.4, 0.48, _vigencia(p).capitalize(), pt=12, color=GRIS, ancla=MSO_ANCHOR.MIDDLE, alinea=PP_ALIGN.RIGHT)
        y += 0.52
    if len(ps) > 9:
        _texto(s, MARGEN, y + 0.05, 8, 0.3, f"y {len(ps) - 9} más.", pt=12, color=GRIS)


def _referencias(prs, refs: list[dict], n: int, etiqueta: str):
    """Lámina final: los archivos de referencia que se adjuntaron al plan y, de las imágenes, una miniatura."""
    s = _lamina(prs)
    _marco(s, n, etiqueta)
    _texto(s, MARGEN, 0.5, 11, 0.7, "Material de referencia", pt=28, negrita=True)
    _texto(s, MARGEN, 1.15, 11.5, 0.4, "Lo que se adjuntó a este plan como guía o material extra.", pt=13, color=GRIS)
    nombres = {"texto": "Documento", "imagen": "Imagen", "archivo": "Archivo"}
    y = 1.85
    for r in refs[:12]:
        _forma(s, MARGEN, y, 6.4, 0.38, GRIS_CLARO if int((y - 1.85) / 0.42) % 2 == 0 else BLANCO, redondeo=0.12)
        _texto(s, MARGEN + 0.15, y, 4.5, 0.38, r["nombre"][:58], pt=11, ancla=MSO_ANCHOR.MIDDLE)
        _texto(s, MARGEN + 4.7, y, 1.6, 0.38, f"{nombres.get(r['tipo'], 'Archivo')} · {r['kb']} KB", pt=10, color=GRIS, ancla=MSO_ANCHOR.MIDDLE, alinea=PP_ALIGN.RIGHT)
        y += 0.42
    imgs = [r for r in refs if r.get("imagen")][:6]
    x0, w, h = 7.4, 2.6, 2.0
    for i, r in enumerate(imgs):
        cx, cy = x0 + (i % 2) * (w + 0.15), 1.85 + (i // 2) * (h + 0.35)
        _forma(s, cx, cy, w, h, GRIS_CLARO, redondeo=0.04)
        _imagen(s, r["imagen"], cx + 0.06, cy + 0.06, w - 0.12, h - 0.12)
        _texto(s, cx, cy + h + 0.02, w, 0.28, r["nombre"][:34], pt=9, color=GRIS)


# ---------------------------------------------------------------------------- armado
def construir(plan: dict, piezas: list[dict]) -> bytes:
    """plan: {nombre, biblia, campana, duracion_spot, duracion_cuna, aprobado: {por, en}}.
    piezas: [{id, hoja, tipo, dinamicas, copy, alternativas, slot, diag, avisos}] en el orden del plan."""
    if plan.get("marca") == "metro" and any(p["tipo"] == "social" for p in piezas):
        from . import plan_ppt_metro            # las dinámicas digitales de Metro van en la estructura de «Dinámicas FDS», no en la de Jumbo
        return plan_ppt_metro.construir(plan, piezas)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
    _TEMA.set(PM.de(plan.get("marca"))["slug"])
    nom = PM.de(plan.get("marca"))["nombre"]
    plan = {**plan, "biblia": X.BIBLIAS.get(plan.get("biblia", "electro"), "Electro")}
    etiqueta = f"{nom} · Biblia {plan['biblia']}" + (f" · {plan['campana']}" if plan.get("campana") else "")
    por_tipo: dict[str, list[dict]] = {}
    for p in piezas:
        por_tipo.setdefault(p["tipo"] if p["tipo"] in dict((g[0], 1) for g in GRUPOS) else "otro", []).append(p)
    # el índice
    filas, num = [], 0
    for tipo, _, nombre in GRUPOS:
        for p in por_tipo.get(tipo, []):
            num += 1
            alts = p.get("alternativas") or []
            texto = ("sí" + (f" (opción {p.get('slot', 0) + 1} de {len(alts)})" if len(alts) > 1 else "")) if p["tipo"] in X.CON_COPY and p.get("copy") else ("pendiente" if p["tipo"] in X.CON_COPY else "a mano")
            filas.append((num, NOMBRE_MEDIO.get(p["tipo"], "Otro"), _titulo(p)[:78] + ("…" if len(_titulo(p)) > 78 else ""), _vigencia(p).capitalize(), texto))
    _portada(prs, plan, piezas)
    paginas_indice = max(1, math.ceil(len(filas) / 11))
    _indice(prs, plan, filas, 2, etiqueta)
    n = 1 + paginas_indice
    for tipo, titulo, nombre in GRUPOS:
        ps = por_tipo.get(tipo, [])
        if not ps:
            continue
        n += 1
        _separador(prs, n, etiqueta, titulo, len(ps))
        if tipo not in X.CON_COPY:
            n += 1
            _sin_texto(prs, nombre, ps, n, etiqueta)
            continue
        for p in ps:
            n += 1
            if tipo in ("spot", "cuna"):
                _locucion(prs, p, n, plan, etiqueta)
            elif tipo == "whatsapp":
                copy = p.get("copy") or IA.vacio("whatsapp")
                _whatsapp(prs, p, n, plan, etiqueta, W.whatsapp_png(copy, p["dinamicas"][0], _titulo(p)))
            elif tipo == "digital":
                copy = p.get("copy") or IA.vacio("digital")
                _digital(prs, p, n, plan, etiqueta, W.digital_png(copy, p["dinamicas"][0], _titulo(p), p.get("diag", 0)))
            else:
                copy = p.get("copy") or IA.vacio("mail", len(p["dinamicas"]))
                mapa: dict = {}
                png = W.mail_png(copy, p["dinamicas"], f"Mail · {p['hoja']}", p.get("diag", 0), mapa)
                n += _mail(prs, p, n, plan, etiqueta, png, mapa) - 1
    if plan.get("referencias"):
        n += 1
        _referencias(prs, plan["referencias"], n, etiqueta)
    prs.core_properties.title = f"{nom} · Biblia {plan['biblia']} · {plan['nombre']}"
    prs.core_properties.author = "Ogilvy · Plataforma de plan de medios"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def nombre_descarga(nombre_origen: str, biblia: str, marca: str = PM.DEFECTO) -> str:
    base = re.sub(r"\.xlsx?m?$", "", nombre_origen, flags=re.I)
    base = re.sub(r"[^\w\- ]+", "", base, flags=re.U).strip() or "plan"
    return f"{PM.de(marca)['nombre']} {X.BIBLIAS.get(biblia, 'Electro')} - {base[:60]}.pptx"
