"""PPT de ofertas de Tarjeta Cencosud, con la estructura de la que arma el equipo con el cliente:

  portada · legales de Jumbo y de Metro · portada de la campaña · historias (1080x1920) y posts (1080x1080) de cada cadena, de a tres
  por lámina, con el texto de cada pieza · textos complementarios de la pauta · referencias (si hay) · gracias.

Los fondos y los colores son los de la PPT del equipo (Cencosud · Tarjeta). Las piezas van como bocetos en grises con los textos que se
aprobaron en la plataforma: el diseño final lo hace el equipo creativo. Fuente: Montserrat, que ya usa su PPT."""
from __future__ import annotations
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from .. import config
from . import plan_ia as IA, plan_tarjeta as PT, plan_wire_tarjeta as WT
from .plan_ppt import ANCHO, ALTO, _forma, _imagen, _nota, _tamano, _texto

FONDOS = Path(__file__).resolve().parent.parent / "assets" / "tarjeta"
NARANJA = RGBColor(0xE0, 0x79, 0x3F)       # el de los títulos de la PPT del equipo
GRIS = RGBColor(0x59, 0x59, 0x59)
GRIS_CLARO = RGBColor(0x8A, 0x8A, 0x8A)
NEGRO = RGBColor(0x1A, 0x1A, 0x1A)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
VERDE_JUMBO = RGBColor(0x4E, 0xA7, 0x2E)
ROJO_METRO = RGBColor(0xD6, 0x28, 0x28)
COLOR_CADENA = {"jumbo": VERDE_JUMBO, "metro": ROJO_METRO}
FUENTE = "Montserrat"
POR_LAMINA = 3


def _legales() -> dict:
    return yaml.safe_load((config.CONFIG / "tarjeta_legales.yaml").read_text(encoding="utf-8")) or {}


def _fuente(r, pt, negrita=False, color=NEGRO):
    r.font.name = FUENTE
    r.font.size = Pt(pt)
    r.font.bold = negrita
    r.font.color.rgb = color


def _txt(s, x, y, w, h, texto, pt=14, negrita=False, color=NEGRO, alinea=PP_ALIGN.LEFT, ancla=MSO_ANCHOR.TOP, espacio=0, interlineado=None):
    caja = _texto(s, x, y, w, h, texto, pt=pt, color=color, negrita=negrita, alinea=alinea, ancla=ancla, interlineado=interlineado)
    for p in caja.text_frame.paragraphs:
        p.space_after = Pt(espacio)
        for r in p.runs:
            r.font.name = FUENTE
    return caja


def _lamina(prs, fondo: str, anio: int | None = None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(str(FONDOS / fondo), 0, 0, Inches(ANCHO), Inches(ALTO))
    # el año va como texto (el fondo ya no lo trae pintado), con la misma letra espaciada de la PPT del equipo
    if anio:
        caja = _txt(s, 0.2, 7.18, 1.0, 0.24, " ".join(str(anio)), pt=8.5, color=GRIS_CLARO, negrita=True)
        for r in caja.text_frame.paragraphs[0].runs:
            r._r.get_or_add_rPr().set("spc", "200")
    return s


def _png_a(png: bytes, escala: float) -> bytes:
    with Image.open(io.BytesIO(png)) as im:
        im = im.convert("RGB")
        im = im.resize((max(1, int(im.width * escala)), max(1, int(im.height * escala))), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)     # los bocetos llevan fotos: en JPEG pesan una cuarta parte y se leen igual
        return b.getvalue()


def _notas_de(p: dict) -> str:
    c = p.get("copy") or {}
    partes = []
    for campo in IA.campos_de(p["tipo"]):
        if c.get(campo["clave"]):
            partes.append(f"{campo['etiqueta']}: {c[campo['clave']]}")
    alts = p.get("alternativas") or []
    if len(alts) > 1:
        for i, a in enumerate(alts):
            if i != p.get("slot", 0):
                partes.append(f"Otra opción ({i + 1}): " + " | ".join(f"{k}: {v}" for k, v in a["copy"].items() if v))
    if p.get("avisos"):
        partes.append("Revisar: " + " ".join(p["avisos"]))
    return "\n".join(partes)


# ---------------------------------------------------------------------------- láminas
def _portada(prs, anio, linea1, linea2, campana):
    s = _lamina(prs, "fondo-portada.png", anio)
    m = re.match(r"^(OFERTAS(?: FDS)?)\s+(.+)$", linea1)
    lineas = [(m.group(1), {"pt": 40, "negrita": True, "color": NARANJA}), (m.group(2), {"pt": 40, "negrita": True, "color": NARANJA})] if m else [(linea1, {"pt": 40, "negrita": True, "color": NARANJA})]
    if linea2:
        lineas.append((linea2, {"pt": 20, "negrita": True, "color": NEGRO}))
    _txt(s, 0.44, 2.35, 6.2, 2.8, lineas, alinea=PP_ALIGN.CENTER, ancla=MSO_ANCHOR.MIDDLE)
    if campana:
        _txt(s, 0.44, 5.3, 6.2, 0.5, campana, pt=14, color=GRIS, alinea=PP_ALIGN.CENTER)
    return s


def _legal(prs, anio, cadena, texto):
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.6, 8, 0.7, f"LEGAL {cadena.capitalize()}", pt=24, negrita=True, color=COLOR_CADENA[cadena])
    pt = _tamano([texto], 12.2, 4.6, 14, 8, 1.3)
    _txt(s, 0.55, 1.6, 12.2, 4.8, texto, pt=pt, color=NEGRO, interlineado=1.25)


