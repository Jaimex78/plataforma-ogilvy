"""Abrir un .xlsx sin que sus estilos inflados tumben el servidor.

Algunos Excel que manda el cliente traen un `xl/styles.xml` de decenas de MB (64.000 «estilos con nombre» copiados de otros libros: el de
Metro pesaba 14 MB descomprimido). openpyxl lo lee entero: ~340 MB de memoria y 3 s de CPU por lectura, en un servidor de 2 GB que ya va justo.
Dos lecturas seguidas (una subida repetida) bastaban para que el sistema matara el proceso.

Aquí solo hacen falta los valores de las celdas. Si el archivo trae esos estilos inflados, se reescribe en memoria con la parte de «estilos con
nombre» reducida a uno (los formatos de cada celda, que son los que dicen qué es una fecha o un número, se conservan). Y las lecturas se hacen de
a una, para que dos personas subiendo a la vez no sumen sus picos de memoria."""
from __future__ import annotations
import io
import re
import threading
import zipfile

import openpyxl

LIMITE_ESTILOS = 2 * 1024 * 1024            # un styles.xml normal pesa decenas de KB
_ESTILOS_CON_NOMBRE_XF = re.compile(r"<cellStyleXfs\b[^>]*?(?:/>|>.*?</cellStyleXfs>)", re.S)
_ESTILOS_CON_NOMBRE = re.compile(r"<cellStyles\b[^>]*?(?:/>|>.*?</cellStyles>)", re.S)
_FORMATOS_DE_CELDA = re.compile(r"<cellXfs\b.*?</cellXfs>", re.S)
_LECTURA = threading.Lock()


def _ligero(estilos: str) -> str:
    estilos = _ESTILOS_CON_NOMBRE_XF.sub('<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>', estilos, count=1)
    estilos = _ESTILOS_CON_NOMBRE.sub('<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>', estilos, count=1)
    # cada formato de celda apuntaba a uno de los estilos con nombre que se quitaron: todos pasan al único que queda
    return _FORMATOS_DE_CELDA.sub(lambda m: re.sub(r'xfId="\d+"', 'xfId="0"', m.group(0)), estilos, count=1)


def abrir(origen) -> "openpyxl.Workbook":
    """`openpyxl.load_workbook(origen, data_only=True)` para una ruta o unos bytes, pero de a una lectura y sin cargar estilos inflados."""
    datos = bytes(origen) if isinstance(origen, (bytes, bytearray)) else None
    with _LECTURA:
        try:
            zf = zipfile.ZipFile(io.BytesIO(datos) if datos is not None else origen)
        except zipfile.BadZipFile:
            return openpyxl.load_workbook(io.BytesIO(datos) if datos is not None else origen, data_only=True)    # openpyxl da el error de siempre
        with zf:
            try:
                inflado = zf.getinfo("xl/styles.xml").file_size > LIMITE_ESTILOS
            except KeyError:
                inflado = False
            if not inflado:
                return openpyxl.load_workbook(io.BytesIO(datos) if datos is not None else origen, data_only=True)
            salida = io.BytesIO()
            with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as nuevo:
                for info in zf.infolist():
                    contenido = zf.read(info.filename)
                    if info.filename == "xl/styles.xml":
                        contenido = _ligero(contenido.decode("utf-8")).encode("utf-8")
                        if len(contenido) > LIMITE_ESTILOS:
                            raise ValueError("Este Excel trae demasiados formatos y no se puede leer. Copia los datos a un libro nuevo (pegar solo valores), guárdalo y vuelve a subirlo.")
                    nuevo.writestr(info, contenido)
        salida.seek(0)
        return openpyxl.load_workbook(salida, data_only=True)
