"""Wireframes de las piezas de Mi Promo (Puntos Cencosud): la guía para que las diseñadoras sepan qué va en cada lugar.

No son el diseño. Muestran la estructura de la pieza «Linkad» 1080x565 con los datos del Excel puestos donde van (la insignia con el
descuento, la píldora con los productos, las imágenes de los links sobre el podio, la vigencia y los legales), y los elementos fijos de la
marca (el encabezado, el sello, el botón, las tiendas de apps, los logos) en color; la persona y todo lo demás, en grises. Las imágenes
llevan el mismo número que tienen en la carpeta del .zip. Mismo lienzo y misma mano que los bocetos de Tarjeta y de Jumbo.

Si la persona sube KV, cada uno va de fondo en la pieza que le toca (las piezas y la portada llevan el podio con los productos; el cierre solo
lleva KV si se le asignó uno): se llena el lienzo con el KV (centrado, recortando lo que sobre) y todo lo demás se dibuja encima. Sin KV, el
fondo es el genérico de siempre. El KV tiene que ser un fondo limpio: si ya trae textos, descuento o podio, quedan duplicados con lo que se dibuja."""
from __future__ import annotations
import io
from PIL import Image, ImageDraw, ImageOps

from .plan_wire import C, Lienzo, S

MORADO, MORADO_PILDORA = "#873894", "#7B2F8E"
TURQUESA, NARANJA = "#19B5C5", "#FFAA00"
VERDE_JUMBO, AMARILLO_METRO, ROJO_METRO = "#43A047", "#FFD400", "#E2231A"
NEGRO_TIENDA = "#15171A"
ANCHO, ALTO = 540, 283            # lógico; sale al doble: 1080x566 (la pieza real es 1080x565)
MAX_EN_PORTADA = 28


# ---------------------------------------------------------------------------- KV
def fondo_kv(datos: bytes) -> Image.Image:
    """El KV listo para pegar de fondo: del tamaño exacto del lienzo, llenándolo (se recorta lo que sobre, centrado)."""
    with Image.open(io.BytesIO(datos)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
    return ImageOps.fit(im, (ANCHO * S, ALTO * S), Image.LANCZOS, centering=(0.5, 0.5))


def _fondo(L: Lienzo, kv: Image.Image | None):
    if kv is not None:
        L.im.paste(kv, (0, 0))


def _velo(L: Lienzo, kv: Image.Image | None, x, y, w, h, r=5, alfa=205):
    """Un velo blanco suave detrás de un texto que no tiene caja propia, para poder leerlo sobre el KV. Sin KV no hace nada."""
    if kv is None:
        return
    capa = Image.new("RGBA", L.im.size, (0, 0, 0, 0))
    ImageDraw.Draw(capa).rounded_rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], radius=r * S, fill=(255, 255, 255, alfa))
    L.im.paste(capa.convert("RGB"), (0, 0), capa.getchannel("A"))


def _persona(L: Lienzo, x, y, w, h, kv: Image.Image | None):
    """«PERSONA CON EL CELULAR»: el marcador gris de siempre. Sobre un KV queda translúcido (velo, marco y diagonales claros) para que el
    fondo se vea y aun así se sepa dónde va la persona."""
    if kv is None:
        L.foto(x, y, w, h, "PERSONA CON EL CELULAR", r=0, fill=C["panel"])
        return
    capa = Image.new("RGBA", L.im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    d.rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], fill=(255, 255, 255, 56), outline=(255, 255, 255, 235), width=S)
    for (x1, y1), (x2, y2) in (((x + 1, y + 1), (x + w - 2, y + h - 2)), ((x + w - 2, y + 1), (x + 1, y + h - 2))):
        d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=(255, 255, 255, 170), width=S)
    L.im.paste(capa.convert("RGB"), (0, 0), capa.getchannel("A"))
    etiqueta = "PERSONA CON EL CELULAR"
    tw = L.ancho_texto(etiqueta, 11, 700) + 16
    L.rect(x + (w - tw) / 2, y + h / 2 - 11, tw, 22, fill=C["claro"], r=4)
    L.texto(x + (w - tw) / 2, y + h / 2 - 7, etiqueta, 11, 700, C["suave"], ancho=tw, align="center")


# ---------------------------------------------------------------------------- piezas sueltas
def _pegar(L: Lienzo, datos: bytes | None, x, y, w, h) -> bool:
    if not datos:
        return False
    try:
        with Image.open(io.BytesIO(datos)) as im:
            im = im.convert("RGBA")
    except Exception:
        return False
    esc = min(w * S / im.width, h * S / im.height)
    nw, nh = max(1, int(im.width * esc)), max(1, int(im.height * esc))
    r = im.resize((nw, nh), Image.LANCZOS)
    L.im.paste(r, (int(x * S + (w * S - nw) / 2), int(y * S + (h * S - nh) / 2)), r)
    return True


