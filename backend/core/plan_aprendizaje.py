"""Lo que el plan aprende de cómo le gustan las cosas al cliente.

Dos señales, las dos solo de lo que la gente deja en el Excel que descarga:
- la diagramación (disposición del wireframe) que dejó cada vez, por tipo de pieza y tipo de campaña;
- los copys que dio por buenos, para mostrárselos a la IA como ejemplo de tono y largo.

Nada se aprende de textos de muestra (sin llave de OpenAI) ni de planes que nadie descargó.
Cada marca aprende lo suyo: lo de Jumbo no le enseña a Metro ni al revés."""
from __future__ import annotations
import json
import re
import time
import zlib

from . import plan_wire as W

ESQUEMA = """
CREATE TABLE IF NOT EXISTS plan_pref(
  cliente TEXT NOT NULL DEFAULT 'jumbo', tipo TEXT NOT NULL, campana TEXT NOT NULL, diag INTEGER NOT NULL, n INTEGER NOT NULL DEFAULT 0, actualizado REAL,
  PRIMARY KEY(cliente, tipo, campana, diag));
CREATE TABLE IF NOT EXISTS plan_aprobado(
  plan_id INTEGER NOT NULL, zid INTEGER NOT NULL, tipo TEXT NOT NULL, copy TEXT NOT NULL, ts REAL NOT NULL,
  PRIMARY KEY(plan_id, zid));
"""
MIN_GLOBAL = 3        # veces que hay que haber visto una disposición, sin importar la campaña, para preferirla sola
MAX_EJEMPLOS = 3
# Los copys aprobados son de la marca del plan del que salieron.
_DE_LA_MARCA = "plan_id IN (SELECT id FROM plan WHERE cliente=?)"


def migrar(c):
    """plan_pref nació sin marca (solo había Jumbo): se rehace con la columna cliente y lo que había queda como de Jumbo."""
    cols = [r["name"] for r in c.execute("PRAGMA table_info(plan_pref)")]
    if not cols or "cliente" in cols:
        return
    c.executescript("""
    ALTER TABLE plan_pref RENAME TO plan_pref_vieja;
    CREATE TABLE plan_pref(
      cliente TEXT NOT NULL DEFAULT 'jumbo', tipo TEXT NOT NULL, campana TEXT NOT NULL, diag INTEGER NOT NULL, n INTEGER NOT NULL DEFAULT 0, actualizado REAL,
      PRIMARY KEY(cliente, tipo, campana, diag));
    INSERT INTO plan_pref(cliente, tipo, campana, diag, n, actualizado) SELECT 'jumbo', tipo, campana, diag, n, actualizado FROM plan_pref_vieja;
    DROP TABLE plan_pref_vieja;""")


def clave_campana(texto: str) -> str:
    """El tipo de campaña como clave: minúsculas, sin tildes sueltas ni espacios de más."""
    t = re.sub(r"\s+", " ", (texto or "")).strip().lower()
    return t[:80]


def diag_defecto(c, cliente: str, tipo: str, campana: str, nombre_plan: str) -> int:
    """La disposición con la que arranca una pieza cuando nadie eligió: la que más se ha dejado para esa campaña,
    si no la que más se deja en general, y si todavía no hay historia, una que cambia según la campaña."""
    n = W.n_diagramaciones(tipo)
    if n <= 1:
        return 0
    clave = clave_campana(campana) or clave_campana(nombre_plan)
    r = c.execute("SELECT diag FROM plan_pref WHERE cliente=? AND tipo=? AND campana=? AND diag<? ORDER BY n DESC, actualizado DESC LIMIT 1", (cliente, tipo, clave, n)).fetchone()
    if r:
        return r["diag"]
    r = c.execute("SELECT diag, SUM(n) AS t FROM plan_pref WHERE cliente=? AND tipo=? AND diag<? GROUP BY diag ORDER BY t DESC LIMIT 1", (cliente, tipo, n)).fetchone()
    if r and r["t"] >= MIN_GLOBAL:
        return r["diag"]
    return zlib.crc32(f"{clave}|{tipo}".encode()) % n