def _divisor(prs, anio, cadena, n, logo):
    s = _lamina(prs, "fondo-interno.jpg", anio)
    if logo:
        s.shapes.add_picture(str(logo), Inches(5.67), Inches(1.5), Inches(2.0), Inches(2.0))
    _txt(s, 0.5, 3.75, ANCHO - 1.0, 0.9, f"OFERTAS {cadena.upper()}", pt=34, negrita=True, color=COLOR_CADENA[cadena], alinea=PP_ALIGN.CENTER)
    _txt(s, 0.5, 4.7, ANCHO - 1.0, 0.5, f"{n} dinámica{'s' if n != 1 else ''}", pt=16, color=GRIS, alinea=PP_ALIGN.CENTER)


def _fila_imagenes(prs, anio, titulo, subtitulo, color, elementos, formato):
    """Una lámina con hasta tres piezas: título arriba, las imágenes en fila y bajo cada una su referencia."""
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.42, 9, 0.6, titulo, pt=24, negrita=True, color=color)
    _txt(s, 0.5, 0.95, 9, 0.4, subtitulo, pt=13, negrita=True, color=NARANJA)
    if formato == "historia":
        h, w, y = 5.35, 5.35 * 9 / 16, 1.45
    else:
        h = w = 3.85
        y = 1.95
    gap = 0.45
    total = len(elementos) * w + (len(elementos) - 1) * gap
    x0 = (ANCHO - total) / 2
    for i, (png, pie, nota) in enumerate(elementos):
        x = x0 + i * (w + gap)
        _forma(s, x - 0.04, y - 0.04, w + 0.08, h + 0.08, BLANCO, borde=RGBColor(0xC8, 0xC8, 0xC8), redondeo=0.0, grosor=0.75)
        s.shapes.add_picture(io.BytesIO(png), Inches(x), Inches(y), Inches(w), Inches(h))
        _txt(s, x, y + h + 0.1, w, 0.3, pie, pt=9, color=GRIS_CLARO, alinea=PP_ALIGN.CENTER)
    _nota(s, "\n\n".join(n for _, _, n in elementos if n))
    return s


def _portada_campana(prs, anio, p, png_h, png_p):
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.42, 9, 0.6, "PORTADA", pt=24, negrita=True, color=NARANJA)
    h = 5.35
    wh = h * 9 / 16
    wp = 4.9
    x0 = (ANCHO - (wh + wp + 0.6)) / 2
    for png, x, w, hh, y, et in ((png_h, x0, wh, h, 1.45, "Historia 1080x1920"), (png_p, x0 + wh + 0.6, wp, wp, 1.45, "Post 1080x1080")):
        _forma(s, x - 0.04, y - 0.04, w + 0.08, hh + 0.08, BLANCO, borde=RGBColor(0xC8, 0xC8, 0xC8), redondeo=0.0, grosor=0.75)
        s.shapes.add_picture(io.BytesIO(png), Inches(x), Inches(y), Inches(w), Inches(hh))
        _txt(s, x, y + hh + 0.1, w, 0.3, et, pt=9, color=GRIS_CLARO, alinea=PP_ALIGN.CENTER)
    _nota(s, _notas_de(p))


