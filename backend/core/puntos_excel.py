"""Lectura del Excel que manda el cliente de Puntos Cencosud (la «pauta» de Mi Promo).

Una fila es una dinámica: sector, sección, fechas de vigencia, la descripción («Hasta 40% Dto en Suavizante Downy, Top Terra...»), los legales
y los links de las imágenes de producto (la primera va bajo «Imagen» y las demás en las columnas de la derecha, a veces sin título).
Se buscan las columnas por su título, no por su posición, para que un Excel con las columnas movidas siga funcionando."""
from __future__ import annotations
import datetime as dt
import io
import re
import unicodedata
from dataclasses import dataclass, field

import openpyxl

from .excel_ligero import abrir as abrir_libro

MAX_FILAS = 200
MAX_LINKS_POR_FILA = 12
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


class ErrorExcel(Exception):
    pass


def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s or "").strip().lower())
    return re.sub(r"[^a-z0-9 ]", "", "".join(c for c in s if not unicodedata.combining(c))).strip()


@dataclass
class Dinamica:
    n: int                                  # posición (1, 2, 3...) en el Excel, entre las filas con contenido
    fila: int                               # fila del Excel (para avisar «revisa la fila 7»)
    hoja: str
    sector: str = ""
    seccion: str = ""
    inicio: dt.date | None = None
    fin: dt.date | None = None
    descripcion: str = ""
    legales: str = ""
    observaciones: str = ""
    links: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    # lo que sale de la descripción
    hasta: bool = False
    porcentaje: str = ""                    # «40»
    productos: str = ""                     # «Suavizante Downy, Top Terra, ...»

    @property
    def vigencia(self) -> str:
        return texto_vigencia(self.inicio, self.fin)

    @property
    def titulo_corto(self) -> str:
        return (self.productos or self.descripcion).strip()


def texto_vigencia(ini: dt.date | None, fin: dt.date | None) -> str:
    """«Válido del 01 al 31 de octubre de 2026», como en las piezas. Si cruza de mes o de año, se dice completo."""
    if not ini and not fin:
        return ""
    if ini and not fin:
        return f"Válido desde el {ini.day:02d} de {MESES[ini.month - 1]} de {ini.year}"
    if fin and not ini:
        return f"Válido hasta el {fin.day:02d} de {MESES[fin.month - 1]} de {fin.year}"
    if ini == fin:
        return f"Válido el {ini.day:02d} de {MESES[ini.month - 1]} de {ini.year}"
    if (ini.year, ini.month) == (fin.year, fin.month):
        return f"Válido del {ini.day:02d} al {fin.day:02d} de {MESES[fin.month - 1]} de {fin.year}"
    if ini.year == fin.year:
        return f"Válido del {ini.day:02d} de {MESES[ini.month - 1]} al {fin.day:02d} de {MESES[fin.month - 1]} de {fin.year}"
    return f"Válido del {ini.day:02d} de {MESES[ini.month - 1]} de {ini.year} al {fin.day:02d} de {MESES[fin.month - 1]} de {fin.year}"


def _fecha(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v or "").strip()
    if not s:
        return None
    for patron in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return dt.datetime.strptime(s, patron).date()
        except ValueError:
            pass
    return None


_DESC = re.compile(r"^\s*(?P<hasta>hasta\s+(?:el\s+)?)?(?P<pct>\d{1,3})\s*%\s*(?:de\s+)?(?:dto\.?|descuento|desc\.?)?\s*(?:en|de|para|sobre)?\s*(?P<resto>.*)$", re.I | re.S)


def separar_descripcion(texto: str) -> tuple[bool, str, str]:
    """(hasta, porcentaje, productos) de «Hasta 40% Dto en Suavizante Downy, Top Terra». Si no empieza con un porcentaje, todo es «productos»."""
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    m = _DESC.match(t)
    if not m:
        return False, "", t
    return bool(m.group("hasta")), m.group("pct"), m.group("resto").strip() or t


