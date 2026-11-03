"""Lectura de la matriz aprobada (.xlsx, o .ods con los nombres completos de las hojas)."""
from __future__ import annotations
import re
from pathlib import Path
import openpyxl

from . import ods
from .excel_ligero import abrir as abrir_libro

REQUERIDAS = {"nomenclatura", "producto"}


def _encabezado(ws):
    """Busca la fila de encabezados: la primera con 'nomenclatura' y 'producto'."""
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        nombres = [str(c).strip().lower() if c is not None else "" for c in row]
        if REQUERIDAS <= set(nombres):
            return i, nombres
    return None, None


def cadena_de(nomenclatura: str, *pistas: str) -> str:
    """Jumbo o Metro, por la nomenclatura (-MIJ- / -MIM-) y, si no alcanza, por el nombre del archivo u hoja."""
    nomen = (nomenclatura or "").upper()
    if "-MIJ-" in nomen or "-MJI-" in nomen:  # -MJI- es un error de tipeo que aparece en una hoja de Jumbo
        return "jumbo"
    if "-MIM-" in nomen:
        return "metro"
    for p in pistas:
        t = (p or "").lower()
        if "jumbo" in t:
            return "jumbo"
        if "metro" in t:
            return "metro"
    return ""


def filas_de_hoja(ws, fila_enc: int, nombres: list[str]) -> list[dict]:
    filas = []
    for r in ws.iter_rows(min_row=fila_enc + 1, values_only=True):
        d = {n: v for n, v in zip(nombres, r) if n}
        if not d.get("nomenclatura"):
            continue
        d = {k: (v.strip() if isinstance(v, str) else v) for k, v in d.items()}
        filas.append(d)
    return filas


def hojas_de(ruta: str | Path) -> list:
    """Las hojas de un libro, sea .xlsx o .ods (se reconoce por el contenido, no por la extensión)."""
    if ods.es_ods(ruta):
        return ods.leer(ruta)
    return list(abrir_libro(ruta).worksheets)


def leer_libro(ruta: str | Path) -> list[dict]:
    """Todas las hojas del libro que son una matriz (traen 'nomenclatura' y 'producto'): cada hoja es un proyecto.
    Devuelve [{hoja, cadena, filas, columnas, tiene_estatus}] en el orden del libro; las demás hojas se ignoran."""
    ruta = Path(ruta)
    out = []
    for ws in hojas_de(ruta):
        fila_enc, nombres = _encabezado(ws)
        if not fila_enc:
            continue
        filas = filas_de_hoja(ws, fila_enc, nombres)
        if not filas:
            continue
        out.append({"hoja": ws.title, "cadena": cadena_de(filas[0]["nomenclatura"], ruta.name, ws.title), "filas": filas,
                    "columnas": [n for n in nombres if n], "tiene_estatus": "estatus" in nombres})
    return out


def leer(ruta: str | Path) -> dict:
    """Devuelve {hoja, cadena, filas:[dict], columnas, meta}. Elige la hoja por sus columnas."""
    ruta = Path(ruta)
    hojas = hojas_de(ruta)
    elegida = None
    for ws in hojas:
        fila_enc, nombres = _encabezado(ws)
        if fila_enc:
            elegida = (ws, fila_enc, nombres)
            break
    if not elegida:
        raise ValueError("No encontré una hoja con las columnas 'nomenclatura' y 'producto'.")
    ws, fila_enc, nombres = elegida
    filas = filas_de_hoja(ws, fila_enc, nombres)
    cadena = cadena_de((filas[0]["nomenclatura"] if filas else "") or "", ruta.name)
    vigencias = sorted({str(f.get("vigencia")) for f in filas if f.get("vigencia")})
    meta = {
        "archivo": ruta.name,
        "hoja": ws.title,
        "total_filas": len(filas),
        "vigencias": vigencias[:6],
        # Las matrices aprobadas traen 'estatus'; la biblia inicial no. Es una pista, no una prueba.
        "tiene_estatus": "estatus" in nombres,
        "hojas": [h.title for h in hojas],
    }
    return {"cadena": cadena, "hoja": ws.title, "filas": filas, "columnas": [n for n in nombres if n], "meta": meta}
