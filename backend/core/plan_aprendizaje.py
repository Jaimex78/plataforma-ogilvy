"""Lo que el plan aprende de cómo le gustan las cosas al cliente, y la bitácora donde el equipo lo ve y lo corrige.

Tres señales:
- la diagramación (disposición del wireframe) que dejó cada vez, por tipo de pieza y tipo de campaña;
- los copys que dio por buenos (al dar el check o descargar el Excel), para mostrárselos a la IA como ejemplo de tono y largo;
- lo que cambió a mano o pidió ajustar con la IA (antes y después), para que la IA no repita lo que ya corrigieron.

Cada señal es una fila de la bitácora (`plan_conocimiento`). El equipo puede quitar las que no quiere que se aprendan: una fila quitada
deja de usarse al redactar, pero se conserva y se puede volver a poner.
Nada se aprende de textos de muestra (sin llave de OpenAI) ni de planes de Tarjeta (su texto sale de la matriz).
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
CREATE TABLE IF NOT EXISTS plan_conocimiento(
  id INTEGER PRIMARY KEY, cliente TEXT NOT NULL, plan_id INTEGER, plan_nombre TEXT NOT NULL DEFAULT '', zid INTEGER,
  titulo TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL, clase TEXT NOT NULL,
  copy TEXT, origen TEXT, cambios TEXT, indicacion TEXT,
  tono TEXT NOT NULL DEFAULT '', campana TEXT NOT NULL DEFAULT '', por TEXT NOT NULL DEFAULT '', ts REAL NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1, quitado_por TEXT, quitado_en REAL);
CREATE INDEX IF NOT EXISTS ix_conocimiento ON plan_conocimiento(cliente, clase, activo, ts);
CREATE INDEX IF NOT EXISTS ix_conocimiento_pieza ON plan_conocimiento(plan_id, zid, clase);
"""
MIN_GLOBAL = 3        # veces que hay que haber visto una disposición, sin importar la campaña, para preferirla sola
MAX_EJEMPLOS = 3
MAX_LECCIONES = 4     # cambios del equipo que se le muestran a la IA al redactar
LARGO_LECCION = 240   # letras de cada lado (antes / después) de un cambio que se le muestra a la IA
CLASES = ("aprobado", "editado", "ajuste")
POR_PAGINA = 40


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


def registrar(c, cliente: str, pid: int, piezas: list[dict], campana: str, nombre_plan: str, contado: dict, por: str = "", tono: str = "") -> dict:
    """Se llama al armar el Excel o al dar el check. `piezas`: dicts con id, tipo, diag (la efectiva), copy, origen y título.
    `contado` es lo que este plan ya sumó antes ({id de pieza: [tipo, campana, diag]}): si se vuelve a armar con otra
    disposición, se resta lo anterior y se suma lo nuevo, así un plan cuenta una sola vez por pieza. Devuelve el nuevo `contado`.
    Cada copy aprobado queda en la bitácora una sola vez por pieza: si después cambia y se aprueba de nuevo, la entrada se actualiza."""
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
            texto = json.dumps(p["copy"], ensure_ascii=False)
            fila = c.execute("SELECT id, copy FROM plan_conocimiento WHERE clase='aprobado' AND plan_id=? AND zid=?", (pid, p["id"])).fetchone()
            if not fila:
                c.execute("INSERT INTO plan_conocimiento(cliente, plan_id, plan_nombre, zid, titulo, tipo, clase, copy, origen, tono, campana, por, ts) "
                          "VALUES(?,?,?,?,?,?,'aprobado',?,?,?,?,?,?)",
                          (cliente, pid, nombre_plan, p["id"], p.get("titulo", ""), p["tipo"], texto, p.get("origen"), tono, campana, por, ahora))
            elif fila["copy"] != texto:       # cambió después de aprobarse: es otro texto aprobado, vuelve a contar aunque lo hubieran quitado
                c.execute("UPDATE plan_conocimiento SET copy=?, origen=?, titulo=?, plan_nombre=?, tono=?, campana=?, por=?, ts=?, activo=1, quitado_por=NULL, quitado_en=NULL WHERE id=?",
                          (texto, p.get("origen"), p.get("titulo", ""), nombre_plan, tono, campana, por, ahora, fila["id"]))
    return nuevo


