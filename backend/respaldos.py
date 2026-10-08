"""Respaldos de la base de datos: uno automático cada cierto tiempo y los que pida la administración.
Guardan la base (personas, generaciones, biblioteca y ajustes). Las capturas, los PDF y los Excel viven en carpetas aparte."""
from __future__ import annotations
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from . import ajustes, config

CARPETA = config.DATA / "respaldos"
_NOMBRE = re.compile(r"^tarjeta-\d{8}-\d{6}\.sqlite$")


def crear() -> dict:
    CARPETA.mkdir(parents=True, exist_ok=True)
    nombre = datetime.now().strftime("tarjeta-%Y%m%d-%H%M%S.sqlite")
    destino = CARPETA / nombre
    origen = sqlite3.connect(config.DB_PATH, timeout=30)
    try:
        dst = sqlite3.connect(destino)
        with dst:
            origen.backup(dst)
        dst.close()
    finally:
        origen.close()
    destino.chmod(0o600)
    limpiar()
    return {"nombre": nombre, "mb": round(destino.stat().st_size / 1e6, 2), "ts": destino.stat().st_mtime}


def listar() -> list[dict]:
    if not CARPETA.exists():
        return []
    out = [{"nombre": p.name, "mb": round(p.stat().st_size / 1e6, 2), "ts": p.stat().st_mtime}
           for p in CARPETA.iterdir() if _NOMBRE.match(p.name)]
    return sorted(out, key=lambda r: r["ts"], reverse=True)


def ruta(nombre: str) -> Path | None:
    return CARPETA / nombre if _NOMBRE.match(nombre) and (CARPETA / nombre).is_file() else None


def limpiar():
    """Deja solo los últimos N respaldos (ajuste respaldos_max)."""
    maximo = int(ajustes.obtener("respaldos_max"))
    for r in listar()[maximo:]:
        (CARPETA / r["nombre"]).unlink(missing_ok=True)


def ciclo():
    """Cada hora revisa si toca un respaldo automático (ajuste respaldo_auto_horas; 0 = apagado)."""
    def tarea():
        while True:
            try:
                horas = int(ajustes.obtener("respaldo_auto_horas"))
                if horas > 0:
                    ult = listar()
                    if not ult or time.time() - ult[0]["ts"] >= horas * 3600:
                        crear()
            except Exception:
                pass
            time.sleep(3600)
    threading.Thread(target=tarea, daemon=True).start()