def _lamina_textos(prs, anio, bloques: list[tuple[str, list[str], int]], nota: str):
    """bloques: [(título, [textos], límite)]. Cada texto en su caja, con (caracteres/límite)."""
    s = _lamina(prs, "fondo-interno.jpg", anio)
    alto_disp = 5.55
    total = sum(len(t) for _, t, _ in bloques)
    cab = 0.5 * len(bloques)
    alto = min(0.95, (alto_disp - cab - 0.12 * total) / max(total, 1))
    y = 0.55
    for titulo, textos, lim in bloques:
        _txt(s, 0.6, y, 12, 0.4, titulo, pt=14, negrita=True, color=GRIS)
        y += 0.5
        for t in textos:
            _forma(s, 0.6, y, ANCHO - 1.2, alto, BLANCO, borde=RGBColor(0xD0, 0xD0, 0xD0), redondeo=0.06)
            pt = _tamano([t or " "], ANCHO - 2.9, alto - 0.12, 16, 9, 1.2)
            _txt(s, 0.8, y, ANCHO - 2.9, alto, t or "—", pt=pt, color=NEGRO, ancla=MSO_ANCHOR.MIDDLE)
            n = len(t or "")
            _txt(s, ANCHO - 1.95, y, 1.2, alto, f"{n}/{lim}", pt=10, negrita=True, color=ROJO_METRO if n > lim else GRIS_CLARO, alinea=PP_ALIGN.RIGHT, ancla=MSO_ANCHOR.MIDDLE)
            y += alto + 0.12
        y += 0.1
    _nota(s, nota)