def _recorte(t: str, n: int = LARGO_LECCION) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def anotar_edicion(c, *, cliente: str, pid: int, plan_nombre: str, zid: int, titulo: str, tipo: str, campo: str, etiqueta: str,
                   antes: str, despues: str, por: str, tono: str, campana: str):
    """Alguien cambió a mano un campo. Cada campo de cada pieza es una sola entrada: guarda lo que había al principio y lo último que quedó,
    así varias ediciones seguidas no llenan la bitácora. Si lo deja como estaba al principio, no hay nada que aprender y la entrada se va."""
    antes, despues = (antes or "").strip(), (despues or "").strip()
    fila = c.execute("SELECT id, cambios FROM plan_conocimiento WHERE clase='editado' AND plan_id=? AND zid=? AND json_extract(cambios, '$[0].campo')=?",
                     (pid, zid, campo)).fetchone()
    ahora = time.time()
    if fila:
        cambio = json.loads(fila["cambios"])[0]
        if cambio["antes"] == despues:
            c.execute("DELETE FROM plan_conocimiento WHERE id=?", (fila["id"],))
            return
        cambio["despues"] = despues
        c.execute("UPDATE plan_conocimiento SET cambios=?, ts=?, por=?, tono=?, campana=?, plan_nombre=?, titulo=? WHERE id=?",
                  (json.dumps([cambio], ensure_ascii=False), ahora, por, tono, campana, plan_nombre, titulo, fila["id"]))
        return
    if antes == despues:
        return
    c.execute("INSERT INTO plan_conocimiento(cliente, plan_id, plan_nombre, zid, titulo, tipo, clase, cambios, tono, campana, por, ts) VALUES(?,?,?,?,?,?,'editado',?,?,?,?,?)",
              (cliente, pid, plan_nombre, zid, titulo, tipo, json.dumps([{"campo": campo, "etiqueta": etiqueta, "antes": antes, "despues": despues}], ensure_ascii=False),
               tono, campana, por, ahora))


def anotar_ajuste(c, *, cliente: str, pid: int, plan_nombre: str, zid: int, titulo: str, tipo: str, indicacion: str, cambios: list[dict],
                  por: str, tono: str, campana: str):
    """Alguien le pidió a la IA un cambio concreto («más corto», «sin signos de exclamación»). Queda lo que pidió y cómo cambió el texto."""
    cambios = [x for x in cambios if (x.get("antes") or "").strip() != (x.get("despues") or "").strip()]
    indicacion = (indicacion or "").strip()
    if not cambios or not indicacion:
        return
    c.execute("INSERT INTO plan_conocimiento(cliente, plan_id, plan_nombre, zid, titulo, tipo, clase, cambios, indicacion, tono, campana, por, ts) VALUES(?,?,?,?,?,?,'ajuste',?,?,?,?,?,?)",
              (cliente, pid, plan_nombre, zid, titulo, tipo, json.dumps(cambios, ensure_ascii=False), indicacion, tono, campana, por, time.time()))


def sumar_diag(c, cliente: str, tipo: str, campana: str, diag: int, delta: int):
    c.execute("INSERT INTO plan_pref(cliente, tipo, campana, diag, n, actualizado) VALUES(?,?,?,?,?,?) "
              "ON CONFLICT(cliente, tipo, campana, diag) DO UPDATE SET n=MAX(0, n+?), actualizado=?",
              (cliente, tipo, campana, diag, max(0, delta), time.time(), delta, time.time()))


def ejemplos(c, tipo: str, pid: int) -> list[dict]:
    """Copys aprobados en otros planes de la misma marca que `pid`. Los que el equipo quitó de la bitácora no cuentan."""
    filas = c.execute("SELECT copy FROM plan_conocimiento WHERE clase='aprobado' AND activo=1 AND tipo=? AND plan_id<>? "
                      "AND cliente=(SELECT cliente FROM plan WHERE id=?) ORDER BY ts DESC LIMIT ?", (tipo, pid, pid, MAX_EJEMPLOS if tipo != "mail" else 1)).fetchall()
    return [json.loads(f["copy"]) for f in filas]


def lecciones(c, tipo: str, pid: int, zid: int) -> list[str]:
    """Lo que el equipo cambió en textos de este mismo tipo (a mano o pidiéndole a la IA), como líneas para el prompt.
    Salen los cambios más nuevos de la misma marca, de cualquier plan, menos los de la misma pieza (esa ya viaja como «texto actual»)."""
    filas = c.execute("SELECT clase, cambios, indicacion FROM plan_conocimiento WHERE clase IN ('editado','ajuste') AND activo=1 AND tipo=? "
                      "AND cliente=(SELECT cliente FROM plan WHERE id=?) AND NOT (plan_id=? AND zid=?) ORDER BY ts DESC LIMIT ?",
                      (tipo, pid, pid, zid, MAX_LECCIONES)).fetchall()
    out = []
    for f in filas:
        for ch in json.loads(f["cambios"] or "[]")[:2]:
            antes, despues = _recorte(ch.get("antes", "")), _recorte(ch.get("despues", ""))
            if f["clase"] == "ajuste":
                out.append(f"Pidieron «{_recorte(f['indicacion'], 160)}» y «{antes}» pasó a «{despues}».")
            else:
                out.append(f"Corrigieron a mano «{ch.get('etiqueta') or ch.get('campo')}»: «{antes}» pasó a «{despues}».")
    return out[:MAX_LECCIONES]


