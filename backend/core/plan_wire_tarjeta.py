"""Bocetos de las piezas de Tarjeta Cencosud: la historia (1080x1920) y el post (1080x1080).

No son el diseño: muestran dónde va cada texto con la estructura de las piezas reales (círculo con el porcentaje, la pastilla
«Pagando con tu Tarjeta Cencosud», «En» y el logo de la cadena, la foto o la captura de la oferta, la descripción, el
«¡Combínalos como quieras!», la vigencia y el pie legal). Los elementos fijos de la marca van en color; lo demás, en grises.
Se dibuja con el mismo lienzo que los bocetos de Jumbo."""
from __future__ import annotations
import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from .. import config
from .plan_wire import C, Lienzo, S

NARANJA, AZUL, ROJO, AMBAR = "#E8731A", "#3B4B9B", "#D6383E", "#F0A02B"
LOGOS = config.FRONTEND / "assets" / "tc"
FORMATOS = {"historia": (540, 960), "post": (540, 540)}      # en unidades del lienzo; salen al doble (1080x1920 y 1080x1080)


@lru_cache(maxsize=8)
def _logo(cadena: str):
    f = LOGOS / f"logo-{cadena}.png"
    return Image.open(f).convert("RGBA") if f.exists() else None


@lru_cache(maxsize=1)
def _tarjeta():
    f = LOGOS / "logo-tarjeta-cencosud.png"
    return Image.open(f).convert("RGBA") if f.exists() else None


def _pegar(L: Lienzo, im, x, y, w, h):
    """Pega una imagen dentro de la caja (x, y, w, h), sin deformarla y centrada."""
    if im is None:
        return False
    esc = min(w * S / im.width, h * S / im.height)
    nw, nh = max(1, int(im.width * esc)), max(1, int(im.height * esc))
    r = im.convert("RGBA").resize((nw, nh), Image.LANCZOS)
    L.im.paste(r, (int(x * S + (w * S - nw) / 2), int(y * S + (h * S - nh) / 2)), r)
    return True


def _degradado(L: Lienzo, x, y, w, h, c1: str, c2: str, r=8):
    """Una caja redondeada con degradado de izquierda a derecha."""
    g = Image.new("RGB", (int(w * S), int(h * S)))
    d = ImageDraw.Draw(g)
    a, b = Image.new("RGB", (1, 1), c1).getpixel((0, 0)), Image.new("RGB", (1, 1), c2).getpixel((0, 0))
    for i in range(g.width):
        t = i / max(1, g.width - 1)
        d.line([(i, 0), (i, g.height)], fill=tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3)))
    m = Image.new("L", g.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, g.width - 1, g.height - 1], radius=int(r * S), fill=255)
    L.im.paste(g, (int(x * S), int(y * S)), m)


def _ajustar(L: Lienzo, texto: str, ancho: float, alto: float, maximo: int, minimo: int, peso=700, inter=1.22) -> int:
    """El tamaño de letra más grande con el que el texto cabe en la caja."""
    px = maximo
    while px > minimo and L.alto_texto(texto, px, peso, ancho, inter=inter) > alto:
        px -= 1
    return px


def _pastilla(L: Lienzo, x, y, w=216, h=58):
    """«Pagando con tu Tarjeta Cencosud»: la pastilla de la marca."""
    _degradado(L, x, y, w, h, ROJO, AMBAR, r=10)
    L.texto(x + 12, y + 9, "Pagando con tu\nTarjeta Cencosud", 14, 700, C["blanco"], ancho=w - 80, inter=1.15)
    L.rect(x + w - 62, y + 9, 52, h - 18, fill=C["blanco"], r=6)
    t = _tarjeta()
    if not _pegar(L, t, x + w - 60, y + 11, 48, h - 22):
        L.texto(x + w - 60, y + h / 2 - 6, "TC", 11, 800, AZUL, ancho=48, align="center")


def _en_logo(L: Lienzo, x, y, cadenas: list[str], tam=78, color=C["texto"]):
    """«En» y el logo de la cadena (o de las cadenas, en la portada)."""
    L.texto(x, y + tam / 2 - 24, "En", 40, 800, color, ancho=60)
    xx = x + 52
    for c in cadenas:
        if not _pegar(L, _logo(c), xx, y, tam, tam):
            L.circulo(xx + tam / 2, y + tam / 2, tam / 2, fill=C["caja"], line=C["linea"])
            L.texto(xx, y + tam / 2 - 7, c.upper(), 12, 800, C["suave"], ancho=tam, align="center")
        xx += tam + 6


