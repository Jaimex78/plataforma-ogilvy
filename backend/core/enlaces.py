"""El enlace .json de cada cadena: los mismos datos del Excel, para que el Equipo Creativo los conecte con Illustrator.

El enlace es público pero no se puede adivinar: lleva un código largo y aleatorio en la dirección (`/matriz/<código>/jumbo.json`), porque
Illustrator no inicia sesión. Siempre devuelve lo último de la generación (si se corrige una dinámica, el enlace ya lo trae). Se puede renovar
(el enlace anterior deja de servir) o quitar."""
from __future__ import annotations
import secrets
import time
from datetime import datetime

from ..db.conexion import db
from . import plan_tarjeta as PT, servicio


def _fila(c, tid: int):
    return c.execute("SELECT * FROM enlace_datos WHERE campana_id=?", (tid,)).fetchone()


def ruta(token: str, cadena: str) -> str:
    return f"/matriz/{token}/{cadena}.json"


def obtener(tid: int) -> dict:
    with db() as c:
        camp = c.execute("SELECT cadena FROM campana WHERE id=?", (tid,)).fetchone()
        if not camp:
            raise LookupError("No encuentro esa generación.")
        e = _fila(c, tid)
    return {"existe": bool(e), "ruta": ruta(e["token"], camp["cadena"]) if e else None, "creado_en": e["creado_en"] if e else None, "cadena": camp["cadena"]}


def crear(tid: int, usuario_id: int, renovar: bool = False) -> dict:
    with db() as c:
        if not c.execute("SELECT 1 FROM campana WHERE id=?", (tid,)).fetchone():
            raise LookupError("No encuentro esa generación.")
        if not _fila(c, tid) or renovar:
            c.execute("INSERT OR REPLACE INTO enlace_datos(campana_id, token, creado_por, creado_en) VALUES(?,?,?,?)", (tid, secrets.token_urlsafe(24), usuario_id, time.time()))
    return obtener(tid)


def quitar(tid: int):
    with db() as c:
        c.execute("DELETE FROM enlace_datos WHERE campana_id=?", (tid,))


def datos(token: str) -> dict | None:
    """Lo que ve Illustrator: las columnas del Excel de la cadena, una dinámica por elemento, más los textos de la pieza (de la columna producto)."""
    with db() as c:
        e = c.execute("SELECT campana_id FROM enlace_datos WHERE token=?", (token,)).fetchone()
    if not e:
        return None
    camp, filas, sin = servicio.filas_confirmadas(e["campana_id"])
    cols = [k for k in servicio.plantilla(camp["cadena"]) if k != "captura"]
    out = []
    for cap, fila, _ in filas:
        d = {k: fila.get(k) for k in cols}
        d["captura"] = cap["nombre"]
        base = PT.base_dinamica({**fila, "cadena": camp["cadena"]})
        d["pieza"] = {"porcentaje": base["porcentaje"], "descripcion": base["descripcion"], "combinalos": base["combinalos"], "vigencia": base["vigencia"]}
        out.append(d)
    return {"plataforma": "Plataforma Ogilvy · Tarjeta Cencosud", "cadena": camp["cadena"], "nombre": camp["nombre"],
            "generado": datetime.now().astimezone().isoformat(timespec="seconds"), "total": len(out), "sin_cruce": len(sin), "dinamicas": out}