def _elipse(L: Lienzo, x0, y0, x1, y1, fill):
    L.d.ellipse([x0 * S, y0 * S, x1 * S, y1 * S], fill=fill)


def _numero(L: Lienzo, x, y, n: int):
    L.circulo(x, y, 6, fill=C["oscuro"])
    L.texto(x - 6, y - 4.3, str(n), 7, 800, C["blanco"], ancho=12, align="center")


def _ajustar(L: Lienzo, texto: str, ancho: float, alto: float, maximo: float, minimo: float, peso=700, inter=1.15) -> float:
    px = maximo
    while px > minimo and L.alto_texto(texto, px, peso, ancho, inter=inter) > alto:
        px -= 0.5
    return px


def _encabezado(L: Lienzo, x=22, y=20, kv: Image.Image | None = None):
    """«TUS CUPONES TE ESTÁN ESPERANDO. ACTÍVALOS EN LA APP [Mi promo] de Puntos Cencosud.»: fijo en todas las piezas."""
    _velo(L, kv, x - 8, y - 6, max(L.ancho_texto("TUS CUPONES TE ESTÁN ESPERANDO.", 14, 700), L.ancho_texto("ACTÍVALOS EN LA APP", 14, 700) + 7 + 62) + 16, 62)
    L.texto(x, y, "TUS CUPONES TE ESTÁN ESPERANDO.", 14, 700, MORADO, ancho=340)
    L.texto(x, y + 21, "ACTÍVALOS EN LA APP", 14, 700, MORADO, ancho=340)
    xl = x + L.ancho_texto("ACTÍVALOS EN LA APP", 14, 700) + 7
    L.rect(xl, y + 18, 62, 22, fill=TURQUESA, r=5)
    L.texto(xl, y + 22, "Mi promo", 11, 800, C["blanco"], ancho=62, align="center")
    L.texto(xl, y + 42, "de Puntos Cencosud.", 6, 700, MORADO, ancho=80)


def _exclusivo(L: Lienzo, x, y, kv: Image.Image | None = None):
    _velo(L, kv, x - 4, y - 8, 66, 15, r=4)
    L.texto(x, y - 5, "Exclusivo en", 8, 700, MORADO, ancho=60)
    L.circulo(x + 78, y, 13, fill=VERDE_JUMBO, line=C["blanco"], ancho=1.5)
    L.texto(x + 65, y - 3.2, "JUMBO", 5.2, 800, C["blanco"], ancho=26, align="center")
    L.circulo(x + 110, y, 13, fill=AMARILLO_METRO, line=C["blanco"], ancho=1.5)
    L.texto(x + 97, y - 3.6, "Metro", 5.8, 800, ROJO_METRO, ancho=26, align="center")


def _tiendas(L: Lienzo, x, y, w=40):
    for i, t in enumerate(("Google Play", "App Store")):
        xx = x + i * (w + 4)
        L.rect(xx, y, w, 13, fill=NEGRO_TIENDA, r=3)
        L.texto(xx, y + 3.2, t, 5.5, 700, C["blanco"], ancho=w, align="center")


def _logo_puntos(L: Lienzo, cx, cy, r=15):
    L.circulo(cx, cy, r, fill=MORADO, line=C["blanco"], ancho=1.5)
    L.texto(cx - r, cy - 3.4, "puntos", 5.8, 800, C["blanco"], ancho=2 * r, align="center")


def _podio(L: Lienzo, x0, x1, y):
    """El podio simplificado: superficie, banda y las dos líneas de luz. Las imágenes se paran sobre la superficie."""
    L.rect(x0, y + 8, x1 - x0, 32, fill=C["oscuro"], r=7)
    _elipse(L, x0, y, x1, y + 20, "#30343B")
    for yy in (y + 24, y + 33):
        L.linea(x0 + 8, yy, x1 - 8, yy, TURQUESA, 1.4)
    L.texto(x0, y + 26.5, "PODIO", 5.5, 700, "#9AA0AA", ancho=x1 - x0, align="center")