def _circulo_porcentaje(L: Lienzo, cx, cy, r, porcentaje: str, hasta=False, texto=C["texto"]):
    L.circulo(cx, cy, r, fill=NARANJA)
    m = re.fullmatch(r"\s*(\d+)\s*%\s*", porcentaje or "")
    if m:
        num = m.group(1)
        px = int(r * 1.05) if len(num) <= 2 else int(r * 0.8)
        w = L.ancho_texto(num, px, 800)
        L.texto(cx - w / 2 - r * 0.05, cy - px * 0.62, num, px, 800, C["blanco"], ancho=w + 4)
        L.texto(cx + r + 8, cy - r * 0.78, "%", int(r * 0.72), 800, texto, ancho=r)
        L.texto(cx + r + 6, cy + r * 0.05, "DTO.", int(r * 0.3), 800, texto, ancho=r)
        if hasta:
            L.texto(cx - r * 0.7, cy - r - r * 0.34, "HASTA", int(r * 0.34), 800, texto, ancho=r * 1.5)
    else:
        t = (porcentaje or "").replace(" LLEVA", "\nLLEVA") if "PAGA" in (porcentaje or "") else (porcentaje or "")
        px = _ajustar(L, t, r * 1.5, r * 1.3, int(r * 0.5), 12, 800, 1.1)
        h = L.alto_texto(t, px, 800, r * 1.5, inter=1.1)
        L.texto(cx - r * 0.75, cy - h / 2, t, px, 800, C["blanco"], ancho=r * 1.5, align="center", inter=1.1)


def _captura(L: Lienzo, ruta, x, y, w, h, etiqueta="CAPTURA DE LA OFERTA"):
    L.rect(x, y, w, h, fill=C["blanco"], line=C["linea"], r=8, ancho=1.2)
    im = None
    if ruta:
        try:
            im = Image.open(ruta).convert("RGBA")
        except Exception:
            im = None
    if not _pegar(L, im, x + 6, y + 6, w - 12, h - 12):
        L.foto(x + 6, y + 6, w - 12, h - 12, "FOTO DE LA OFERTA", r=6)
    else:
        L.etiqueta(x + 8, y - 9, etiqueta, fill=C["oscuro"], px=9, peso=800)


def _con_fondo(L: Lienzo, fondo: bytes, desde: float):
    """El fondo que subió Creativo llena la caja entera, ajustado a su tamaño. Abajo va un degradado oscuro que deja leer el texto, como en las
    piezas diseñadas."""
    with Image.open(io.BytesIO(fondo)) as im:
        L.im.paste(ImageOps.fit(im.convert("RGB"), L.im.size, Image.LANCZOS, centering=(0.5, 0.35)), (0, 0))
    w, h = L.im.size
    y0 = int(h * desde)
    alfa = Image.linear_gradient("L").resize((w, h - y0)).point(lambda v: int(v * 0.82))
    L.im.paste(Image.new("RGB", (w, h - y0), (0, 0, 0)), (0, y0), alfa)
    # arriba, uno más suave: el «%», el «DTO.» y el «En» van en blanco y tienen que leerse aunque el fondo sea claro
    y1 = int(h * 0.34)
    arriba = Image.linear_gradient("L").rotate(180).resize((w, y1)).point(lambda v: int(v * 0.5))
    L.im.paste(Image.new("RGB", (w, y1), (0, 0, 0)), (0, 0), arriba)


def _pie(L: Lienzo, y, ancho, alto=34, px=14, oscuro=False):
    """DAVIbank, el legal fijo y el logo de Cencosud."""
    L.texto(26, y + 4, "DAVIbank", px, 800, C["blanco"] if oscuro else C["suave"], ancho=100)
    for i, ww in enumerate((1, .96, 1, .7)):
        L.rect(138, y + 3 + i * 7, (ancho - 138 - 118) * ww, 4, fill="#C9CED6" if oscuro else C["trazo"], r=2)
    L.rect(ancho - 98, y, 74, alto - 6, fill=AZUL, r=5)
    L.texto(ancho - 98, y + (alto - 6) / 2 - 8, "cencosud", 12, 800, C["blanco"], ancho=74, align="center")


def _comun(L: Lienzo, copy: dict, fila: dict, cadena: str, formato: str, captura, fondo: bytes | None = None):
    """Los elementos de una dinámica (historia o post); cambian las medidas. Con `fondo` (el de Creativo) el texto va en blanco sobre el degradado."""
    historia = formato == "historia"
    ancho = L.w
    texto = C["blanco"] if fondo else C["texto"]
    if fondo:
        _con_fondo(L, fondo, 0.55)
    if historia:
        if not fondo:
            L.rect(0, 640, ancho, 320, fill=C["caja"])
        _circulo_porcentaje(L, 118, 175, 74, copy.get("porcentaje", ""), texto=texto)
        _pastilla(L, 268, 126)
        _en_logo(L, 296, 196, [cadena], 84, texto)
        _captura(L, captura, 50, 300, ancho - 100, 320)
        desc_y, desc_h, pill_y, vig_y, pie_y = 656, 108, 776, 828, 898
    else:
        if not fondo:
            L.rect(0, 360, ancho, 180, fill=C["caja"])
        _circulo_porcentaje(L, 84, 84, 52, copy.get("porcentaje", ""), texto=texto)
        _pastilla(L, 268, 32, 232, 52)
        _en_logo(L, 330, 94, [cadena], 56, texto)
        _captura(L, captura, 40, 166, ancho - 80, 190)
        desc_y, desc_h, pill_y, vig_y, pie_y = 366, 68, 440, 474, 506
    # descripción
    d = (copy.get("descripcion") or "").strip()
    if d:
        px = _ajustar(L, d, ancho - 130, desc_h - 14, 26 if historia else 19, 11, 700)
        h = L.alto_texto(d, px, 700, ancho - 130, inter=1.22)
        L.texto(65, desc_y + (desc_h - h) / 2, d, px, 700, texto, ancho=ancho - 130, align="center", inter=1.22)
    else:
        L.rect(90, desc_y + desc_h / 2 - 6, ancho - 180, 12, fill=C["trazo"], r=6)
    comb = (copy.get("combinalos") or "").strip()
    if comb:
        w = min(ancho - 120, L.ancho_texto(comb, 16 if historia else 13, 700) + 44)
        L.rect((ancho - w) / 2, pill_y, w, 32 if historia else 26, fill=AZUL, r=16)
        L.texto((ancho - w) / 2, pill_y + (8 if historia else 5), comb, 16 if historia else 13, 700, C["blanco"], ancho=w, align="center", max_lineas=1)
    v = (copy.get("vigencia") or "").strip()
    L.texto(30, vig_y, v or "Válido del … al …", 18 if historia else 14, 800, texto if fondo else C["oscuro"], ancho=ancho - 60, align="center", max_lineas=1)
    _pie(L, pie_y, ancho, 34 if historia else 26, 14 if historia else 11, oscuro=bool(fondo))


