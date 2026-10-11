"""Texto de un documento de branding (.pdf, .docx, .txt, .md) para dárselo a la IA como guía de estilo.

El documento es de quien arma el plan: se lee su texto y nada más (no se ejecuta, no se guarda el archivo). Se limita el tamaño y
lo que se lee, porque un archivo raro no debe poder tumbar la plataforma ni llenar el prompt."""
from __future__ import annotations
import html
import io
import re
import zipfile
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024          # peso del archivo
MAX_CARACTERES = 8000                # lo que se le da a la IA
MAX_DESCOMPRIMIDO = 30 * 1024 * 1024  # un .docx es un zip: se mira cuánto ocupa por dentro antes de abrirlo
MAX_PAGINAS = 40


class ErrorBranding(ValueError):
    pass


def _texto_plano(datos: bytes) -> str:
    for cod in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return datos.decode(cod)
        except UnicodeError:
            continue
    return ""


def _docx(datos: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO or len(z.infolist()) > 2000:
                raise ErrorBranding("Ese Word es demasiado grande por dentro. Pega lo importante en el cuadro de instrucciones.")
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except (zipfile.BadZipFile, KeyError):
        raise ErrorBranding("Ese archivo no es un Word .docx válido. Si es un .doc antiguo, guárdalo como .docx.")
    xml = re.sub(r"</w:p>|<w:br\s*/?>", "\n", xml)
    xml = re.sub(r"<w:tab\s*/?>", " ", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def _pdf(datos: bytes) -> str:
    try:
        import pymupdf
        with pymupdf.open(stream=datos, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ErrorBranding("Ese PDF tiene contraseña. Quítasela o pega lo importante en el cuadro de instrucciones.")
            partes, total = [], 0
            for pag in doc:
                if pag.number >= MAX_PAGINAS or total > MAX_CARACTERES * 2:
                    break
                tx = pag.get_text()
                partes.append(tx)
                total += len(tx)
            return "\n".join(partes)
    except ErrorBranding:
        raise
    except Exception:
        raise ErrorBranding("No pude abrir ese PDF. Pega lo importante en el cuadro de instrucciones.")


def _limpiar(t: str) -> str:
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", t).replace("\r", "")
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t)
    return t.strip()


def extraer(nombre: str, datos: bytes) -> tuple[str, bool]:
    """(texto, recortado). Levanta ErrorBranding con un mensaje que la persona entienda."""
    if len(datos) > MAX_BYTES:
        raise ErrorBranding(f"Ese archivo pesa más de {MAX_BYTES // (1024 * 1024)} MB. Sube uno más liviano o pega lo importante en el cuadro de instrucciones.")
    ext = Path(nombre or "").suffix.lower()
    if ext in (".txt", ".md"):
        texto = _texto_plano(datos)
    elif ext == ".docx":
        texto = _docx(datos)
    elif ext == ".pdf":
        texto = _pdf(datos)
    else:
        raise ErrorBranding("Sube un archivo PDF, Word (.docx) o de texto (.txt). Si es otra cosa, pega lo importante en el cuadro de instrucciones.")
    texto = _limpiar(texto)
    if len(texto) < 20:
        raise ErrorBranding("No encontré texto que leer en ese archivo (si es un PDF hecho de imágenes, la plataforma no lo lee). Pega lo importante en el cuadro de instrucciones.")
    return texto[:MAX_CARACTERES], len(texto) > MAX_CARACTERES