def _insignia(L: Lienzo, x, y, d):
    """La insignia naranja: «HASTA 40% DTO.». Si el Excel no trae porcentaje, queda marcada para que no se invente."""
    L.rect(x, y, 86, 44, fill=NARANJA, r=7)
    if not d.porcentaje:
        L.texto(x, y + 11, "SIN % EN LA\nDESCRIPCIÓN", 8, 800, C["blanco"], ancho=86, align="center", inter=1.2)
        return
    if d.hasta:
        L.texto(x + 8, y + 3.5, "HASTA", 7.5, 700, C["blanco"], ancho=40)
    px = 34 if len(d.porcentaje) <= 2 else 26
    w = L.ancho_texto(d.porcentaje, px, 800)
    L.texto(x + 6, y + 7, d.porcentaje, px, 800, C["blanco"], ancho=w + 6)
    xp = x + 6 + w + 3
    L.texto(xp, y + 8, "%", 16, 800, C["blanco"], ancho=20)
    L.texto(xp, y + 28, "DTO.", 8, 800, C["blanco"], ancho=26)


def _pildora(L: Lienzo, x, y, d):
    """La píldora morada con «En Suavizante Downy, Top Terra...»."""
    L.rect(x, y, 116, 38, fill=MORADO_PILDORA, r=7)
    t = "En " + d.productos if d.productos else d.descripcion
    px = _ajustar(L, t, 104, 32, 10, 4.5, 800, 1.1)
    h = min(L.alto_texto(t, px, 800, 104, inter=1.1), 32)
    L.texto(x + 6, y + 19 - h / 2, t, px, 800, C["blanco"], ancho=104, align="center", inter=1.1, max_lineas=4)


def _imagenes(L: Lienzo, imagenes: list[bytes | None], x0, x1, y_base):
    """Las imágenes de los links, paradas sobre el podio y numeradas como en la carpeta del .zip."""
    n = len(imagenes)
    if not n:
        L.foto(x0 + 20, y_base - 46, x1 - x0 - 40, 46, "SIN IMÁGENES EN EL EXCEL", r=4)
        return
    t = min(42, (x1 - x0) / n - 3)
    total = n * t + (n - 1) * 3
    xx = x0 + ((x1 - x0) - total) / 2
    for i, datos in enumerate(imagenes, 1):
        L.rect(xx, y_base - t * 0.9, t, t * 0.9, fill=C["blanco"], line=C["linea"], r=3)
        if not _pegar(L, datos, xx + 1.5, y_base - t * 0.9 + 1.5, t - 3, t * 0.9 - 3):
            L.texto(xx, y_base - t * 0.45 - 4, "no se\npudo", 5.5, 700, "#B03A3A", ancho=t, align="center", inter=1.1)
        _numero(L, xx + 5, y_base - t * 0.9 + 5, i)
        xx += t + 3


def pieza(d, imagenes: list[bytes | None], kv: Image.Image | None = None) -> Image.Image:
    """Wireframe del Linkad 1080x565 de una dinámica. `imagenes`: una por link, en el orden del Excel (None si no se pudo descargar).
    `kv`: el fondo preparado con `fondo_kv` (None = el fondo genérico)."""
    L = Lienzo(ANCHO, ALTO, fondo=C["pagina"])
    _fondo(L, kv)
    _persona(L, 364, 52, 176, 231, kv)
    _exclusivo(L, 388, 28, kv)
    _encabezado(L, kv=kv)
    _insignia(L, 30, 92, d)
    L.etiqueta(30, 83, "DESCUENTO", px=5, peso=800)
    _pildora(L, 126, 92, d)
    L.etiqueta(126, 83, "PRODUCTOS", px=5, peso=800)
    _podio(L, 38, 222, 176)
    _imagenes(L, imagenes, 46, 214, 188)
    L.etiqueta(46, 136, f"IMÁGENES DE LOS LINKS ({len(imagenes)})", px=5, peso=800)
    # sello fijo + botón + tiendas
    L.circulo(296, 128, 30, fill=MORADO)
    L.texto(266, 120, "SELLO", 9, 800, C["blanco"], ancho=60, align="center")
    L.texto(266, 132, "Top Ahorro o\nMás Redimidos", 5.5, 600, "#E7D5EC", ancho=60, align="center", inter=1.1)
    L.rect(244, 162, 104, 17, fill=TURQUESA, r=6)
    L.texto(244, 166, "¡ACTIVA TUS CUPONES!", 7.5, 800, C["blanco"], ancho=104, align="center")
    _tiendas(L, 256, 184)
    # vigencia y legales
    vig = d.vigencia or "Falta la vigencia en el Excel"
    w = min(300, L.ancho_texto(vig, 10.5, 700) + 26)
    _velo(L, kv, 86, 229, w, 20, r=8, alfa=225)
    L.rect(86, 229, w, 20, fill=None, line=MORADO, r=8, ancho=1)
    L.texto(86, 234, vig, 10.5, 700, MORADO, ancho=w, align="center")
    L.etiqueta(86, 216, "VIGENCIA", px=5, peso=800)
    legal = d.legales or "Faltan los legales en el Excel."
    px = _ajustar(L, legal, 345, 22, 5.5, 3.0, 600, 1.12)
    _velo(L, kv, 8, 255, 353, 27, r=4, alfa=225)
    L.texto(12, 259, legal, px, 600, MORADO, ancho=345, align="center", inter=1.12)
    L.etiqueta(12, 245, "LEGALES", px=5, peso=800)
    _logo_puntos(L, 400, 258)
    return L.im