def _lamina_referencias(prs, anio, refs):
    """Los archivos que se adjuntaron al plan como guía o material extra, con miniatura de las imágenes."""
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.32, 9, 0.6, "MATERIAL DE REFERENCIA", pt=24, negrita=True, color=NARANJA)
    nombres = {"texto": "Documento", "imagen": "Imagen", "archivo": "Archivo"}
    y = 1.4
    for r in refs[:12]:
        _forma(s, 0.6, y, 6.6, 0.4, BLANCO, borde=RGBColor(0xD0, 0xD0, 0xD0), redondeo=0.12)
        _txt(s, 0.75, y, 4.6, 0.4, r["nombre"][:56], pt=10.5, ancla=MSO_ANCHOR.MIDDLE)
        _txt(s, 5.3, y, 1.8, 0.4, f"{nombres.get(r['tipo'], 'Archivo')} · {r['kb']} KB", pt=9, color=GRIS_CLARO, alinea=PP_ALIGN.RIGHT, ancla=MSO_ANCHOR.MIDDLE)
        y += 0.46
    for i, r in enumerate([r for r in refs if r.get("imagen")][:6]):
        cx, cy = 7.7 + (i % 2) * 2.65, 1.4 + (i // 2) * 1.85
        _forma(s, cx, cy, 2.5, 1.65, BLANCO, borde=RGBColor(0xD0, 0xD0, 0xD0), redondeo=0.04)
        _imagen(s, r["imagen"], cx + 0.05, cy + 0.05, 2.4, 1.55)


def _gracias(prs, anio):
    s = _lamina(prs, "fondo-portada.png", anio)
    _txt(s, 0.44, 2.9, 6.2, 1.4, "GRACIAS", pt=40, negrita=True, color=NARANJA, alinea=PP_ALIGN.CENTER, ancla=MSO_ANCHOR.MIDDLE)


# ---------------------------------------------------------------------------- armado
def construir(plan: dict, piezas: list[dict]) -> bytes:
    """plan: {nombre, campana, aprobado, referencias, capturas (carpeta con las capturas), generaciones, formatos}.
    piezas: [{tipo, hoja, dinamicas, copy, alternativas, slot, avisos}] en el orden del plan."""
    formatos = plan.get("formatos") or ["historia", "post"]
    capturas = Path(plan.get("capturas") or "")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
    dinamicas = [p for p in piezas if p["tipo"] == "tarjeta"]
    filas = [p["dinamicas"][0][0] for p in dinamicas]
    comun = PT.vigencia_comun(filas)
    anio = (comun or {}).get("anio") or time.localtime().tm_year
    linea1, linea2 = PT.titulo_portada(filas)
    _portada(prs, anio, linea1, linea2, plan.get("campana", ""))
    cadenas = [c for c in PT.CADENAS if any(f.get("cadena") == c for f in filas)]
    legales = _legales()
    for c in cadenas:
        if legales.get(c):
            _legal(prs, anio, c, legales[c])

    # los bocetos se dibujan en paralelo: son muchos y cada uno tarda un poco
    def dibujar(p):
        copy = p.get("copy") or IA.vacio(p["tipo"])
        f = p["dinamicas"][0][0]
        out = {}
        for fm in formatos:
            if p["tipo"] == "tarjeta_portada":
                png = WT.portada_png(fm, copy, f.get("cadenas", []))
            else:
                cap = capturas / f["captura"] if f.get("captura") else None
                png = WT.dinamica_png(fm, copy, f, f.get("cadena", "jumbo"), cap if cap and cap.exists() else None)
            out[fm] = _png_a(png, 0.6)
        return out
    visibles = [p for p in piezas if p["tipo"] in ("tarjeta", "tarjeta_portada")]
    with ThreadPoolExecutor(max_workers=4) as ex:
        imagenes = dict(zip((id(p) for p in visibles), ex.map(dibujar, visibles)))

    portada = next((p for p in piezas if p["tipo"] == "tarjeta_portada"), None)
    if portada and portada.get("copy") and {"historia", "post"} <= set(formatos):
        im = imagenes[id(portada)]
        _portada_campana(prs, anio, portada, im["historia"], im["post"])
    for c in cadenas:
        grupo = [p for p in dinamicas if p["dinamicas"][0][0].get("cadena") == c]
        logo = WT.LOGOS / f"logo-{c}.png"
        _divisor(prs, anio, c, len(grupo), logo if logo.exists() else None)
        for fm, sub in (("historia", "Historias · 1080x1920"), ("post", "Posts · 1080x1080")):
            if fm not in formatos:
                continue
            for i in range(0, len(grupo), POR_LAMINA):
                trozo = grupo[i:i + POR_LAMINA]
                _fila_imagenes(prs, anio, f"OFERTAS {c.upper()}", sub if len(grupo) <= POR_LAMINA else f"{sub} · {i // POR_LAMINA + 1} de {-(-len(grupo) // POR_LAMINA)}",
                               COLOR_CADENA[c], [(imagenes[id(p)][fm], p["dinamicas"][0][0].get("nomenclatura", ""), _notas_de(p)) for p in trozo], fm)
    textos = next((p for p in piezas if p["tipo"] == "tarjeta_textos"), None)
    if textos and textos.get("copy"):
        cp = textos["copy"]
        lim = PT.LIMITES_TEXTOS
        _lamina_textos(prs, anio, [("TEXTO PRINCIPAL MÁX 125 CARACTERES", [cp.get("principal_1", ""), cp.get("principal_2", "")], lim["principal"])], _notas_de(textos))
        _lamina_textos(prs, anio, [("3 TÍTULOS MÁX 40 CARACTERES", [cp.get(f"titulo_{i}", "") for i in (1, 2, 3)], lim["titulo"]),
                                   ("5 DESCRIPCIONES MÁX 90 CARACTERES", [cp.get(f"desc_{i}", "") for i in (1, 2, 3, 4, 5)], lim["desc"])], "")
    if plan.get("referencias"):
        _lamina_referencias(prs, anio, plan["referencias"])
    _gracias(prs, anio)
    prs.core_properties.title = f"Tarjeta Cencosud · {plan['nombre']}"
    prs.core_properties.author = "Ogilvy · Plataforma de PPT de Tarjeta Cencosud"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def nombre_descarga(nombre: str) -> str:
    base = re.sub(r"^\s*tarjeta\s*[·\-]\s*", "", nombre, flags=re.I)      # el plan se llama «Tarjeta · Jumbo y Metro · ...»
    base = re.sub(r"\s*[·|]\s*", " - ", base)
    base = re.sub(r"[^\w\- ]+", "", base, flags=re.U)
    base = re.sub(r"\s+", " ", base).strip() or "ofertas"
    return f"CENCOSUD - TARJETA - {base[:70]}.pptx"
