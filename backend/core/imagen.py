"""Normaliza las capturas que llegan del correo: reconoce la imagen por su contenido (no por el nombre)
y la deja en un formato que el navegador y el OCR leen siempre (PNG o JPG)."""
from __future__ import annotations
import io

from PIL import Image, ImageOps

try:  # HEIC/HEIF (fotos de iPhone). Si el paquete no está instalado, esos archivos se rechazan con un mensaje claro.
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover
    pass

Image.MAX_IMAGE_PIXELS = 400_000_000  # capturas largas del correo pueden pasar de 90 Mpx

# Formatos que el navegador muestra tal cual. Todo lo demás se convierte a PNG.
DIRECTOS = {"PNG": ".png", "JPEG": ".jpg"}


def es_imagen(datos: bytes) -> bool:
    """True si Pillow reconoce el contenido como imagen, sin importar nombre ni extensión."""
    try:
        with Image.open(io.BytesIO(datos)) as im:
            im.verify()
        return True
    except Exception:
        return False


def normalizar(datos: bytes) -> tuple[bytes, str]:
    """Devuelve (bytes, extensión) de una imagen que cualquier navegador puede mostrar.
    PNG y JPG sanos pasan intactos; WEBP, HEIC, AVIF, GIF, BMP, TIFF, etc. se convierten a PNG.
    Levanta ValueError si el contenido no es una imagen legible."""
    try:
        im = Image.open(io.BytesIO(datos))
        formato = im.format
        im.load()
    except Image.DecompressionBombError:
        raise ValueError("La imagen es demasiado grande para procesarla.")
    except Exception:
        raise ValueError("no se pudo leer como imagen")
    giro = im.getexif().get(0x0112, 1) not in (0, 1)  # fotos de celular: la orientación EXIF pide girar
    if formato in DIRECTOS and not giro and getattr(im, "n_frames", 1) == 1:
        return datos, DIRECTOS[formato]
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "transparency" in im.info or im.mode in ("P", "PA", "RGBa", "La") else "RGB")
    salida = io.BytesIO()
    im.save(salida, "PNG", optimize=False)
    return salida.getvalue(), ".png"