def portada(imagenes: list[bytes | None], total: int, kv: Image.Image | None = None) -> Image.Image:
    """Wireframe de la portada: la persona con el celular y el podio con los productos de TODOS los links. `kv`: igual que en `pieza`."""
    L = Lienzo(ANCHO, ALTO, fondo=C["pagina"])
    _fondo(L, kv)
    _persona(L, 0, 0, 196, 283, kv)
    L.rect(236, 18, 74, 26, fill=TURQUESA, r=6)
    L.texto(236, 23, "Mi promo", 13, 800, C["blanco"], ancho=74, align="center")
    _velo(L, kv, 233, 45, 92, 14, r=4)
    L.texto(236, 47, "de Puntos Cencosud.", 7, 700, MORADO, ancho=120)
    _exclusivo(L, 372, 28, kv)
    # podio grande + collage
    x0, x1 = 206, 520
    _podio(L, x0, x1, 178)
    muestra = imagenes[:MAX_EN_PORTADA]
    n = len(muestra)
    filas = 1 if n <= 8 else 2 if n <= 16 else 3 if n <= 24 else 4
    por_fila = -(-n // filas) if n else 1
    t = min(46, (x1 - x0 - 26) / max(por_fila, 1) - 3, 160 / filas - 3)
    alto_f = t * 0.9 + 3
    y_base = 190
    i = 0
    for f in range(filas):
        en_fila = min(por_fila, n - i)
        if en_fila <= 0:
            break
        total_w = en_fila * t + (en_fila - 1) * 3
        xx = x0 + ((x1 - x0) - total_w) / 2
        yy = y_base - alto_f * (filas - f)
        for _ in range(en_fila):
            L.rect(xx, yy, t, t * 0.9, fill=C["blanco"], line=C["linea"], r=3)
            _pegar(L, muestra[i], xx + 1.5, yy + 1.5, t - 3, t * 0.9 - 3)
            xx += t + 3
            i += 1
    L.etiqueta(x0, 58, f"PRODUCTOS DE TODOS LOS LINKS ({total})" + (f" · aquí se ven {n}" if total > n else ""), px=5.5, peso=800)
    _velo(L, kv, 220, 227, 208, 47, r=5)
    _velo(L, kv, 464, 237, 46, 32, r=5)
    L.texto(226, 232, "TIENES NUEVOS\nCUPONES PARA ACTIVAR\nCONÓCELOS AHORA", 11, 800, MORADO, ancho=240, inter=1.1)
    L.texto(470, 236, "››", 30, 800, MORADO, ancho=40)
    return L.im


def cierre(kv: Image.Image | None = None) -> Image.Image:
    """Wireframe del cierre: «Encuentra estos y más cupones en la app», con las tiendas. Sin KV, el fondo turquesa de siempre."""
    L = Lienzo(ANCHO, ALTO, fondo=TURQUESA)
    _fondo(L, kv)
    L.circulo(270, 141, 112, fill=C["blanco"])
    L.texto(150, 62, "ENCUENTRA ESTOS\nY MÁS CUPONES\nEN LA APP", 15, 800, MORADO, ancho=240, align="center", inter=1.1)
    L.rect(228, 118, 84, 28, fill=TURQUESA, r=7)
    L.texto(228, 124, "Mi promo", 14, 800, C["blanco"], ancho=84, align="center")
    L.texto(200, 148, "de Puntos Cencosud.", 7, 700, MORADO, ancho=140, align="center")
    L.texto(150, 170, "DESCÁRGALA", 13, 800, MORADO, ancho=240, align="center")
    _tiendas(L, 222, 192, w=46)
    return L.im


def a_jpeg(im: Image.Image, calidad: int = 90) -> bytes:
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=calidad, optimize=True)
    return b.getvalue()