def registrar(c, cliente: str, pid: int, piezas: list[dict], campana: str, nombre_plan: str, contado: dict) -> dict:
    """Se llama al armar el Excel. `piezas`: dicts con id, tipo, diag (la efectiva), copy y origen.
    `contado` es lo que este plan ya sumó antes ({id de pieza: [tipo, campana, diag]}): si se vuelve a armar con otra
    disposición, se resta lo anterior y se suma lo nuevo, así un plan cuenta una sola vez por pieza. Devuelve el nuevo `contado`."""
    clave = clave_campana(campana) or clave_campana(nombre_plan)
    ahora = time.time()
    nuevo = {}
    for p in piezas:
        if p["tipo"] in ("digital", "mail") and W.n_diagramaciones(p["tipo"]) > 1:
            antes = contado.get(str(p["id"]))
            if antes and antes != [p["tipo"], clave, p["diag"]]:
                sumar_diag(c, cliente, antes[0], antes[1], antes[2], -1)
                antes = None
            if not antes:
                sumar_diag(c, cliente, p["tipo"], clave, p["diag"], 1)
            nuevo[str(p["id"])] = [p["tipo"], clave, p["diag"]]
        if p.get("copy") and p.get("origen") not in (None, "muestra") and not p["tipo"].startswith("tarjeta"):     # el texto de Tarjeta sale de la matriz: no es un ejemplo de tono
            c.execute("INSERT OR REPLACE INTO plan_aprobado(plan_id, zid, tipo, copy, ts) VALUES(?,?,?,?,?)",
                      (pid, p["id"], p["tipo"], json.dumps(p["copy"], ensure_ascii=False), ahora))
    return nuevo


def sumar_diag(c, cliente: str, tipo: str, campana: str, diag: int, delta: int):
    c.execute("INSERT INTO plan_pref(cliente, tipo, campana, diag, n, actualizado) VALUES(?,?,?,?,?,?) "
              "ON CONFLICT(cliente, tipo, campana, diag) DO UPDATE SET n=MAX(0, n+?), actualizado=?",
              (cliente, tipo, campana, diag, max(0, delta), time.time(), delta, time.time()))


def ejemplos(c, tipo: str, pid: int) -> list[dict]:
    """Copys aprobados en otros planes de la misma marca que `pid`."""
    filas = c.execute("SELECT copy FROM plan_aprobado WHERE tipo=? AND plan_id<>? AND plan_id IN (SELECT id FROM plan WHERE cliente=(SELECT cliente FROM plan WHERE id=?)) "
                      "ORDER BY ts DESC LIMIT ?", (tipo, pid, pid, MAX_EJEMPLOS if tipo != "mail" else 1)).fetchall()
    return [json.loads(f["copy"]) for f in filas]


def resumen(c, cliente: str) -> dict:
    """Lo que se ha aprendido, para que la administración lo vea (y lo pueda borrar)."""
    prefs = []
    for t in ("digital", "mail"):
        for r in c.execute("SELECT campana, diag, n FROM plan_pref WHERE cliente=? AND tipo=? AND n>0 ORDER BY n DESC LIMIT 12", (cliente, t)):
            prefs.append({"tipo": t, "campana": r["campana"], "diag": r["diag"], "nombre": W.nombre_diagramacion(t, r["diag"])[0], "veces": r["n"]})
    aprobados = {t: c.execute(f"SELECT COUNT(*) FROM plan_aprobado WHERE tipo=? AND {_DE_LA_MARCA}", (t, cliente)).fetchone()[0] for t in ("spot", "cuna", "digital", "social", "whatsapp", "mail")}
    return {"diagramaciones": prefs, "copys_aprobados": aprobados}


def olvidar(c, cliente: str):
    c.execute("DELETE FROM plan_pref WHERE cliente=?", (cliente,))
    c.execute(f"DELETE FROM plan_aprobado WHERE {_DE_LA_MARCA}", (cliente,))