def resumen(c, cliente: str) -> dict:
    """Lo que se ha aprendido, para la administración (Configuración) y para el encabezado de la bitácora."""
    prefs = []
    for t in ("digital", "mail"):
        for r in c.execute("SELECT campana, diag, n FROM plan_pref WHERE cliente=? AND tipo=? AND n>0 ORDER BY n DESC LIMIT 12", (cliente, t)):
            prefs.append({"tipo": t, "campana": r["campana"], "diag": r["diag"], "nombre": W.nombre_diagramacion(t, r["diag"])[0], "veces": r["n"]})
    aprobados = {t: c.execute("SELECT COUNT(*) FROM plan_conocimiento WHERE clase='aprobado' AND activo=1 AND tipo=? AND cliente=?", (t, cliente)).fetchone()[0]
                 for t in ("spot", "cuna", "digital", "social", "whatsapp", "mail")}
    return {"diagramaciones": prefs, "copys_aprobados": aprobados}


def _entrada(f) -> dict:
    return {"id": f["id"], "clase": f["clase"], "tipo": f["tipo"], "titulo": f["titulo"], "plan_id": f["plan_id"], "plan_nombre": f["plan_nombre"], "zid": f["zid"],
            "tono": f["tono"], "campana": f["campana"], "por": f["por"], "ts": f["ts"], "activo": bool(f["activo"]), "origen": f["origen"],
            "copy": json.loads(f["copy"]) if f["copy"] else None, "cambios": json.loads(f["cambios"]) if f["cambios"] else [], "indicacion": f["indicacion"] or "",
            "quitado_por": f["quitado_por"] or "", "quitado_en": f["quitado_en"]}


def bitacora(c, cliente: str, clase: str = "todo", tipo: str = "", desplazar: int = 0, limite: int = POR_PAGINA) -> dict:
    """La bitácora de una marca, de lo más nuevo a lo más viejo. `clase`: todo, aprobado, editado, ajuste o quitado (lo que el equipo sacó)."""
    donde, args = ["cliente=?", "activo=?"], [cliente, 0 if clase == "quitado" else 1]
    if clase in CLASES:
        donde.append("clase=?")
        args.append(clase)
    if tipo:
        donde.append("tipo=?")
        args.append(tipo)
    filas = c.execute(f"SELECT * FROM plan_conocimiento WHERE {' AND '.join(donde)} ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?", (*args, limite + 1, max(0, desplazar))).fetchall()
    cuenta = {k: n for k, n in c.execute("SELECT clase, COUNT(*) FROM plan_conocimiento WHERE cliente=? AND activo=1 GROUP BY clase", (cliente,))}
    tonos = [{"tono": t or "La voz de siempre", "n": n} for t, n in c.execute(
        "SELECT tono, COUNT(*) AS n FROM plan_conocimiento WHERE cliente=? AND clase='aprobado' AND activo=1 GROUP BY tono ORDER BY n DESC LIMIT 4", (cliente,))]
    por_tipo = {t: n for t, n in c.execute("SELECT tipo, COUNT(*) FROM plan_conocimiento WHERE cliente=? AND activo=? GROUP BY tipo", (cliente, 0 if clase == "quitado" else 1))}
    return {"entradas": [_entrada(f) for f in filas[:limite]], "hay_mas": len(filas) > limite,
            "cuenta": {"aprobado": cuenta.get("aprobado", 0), "editado": cuenta.get("editado", 0), "ajuste": cuenta.get("ajuste", 0),
                       "quitado": c.execute("SELECT COUNT(*) FROM plan_conocimiento WHERE cliente=? AND activo=0", (cliente,)).fetchone()[0]},
            "tonos": tonos, "tipos": por_tipo, "diagramaciones": resumen(c, cliente)["diagramaciones"]}


def poner_activo(c, cliente: str, eid: int, activo: bool, por: str) -> bool:
    """Quita una entrada de lo que se aprende (o la vuelve a poner). False si la entrada no es de esa marca."""
    f = c.execute("SELECT id FROM plan_conocimiento WHERE id=? AND cliente=?", (eid, cliente)).fetchone()
    if not f:
        return False
    if activo:
        c.execute("UPDATE plan_conocimiento SET activo=1, quitado_por=NULL, quitado_en=NULL WHERE id=?", (eid,))
    else:
        c.execute("UPDATE plan_conocimiento SET activo=0, quitado_por=?, quitado_en=? WHERE id=?", (por, time.time(), eid))
    return True


def olvidar_diag(c, cliente: str, tipo: str, campana: str, diag: int) -> bool:
    """El equipo no quiere que se siga prefiriendo esta disposición para ese tipo de campaña."""
    return c.execute("UPDATE plan_pref SET n=0, actualizado=? WHERE cliente=? AND tipo=? AND campana=? AND diag=? AND n>0", (time.time(), cliente, tipo, campana, diag)).rowcount > 0


def olvidar(c, cliente: str):
    c.execute("DELETE FROM plan_pref WHERE cliente=?", (cliente,))
    c.execute("DELETE FROM plan_conocimiento WHERE cliente=?", (cliente,))
