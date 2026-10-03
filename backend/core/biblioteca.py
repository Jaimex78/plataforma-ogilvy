"""Biblioteca de matrices aprobadas: se suben una vez y el equipo de Tarjeta las elige, agrupadas por año y mes."""
from __future__ import annotations
import json
import re
import tempfile
import time
from datetime import date
from pathlib import Path

from .. import config
from ..db.conexion import db
from . import matriz
from .texto import norm

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
ABREV = {"sept": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12, "ene": 1, "feb": 2, "mar": 3, "abr": 4,
         "may": 5, "jun": 6, "jul": 7, "ago": 8, "agst": 8, "agos": 8}


def _mes_en(texto: str) -> int | None:
    t = norm(texto)
    for i, m in enumerate(MESES, 1):
        if m in t:
            return i
    for k, v in ABREV.items():
        if re.search(rf"\b{k}\b", t):
            return v
    return None


def adivinar(nombre: str, meta: dict) -> tuple[int, int]:
    """Mes y año probables, a partir del nombre del archivo y de la vigencia. La persona puede corregirlos."""
    mes = _mes_en(nombre) or _mes_en(" ".join(meta.get("vigencias") or []))
    m = re.search(r"\b(20\d\d)\b", nombre + " " + " ".join(meta.get("vigencias") or []))
    anio = int(m.group(1)) if m else date.today().year
    return mes or date.today().month, anio


def analizar(datos: bytes, nombre: str) -> dict:
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / re.sub(r"[^\w.\- ]", "_", Path(nombre).name)
        ruta.write_bytes(datos)
        m = matriz.leer(ruta)
    avisos = []
    if "inicial" in nombre.lower() and not m["meta"]["tiene_estatus"]:
        avisos.append("El nombre dice 'Inicial' y no trae columna 'estatus': puede ser la versión previa a la aprobación.")
    elif not m["meta"]["tiene_estatus"]:
        avisos.append("No trae las columnas 'estatus' de una matriz aprobada.")
    mes, anio = adivinar(nombre, m["meta"])
    return {"cadena": m["cadena"], "mes": mes, "anio": anio, "filas": m["meta"]["total_filas"], "hoja": m["hoja"],
            "vigencias": m["meta"]["vigencias"], "avisos": avisos, "tiene_estatus": m["meta"]["tiene_estatus"]}


def guardar(datos: bytes, nombre: str, cadena: str, mes: int, anio: int, usuario_id: int) -> int:
    nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(nombre).name)[:150]
    dest = config.BIBLIOTECA / f"{int(time.time()*1000)}_{nombre}"
    dest.write_bytes(datos)
    m = matriz.leer(dest)
    if m["cadena"] != cadena:
        dest.unlink(missing_ok=True)
        raise ValueError(f"La matriz es de {m['cadena'].capitalize() or 'una cadena que no reconozco'}, no de {cadena.capitalize()}.")
    with db() as c:
        cur = c.execute("""INSERT INTO biblioteca(cadena,anio,mes,nombre,archivo,ruta,filas,meta,subido_por,subido_en)
                           VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (cadena, anio, mes, Path(nombre).stem, nombre, str(dest), json.dumps(m["filas"], default=str),
                         json.dumps(m["meta"]), usuario_id, time.time()))
        return cur.lastrowid


def listar(cadena: str | None = None) -> list[dict]:
    q = """SELECT b.id,b.cadena,b.anio,b.mes,b.nombre,b.meta,b.subido_en,b.subido_por AS subido_por_id,u.nombre AS subido_por
           FROM biblioteca b JOIN usuario u ON u.id=b.subido_por WHERE b.activa=1"""
    args = []
    if cadena:
        q += " AND b.cadena=?"
        args.append(cadena)
    q += " ORDER BY b.anio DESC, b.mes DESC, b.nombre"
    with db() as c:
        rows = c.execute(q, args).fetchall()
    out = []
    for r in rows:
        meta = json.loads(r["meta"])
        out.append({"id": r["id"], "cadena": r["cadena"], "anio": r["anio"], "mes": r["mes"], "mes_nombre": MESES[r["mes"] - 1].capitalize(),
                    "nombre": r["nombre"], "filas": meta.get("total_filas"), "vigencias": meta.get("vigencias", []),
                    "subido_por": r["subido_por"], "subido_por_id": r["subido_por_id"], "subido_en": r["subido_en"]})
    return out


def obtener(bid: int) -> dict | None:
    with db() as c:
        r = c.execute("SELECT * FROM biblioteca WHERE id=? AND activa=1", (bid,)).fetchone()
    return dict(r) if r else None


def actualizar(bid: int, nombre: str, mes: int, anio: int):
    nombre = nombre.strip()
    if not nombre:
        raise ValueError("El nombre no puede quedar vacío.")
    with db() as c:
        c.execute("UPDATE biblioteca SET nombre=?, mes=?, anio=? WHERE id=?", (nombre[:150], mes, anio, bid))


def reemplazar(bid: int, datos: bytes, nombre: str):
    """Cambia el archivo de una matriz ya publicada (misma cadena). Las generaciones anteriores conservan su copia."""
    actual = obtener(bid)
    nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(nombre).name)[:150]
    dest = config.BIBLIOTECA / f"{int(time.time()*1000)}_{nombre}"
    dest.write_bytes(datos)
    m = matriz.leer(dest)
    if m["cadena"] != actual["cadena"]:
        dest.unlink(missing_ok=True)
        raise ValueError(f"La matriz nueva es de {m['cadena'].capitalize() or 'otra cadena'}, no de {actual['cadena'].capitalize()}.")
    with db() as c:
        c.execute("UPDATE biblioteca SET archivo=?, ruta=?, filas=?, meta=? WHERE id=?",
                  (nombre, str(dest), json.dumps(m["filas"], default=str), json.dumps(m["meta"]), bid))
