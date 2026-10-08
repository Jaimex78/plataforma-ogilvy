"""Lectura de libros OpenDocument (.ods), sin dependencias.

Por qué existe: el formato .xlsx de Excel no admite nombres de hoja de más de 31 letras. Al descargar de Google Sheets como .xlsx,
los nombres largos se cortan y los que quedarían repetidos se reemplazan por «Hoja 270». El .ods no tiene ese límite y conserva el
nombre completo de cada hoja («Metro Matriz Biblia Inicial Octavilla 18 al 20 Septiembre 2026»).

Un .ods es un zip con un content.xml. Aquí se leen las hojas como listas de filas, con los mismos tipos que entrega openpyxl al leer
el .xlsx que baja de Google Sheets con data_only=True (números como decimales: 1.0, 20390.0; fechas como datetime; celdas vacías
como None), para que lo que sale de un .ods y de un .xlsx del mismo libro sea igual y la plataforma lo reconozca como la misma matriz."""
from __future__ import annotations
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

MIME = "application/vnd.oasis.opendocument.spreadsheet"
T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
MAX_XML_MB = 400            # tope del content.xml descomprimido (una «bomba zip» pesa poco y se expande a gigas)
RELLENO_COLUMNAS = 256      # una repetición de celdas vacías mayor que esto es el relleno hasta el final de la hoja
RELLENO_FILAS = 1000        # igual con las filas vacías repetidas


class HojaMem:
    """Una hoja en memoria con la parte de la interfaz de openpyxl que usa la lectura de matrices."""

    def __init__(self, title: str, filas: list[tuple]):
        self.title, self._filas = title, filas
        self._ancho = max((len(r) for r in filas), default=0)

    def iter_rows(self, min_row: int = 1, max_row: int | None = None, values_only: bool = True):
        """Todas las filas con el mismo ancho, como openpyxl: una columna vacía al final de una fila es None, no falta."""
        for r in self._filas[min_row - 1:max_row]:
            yield tuple(r) + (None,) * (self._ancho - len(r))


def es_ods(ruta: str | Path) -> bool:
    """Se reconoce por su contenido (el archivo 'mimetype' del zip), no por el nombre."""
    try:
        with zipfile.ZipFile(ruta) as z:
            return "mimetype" in z.namelist() and z.read("mimetype").decode("ascii", "ignore").strip() == MIME
    except (zipfile.BadZipFile, OSError):
        return False


def _texto_p(el) -> str:
    out = el.text or ""
    for h in el:
        if h.tag == X + "s":
            out += " " * int(h.get(X + "c", "1"))
        elif h.tag == X + "tab":
            out += "\t"
        elif h.tag == X + "line-break":
            out += "\n"
        else:
            out += _texto_p(h)
        out += h.tail or ""
    return out


def _texto(celda) -> str:
    return "\n".join(_texto_p(p) for p in celda.findall(X + "p"))


def _valor(c):
    t = c.get(O + "value-type")
    if t in ("float", "percentage", "currency"):
        v = c.get(O + "value")
        return float(v) if v is not None else None
    if t == "string":
        s = c.get(O + "string-value")
        s = s if s is not None else _texto(c)
        return s if s.strip() != "" else None       # una celda con solo un espacio es una celda vacía (en el .xlsx de Google ni existe)
    if t == "date":
        iso = c.get(O + "date-value") or ""
        try:
            return datetime.fromisoformat(iso)
        except ValueError:
            return iso or None
    if t == "boolean":
        return c.get(O + "boolean-value") == "true"
    txt = _texto(c)
    return txt if txt.strip() != "" else None


def _fila(row) -> list:
    vals = []
    for c in row:
        if c.tag not in (T + "table-cell", T + "covered-table-cell"):
            continue
        rep = int(c.get(T + "number-columns-repeated", "1"))
        v = _valor(c) if c.tag == T + "table-cell" else None
        if v is None and rep > RELLENO_COLUMNAS:
            break
        vals.extend([v] * rep)
    while vals and vals[-1] is None:
        vals.pop()
    return vals


def leer(ruta: str | Path) -> list[HojaMem]:
    """Todas las hojas del libro, en su orden y con su nombre completo."""
    try:
        z = zipfile.ZipFile(ruta)
    except zipfile.BadZipFile as e:
        raise ValueError("Ese archivo no es un libro .ods válido.") from e
    with z:
        if "content.xml" not in z.namelist():
            raise ValueError("Ese archivo no es un libro .ods válido.")
        if z.getinfo("content.xml").file_size > MAX_XML_MB * 1024 * 1024:
            raise ValueError("Ese libro es demasiado grande por dentro. Revisa que sea el archivo correcto.")
        hojas: list[HojaMem] = []
        pila: list[tuple[str, list]] = []
        with z.open("content.xml") as f:
            for evento, el in ET.iterparse(f, events=("start", "end")):
                if el.tag == T + "table":
                    if evento == "start":
                        pila.append((el.get(T + "name") or f"Hoja {len(hojas) + 1}", []))
                    else:
                        nombre, filas = pila.pop()
                        if not pila:                                   # una tabla dentro de una celda no es una hoja
                            hojas.append(HojaMem(nombre, [tuple(r) for r in filas]))
                        el.clear()
                elif evento == "end" and el.tag == T + "table-row" and len(pila) == 1:
                    fila = _fila(el)
                    rep = int(el.get(T + "number-rows-repeated", "1"))
                    if fila or rep <= RELLENO_FILAS:
                        pila[0][1].extend([fila] * rep)
                    el.clear()
    return hojas