def _es_link(v) -> bool:
    return isinstance(v, str) and bool(re.match(r"^\s*https?://\S+", v))


def leer(datos: bytes) -> tuple[list[Dinamica], list[str]]:
    """(dinámicas, avisos generales). Lanza ErrorExcel si no es un Excel de pauta."""
    try:
        wb = abrir_libro(datos)
    except Exception:
        raise ErrorExcel("No pude abrir el archivo. Tiene que ser el Excel (.xlsx) que manda el cliente.")
    filas: list[Dinamica] = []
    avisos: list[str] = []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        # la fila de títulos: la primera (entre las 20 primeras) con «Sector» y «Descripción»
        cab = None
        for r in range(1, min(ws.max_row, 20) + 1):
            celdas = {_norm(c.value): c.column for c in ws[r] if c.value is not None}
            if "sector" in celdas and any(k.startswith("descripcion") for k in celdas):
                cab = (r, celdas)
                break
        if not cab:
            continue
        r0, cols = cab

        def col(*nombres):
            for k, v in cols.items():
                if any(k.startswith(n) for n in nombres):
                    return v
            return None
        c_sec, c_sub = col("sector"), col("seccion")
        c_ini, c_fin = col("fecha inicio", "inicio"), col("fecha fin", "fin")
        c_des, c_leg, c_obs, c_img = col("descripcion"), col("legal"), col("observ"), col("imagen")
        for r in range(r0 + 1, ws.max_row + 1):
            def v(c):
                x = ws.cell(r, c).value if c else None
                return "" if x is None else (x if not isinstance(x, str) else x.strip())
            desc = str(v(c_des))
            links = []
            if c_img:
                for c in range(c_img, ws.max_column + 1):
                    cel = ws.cell(r, c)
                    val = cel.value
                    if not _es_link(val) and cel.hyperlink is not None and _es_link(cel.hyperlink.target or ""):
                        val = cel.hyperlink.target
                    if _es_link(val):
                        links.append(val.strip())
            if not desc and not links:
                continue                                    # fila vacía o de relleno
            if len(filas) >= MAX_FILAS:
                raise ErrorExcel(f"El Excel trae más de {MAX_FILAS} dinámicas. Revisa que sea el de la pauta.")
            d = Dinamica(n=len(filas) + 1, fila=r, hoja=ws.title, sector=str(v(c_sec)), seccion=str(v(c_sub)),
                         inicio=_fecha(v(c_ini)), fin=_fecha(v(c_fin)), descripcion=re.sub(r"\s+", " ", desc),
                         legales=re.sub(r"\s+", " ", str(v(c_leg))), observaciones=str(v(c_obs)), links=links[:MAX_LINKS_POR_FILA])
            d.hasta, d.porcentaje, d.productos = separar_descripcion(desc)
            if len(links) > MAX_LINKS_POR_FILA:
                d.avisos.append(f"Trae {len(links)} links; solo se toman los primeros {MAX_LINKS_POR_FILA}.")
            if not desc:
                d.avisos.append("No tiene descripción de la dinámica.")
            elif not d.porcentaje:
                d.avisos.append("La descripción no empieza con un porcentaje («Hasta 40% Dto en...»): se pone entera en la píldora y la insignia queda vacía.")
            if not links:
                d.avisos.append("No trae links de imágenes.")
            if not d.inicio or not d.fin:
                d.avisos.append("Falta la fecha de inicio o la de fin: la vigencia queda incompleta.")
            elif d.fin < d.inicio:
                d.avisos.append("La fecha de fin es anterior a la de inicio.")
            if not d.legales:
                d.avisos.append("No trae legales.")
            filas.append(d)
    if not filas:
        raise ErrorExcel("No encontré dinámicas. El Excel tiene que traer las columnas «Sector», «Descripción Dinámica» e «Imagen».")
    return filas, avisos
