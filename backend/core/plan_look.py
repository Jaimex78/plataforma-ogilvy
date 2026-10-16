"""El look que el Equipo Creativo le pone a las cajas de la PPT de ofertas de Tarjeta: el fondo de cada historia y de cada post.

Creativo sube una imagen (PNG o JPG) y la plataforma la acomoda al tamaño de la caja: 1080x1920 para la historia y 1080x1080 para el post.
Los elementos de la dinámica (el círculo con el porcentaje, la pastilla, el logo, la captura, el texto y el pie) van adelante. Un mismo fondo
sirve para todas las dinámicas, y cualquiera puede tener el suyo."""
from __future__ import annotations
import io

from PIL import Image, ImageOps

FORMATOS = {"historia": (1080, 1920), "post": (1080, 1080)}
MAX_ARCHIVO = 25 * 1024 * 1024
MAX_ARCHIVOS = 2
EXT_IMAGEN = (".png", ".jpg", ".jpeg", ".webp")
MAGIA = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF")


class ErrorLook(Exception):
    pass


def _abrir(nombre: str, contenido: bytes) -> Image.Image:
    if len(contenido) > MAX_ARCHIVO:
        raise ErrorLook(f"«{nombre}» pesa más de 25 MB.")
    if not ((nombre or "").lower().endswith(EXT_IMAGEN) or contenido[:4].startswith(MAGIA)):
        raise ErrorLook(f"«{nombre}» no es una imagen. Sube el fondo como PNG o JPG.")
    try:
        im = Image.open(io.BytesIO(contenido))
        im.load()
    except Exception:
        raise ErrorLook(f"No pude leer «{nombre}». Sube el fondo como PNG o JPG.")
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):                  # un PNG con transparencia se apoya sobre negro: el degradado de abajo ya es oscuro
        im = im.convert("RGBA")
        base = Image.new("RGB", im.size, (0, 0, 0))
        base.paste(im, mask=im.split()[-1])
        return base
    return im.convert("RGB")


def _recorte(im: Image.Image, formato: str) -> bytes:
    """El fondo llena la caja sin deformarse: recorta lo que sobre, un poco más hacia arriba que hacia abajo (donde va el texto)."""
    b = io.BytesIO()
    ImageOps.fit(im, FORMATOS[formato], Image.LANCZOS, centering=(0.5, 0.35)).save(b, "JPEG", quality=90)
    return b.getvalue()


def procesar(archivos: list[tuple[str, bytes]]) -> dict[str, bytes]:
    """[(nombre, contenido)] -> {'historia': jpeg, 'post': jpeg}.
    Una sola imagen sirve para las dos cajas. Con dos, la vertical es la historia y la cuadrada o ancha, el post."""
    if not archivos:
        raise ErrorLook("No llegó ningún archivo.")
    if len(archivos) > MAX_ARCHIVOS:
        raise ErrorLook("Sube hasta 2 imágenes: una para la historia y otra para el post.")
    ims = [_abrir(n, c) for n, c in archivos]
    if len(ims) == 1:
        return {f: _recorte(ims[0], f) for f in FORMATOS}
    vertical = [i for i in ims if i.width / i.height < 0.85]
    historia = vertical[0] if vertical else ims[0]
    post = next((i for i in ims if i is not historia), ims[1])
    return {"historia": _recorte(historia, "historia"), "post": _recorte(post, "post")}
