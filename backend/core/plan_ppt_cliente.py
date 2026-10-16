"""La PPT para el cliente, armada con los PNG finales que sube el Equipo Creativo.

Es la misma estructura de la PPT del equipo (portada, legales, portada de la campaña, un separador por cadena, las historias y los posts, y
el cierre), pero cada lámina lleva el arte final de Creativo en vez del boceto: sin capturas, sin textos de apoyo y sin notas. Creativo decide
qué dinámicas entran, en qué orden, cuántas piezas van por lámina y si el historia y el post de cada dinámica van juntos o separados."""
from __future__ import annotations
import io
import time

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

from . import plan_tarjeta as PT, plan_wire_tarjeta as WT
from .plan_ppt import ALTO, ANCHO, _forma, _nota
from .plan_ppt_tarjeta import (BLANCO, COLOR_CADENA, GRIS, GRIS_CLARO, NARANJA, _divisor, _gracias, _lamina, _legal, _legales, _portada, _txt)

GAP = 0.45
MARCO = RGBColor(0xC8, 0xC8, 0xC8)


def _medidas(formato: str, n: int) -> tuple[float, float, float]:
    """(ancho, alto, y) de cada pieza cuando hay `n` en la lámina: lo más grande que cabe, centrado en el alto disponible."""
    disp = ANCHO - 1.0 - (n - 1) * GAP
    if formato == "historia":
        h = min(5.35, disp / n * 16 / 9)
        return h * 9 / 16, h, 1.45 + (5.35 - h) / 2
    s = min(5.0, disp / n)
    return s, s, 1.45 + (5.35 - s) / 2 - 0.05


def _poner(s, jpeg: bytes, x: float, y: float, w: float, h: float, marco: bool = False):
    if marco:
        _forma(s, x - 0.04, y - 0.04, w + 0.08, h + 0.08, BLANCO, borde=MARCO, redondeo=0.0, grosor=0.75)
    s.shapes.add_picture(io.BytesIO(jpeg), Inches(x), Inches(y), Inches(w), Inches(h))


def _lamina_piezas(prs, anio, titulo, subtitulo, color, piezas: list[tuple[bytes, str]], formato: str):
    """Una lámina con hasta cuatro piezas del mismo formato, en fila; debajo de cada una, su referencia si se pidió."""
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.42, 9, 0.6, titulo, pt=24, negrita=True, color=color)
    _txt(s, 0.5, 0.95, 9, 0.4, subtitulo, pt=13, negrita=True, color=NARANJA)
    w, h, y = _medidas(formato, len(piezas))
    x0 = (ANCHO - (len(piezas) * w + (len(piezas) - 1) * GAP)) / 2
    for i, (jpeg, pie) in enumerate(piezas):
        x = x0 + i * (w + GAP)
        _poner(s, jpeg, x, y, w, h)
        if pie:
            _txt(s, x - 0.3, y + h + 0.1, w + 0.6, 0.3, pie, pt=9, color=GRIS_CLARO, alinea=PP_ALIGN.CENTER)
    _nota(s, "")
    return s


def _lamina_dinamica(prs, anio, titulo, subtitulo, color, historia: bytes | None, post: bytes | None, pie: str):
    """La historia y el post de una misma dinámica, juntos en una lámina."""
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.42, 9, 0.6, titulo, pt=24, negrita=True, color=color)
    if subtitulo:
        _txt(s, 0.5, 0.95, 12, 0.4, subtitulo, pt=13, negrita=True, color=NARANJA)
    items = [(historia, *_medidas("historia", 1)[:2]), (post, 4.6, 4.6)]
    items = [(j, w, h) for j, w, h in items if j]
    total = sum(w for _, w, _ in items) + (len(items) - 1) * 0.7
    x = (ANCHO - total) / 2
    for jpeg, w, h in items:
        _poner(s, jpeg, x, 1.45 + (5.35 - h) / 2, w, h)
        x += w + 0.7
    if pie:
        _txt(s, 0.5, 6.95, ANCHO - 1.0, 0.3, pie, pt=9, color=GRIS_CLARO, alinea=PP_ALIGN.CENTER)
    _nota(s, "")


