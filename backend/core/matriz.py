"""Lectura de la matriz aprobada (.xlsx)."""
from __future__ import annotations
import re
from pathlib import Path
import openpyxl

REQUERIDAS = {"nomenclatura", "producto"}


def _encabezado(ws):
    """Busca la fila de encabezados: la primera con 'nomenclatura' y 'producto'."""
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        nombres = [str(c).strip().lower() if c is not None else "" for c in row]
        if REQUERIDAS <= set(nombres):
            return i, nombres
    return None, None


def leer(ruta: str | Path) -> dict:
    """Devuelve {hoja, cadena, filas:[dict], columnas, meta}. Elige la hoja por sus columnas."""
    ruta = Path(ruta)
    wb = openpyxl.load_workbook(ruta, data_only=True)
    elegida = None
    for ws in wb.worksheets:
        fila_enc, nombres = _encabezado(ws)
        if fila_enc:
            elegida = (ws, fila_enc, nombres)
            break
    if not elegida:
        raise ValueError("No encontré una hoja con las columnas 'nomenclatura' y 'producto'.")
    ws, fila_enc, nombres = elegida
    filas = []
    for r in ws.iter_rows(min_row=fila_enc + 1, values_only=True):
        d = {n: v for n, v in zip(nombres, r) if n}
        if not d.get("nomenclatura"):
            continue
        d = {k: (v.strip() if isinstance(v, str) else v) for k, v in d.items()}
        filas.append(d)
    nomen = (filas[0]["nomenclatura"] if filas else "") or ""
    if "-MIJ-" in nomen:
        cadena = "jumbo"
    elif "-MIM-" in nomen:
        cadena = "metro"
    else:
        cadena = "jumbo" if "jumbo" in ruta.name.lower() else ("metro" if "metro" in ruta.name.lower() else "")
    vigencias = sorted({str(f.get("vigencia")) for f in filas if f.get("vigencia")})
    meta = {
        "archivo": ruta.name,
        "hoja": ws.title,
        "total_filas": len(filas),
        "vigencias": vigencias[:6],
        # Las matrices aprobadas traen 'estatus'; la biblia inicial no. Es una pista, no una prueba.
        "tiene_estatus": "estatus" in nombres,
        "hojas": wb.sheetnames,
    }
    return {"cadena": cadena, "hoja": ws.title, "filas": filas, "columnas": [n for n in nombres if n], "meta": meta}
