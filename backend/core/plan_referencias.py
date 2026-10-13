"""Material de referencia de un plan: lo que quien arma el plan quiera adjuntar «por si acaso» (una PPT de otra semana, un PDF,
un Word, fotos de referencia).

Los archivos se guardan con el plan. De los que traen texto (PDF, Word, PPT, .txt, .md) se lee el texto para dárselo a la IA como
ejemplo de tono y estructura, nunca como datos de la pieza. Las imágenes y los demás archivos solo se guardan y se listan.
Nada se ejecuta: se mira que el archivo sea de verdad lo que dice su extensión y se limita lo que se lee."""
from __future__ import annotations
import io
import re
import zipfile
from pathlib import Path

from PIL import Image

from . import plan_branding as B

EXTENSIONES = {".pdf": "texto", ".docx": "texto", ".pptx": "texto", ".txt": "texto", ".md": "texto",
               ".xlsx": "archivo", ".png": "imagen", ".jpg": "imagen", ".jpeg": "imagen", ".webp": "imagen", ".gif": "imagen"}
MAX_ARCHIVOS = 12                     # por plan
MAX_BYTES = 25 * 1024 * 1024          # por archivo (una PPT con fotos pesa fácil 20 MB)
MAX_TOTAL = 100 * 1024 * 1024         # por plan
TEXTO_POR_ARCHIVO = 2500              # letras de cada archivo que ve la IA
TEXTO_TOTAL = 7000                    # letras de todos los archivos juntos
MAX_DESCOMPRIMIDO = 400 * 1024 * 1024
FORMATOS_IMAGEN = {"PNG", "JPEG", "WEBP", "GIF"}
MAX_PIXELES = 40_000_000


class ErrorReferencia(ValueError):
    pass


def _zip_ok(datos: bytes, nombre: str):
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            info = z.infolist()
            if len(info) > 4000 or sum(i.file_size for i in info) > MAX_DESCOMPRIMIDO:
                raise ErrorReferencia(f"«{nombre}» es demasiado grande por dentro. Sube una versión más liviana.")
    except zipfile.BadZipFile:
        raise ErrorReferencia(f"«{nombre}» no es un archivo de Office válido. Si es antiguo (.ppt, .doc, .xls), guárdalo como .pptx, .docx o .xlsx.")


def _pptx(datos: bytes) -> str:
    from pptx import Presentation
    try:
        prs = Presentation(io.BytesIO(datos))
    except Exception:
        raise ErrorReferencia("No pude abrir esa PPT. Guárdala de nuevo como .pptx.")
    partes = []
    for n, sl in enumerate(prs.slides, 1):
        if n > 80 or sum(len(p) for p in partes) > TEXTO_POR_ARCHIVO * 3:
            break
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                partes.append(sh.text_frame.text)
            elif getattr(sh, "has_table", False) and sh.has_table:
                partes += [c.text_frame.text for r in sh.table.rows for c in r.cells if c.text_frame.text.strip()]
        if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip():
            partes.append(sl.notes_slide.notes_text_frame.text)
    return "\n".join(partes)


def revisar(nombre: str, datos: bytes) -> tuple[str, str]:
    """(tipo, texto). tipo: texto, imagen o archivo. texto: lo que lee la IA (vacío si el archivo no trae texto)."""
    ext = Path(nombre or "").suffix.lower()
    if ext not in EXTENSIONES:
        raise ErrorReferencia(f"«{nombre}»: ese tipo de archivo no se puede adjuntar. Sirven PDF, Word, PPT, Excel, texto (.txt, .md) e imágenes (.png, .jpg, .webp, .gif).")
    if not datos:
        raise ErrorReferencia(f"«{nombre}» está vacío.")
    if len(datos) > MAX_BYTES:
        raise ErrorReferencia(f"«{nombre}» pesa más de {MAX_BYTES // (1024 * 1024)} MB. Sube una versión más liviana.")
    tipo = EXTENSIONES[ext]
    if tipo == "imagen":
        try:
            Image.MAX_IMAGE_PIXELS = MAX_PIXELES
            with Image.open(io.BytesIO(datos)) as im:
                im.verify()
                if im.format not in FORMATOS_IMAGEN:
                    raise ValueError
        except Exception:
            raise ErrorReferencia(f"«{nombre}» no es una imagen válida.")
        return tipo, ""
    if ext == ".pdf":
        if not datos.startswith(b"%PDF"):
            raise ErrorReferencia(f"«{nombre}» no es un PDF válido.")
    elif ext in (".docx", ".pptx", ".xlsx"):
        _zip_ok(datos, nombre)
    if tipo == "archivo":
        return tipo, ""
    try:
        if ext in (".txt", ".md"):
            texto = B._texto_plano(datos)
        elif ext == ".docx":
            texto = B._docx(datos)
        elif ext == ".pptx":
            texto = _pptx(datos)
        else:
            texto = B._pdf(datos)
    except B.ErrorBranding:
        texto = ""       # un PDF con contraseña o hecho de imágenes se guarda igual, solo que la IA no lo lee
    texto = B._limpiar(texto)
    return tipo, texto[:TEXTO_POR_ARCHIVO]


def texto_para_ia(refs: list[dict]) -> list[dict]:
    """Los textos que ve la IA: cada archivo con su nombre, sin pasar de TEXTO_TOTAL letras entre todos."""
    out, usado = [], 0
    for r in refs:
        t = (r.get("texto") or "").strip()
        if not t or usado >= TEXTO_TOTAL:
            continue
        t = t[:TEXTO_TOTAL - usado]
        usado += len(t)
        out.append({"nombre": r["nombre"], "texto": t})
    return out


def nombre_seguro(nombre: str) -> str:
    n = re.sub(r"[^\w\-. ()]+", "", Path(nombre or "archivo").name, flags=re.U).strip()
    return (n or "archivo")[:120]
