"""El look que el Equipo Creativo le pone de fondo a la PPT de ofertas de Tarjeta.

Creativo sube el fondo diseñado (una o dos imágenes, un PDF o una PPT) y la plataforma lo deja detrás de todas las láminas de la PPT de
Cuentas: las dinámicas, los textos y los bocetos quedan adelante, como objetos editables. La primera imagen es el fondo de la portada y la
segunda el de las demás láminas; si solo hay una, sirve para todas."""
from __future__ import annotations
import io

import pymupdf
from PIL import Image, ImageOps

ANCHO_PX, ALTO_PX = 2560, 1440          # 16:9, como las láminas
MAX_ARCHIVO = 25 * 1024 * 1024
MAX_ARCHIVOS = 4
EXT_IMAGEN = (".png", ".jpg", ".jpeg", ".webp")


class ErrorLook(Exception):
    pass


def _jpeg(im: Image.Image) -> bytes:
    """A 16:9 llenando la lámina (recorta al centro lo que sobre) y en JPEG: un fondo de pantalla completa pesa poco así."""
    im = ImageOps.exif_transpose(im).convert("RGB")
    im = ImageOps.fit(im, (ANCHO_PX, ALTO_PX), Image.LANCZOS, centering=(0.5, 0.5))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=90)
    return b.getvalue()


def _de_imagen(contenido: bytes) -> list[bytes]:
    try:
        with Image.open(io.BytesIO(contenido)) as im:
            return [_jpeg(im)]
    except Exception:
        raise ErrorLook("No pude leer esa imagen. Sube un PNG o un JPG.")


def _de_pdf(contenido: bytes) -> list[bytes]:
    try:
        doc = pymupdf.open(stream=contenido, filetype="pdf")
    except Exception:
        raise ErrorLook("No pude abrir ese PDF.")
    out = []
    with doc:
        for pag in list(doc)[:2]:
            zoom = ANCHO_PX / max(pag.rect.width, 1)
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            out.append(_jpeg(Image.open(io.BytesIO(pix.tobytes("png")))))
    if not out:
        raise ErrorLook("Ese PDF no tiene páginas.")
    return out


def _fondo_de(contenedor, ancho: int, alto: int) -> bytes | None:
    """La imagen que hace de fondo en una lámina, un diseño o un patrón: la del fondo de la lámina o, si no, la imagen más grande
    que cubre casi toda la lámina."""
    from pptx.oxml.ns import qn
    bg = contenedor._element.find(".//" + qn("p:bg"))
    if bg is not None:
        blip = bg.find(".//" + qn("a:blip"))
        if blip is not None:
            parte = contenedor.part.related_part(blip.get(qn("r:embed")))
            return parte.blob
    mejor, area = None, 0
    for sh in contenedor.shapes:
        if sh.shape_type == 13:                     # imagen
            a = (sh.width or 0) * (sh.height or 0)
            if a > area and a >= 0.6 * ancho * alto:
                mejor, area = sh.image.blob, a
    return mejor


def _de_pptx(contenido: bytes) -> list[bytes]:
    from pptx import Presentation
    try:
        prs = Presentation(io.BytesIO(contenido))
    except Exception:
        raise ErrorLook("No pude abrir esa PPT.")
    out = []
    for sl in list(prs.slides)[:2]:
        blob = _fondo_de(sl, prs.slide_width, prs.slide_height) or _fondo_de(sl.slide_layout, prs.slide_width, prs.slide_height) \
            or _fondo_de(sl.slide_layout.slide_master, prs.slide_width, prs.slide_height)
        if blob:
            out.append(_de_imagen(blob)[0])
    if not out:
        raise ErrorLook("No encontré una imagen de fondo en esa PPT. Expórtala como imagen o PDF y súbela de nuevo.")
    return out


def procesar(archivos: list[tuple[str, bytes]]) -> dict[str, bytes]:
    """[(nombre, contenido)] -> {'portada': jpeg, 'interior': jpeg}. La primera imagen es la portada y la segunda, el interior."""
    if not archivos:
        raise ErrorLook("No llegó ningún archivo.")
    if len(archivos) > MAX_ARCHIVOS:
        raise ErrorLook(f"Sube hasta {MAX_ARCHIVOS} archivos: la portada y el interior bastan.")
    imagenes: list[bytes] = []
    for nombre, contenido in archivos:
        n = (nombre or "").lower()
        if len(contenido) > MAX_ARCHIVO:
            raise ErrorLook(f"«{nombre}» pesa más de 25 MB.")
        if n.endswith(".pdf") or contenido[:4] == b"%PDF":
            imagenes += _de_pdf(contenido)
        elif n.endswith(".pptx") or (contenido[:2] == b"PK" and n.endswith(".pptx")):
            imagenes += _de_pptx(contenido)
        elif n.endswith(EXT_IMAGEN) or contenido[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"RIFF"):
            imagenes += _de_imagen(contenido)
        else:
            raise ErrorLook(f"«{nombre}» no es una imagen, un PDF ni una PPT (.pptx).")
    return {"portada": imagenes[0], "interior": imagenes[1] if len(imagenes) > 1 else imagenes[0]}