def dinamica_img(formato: str, copy: dict, fila: dict, cadena: str, captura=None, fondo: bytes | None = None) -> Image.Image:
    """La caja de una dinámica como imagen, sin codificar: casi todo el tiempo de un boceto se iba en armar el PNG."""
    w, h = FORMATOS[formato]
    L = Lienzo(w, h, C["panel"])
    _comun(L, copy, fila, cadena, formato, captura, fondo)
    return L.im


def dinamica_png(formato: str, copy: dict, fila: dict, cadena: str, captura=None, fondo: bytes | None = None) -> bytes:
    return _png(dinamica_img(formato, copy, fila, cadena, captura, fondo))


def _png(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def a_jpeg(im: Image.Image, escala: float = 1.0, calidad: int = 88) -> bytes:
    """La imagen en JPEG, a esa escala: una caja con fondo en PNG pesa varios MB y tarda en armarse; en JPEG, una fracción."""
    if escala != 1.0:
        im = im.resize((max(1, int(im.width * escala)), max(1, int(im.height * escala))), Image.LANCZOS)
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=calidad)
    return b.getvalue()


def portada_png(formato: str, copy: dict, cadenas: list[str], fondo: bytes | None = None) -> bytes:
    return _png(portada_img(formato, copy, cadenas, fondo))


def portada_img(formato: str, copy: dict, cadenas: list[str], fondo: bytes | None = None) -> Image.Image:
    """La portada de la campaña: «Hasta 50% DTO.», la pastilla, «En» y las cadenas, una foto grande y la vigencia."""
    w, h = FORMATOS[formato]
    historia = formato == "historia"
    L = Lienzo(w, h, C["panel"])
    m = re.search(r"(\d+)", copy.get("hasta", "") or "")
    texto = f"{m.group(1)}%" if m else ""
    cads = [c for c in ("metro", "jumbo") if c in cadenas] or ["jumbo"]
    tinta = C["blanco"] if fondo else C["texto"]
    if fondo:
        _con_fondo(L, fondo, 0.6)
    if historia:
        if not fondo:
            L.rect(0, 700, w, 260, fill=C["caja"])
        _circulo_porcentaje(L, 140, 190, 84, texto, hasta=True, texto=tinta)
        _pastilla(L, 306, 120, 210)
        _en_logo(L, 300, 200, cads, 66, tinta)
        L.foto(40, 330, w - 80, 380, "FOTO DE PORTADA", r=8)
        vig_y, pie_y = 790, 898
    else:
        if not fondo:
            L.rect(0, 410, w, 130, fill=C["caja"])
        _circulo_porcentaje(L, 96, 98, 56, texto, hasta=True, texto=tinta)
        _pastilla(L, 272, 36, 232, 52)
        _en_logo(L, 300, 98, cads, 52, tinta)
        L.foto(34, 168, w - 68, 232, "FOTO DE PORTADA", r=8)
        vig_y, pie_y = 440, 506
    L.texto(30, vig_y, (copy.get("vigencia") or "Válido del … al …"), 20 if historia else 15, 800, tinta if fondo else C["oscuro"], ancho=w - 60, align="center", max_lineas=1)
    _pie(L, pie_y, w, 34 if historia else 26, 14 if historia else 11, oscuro=bool(fondo))
    return L.im


def miniatura_captura(datos: bytes, lado: int = 900) -> bytes | None:
    """La captura de la oferta, más liviana, para guardarla con el plan (los archivos de la generación se purgan con el tiempo)."""
    try:
        im = Image.open(io.BytesIO(datos)).convert("RGB")
        im.thumbnail((lado, lado))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        return b.getvalue()
    except Exception:
        return None