def _lamina_portada(prs, anio, historia: bytes | None, post: bytes | None):
    s = _lamina(prs, "fondo-interno.jpg", anio)
    _txt(s, 0.5, 0.42, 9, 0.6, "PORTADA", pt=24, negrita=True, color=NARANJA)
    items = [(historia, 5.35 * 9 / 16, 5.35), (post, 4.9, 4.9)]
    items = [(j, w, h) for j, w, h in items if j]
    total = sum(w for _, w, _ in items) + (len(items) - 1) * 0.6
    x = (ANCHO - total) / 2
    for jpeg, w, h in items:
        _poner(s, jpeg, x, 1.45 + (5.35 - h) / 2 if h < 5.35 else 1.45, w, h)
        x += w + 0.6
    _nota(s, "")


def construir(plan: dict, secciones: list[dict], portada: dict | None, armado: dict) -> bytes:
    """plan: {nombre, campana, filas (las dinámicas de la PPT, para la portada y los legales)}.
    secciones: [{cadena, piezas: [{titulo, nomenclatura, historia: jpeg|None, post: jpeg|None}]}], ya en el orden y con lo que entra.
    portada: {historia, post} de la pieza de portada de la campaña, o None. armado: las opciones de Creativo."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
    filas = plan.get("filas") or []
    comun = PT.vigencia_comun(filas)
    anio = (comun or {}).get("anio") or time.localtime().tm_year
    if armado.get("portada", True):
        linea1, linea2 = PT.titulo_portada(filas)
        _portada(prs, anio, linea1, linea2, plan.get("campana", ""))
    if armado.get("legales", True):
        legales = _legales()
        for sec in secciones:
            if legales.get(sec["cadena"]):
                _legal(prs, anio, sec["cadena"], legales[sec["cadena"]])
    if portada and armado.get("portada_campana", True) and (portada.get("historia") or portada.get("post")):
        _lamina_portada(prs, anio, portada.get("historia"), portada.get("post"))
    n = max(1, min(4, int(armado.get("por_lamina", 3))))
    pie = bool(armado.get("pie"))
    for sec in secciones:
        c = sec["cadena"]
        piezas = sec["piezas"]
        titulo, color = f"OFERTAS {c.upper()}", COLOR_CADENA.get(c, NARANJA)
        if armado.get("divisores", True):
            logo = WT.LOGOS / f"logo-{c}.png"
            _divisor(prs, anio, c, len(piezas), logo if logo.exists() else None)
        if armado.get("distribucion") == "por_dinamica":
            for p in piezas:
                _lamina_dinamica(prs, anio, titulo, "", color, p.get("historia"), p.get("post"), p["nomenclatura"] if pie else "")
            continue
        for fm, etiqueta in (("historia", "Historias"), ("post", "Posts")):
            grupo = [p for p in piezas if p.get(fm)]
            for i in range(0, len(grupo), n):
                trozo = grupo[i:i + n]
                sub = etiqueta if len(grupo) <= n else f"{etiqueta} · {i // n + 1} de {-(-len(grupo) // n)}"
                _lamina_piezas(prs, anio, titulo, sub, color, [(p[fm], p["nomenclatura"] if pie else "") for p in trozo], fm)
    if armado.get("gracias", True):
        _gracias(prs, anio)
    prs.core_properties.title = f"Tarjeta Cencosud · {plan['nombre']}"
    prs.core_properties.author = "Ogilvy · Equipo Creativo"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def nombre_descarga(nombre: str) -> str:
    from .plan_ppt_tarjeta import nombre_descarga as base
    return base(nombre).replace(".pptx", " - CLIENTE.pptx")
