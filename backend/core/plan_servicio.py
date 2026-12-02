"""Plan de medios de Jumbo y de Metro: de un Excel del cliente a un Excel limpio con copys y wireframes.

Un «plan» es una subida. Se limpia al instante (solo la marca del plan, una sola lista) y se parte en «piezas»: un spot, una cuña,
una dinámica digital, un mail. El copy de cada pieza se redacta aparte (generar) y se puede editar o regenerar."""
from __future__ import annotations
import io
import json
import re
import secrets
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from .. import config
from ..db.conexion import db
from . import plan_mailing as ML, plan_wire_easy as WE
from . import (plan_aprendizaje as AP, plan_branding as B, plan_cm as CM, plan_excel as X, plan_export as XE, plan_ia as IA, plan_marca as PM, plan_ppt as PPT, plan_look as LK, plan_ppt_cliente as PPTC, plan_ppt_tarjeta as PPTT,
               plan_referencias as RF, plan_tarjeta as PT, plan_wire as W, plan_wire_tarjeta as WT, plan_word as WD)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS plan(
  id INTEGER PRIMARY KEY, cliente TEXT NOT NULL DEFAULT 'jumbo', nombre TEXT NOT NULL, ruta TEXT NOT NULL,
  creado_por INTEGER NOT NULL, creado_en REAL NOT NULL, estado TEXT NOT NULL DEFAULT 'limpio',
  progreso REAL NOT NULL DEFAULT 0, mensaje TEXT NOT NULL DEFAULT '', meta TEXT NOT NULL DEFAULT '{}',
  archivo_export TEXT, exportado_en REAL, archivado_en REAL);
CREATE TABLE IF NOT EXISTS plan_pieza(
  id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES plan(id) ON DELETE CASCADE, orden INTEGER NOT NULL,
  hoja TEXT NOT NULL, tipo TEXT NOT NULL, filas TEXT NOT NULL, copy TEXT, origen TEXT,
  avisos TEXT NOT NULL DEFAULT '[]', estado TEXT NOT NULL DEFAULT 'pendiente', mensaje TEXT NOT NULL DEFAULT '',
  actualizado REAL, versiones TEXT NOT NULL DEFAULT '[]');
CREATE INDEX IF NOT EXISTS ix_plan_pieza ON plan_pieza(plan_id, orden);
"""
TIPOS_COPY = ("spot", "cuna", "digital", "social", "whatsapp", "mail", *CM.TIPOS)
MAX_COPYS = 5          # opciones de copy que se pueden pedir por categoría
OPCIONES_DEFECTO = {"duracion_spot": 10, "duracion_cuna": 20, "tono": "defecto", "tono_texto": "", "instrucciones": "",
                    "n_copys": {t: 1 for t in TIPOS_COPY}, "campana": ""}
LIMITE_MB = 15
LIMITE_DESCOMPRIMIDO_MB = 200
MAX_VERSIONES = 8      # versiones anteriores que se guardan por pieza
_vivos: set[int] = set()   # planes que se están redactando ahora (evita lanzar dos veces)


class ErrorPlan(Exception):
    def __init__(self, msg: str, codigo: int = 422):
        super().__init__(msg)
        self.codigo = codigo


def al_arrancar(c):
    """Si el servidor se reinició mientras se redactaba, el hilo murió: el plan no puede quedar «generando» para siempre."""
    c.execute("UPDATE plan SET estado='error', progreso=1, mensaje='La redacción se interrumpió porque el servidor se reinició. Pulsa Reintentar.' WHERE estado='generando'")
    # WhatsApp pasó a llevar copy: las piezas de planes anteriores esperan su propuesta en vez de quedar «sin copy»
    c.execute("UPDATE plan_pieza SET estado='pendiente' WHERE tipo='whatsapp' AND estado='sin_copy'")
    _traer_aprobados(c)


def _traer_aprobados(c):
    """Los copys que se aprobaron antes de que existiera la bitácora (tabla plan_aprobado) pasan a ella, una sola vez, para que el equipo los vea y los pueda quitar.
    Una fila rara se salta (con el nombre de la hoja de título): esto corre al arrancar y no puede tumbar el servidor."""
    if c.execute("SELECT 1 FROM ajuste WHERE clave='conocimiento_migrado'").fetchone():
        return
    for a in c.execute("SELECT a.plan_id, a.zid, a.tipo, a.copy, a.ts, p.cliente, p.nombre, p.meta, z.hoja, z.filas, z.origen FROM plan_aprobado a "
                       "JOIN plan p ON p.id=a.plan_id LEFT JOIN plan_pieza z ON z.id=a.zid").fetchall():
        if a["cliente"] not in PM.MARCAS or c.execute("SELECT 1 FROM plan_conocimiento WHERE clase='aprobado' AND plan_id=? AND zid=?", (a["plan_id"], a["zid"])).fetchone():
            continue
        try:
            m = json.loads(a["meta"] or "{}")
            op = {**OPCIONES_DEFECTO, **m.get("opciones", {}), "marca": a["cliente"]}
            try:
                titulo = _titulo(json.loads(a["filas"]), a["tipo"], a["hoja"] or "")
            except Exception:
                titulo = a["hoja"] or ""
            c.execute("INSERT INTO plan_conocimiento(cliente, plan_id, plan_nombre, zid, titulo, tipo, clase, copy, origen, tono, campana, por, ts) VALUES(?,?,?,?,?,?,'aprobado',?,?,?,?,?,?)",
                      (a["cliente"], a["plan_id"], a["nombre"], a["zid"], titulo, a["tipo"], a["copy"], a["origen"] or "ia", IA.etiqueta_tono(op), op["campana"],
                       (m.get("aprobado") or {}).get("por", ""), a["ts"]))
        except Exception:
            continue
    c.execute("INSERT OR IGNORE INTO ajuste(clave, valor) VALUES('conocimiento_migrado', '1')")


# ---------------------------------------------------------------------------- lectura
def _meta(r) -> dict:
    return json.loads(r["meta"] or "{}")


def _plan_row(c, pid: int):
    r = c.execute("SELECT p.*, u.nombre AS autor FROM plan p LEFT JOIN usuario u ON u.id=p.creado_por WHERE p.id=?", (pid,)).fetchone()
    if not r:
        raise ErrorPlan("No encuentro ese plan.", 404)
    return r


def _titulo(dinamicas: list[list[dict]], tipo: str, hoja: str) -> str:
    if tipo in CM.TIPOS:
        return CM.titulo(dinamicas[0][0])
    if tipo == "tarjeta_portada":
        return "Portada de la campaña"
    if tipo == "tarjeta":
        b = dinamicas[0][0]
        t = re.sub(r"\s+", " ", str(b.get("producto") or hoja)).strip()
        return f"{str(b.get('cadena', '')).capitalize()} · " + (t[:72] + "…" if len(t) > 72 else t)
    if tipo == "mail":
        return f"Mail · {len(dinamicas)} dinámicas"
    b = dinamicas[0][0]
    t = (b["texto_llamado"] if b["llamado"] else (b["desc_folleto"] or b["desc_sistema"])) or hoja
    t = re.sub(r"\s+", " ", t).strip()
    return ("Llamado: " if b["llamado"] else "") + (t[:72] + "…" if len(t) > 72 else t)


def _resumen_dinamica(g: list[dict]) -> dict:
    b = g[0]
    if b.get("biblia") == CM.BIBLIA:      # una fila del cuadro de materiales: el formato con sus especificaciones, tal cual
        return dict(b)
    if b.get("biblia") == "tarjeta":
        return {"llamado": False, "no": b.get("pagina") or "", "seccion": "", "marca": "", "nombre": str(b.get("producto") or ""), "texto": "", "bullets": [],
                "pvp_regular": None, "pvp_oferta": None, "pvp_tmc": b.get("pvp_tmc"), "unidades": b.get("unidades") or "", "garantia": "",
                "vigencia": b.get("vigencia") or "", "obs_agencia": "", "foto": "", "apoyo": [], "biblia": "tarjeta", "legales": b.get("legales") or "",
                "cadena": b.get("cadena", ""), "nomenclatura": b.get("nomenclatura", ""), "con_captura": bool(b.get("captura")),
                "descuento": b.get("tmc_dto"), "pague": b.get("pague_tmc"), "lleve": b.get("lleve_tmc"), "n": b.get("n"), "cadenas": b.get("cadenas", [])}
    return {"llamado": b["llamado"], "no": b["no"], "seccion": b["seccion"], "marca": b["marca"],
            "nombre": W._nombre(g), "texto": b.get("texto_llamado", ""), "bullets": W._bullets(g),
            "pvp_regular": b["pvp_regular"], "pvp_oferta": b["pvp_oferta"], "pvp_tmc": b["pvp_tmc"],
            "unidades": b["unidades"], "garantia": b["garantia"], "vigencia": b["vigencia"],
            "obs_agencia": b["obs_agencia"], "foto": b["foto"], "apoyo": [p["desc_sistema"] for p in g[1:]],
            "biblia": b.get("biblia", ""), "legales": (b.get("extras") or {}).get("Legales", "")}


def _resumen_copy(tipo: str, copy: dict) -> str:
    """Una línea para reconocer una versión sin abrirla."""
    if tipo in ("spot", "cuna"):
        t = copy.get("locucion", "")
    elif tipo == "tarjeta":
        t = " · ".join(x for x in (copy.get("porcentaje"), copy.get("descripcion")) if x)
    elif tipo == "tarjeta_portada":
        t = " · ".join(x for x in (copy.get("hasta"), copy.get("vigencia")) if x)
    elif tipo == "whatsapp":
        t = " · ".join(x for x in (copy.get("titular"), copy.get("oferta")) if x)
    elif tipo == "digital":
        t = " · ".join(x for x in (copy.get("ap_titular"), copy.get("pr_titular")) if x)
    elif tipo == "social":
        t = " · ".join(x for x in (copy.get("vp_titulo"), copy.get("sr_1_pantalla")) if x)
    elif tipo in CM.TIPOS:
        t = CM.resumen(copy)
    else:
        t = " · ".join(x for x in (copy.get("asunto"), copy.get("hero_titular")) if x)
    t = re.sub(r"\s+", " ", t or "").strip()
    return t[:150] + "…" if len(t) > 150 else t


def _archivar(r, versiones: list) -> list:
    """Pone el copy actual de la pieza al frente de sus versiones anteriores (las más viejas se van cayendo)."""
    if r["copy"]:
        versiones = [{"n": int(time.time() * 1000), "copy": json.loads(r["copy"]), "origen": r["origen"],
                      "avisos": json.loads(r["avisos"] or "[]"), "ts": r["actualizado"] or time.time()}] + versiones
    return versiones[:MAX_VERSIONES]


def _n_copys(opciones: dict, tipo: str) -> int:
    n = (opciones.get("n_copys") or {}).get(tipo, 1)
    return n if isinstance(n, int) and 1 <= n <= MAX_COPYS else 1


def _alternativas(r) -> list[dict]:
    """Las opciones de copy de la pieza. Una pieza de antes de las opciones tiene su copy y nada más: ese copy es su única opción."""
    alts = json.loads(r["alternativas"] or "[]")
    if not alts and r["copy"]:
        alts = [{"copy": json.loads(r["copy"]), "origen": r["origen"], "avisos": json.loads(r["avisos"] or "[]")}]
    return alts


def _defectos(c, pid: int) -> dict:
    """La disposición con la que arranca cada tipo de pieza en este plan (lo aprendido, o una que cambia según la campaña)."""
    p = _plan_row(c, pid)
    campana = {**OPCIONES_DEFECTO, **_meta(p).get("opciones", {})}["campana"]
    return {t: AP.diag_defecto(c, p["cliente"], t, campana, p["nombre"]) for t in ("digital", "mail")}


def _diag_de(r, defectos: dict) -> int:
    n = W.n_diagramaciones(r["tipo"])
    d = r["diag"] if r["diag"] is not None else defectos.get(r["tipo"], 0)
    return d % n if n else 0


def _con_wireframe(tipo: str, cliente: str = "") -> bool:
    """Las piezas que tienen boceto: las del plan de medios, las de Tarjeta y los formatos del cuadro de Easy (menos la radio)."""
    return tipo in ("digital", "social", "whatsapp", "mail", "tarjeta", "tarjeta_portada") or (cliente == "easy" and WE.tiene(tipo))


def pieza_json(r, defectos: dict | None = None, cliente: str = "") -> dict:
    din = json.loads(r["filas"])
    tipo = r["tipo"]
    n_bl = len(din) if tipo == "mail" else 0
    copy = json.loads(r["copy"]) if r["copy"] else None
    alts = _alternativas(r)
    out = {"id": r["id"], "orden": r["orden"], "hoja": r["hoja"], "tipo": tipo, "tipo_nombre": X.TIPOS.get(tipo, tipo),
           "con_copy": tipo in X.CON_COPY, "titulo": _titulo(din, tipo, r["hoja"]), "estado": r["estado"], "mensaje": r["mensaje"],
           "origen": r["origen"], "avisos": json.loads(r["avisos"] or "[]"), "copy": copy,
           "campos": CM.campos_pieza(tipo, din[0][0]) if tipo in CM.TIPOS else IA.campos_de(tipo, n_bl), "wireframe": _con_wireframe(tipo, cliente), "ia": tipo not in PT.TIPOS,
           "formatos": ["historia", "post"] if tipo in ("tarjeta", "tarjeta_portada") else [], "version": int((r["actualizado"] or 0) * 1000),
           "slot": min(r["slot"] or 0, max(len(alts) - 1, 0)),
           "alternativas": [{"slot": i, "origen": a["origen"], "resumen": _resumen_copy(tipo, a["copy"])} for i, a in enumerate(alts)] if len(alts) > 1 else [],
           "versiones": [{"n": v["n"], "origen": v["origen"], "ts": v["ts"], "resumen": _resumen_copy(tipo, v["copy"])} for v in json.loads(r["versiones"] or "[]")],
           "dinamicas": [_resumen_dinamica(g) for g in din]}
    if tipo in ("digital", "mail") and defectos is not None:
        n = W.n_diagramaciones(tipo)
        out.update({"diag": _diag_de(r, defectos), "diag_elegida": r["diag"] is not None,
                    "diagramaciones": [{"nombre": W.nombre_diagramacion(tipo, i)[0], "desc": W.nombre_diagramacion(tipo, i)[1]} for i in range(n)]})
    return out


def _pieza(c, pid: int, zid: int) -> dict:
    cliente = (c.execute("SELECT cliente FROM plan WHERE id=?", (pid,)).fetchone() or {"cliente": ""})["cliente"]
    return pieza_json(c.execute("SELECT * FROM plan_pieza WHERE id=?", (zid,)).fetchone(), _defectos(c, pid), cliente)


def detalle(pid: int) -> dict:
    with db() as c:
        p = _plan_row(c, pid)
        defectos = _defectos(c, pid)
        piezas = [pieza_json(r, defectos, p["cliente"]) for r in c.execute("SELECT * FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,))]
        aprobado = _aprobacion(c, p)
    m = _meta(p)
    return {"id": p["id"], "nombre": p["nombre"], "autor": p["autor"], "creado_en": p["creado_en"], "estado": p["estado"],
            "progreso": p["progreso"], "mensaje": p["mensaje"], "archivo_export": bool(p["archivo_export"]), "exportado_en": p["exportado_en"],
            "archivado_en": p["archivado_en"],
            "cliente": p["cliente"], "generaciones": m.get("generaciones", []),
            "biblia": m.get("biblia", "electro"), "biblias": X.BIBLIAS, "desde": m.get("desde"), "hasta": m.get("hasta"), "aprobado": aprobado, "hojas": m.get("hojas", []), "descartadas": len(m.get("descartadas", [])), "descartadas_antes": sum(1 for d in m.get("descartadas", []) if str(d.get("agrupado", "")).startswith("Antes del")),
            "descartadas_despues": sum(1 for d in m.get("descartadas", []) if str(d.get("agrupado", "")).startswith("Después del")), "descartadas_detalle": m.get("descartadas", [])[:60],
            "avisos": m.get("avisos", []), "ignoradas": m.get("ignoradas", []), "opciones": {**OPCIONES_DEFECTO, **m.get("opciones", {})},
            "marca": PM.de(p["cliente"])["nombre"] if p["cliente"] in PM.MARCAS else "", "tonos": IA.tonos(p["cliente"]), "max_copys": MAX_COPYS, "branding": _branding_publico(m), "referencias": _referencias_publicas(m), "referencias_max": RF.MAX_ARCHIVOS, "ia_activa": bool(IA.clave()),
            "tipos": {k: v for k, v in X.TIPOS.items() if k not in PT.TIPOS and k not in CM.TIPOS}, "campana_excel": m.get("campana_excel", ""),
            "compaginada": {k: v for k, v in (m.get("compaginada") or {}).items() if k != "ruta"} or None,
            "con_compaginada": m.get("biblia") == CM.BIBLIA and p["cliente"] in CM.CON_COMPAGINADA, "piezas": piezas}


def listar(cliente: str = "jumbo", biblia: str = "") -> list[dict]:
    """Los planes de la marca. Los cuadros de materiales y los mailings tienen cada uno su propia lista (su módulo es otro): `biblia` es la suya;
    vacía, la del plan de medios (todo lo que no es cuadro ni mailing)."""
    filtro = ("COALESCE(json_extract(p.meta, '$.biblia'), '') = ?", (biblia,)) if biblia in CM.BIBLIAS_CM else \
        (f"COALESCE(json_extract(p.meta, '$.biblia'), '') NOT IN ({','.join('?' * len(CM.BIBLIAS_CM))})", CM.BIBLIAS_CM)
    with db() as c:
        out = []
        for p in c.execute("SELECT p.*, u.nombre AS autor FROM plan p LEFT JOIN usuario u ON u.id=p.creado_por WHERE p.cliente=? AND p.oculto_en IS NULL "
                           f"AND {filtro[0]} ORDER BY p.creado_en DESC LIMIT 100", (cliente, *filtro[1])):
            n = c.execute("SELECT COUNT(*) FROM plan_pieza WHERE plan_id=?", (p["id"],)).fetchone()[0]
            out.append({"id": p["id"], "nombre": p["nombre"], "autor": p["autor"], "creado_en": p["creado_en"], "estado": p["estado"],
                        "piezas": n, "exportado_en": p["exportado_en"], "biblia": _meta(p).get("biblia", "electro"),
                        "generaciones": [g["id"] for g in _meta(p).get("generaciones", [])],
                        "aprobado": bool((_aprobacion(c, p) or {}).get("vigente"))})
    return out


def ocultar(pid: int, oculto: bool):
    """Saca un plan de prueba de la lista sin borrarlo: sigue en la base y se vuelve a mostrar con oculto=False."""
    with db() as c:
        _plan_row(c, pid)
        c.execute("UPDATE plan SET oculto_en=? WHERE id=?", (time.time() if oculto else None, pid))


# ---------------------------------------------------------------------------- creación
def _guardar_piezas(c, pid: int, piezas: list[dict]):
    c.execute("DELETE FROM plan_pieza WHERE plan_id=?", (pid,))
    for p in piezas:
        c.execute("INSERT INTO plan_pieza(plan_id,orden,hoja,tipo,filas,estado,actualizado) VALUES(?,?,?,?,?,?,?)",
                  (pid, p["orden"], p["hoja"], p["tipo"], json.dumps(p["dinamicas"], ensure_ascii=False, default=str),
                   "pendiente" if p["tipo"] in X.CON_COPY else "sin_copy", time.time()))


def _desde_de(meta: dict) -> date | None:
    """El día desde el que se tomó un calendario del mes (queda guardado: al releer el archivo no cambia con los días)."""
    try:
        return date.fromisoformat(meta.get("desde") or "")
    except ValueError:
        return None


def _hasta_de(meta: dict) -> date | None:
    """El día hasta el que se tomó un calendario del mes (si se puso; queda guardado igual que el «desde»)."""
    try:
        return date.fromisoformat(meta.get("hasta") or "")
    except ValueError:
        return None


def _leer_con_tipos(ruta: Path, tipos: dict, biblia: str = "electro", marca: str = PM.DEFECTO, desde: date | None = None, hasta: date | None = None) -> tuple[dict, list[dict]]:
    r = X.limpiar_biblia(ruta, biblia, marca, desde, hasta)
    for h in r["hojas"]:
        if h["nombre"] in tipos and tipos[h["nombre"]] in X.TIPOS:
            h["tipo"] = tipos[h["nombre"]]
    return r, X.armar_piezas(r["hojas"])


def _meta_de(r: dict, tipos: dict, opciones: dict, biblia: str = "electro") -> dict:
    meta = {"biblia": r.get("biblia", biblia), "hojas": [{k: h[k] for k in ("nombre", "tipo", "tipo_detectado", "total", "jumbo")} for h in r["hojas"]],
            "descartadas": r["descartadas"], "avisos": r["avisos"], "ignoradas": r["ignoradas"], "tipos": tipos, "opciones": opciones}
    if r.get("desde"):
        meta["desde"] = r["desde"]
    if r.get("hasta"):
        meta["hasta"] = r["hasta"]
    return meta


def crear(nombre: str, contenido: bytes, usuario_id: int, biblia: str = "electro", cliente: str = PM.DEFECTO, desde: str = "", hasta: str = "") -> int:
    if cliente not in PM.MARCAS or (biblia not in CM.BIBLIAS_CM and cliente not in PM.CON_PLAN):
        raise ErrorPlan("Ese cliente no tiene plan de medios.")
    if biblia in CM.BIBLIAS_CM and not CM.modulo_de(biblia, cliente):
        raise ErrorPlan("Esa marca no tiene cuadro de materiales." if biblia == CM.BIBLIA else "Esa marca no tiene mailings.")
    if biblia not in X.BIBLIAS and biblia not in CM.BIBLIAS_CM:
        raise ErrorPlan("Elige primero si el Excel es de Electro, de Food o el calendario del mes.")
    try:
        desde_d = date.fromisoformat(desde) if desde else None       # sin día, un calendario del mes toma desde hoy
    except ValueError:
        raise ErrorPlan("El día desde el que se toma el calendario no es una fecha válida.")
    try:
        hasta_d = date.fromisoformat(hasta) if hasta else None       # sin día, toma hasta el final del calendario
    except ValueError:
        raise ErrorPlan("El día hasta el que se toma el calendario no es una fecha válida.")
    ruta = _guardar_xlsx(nombre, contenido, "Word .docx" if biblia == ML.BIBLIA else "Excel .xlsx")
    try:
        if biblia == ML.BIBLIA:        # el mailing de Easy: el Word de la solicitud, una sola pieza (sus fotos quedan en uploads/plan-mail)
            r = ML.leer(ruta, config.UPLOADS / "plan-mail" / ruta.stem)
            r.update({"hojas": [], "descartadas": [], "ignoradas": [], "campana": r.get("nombre", "")})
            piezas = [ML.pieza(r, nombre)]
        elif biblia == CM.BIBLIA:
            r = CM.leer(ruta, PM.de(cliente)["nombre"])
            piezas = r["piezas"]
        else:
            r, piezas = _leer_con_tipos(ruta, {}, biblia, cliente, desde_d, hasta_d)
    except ValueError as e:
        ruta.unlink(missing_ok=True)
        raise ErrorPlan(str(e))
    # si todas las piezas de un medio traen la misma duración («10 segundos»), el plan nace con ella
    opciones = {**OPCIONES_DEFECTO, **PM.de(cliente).get("opciones", {}), **{f"duracion_{k}": v for k, v in (r.get("duraciones") or {}).items()}}
    with db() as c:
        meta = _meta_de(r, {}, opciones, biblia)
        if biblia in CM.BIBLIAS_CM:
            meta["campana_excel"] = r.get("campana", "")
        cur = c.execute("INSERT INTO plan(cliente,nombre,ruta,creado_por,creado_en,meta) VALUES(?,?,?,?,?,?)",
                        (cliente, Path(nombre).name, str(ruta), usuario_id, time.time(),
                         json.dumps(meta, ensure_ascii=False, default=str)))
        pid = cur.lastrowid
        _guardar_piezas(c, pid, piezas)
    return pid


def _guardar_xlsx(nombre: str, contenido: bytes, que: str = "Excel .xlsx") -> Path:
    """Revisa que sea un .xlsx (o un .docx: también es un zip) sano, por tamaño y «bomba zip», y lo guarda en uploads/plan con la hora delante."""
    if not contenido[:4] == b"PK\x03\x04":
        raise ErrorPlan(f"Ese archivo no es un {que}." + (" Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx." if "xlsx" in que else
                                                         " Si es un .doc antiguo, ábrelo en Word y guárdalo como .docx."))
    if len(contenido) > LIMITE_MB * 1024 * 1024:
        raise ErrorPlan(f"El archivo pesa más de {LIMITE_MB} MB. Un plan de medios no debería pesar tanto.")
    # Un .xlsx es un zip: se mira cuánto ocupa descomprimido antes de abrirlo (una «bomba zip» pesa poco y se expande a gigas).
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            piezas = z.infolist()
            if len(piezas) > 2000 or sum(i.file_size for i in piezas) > LIMITE_DESCOMPRIMIDO_MB * 1024 * 1024:
                raise ErrorPlan("Ese Excel es demasiado grande por dentro para un plan de medios. Revisa que sea el archivo correcto.")
    except zipfile.BadZipFile:
        raise ErrorPlan("Ese archivo no es un Excel .xlsx válido. Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx.")
    carpeta = config.UPLOADS / "plan"
    carpeta.mkdir(parents=True, exist_ok=True)
    seguro = re.sub(r"[^\w\-. ]+", "", Path(nombre).name, flags=re.U).strip() or "plan.xlsx"
    ruta = carpeta / f"{int(time.time())}-{seguro}"
    ruta.write_bytes(contenido)
    return ruta


def _cuadro_sin_textos(c, pid: int):
    """La compaginada rearma las piezas del cuadro: solo se puede antes de escribir textos."""
    p = _plan_row(c, pid)
    m = _meta(p)
    if m.get("biblia") != CM.BIBLIA or p["cliente"] not in CM.CON_COMPAGINADA:
        raise ErrorPlan("La compaginada se sube en el cuadro de materiales de Jumbo.", 404)
    if p["estado"] == "generando" or c.execute("SELECT 1 FROM plan_pieza WHERE plan_id=? AND copy IS NOT NULL LIMIT 1", (pid,)).fetchone():
        raise ErrorPlan("Este cuadro ya tiene textos escritos. La compaginada se sube antes de generar: sube el cuadro de nuevo para usarla.", 409)
    return p, m


def cargar_compaginada(pid: int, nombre: str, contenido: bytes) -> dict:
    """Lee la compaginada del folleto y rearma el cuadro: cada dinámica por cada formato del Excel del cuadro."""
    ruta = _guardar_xlsx(nombre, contenido)
    try:
        r = CM.leer_compaginada(ruta)
    except ValueError as e:
        ruta.unlink(missing_ok=True)
        raise ErrorPlan(str(e))
    with db() as c:
        p, m = _cuadro_sin_textos(c, pid)
        base = m.get("formatos_base") or [{"orden": x["orden"], "hoja": x["hoja"], "tipo": x["tipo"], "dinamicas": json.loads(x["filas"])}
                                          for x in c.execute("SELECT orden, hoja, tipo, filas FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,))]
        piezas = CM.cruzar(base, r["grupos"])
        if len(piezas) > CM.MAX_PIEZAS:
            ruta.unlink(missing_ok=True)
            raise ErrorPlan(f"La compaginada da {len(r['grupos'])} dinámicas por {len(base)} formatos: {len(piezas)} piezas. El máximo es {CM.MAX_PIEZAS}: "
                            "divide la compaginada o el cuadro.")
        _guardar_piezas(c, pid, piezas)
        m["formatos_base"] = base
        m["compaginada"] = {"nombre": Path(nombre).name, "ruta": str(ruta), "paginas": r["paginas"], "avisos": r["avisos"], "formatos": len(base),
                            "grupos": [{"id": g["id"], "pagina": g["pagina"], "texto": g["texto"], "productos": len(g["productos"])} for g in r["grupos"]]}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return detalle(pid)


def quitar_compaginada(pid: int) -> dict:
    """Vuelve al cuadro tal como vino: un formato por fila del Excel."""
    with db() as c:
        p, m = _cuadro_sin_textos(c, pid)
        if m.get("formatos_base"):
            _guardar_piezas(c, pid, m["formatos_base"])
        m.pop("formatos_base", None)
        m.pop("compaginada", None)
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return detalle(pid)


def crear_tarjeta(campana_id: int, otra_id: int | None, usuario_id: int) -> int:
    """El plan de PPT de Tarjeta Cencosud a partir de una generación y, si se quiere, la de la otra cadena (Jumbo y Metro juntas).
    Cada dinámica confirmada es una pieza; además van la portada de la campaña y los textos complementarios de la pauta."""
    from . import servicio as SV
    ids = [campana_id] + ([otra_id] if otra_id else [])
    if len(set(ids)) != len(ids):
        raise ErrorPlan("Elige dos generaciones distintas.")
    gens, avisos = [], []
    for cid in ids:
        with db() as c:
            camp = c.execute("SELECT id, nombre, cadena, estado FROM campana WHERE id=?", (cid,)).fetchone()
        if not camp:
            raise ErrorPlan("No encuentro esa generación.", 404)
        if camp["estado"] not in ("revision", "exportada"):
            raise ErrorPlan(f"«{camp['nombre']}» todavía no está lista: termina de verificar sus dinámicas primero.", 409)
        _, filas, sin = SV.filas_confirmadas(cid)
        if not filas:
            raise ErrorPlan(f"«{camp['nombre']}» no tiene dinámicas confirmadas.", 409)
        if sin:
            avisos.append(f"«{camp['nombre']}»: {len(sin)} captura(s) sin cruce o sin revisar no entraron a la PPT.")
        gens.append({"id": cid, "cadena": camp["cadena"], "nombre": camp["nombre"], "filas": filas})
    if len({g["cadena"] for g in gens}) != len(gens):
        raise ErrorPlan("Para sumar otra generación elige una de la otra cadena (Jumbo con Metro).")
    gens.sort(key=lambda g: PT.CADENAS.index(g["cadena"]))
    todas = [f for g in gens for _, f, _ in g["filas"]]
    cadenas = [g["cadena"] for g in gens]
    linea1, linea2 = PT.titulo_portada(todas)
    nombre = f"Tarjeta · {PT.cadenas_nombres(cadenas)} · {(linea1 + ' ' + linea2).strip().lower()}"
    meta = {"biblia": "tarjeta", "hojas": [], "descartadas": [], "ignoradas": [], "avisos": avisos, "tipos": {}, "opciones": dict(OPCIONES_DEFECTO),
            "generaciones": [{"id": g["id"], "cadena": g["cadena"], "nombre": g["nombre"], "dinamicas": len(g["filas"])} for g in gens]}
    with db() as c:
        pid = c.execute("INSERT INTO plan(cliente,nombre,ruta,creado_por,creado_en,meta) VALUES('tarjeta',?,?,?,?,?)",
                        (nombre, "", usuario_id, time.time(), json.dumps(meta, ensure_ascii=False, default=str))).lastrowid
    carpeta = config.UPLOADS / "plan-tarjeta" / str(pid)
    carpeta.mkdir(parents=True, exist_ok=True)
    piezas, k = [], 0
    portada = {"biblia": "tarjeta", "cadenas": cadenas, "base": PT.base_portada(todas), "hasta": PT.maximo_descuento(todas)}
    piezas.append({"hoja": "Portada", "tipo": "tarjeta_portada", "dinamicas": [[portada]]})
    for g in gens:
        for _, fila, ruta in g["filas"]:
            k += 1
            nombre_cap = ""
            try:
                mini = WT.miniatura_captura(Path(ruta).read_bytes()) if ruta else None
            except OSError:
                mini = None
            if mini:
                nombre_cap = f"c{k}.jpg"
                (carpeta / nombre_cap).write_bytes(mini)
            fila = {**fila, "biblia": "tarjeta", "cadena": g["cadena"], "captura": nombre_cap}
            piezas.append({"hoja": g["cadena"].capitalize(), "tipo": "tarjeta", "dinamicas": [[fila]]})
    for i, p in enumerate(piezas):
        p["orden"] = i
    with db() as c:
        _guardar_piezas(c, pid, piezas)
        # Aquí no se redacta nada: el texto de cada pieza sale de la matriz (la columna «producto», igual que la captura) y el plan nace listo.
        for r in c.execute("SELECT * FROM plan_pieza WHERE plan_id=?", (pid,)).fetchall():
            din = json.loads(r["filas"])
            copy, origen = IA.generar(r["tipo"], din, {})
            el = {"copy": copy, "origen": origen, "avisos": IA.validar(r["tipo"], copy, din, {})}
            c.execute("UPDATE plan_pieza SET copy=?, origen=?, avisos=?, alternativas=?, slot=0, estado='listo', mensaje='', actualizado=? WHERE id=?",
                      (json.dumps(copy, ensure_ascii=False), origen, json.dumps(el["avisos"], ensure_ascii=False), json.dumps([el], ensure_ascii=False), time.time(), r["id"]))
        c.execute("UPDATE plan SET estado='listo', progreso=1, mensaje='' WHERE id=?", (pid,))
    return pid


def cambiar_tipo(pid: int, hoja: str, tipo: str):
    if tipo not in X.TIPOS:
        raise ErrorPlan("Tipo de hoja no válido.")
    with db() as c:
        p = _plan_row(c, pid)
        if p["estado"] != "limpio":
            raise ErrorPlan("El tipo de hoja solo se cambia antes de generar. Sube el archivo de nuevo si necesitas otro.", 409)
        m = _meta(p)
        if m.get("biblia") in CM.BIBLIAS_CM:
            raise ErrorPlan("En el cuadro de materiales cada formato ya sabe qué es: no hay tipo de hoja que cambiar.", 409)
        tipos = {**m.get("tipos", {}), hoja: tipo}
        r, piezas = _leer_con_tipos(Path(p["ruta"]), tipos, m.get("biblia", "electro"), p["cliente"], _desde_de(m), _hasta_de(m))
        if hoja not in {h["nombre"] for h in r["hojas"]}:
            raise ErrorPlan("Esa hoja no existe en el archivo.", 404)
        nuevo = _meta_de(r, tipos, m.get("opciones", dict(OPCIONES_DEFECTO)), m.get("biblia", "electro"))
        for k in ("branding", "referencias"):
            if m.get(k):
                nuevo[k] = m[k]      # el branding y las referencias sobreviven a corregir el tipo de una hoja
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(nuevo, ensure_ascii=False, default=str), pid))
        _guardar_piezas(c, pid, piezas)


def cambiar_fechas(pid: int, desde: str, hasta: str = ""):
    """Vuelve a leer el calendario del mes con otras fechas. Solo antes de generar (como el tipo de hoja): después ya hay textos escritos
    y se perderían; en ese caso se sube el archivo de nuevo. Lo demás del plan (tono, instrucciones, duraciones, branding y referencias) se conserva."""
    try:
        desde_d = date.fromisoformat(desde) if desde else None
    except ValueError:
        raise ErrorPlan("El día desde el que se toma el calendario no es una fecha válida.")
    try:
        hasta_d = date.fromisoformat(hasta) if hasta else None
    except ValueError:
        raise ErrorPlan("El día hasta el que se toma el calendario no es una fecha válida.")
    with db() as c:
        p = _plan_row(c, pid)
        m = _meta(p)
        if m.get("biblia") != "mes":
            raise ErrorPlan("Las fechas solo se cambian en un plan que viene del calendario del mes.", 409)
        if p["estado"] != "limpio":
            raise ErrorPlan("Las fechas solo se cambian antes de generar los textos. Sube el archivo de nuevo si necesitas otras.", 409)
        if not Path(p["ruta"]).exists():
            raise ErrorPlan("El Excel de este plan ya pasó al backup. Sube el archivo de nuevo con las fechas que quieres.", 409)
        try:
            r, piezas = _leer_con_tipos(Path(p["ruta"]), m.get("tipos", {}), "mes", p["cliente"], desde_d, hasta_d)
        except ValueError as e:
            raise ErrorPlan(str(e))
        nuevo = _meta_de(r, m.get("tipos", {}), m.get("opciones", dict(OPCIONES_DEFECTO)), "mes")
        for k in ("branding", "referencias"):
            if m.get(k):
                nuevo[k] = m[k]
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(nuevo, ensure_ascii=False, default=str), pid))
        _guardar_piezas(c, pid, piezas)


def cambiar_opciones(pid: int, spot: int, cuna: int, tono: str | None = None, tono_texto: str | None = None, instrucciones: str | None = None,
                     n_copys: dict | None = None, campana: str | None = None):
    for v, lo, hi, n in ((spot, 5, 60, "del spot"), (cuna, 5, 90, "de la cuña")):
        if not isinstance(v, int) or not lo <= v <= hi:
            raise ErrorPlan(f"La duración {n} debe estar entre {lo} y {hi} segundos.")
    nuevas = {"duracion_spot": spot, "duracion_cuna": cuna}
    if tono is not None:
        if tono not in IA.TONOS:
            raise ErrorPlan("Ese tono no existe. Elige uno de la lista.")
        nuevas["tono"] = tono
    if tono_texto is not None:
        nuevas["tono_texto"] = re.sub(r"\s+", " ", tono_texto).strip()
        if len(nuevas["tono_texto"]) > IA.LIMITE_TONO_TEXTO:
            raise ErrorPlan(f"Cuenta el tono en menos de {IA.LIMITE_TONO_TEXTO} letras.")
    if instrucciones is not None:
        nuevas["instrucciones"] = instrucciones.replace("\r", "").strip()
        if len(nuevas["instrucciones"]) > IA.LIMITE_INSTRUCCIONES:
            raise ErrorPlan(f"Las instrucciones pasan de {IA.LIMITE_INSTRUCCIONES} letras. Déjalas más cortas o sube el documento de branding.")
    if n_copys is not None:
        if not isinstance(n_copys, dict):
            raise ErrorPlan("Las opciones de copy por categoría no llegaron bien.")
        previo = {}
        for t in TIPOS_COPY:
            v = n_copys.get(t, 1)
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= MAX_COPYS:
                raise ErrorPlan(f"Las opciones de copy de {X.TIPOS.get(t, t).lower()} deben ser de 1 a {MAX_COPYS}.")
            previo[t] = v
        nuevas["n_copys"] = previo
    if campana is not None:
        nuevas["campana"] = re.sub(r"\s+", " ", campana).strip()
        if len(nuevas["campana"]) > 80:
            raise ErrorPlan("Cuenta de qué campaña es en menos de 80 letras.")
    with db() as c:
        p = _plan_row(c, pid)
        m = _meta(p)
        actuales = {**OPCIONES_DEFECTO, **m.get("opciones", {}), **nuevas}
        if actuales["tono"] == "otro" and not actuales["tono_texto"].strip():
            raise ErrorPlan("Escribe cómo quieres que suene, o elige otro tono de la lista.")
        m["opciones"] = actuales
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def _branding_publico(m: dict) -> dict | None:
    b = m.get("branding")
    return {"nombre": b["nombre"], "caracteres": len(b["texto"]), "recortado": bool(b.get("recortado"))} if b else None


def guardar_branding(pid: int, nombre: str, contenido: bytes):
    """Lee el documento de branding y deja su texto en el plan, para que la IA lo use como guía de estilo."""
    try:
        texto, recortado = B.extraer(nombre, contenido)
    except B.ErrorBranding as e:
        raise ErrorPlan(str(e))
    with db() as c:
        p = _plan_row(c, pid)
        m = _meta(p)
        m["branding"] = {"nombre": Path(nombre or "branding").name[:120], "texto": texto, "recortado": recortado}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def quitar_branding(pid: int):
    with db() as c:
        p = _plan_row(c, pid)
        m = _meta(p)
        m.pop("branding", None)
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


# ---------------------------------------------------------------------------- referencias y material extra
def _referencias_publicas(m: dict) -> list[dict]:
    return [{"id": r["id"], "nombre": r["nombre"], "tipo": r["tipo"], "kb": max(1, round(r["bytes"] / 1024)), "lee": len(r.get("texto") or ""),
             "por": r.get("por", ""), "ts": r.get("ts")} for r in m.get("referencias", [])]


def _carpeta_refs(pid: int) -> Path:
    return config.UPLOADS / "plan-refs" / str(pid)


def agregar_referencias(pid: int, archivos: list[tuple[str, bytes]], por: str) -> list[dict]:
    """Guarda varios archivos de referencia. Se revisan todos primero: si uno no sirve, no se guarda ninguno."""
    if not archivos:
        raise ErrorPlan("No llegó ningún archivo.")
    with db() as c:
        m = _meta(_plan_row(c, pid))
    actuales = m.get("referencias", [])
    if len(actuales) + len(archivos) > RF.MAX_ARCHIVOS:
        raise ErrorPlan(f"Un plan admite hasta {RF.MAX_ARCHIVOS} archivos de referencia. Quita alguno para subir más.")
    if sum(r["bytes"] for r in actuales) + sum(len(d) for _, d in archivos) > RF.MAX_TOTAL:
        raise ErrorPlan(f"Los archivos de referencia de un plan no pueden pasar de {RF.MAX_TOTAL // (1024 * 1024)} MB en total.")
    listos = []
    for nombre, datos in archivos:
        try:
            tipo, texto = RF.revisar(nombre, datos)
        except RF.ErrorReferencia as e:
            raise ErrorPlan(str(e))
        listos.append((nombre, datos, tipo, texto))
    carpeta = _carpeta_refs(pid)
    carpeta.mkdir(parents=True, exist_ok=True)
    nuevos = []
    for nombre, datos, tipo, texto in listos:
        rid = secrets.token_hex(6)
        seguro = RF.nombre_seguro(nombre)
        (carpeta / f"{rid}{Path(seguro).suffix.lower()}").write_bytes(datos)
        nuevos.append({"id": rid, "nombre": seguro, "tipo": tipo, "bytes": len(datos), "texto": texto, "por": por, "ts": time.time()})
    with db() as c:
        m = _meta(_plan_row(c, pid))
        m["referencias"] = m.get("referencias", []) + nuevos
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return nuevos


def _archivo_de_referencia(pid: int, rid: str) -> tuple[dict, Path]:
    with db() as c:
        m = _meta(_plan_row(c, pid))
    r = next((x for x in m.get("referencias", []) if x["id"] == rid), None)
    if not r:
        raise ErrorPlan("Ese archivo de referencia ya no está.", 404)
    return r, _carpeta_refs(pid) / f"{rid}{Path(r['nombre']).suffix.lower()}"


def ruta_referencia(pid: int, rid: str) -> tuple[Path, str, str]:
    r, ruta = _archivo_de_referencia(pid, rid)
    if not ruta.exists():
        raise ErrorPlan("El archivo ya no está en el servidor. Vuelve a subirlo.", 404)
    return ruta, r["nombre"], r["tipo"]


def quitar_referencia(pid: int, rid: str):
    r, ruta = _archivo_de_referencia(pid, rid)
    ruta.unlink(missing_ok=True)
    with db() as c:
        m = _meta(_plan_row(c, pid))
        m["referencias"] = [x for x in m.get("referencias", []) if x["id"] != rid]
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def _referencias_para_ppt(pid: int, m: dict) -> list[dict]:
    """Nombres de todos los archivos y, de las imágenes, una versión liviana para la lámina final."""
    from PIL import Image
    out = []
    for r in m.get("referencias", []):
        item = {"nombre": r["nombre"], "tipo": r["tipo"], "kb": max(1, round(r["bytes"] / 1024)), "imagen": None}
        ruta = _carpeta_refs(pid) / f"{r['id']}{Path(r['nombre']).suffix.lower()}"
        if r["tipo"] == "imagen" and ruta.exists() and sum(1 for o in out if o["imagen"]) < 6:
            try:
                with Image.open(ruta) as im:
                    im = im.convert("RGB")
                    im.thumbnail((900, 900))
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=80)
                    item["imagen"] = buf.getvalue()
            except Exception:
                pass
        out.append(item)
    return out


# ---------------------------------------------------------------------------- redacción
def _contexto(c, pid: int) -> dict | None:
    """Lo que la bitácora anota de un plan: su marca, su nombre, el tono y la campaña. None si el plan no aprende (Tarjeta saca el texto de la matriz)."""
    p = _plan_row(c, pid)
    if p["cliente"] not in PM.MARCAS:
        return None
    op = {**OPCIONES_DEFECTO, **_meta(p).get("opciones", {}), "marca": p["cliente"]}
    return {"cliente": p["cliente"], "pid": pid, "plan_nombre": p["nombre"], "tono": IA.etiqueta_tono(op), "campana": op["campana"]}


def _se_aprende(r) -> bool:
    """Un texto de ejemplo (sin llave de OpenAI) no enseña nada: solo lo que escribió la IA o una persona."""
    return bool(r["copy"]) and r["origen"] not in (None, "muestra", "datos", "sin_copy")


def _bloques_de(tipo: str, copy: dict) -> int:
    """Cuántos bloques tiene un mail, según los campos que trae su copy (b1_titular, b2_texto...)."""
    return max([int(m.group(1)) for k in copy for m in [re.match(r"^b(\d+)_", k)] if m] or [0]) if tipo == "mail" else 0


def _etiquetas(tipo: str, copy: dict) -> dict:
    return {f["clave"]: f["etiqueta"] for f in IA.campos_de(tipo, _bloques_de(tipo, copy))}


def _anotar_cambios(c, r, antes: dict, despues: dict, por: str, indicacion: str = "", campo: str | None = None):
    """Deja en la bitácora lo que cambió en una pieza: a mano (una entrada por campo) o con una indicación a la IA (una entrada con todos los cambios)."""
    ctx = _contexto(c, r["plan_id"])
    if not ctx or not _se_aprende(r):
        return
    din = json.loads(r["filas"])
    etiquetas = _etiquetas(r["tipo"], {**antes, **despues})
    titulo = _titulo(din, r["tipo"], r["hoja"])
    claves = [campo] if campo else [k for k in despues if k in etiquetas]
    cambios = [{"campo": k, "etiqueta": etiquetas.get(k, k), "antes": str(antes.get(k, "") or ""), "despues": str(despues.get(k, "") or "")} for k in claves]
    if indicacion.strip():
        AP.anotar_ajuste(c, cliente=ctx["cliente"], pid=ctx["pid"], plan_nombre=ctx["plan_nombre"], zid=r["id"], titulo=titulo, tipo=r["tipo"],
                         indicacion=indicacion, cambios=cambios, por=por, tono=ctx["tono"], campana=ctx["campana"])
    else:
        for x in cambios:
            AP.anotar_edicion(c, cliente=ctx["cliente"], pid=ctx["pid"], plan_nombre=ctx["plan_nombre"], zid=r["id"], titulo=titulo, tipo=r["tipo"],
                              campo=x["campo"], etiqueta=x["etiqueta"], antes=x["antes"], despues=x["despues"], por=por, tono=ctx["tono"], campana=ctx["campana"])


def _opciones(c, pid: int) -> dict:
    """Lo que la redacción necesita: las opciones del plan y, aparte, el texto del documento de branding si hay uno."""
    p = _plan_row(c, pid)
    m = _meta(p)
    return {**OPCIONES_DEFECTO, **m.get("opciones", {}), "marca": p["cliente"], "branding": (m.get("branding") or {}).get("texto", ""),
            "referencias": RF.texto_para_ia(m.get("referencias", []))}


def _redactar(pid: int, zid: int, indicacion: str = "", todas: bool = False, por: str = ""):
    """Redacta una pieza y guarda el resultado. Con `todas` escribe las N opciones que pidió el plan (la primera queda elegida);
    si no, vuelve a escribir solo la opción elegida (con `indicacion`, a partir de ella). Deja el error en la pieza si falla."""
    with db() as c:
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        if not r:
            raise ErrorPlan("No encuentro esa pieza.", 404)
        opciones = _opciones(c, pid)
        ejemplos = AP.ejemplos(c, r["tipo"], pid)
        lecciones = AP.lecciones(c, r["tipo"], pid, zid)
    din = json.loads(r["filas"])
    alts = _alternativas(r)
    slot = min(r["slot"] or 0, max(len(alts) - 1, 0))
    nuevas: list[dict] = []
    try:
        if todas:
            for _ in range(_n_copys(opciones, r["tipo"])):
                copy, origen = IA.generar(r["tipo"], din, opciones, ejemplos=ejemplos, previas=[x["copy"] for x in nuevas] or None, lecciones=lecciones)
                nuevas.append({"copy": copy, "origen": origen, "avisos": IA.validar(r["tipo"], copy, din, opciones)})
                if origen in ("muestra", "datos"):
                    break      # sin llave todas saldrían iguales: una sola, y el plan lo dice
        else:
            actual = json.loads(r["copy"]) if (indicacion.strip() and r["copy"]) else None
            otras = [x["copy"] for i, x in enumerate(alts) if i != slot]
            copy, origen = IA.generar(r["tipo"], din, opciones, indicacion, actual, otras or None, ejemplos, lecciones)
            nuevas.append({"copy": copy, "origen": origen, "avisos": IA.validar(r["tipo"], copy, din, opciones, indicacion)})
        estado, msg = "listo", ""
    except IA.ErrorIA as e:
        estado, msg = "error", str(e)
    with db() as c:
        if estado == "listo":
            versiones = _archivar(r, json.loads(r["versiones"] or "[]"))   # lo que había queda como versión anterior
            if todas:
                lista, slot = nuevas, 0
            else:
                lista = alts[:] or [None]
                lista[slot] = nuevas[0]
            el = lista[slot]
            c.execute("UPDATE plan_pieza SET copy=?, origen=?, avisos=?, alternativas=?, slot=?, versiones=?, estado='listo', mensaje='', actualizado=? WHERE id=?",
                      (json.dumps(el["copy"], ensure_ascii=False), el["origen"], json.dumps(el["avisos"], ensure_ascii=False),
                       json.dumps(lista, ensure_ascii=False), slot, json.dumps(versiones, ensure_ascii=False), time.time(), zid))
            if indicacion.strip() and r["copy"] and not todas:      # pidió un cambio concreto: queda lo que pidió y cómo cambió el texto
                _anotar_cambios(c, r, json.loads(r["copy"]), el["copy"], por, indicacion)
        elif not r["copy"]:   # si ya había un copy, un intento fallido no lo esconde: solo se avisa
            c.execute("UPDATE plan_pieza SET estado='error', mensaje=?, actualizado=? WHERE id=?", (msg, time.time(), zid))
    if estado == "error":
        raise IA.ErrorIA(msg)


def regenerar(pid: int, zid: int, indicacion: str = "", por: str = "") -> dict:
    """Otra versión de la opción elegida (sola, o a partir de lo que pide la persona). Las otras opciones de la pieza no se tocan."""
    indicacion = (indicacion or "").strip()
    if len(indicacion) > IA.LIMITE_INDICACION:
        raise ErrorPlan(f"Lo que quieres cambiar pasa de {IA.LIMITE_INDICACION} letras. Resúmelo un poco.")
    with db() as c:
        _sin_ia(c, pid)
    try:
        _redactar(pid, zid, indicacion, por=por)
    except IA.ErrorIA as e:
        raise ErrorPlan(str(e), 502)
    with db() as c:
        c.execute("UPDATE plan SET estado='listo', mensaje='' WHERE id=? AND estado IN ('limpio','error')", (pid,))
        return _pieza(c, pid, zid)


def _pieza_para_editar(c, pid: int, zid: int):
    _plan_row(c, pid)
    r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
    if not r:
        raise ErrorPlan("No encuentro esa pieza.", 404)
    return r


def _poner_en_slot(c, r, copy: dict, origen: str, avisos: list, versiones: list | None = None):
    """Guarda `copy` como la opción elegida de la pieza y deja `alternativas` al día: lo que se ve y lo que se descarga es siempre lo último."""
    alts = _alternativas(r) or [None]
    slot = min(r["slot"] or 0, len(alts) - 1)
    alts[slot] = {"copy": copy, "origen": origen, "avisos": avisos}
    c.execute("UPDATE plan_pieza SET copy=?, origen=?, avisos=?, alternativas=?, slot=?, versiones=?, estado='listo', mensaje='', actualizado=? WHERE id=?",
              (json.dumps(copy, ensure_ascii=False), origen, json.dumps(avisos, ensure_ascii=False), json.dumps(alts, ensure_ascii=False), slot,
               r["versiones"] if versiones is None else json.dumps(versiones, ensure_ascii=False), time.time(), r["id"]))


def elegir_opcion(pid: int, zid: int, slot: int) -> dict:
    with db() as c:
        r = _pieza_para_editar(c, pid, zid)
        alts = _alternativas(r)
        if not isinstance(slot, int) or not 0 <= slot < len(alts):
            raise ErrorPlan("Esa opción no existe.", 404)
        el = alts[slot]
        c.execute("UPDATE plan_pieza SET copy=?, origen=?, avisos=?, slot=?, actualizado=? WHERE id=?",
                  (json.dumps(el["copy"], ensure_ascii=False), el["origen"], json.dumps(el["avisos"], ensure_ascii=False), slot, time.time(), zid))
        return _pieza(c, pid, zid)


def ajustar_campo(pid: int, zid: int, campo: str, indicacion: str, por: str = "") -> dict:
    """Reescribe con IA un solo campo del copy elegido. Lo anterior queda en las versiones."""
    indicacion = (indicacion or "").strip()
    if not indicacion:
        raise ErrorPlan("Cuéntale a la IA qué quieres cambiar en este texto.")
    if len(indicacion) > IA.LIMITE_INDICACION:
        raise ErrorPlan(f"Lo que quieres cambiar pasa de {IA.LIMITE_INDICACION} letras. Resúmelo un poco.")
    with db() as c:
        _sin_ia(c, pid)
        r = _pieza_para_editar(c, pid, zid)
        if r["tipo"] not in X.CON_COPY or not r["copy"]:
            raise ErrorPlan("Esta pieza todavía no tiene un texto que ajustar.")
        opciones = _opciones(c, pid)
        ejemplos = AP.ejemplos(c, r["tipo"], pid)
        lecciones = AP.lecciones(c, r["tipo"], pid, zid)
    din = json.loads(r["filas"])
    copy = json.loads(r["copy"])
    try:
        nuevo = IA.ajustar_campo(r["tipo"], din, opciones, copy, campo, indicacion, ejemplos, lecciones)
    except IA.ErrorIA as e:
        raise ErrorPlan(str(e), 502)
    copy[campo] = nuevo
    avisos = IA.validar(r["tipo"], copy, din, opciones, indicacion)
    with db() as c:
        r = _pieza_para_editar(c, pid, zid)   # por si cambió mientras la IA escribía
        versiones = _archivar(r, json.loads(r["versiones"] or "[]"))
        actual = json.loads(r["copy"]) if r["copy"] else {}
        antes = dict(actual)
        actual[campo] = nuevo
        _poner_en_slot(c, r, actual, "ia", avisos, versiones)
        _anotar_cambios(c, r, antes, actual, por, indicacion, campo)
        return _pieza(c, pid, zid)


def cambiar_diagramacion(pid: int, zid: int, diag: int | None = None) -> dict:
    """Otra propuesta de rediagramación para el wireframe. Sin `diag` pasa a la siguiente."""
    with db() as c:
        r = _pieza_para_editar(c, pid, zid)
        if r["tipo"] not in ("digital", "mail"):
            raise ErrorPlan("Solo las piezas digitales y los mails tienen diagramación.")
        n = W.n_diagramaciones(r["tipo"])
        if diag is None:
            diag = (_diag_de(r, _defectos(c, pid)) + 1) % n
        if not isinstance(diag, int) or isinstance(diag, bool) or not 0 <= diag < n:
            raise ErrorPlan("Esa diagramación no existe.", 404)
        c.execute("UPDATE plan_pieza SET diag=?, actualizado=? WHERE id=?", (diag, time.time(), zid))
        return _pieza(c, pid, zid)


def _correr(pid: int, incluir_editadas: bool):
    try:
        with db() as c:
            zs = [r["id"] for r in c.execute("SELECT id, origen, copy FROM plan_pieza WHERE plan_id=? AND tipo IN ({}) ORDER BY orden".format(",".join("?" * len(X.CON_COPY))), (pid, *X.CON_COPY))
                  if incluir_editadas or r["origen"] != "editado"]
        total, hechas, fallos = len(zs), 0, []
        lock = threading.Lock()

        def una(zid):
            nonlocal hechas
            try:
                _redactar(pid, zid, todas=True)
            except IA.ErrorIA as e:
                with lock:
                    fallos.append(str(e))
            finally:
                with lock:
                    hechas += 1
                    with db() as c:
                        c.execute("UPDATE plan SET progreso=?, mensaje=? WHERE id=?", (hechas / max(total, 1), f"Redactando {hechas} de {total}", pid))
        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(una, zs))
        with db() as c:
            if fallos and len(fallos) == total:
                c.execute("UPDATE plan SET estado='error', progreso=1, mensaje=? WHERE id=?", (fallos[0], pid))
            else:
                msg = f"{len(fallos)} pieza(s) no se pudieron redactar: regenéralas una por una." if fallos else "Listo"
                c.execute("UPDATE plan SET estado='listo', progreso=1, mensaje=? WHERE id=?", (msg, pid))
    except Exception as e:  # nada debe dejar el plan «generando» para siempre
        with db() as c:
            c.execute("UPDATE plan SET estado='error', mensaje=? WHERE id=?", (f"Error inesperado: {e}", pid))
    finally:
        _vivos.discard(pid)


SIN_IA = "La PPT de Tarjeta no usa IA: el texto sale de la columna «producto» de la matriz. Edítalo a mano si hace falta."


def _sin_ia(c, pid: int):
    if _plan_row(c, pid)["cliente"] == "tarjeta":
        raise ErrorPlan(SIN_IA, 409)


def lanzar(pid: int, incluir_editadas: bool = False):
    with db() as c:
        p = _plan_row(c, pid)
        _sin_ia(c, pid)
        if pid in _vivos:
            raise ErrorPlan("Ya se están redactando las propuestas.", 409)
        n = c.execute("SELECT COUNT(*) FROM plan_pieza WHERE plan_id=? AND tipo IN ({})".format(",".join("?" * len(X.CON_COPY))), (pid, *X.CON_COPY)).fetchone()[0]
        if not n:
            raise ErrorPlan(f"En este archivo no hay piezas de {PM.de(p['cliente'])['nombre']} que lleven copy (spot, cuña, digital o mail).")
        c.execute("UPDATE plan SET estado='generando', progreso=0, mensaje='Empezando…' WHERE id=?", (pid,))
    _vivos.add(pid)
    threading.Thread(target=_correr, args=(pid, incluir_editadas), daemon=True).start()


def estado(pid: int) -> dict:
    with db() as c:
        p = _plan_row(c, pid)
        piezas = [{"id": r["id"], "estado": r["estado"], "version": int((r["actualizado"] or 0) * 1000)}
                  for r in c.execute("SELECT id, estado, actualizado FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,))]
    return {"estado": p["estado"], "progreso": p["progreso"], "mensaje": p["mensaje"], "piezas": piezas}


# ---------------------------------------------------------------------------- edición
def guardar_copy(pid: int, zid: int, nuevo: dict, por: str = "") -> dict:
    with db() as c:
        _plan_row(c, pid)
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        if not r:
            raise ErrorPlan("No encuentro esa pieza.", 404)
        din = json.loads(r["filas"])
        campos = {f["clave"]: f for f in IA.campos_de(r["tipo"], len(din) if r["tipo"] == "mail" else 0)}
        if not campos:
            raise ErrorPlan("Esta pieza no lleva copy.")
        actual = json.loads(r["copy"]) if r["copy"] else IA.vacio(r["tipo"], len(din) if r["tipo"] == "mail" else 0)
        cambio = False
        antes = dict(actual)
        for k, v in (nuevo or {}).items():
            if k not in campos:
                raise ErrorPlan(f"Campo desconocido: {k}")
            v = str(v or "").strip()
            if len(v) > campos[k]["max"] * 3:
                raise ErrorPlan(f"«{campos[k]['etiqueta']}» es demasiado largo.")
            if actual.get(k, "") != v:
                actual[k] = v
                cambio = True
        opciones = _opciones(c, pid)
        avisos = IA.validar(r["tipo"], actual, din, opciones)
        if cambio:
            _poner_en_slot(c, r, actual, "editado", avisos)
            c.execute("UPDATE plan SET estado='listo' WHERE id=? AND estado='limpio'", (pid,))
            for k in (nuevo or {}):       # a mano: una entrada por campo que cambió
                if antes.get(k, "") != actual.get(k, ""):
                    _anotar_cambios(c, r, antes, actual, por, campo=k)
        return _pieza(c, pid, zid)


def restaurar(pid: int, zid: int, n: int) -> dict:
    """Vuelve a una versión anterior. Lo que estaba puesto pasa a ser versión anterior: se puede ir y volver."""
    with db() as c:
        _plan_row(c, pid)
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        if not r:
            raise ErrorPlan("No encuentro esa pieza.", 404)
        versiones = json.loads(r["versiones"] or "[]")
        v = next((x for x in versiones if x["n"] == n), None)
        if not v:
            raise ErrorPlan("Esa versión ya no existe.", 404)
        resto = _archivar(r, [x for x in versiones if x["n"] != n])
        din = json.loads(r["filas"])
        avisos = IA.validar(r["tipo"], v["copy"], din, _opciones(c, pid))
        _poner_en_slot(c, r, v["copy"], v["origen"], avisos, resto)
        return _pieza(c, pid, zid)


# ---------------------------------------------------------------------------- wireframe y Excel
def wireframe(pid: int, zid: int, formato: str = "historia", con_look: bool = False, ancho: int = 0) -> bytes:
    """El boceto de una pieza. Las cajas de Tarjeta (historia y post) salen de la caché; con `ancho` van chicas y en JPEG (para las cuadrículas),
    y sin él, a tamaño completo y en PNG (para verlas grandes)."""
    with db() as c:
        p = _plan_row(c, pid)
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        defectos = _defectos(c, pid)
        opciones = _opciones(c, pid) if r and r["tipo"] in CM.TIPOS else {}
    if not r or not _con_wireframe(r["tipo"], p["cliente"]):
        raise ErrorPlan("Esta pieza no tiene wireframe.", 404)
    din = json.loads(r["filas"])
    if r["tipo"] in CM.TIPOS:            # el cuadro de Easy: la estructura de sus piezas finales, con los productos de los llamados
        with _DIBUJO:
            return WE.png(r["tipo"], din[0][0], json.loads(r["copy"]) if r["copy"] else {}, opciones)
    if r["tipo"] in ("tarjeta", "tarjeta_portada"):
        formato = formato if formato in WT.FORMATOS else "historia"
        pieza = _pieza_de_caja(r)
        if ancho:
            jpeg = _caja(pid, pieza, formato, con_look)
            return _reducir(jpeg, max(60, min(int(ancho), 640)))
        with _DIBUJO:                                                    # a tamaño completo: de a una, para no llenar la memoria del servidor
            return WT._png(_dibujar_caja(pid, pieza, formato, con_look))
    copy = json.loads(r["copy"]) if r["copy"] else IA.vacio(r["tipo"], len(din) if r["tipo"] == "mail" else 0)
    diag = _diag_de(r, defectos)
    if r["tipo"] == "digital":
        return W.digital_png(copy, din[0], _titulo(din, "digital", r["hoja"]), diag)
    if r["tipo"] == "social":
        return W.social_png(copy, din[0], _titulo(din, "social", r["hoja"]), formato if formato in W.FORMATOS_SOCIAL else "todo")
    if r["tipo"] == "whatsapp":
        return W.whatsapp_png(copy, din[0], _titulo(din, "whatsapp", r["hoja"]))
    return W.mail_png(copy, din, f"Mail · {r['hoja']}", diag)


# ---- las cajas de Tarjeta: una sola cola de dibujo, caché en disco y preparación en segundo plano
# El servidor tiene un solo núcleo y poca memoria: dibujar 40 cajas a la vez lo saturaba. Cada caja se dibuja una vez, de a una, y queda en JPEG
# (la caché guarda la caja a la escala que usa la PPT); las vistas previas y la PPT salen de ahí.
VERSION_DIBUJO = 1          # sube cuando cambia cómo se dibuja una caja: invalida las guardadas
ESCALA_CAJA = 0.6           # la de la PPT: 648x1152 la historia y 648x648 el post
_DIBUJO = threading.Semaphore(1)
_calentando: dict[int, threading.Thread] = {}


def _pieza_de_caja(r) -> dict:
    return {"id": r["id"], "tipo": r["tipo"], "dinamicas": json.loads(r["filas"]), "copy": json.loads(r["copy"]) if r["copy"] else IA.vacio(r["tipo"])}


def _archivo_fondo(pid: int, zid: int, formato: str) -> Path | None:
    """El archivo del fondo de esa caja: el propio de la dinámica si lo tiene y, si no, el general."""
    for cual in (zid, None):
        f = _archivo_look(pid, cual, formato)
        if f.exists():
            return f
    return None


def _firma(f: Path | None) -> str:
    if not f or not f.exists():
        return ""
    st = f.stat()
    return f"{st.st_mtime_ns}:{st.st_size}"


def _clave_caja(pid: int, p: dict, formato: str, con_look: bool) -> str:
    import hashlib
    fila = p["dinamicas"][0][0]
    captura = _carpeta_look(pid) / fila["captura"] if fila.get("captura") else None
    datos = json.dumps([VERSION_DIBUJO, p["tipo"], p["copy"], fila, formato, _firma(captura), _firma(_archivo_fondo(pid, p["id"], formato)) if con_look else ""],
                       sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(datos.encode()).hexdigest()[:24]


def _dibujar_caja(pid: int, p: dict, formato: str, con_look: bool):
    fila = p["dinamicas"][0][0]
    f = _archivo_fondo(pid, p["id"], formato) if con_look else None
    fondo = f.read_bytes() if f else None
    if p["tipo"] == "tarjeta_portada":
        return WT.portada_img(formato, p["copy"], fila.get("cadenas", []), fondo)
    ruta = _carpeta_look(pid) / fila["captura"] if fila.get("captura") else None
    return WT.dinamica_img(formato, p["copy"], fila, fila.get("cadena", "jumbo"), ruta, fondo)


def _caja(pid: int, p: dict, formato: str, con_look: bool) -> bytes:
    """La caja en JPEG a la escala de la PPT. Si ya se dibujó (misma pieza, mismo texto, mismo fondo) sale del disco."""
    carpeta = _carpeta_look(pid) / "cache"
    arch = carpeta / f"{_clave_caja(pid, p, formato, con_look)}.jpg"
    if arch.exists():
        return arch.read_bytes()
    with _DIBUJO:
        if arch.exists():                                                # otra petición la dibujó mientras esperábamos
            return arch.read_bytes()
        jpeg = WT.a_jpeg(_dibujar_caja(pid, p, formato, con_look), ESCALA_CAJA)
        carpeta.mkdir(parents=True, exist_ok=True)
        tmp = arch.with_suffix(".tmp")
        tmp.write_bytes(jpeg)
        tmp.replace(arch)
        return jpeg


def _reducir(jpeg: bytes, ancho: int) -> bytes:
    from PIL import Image
    with Image.open(io.BytesIO(jpeg)) as im:
        im = im.convert("RGB")
        im = im.resize((ancho, max(1, round(im.height * ancho / im.width))), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=82)
        return b.getvalue()


def _hay_fondos(pid: int) -> bool:
    return any(_carpeta_look(pid).glob("look-*.jpg")) if _carpeta_look(pid).exists() else False


def _cajas_pendientes(pid: int) -> tuple[int, int, list]:
    """(hechas, total, faltan) de las cajas con el look puesto (o en grises, si Creativo todavía no subió fondo)."""
    con = _hay_fondos(pid)
    with db() as c:
        rs = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada') ORDER BY orden", (pid,)).fetchall()
    faltan, total = [], 0
    for r in rs:
        p = _pieza_de_caja(r)
        for fm in WT.FORMATOS:
            total += 1
            if not (_carpeta_look(pid) / "cache" / f"{_clave_caja(pid, p, fm, con)}.jpg").exists():
                faltan.append((p, fm, con))
    return total - len(faltan), total, faltan


def progreso_cajas(pid: int) -> dict:
    hechas, total, _ = _cajas_pendientes(pid)
    return {"hechas": hechas, "total": total, "listo": hechas >= total, "trabajando": pid in _calentando and _calentando[pid].is_alive()}


def calentar(pid: int):
    """Deja dibujadas, en segundo plano y de a una, las cajas que faltan. Se llama al subir o quitar un fondo y al abrir la pantalla de Creativo."""
    if pid in _calentando and _calentando[pid].is_alive():
        return

    def correr():
        try:
            _, _, faltan = _cajas_pendientes(pid)
            for p, fm, con in faltan:
                _caja(pid, p, fm, con)
            _limpiar_cajas(pid)
        except Exception:
            pass
        finally:
            _calentando.pop(pid, None)
    t = threading.Thread(target=correr, daemon=True)
    _calentando[pid] = t
    t.start()


def _limpiar_cajas(pid: int):
    """Borra las cajas guardadas que ya no corresponden a ningún texto ni fondo (queda lo vigente, en grises y con look)."""
    carpeta = _carpeta_look(pid) / "cache"
    if not carpeta.exists():
        return
    with db() as c:
        rs = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada')", (pid,)).fetchall()
    vigentes = {f"{_clave_caja(pid, _pieza_de_caja(r), fm, con)}.jpg" for r in rs for fm in WT.FORMATOS for con in (False, True)}
    for f in carpeta.glob("*.jpg"):
        if f.name not in vigentes:
            f.unlink(missing_ok=True)


def _piezas_de_salida(filas, defectos: dict) -> list[dict]:
    """Las piezas tal como salen en el Excel y en la PPT: el copy elegido de cada una, con su boceto y sus opciones."""
    return [{"id": r["id"], "hoja": r["hoja"], "tipo": r["tipo"], "titulo": _titulo(json.loads(r["filas"]), r["tipo"], r["hoja"]), "dinamicas": json.loads(r["filas"]), "copy": json.loads(r["copy"]) if r["copy"] else None,
             "origen": r["origen"], "avisos": json.loads(r["avisos"] or "[]"), "slot": min(r["slot"] or 0, max(len(_alternativas(r)) - 1, 0)),
             "alternativas": _alternativas(r), "diag": _diag_de(r, defectos) if r["tipo"] in ("digital", "mail") else 0} for r in filas]


def _aprender(pid: int, piezas: list[dict], por: str = ""):
    """Lo que el equipo dejó (diagramaciones y copys) pasa a la memoria del plan y a la bitácora. Un plan cuenta una sola vez por pieza."""
    with db() as c:
        p = _plan_row(c, pid)
        m = _meta(p)
        op = {**OPCIONES_DEFECTO, **m.get("opciones", {}), "marca": p["cliente"]}
        m["pref_contado"] = AP.registrar(c, p["cliente"], pid, piezas, op["campana"], p["nombre"], m.get("pref_contado", {}), por, IA.etiqueta_tono(op))
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


_mapas: dict = {}


def mapa_mail(pid: int, zid: int) -> dict:
    """Dónde queda cada parte del boceto del mail como fracciones del alto de la imagen: en el mail del plan de medios, la portada, cada bloque
    y el cierre; en el del cuadro de materiales (y los mailings), cada texto ({"campos": {clave: [desde, hasta]}}).
    Sirve para que el boceto siga al texto mientras se lee. Se guarda por versión de la pieza: dibujar el mail cuesta."""
    with db() as c:
        p = _plan_row(c, pid)
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        defectos = _defectos(c, pid)
        opciones = _opciones(c, pid) if r and r["tipo"] == "cm_mail" else {}
    if not r or not (r["tipo"] == "mail" or (r["tipo"] == "cm_mail" and _con_wireframe(r["tipo"], p["cliente"]))):
        raise ErrorPlan("Esta pieza no es un mail.", 404)
    clave = (zid, r["actualizado"], r["diag"], defectos.get("mail"))
    if clave not in _mapas and r["tipo"] == "cm_mail":
        m: dict = {}
        with _DIBUJO:
            WE.png("cm_mail", json.loads(r["filas"])[0][0], json.loads(r["copy"]) if r["copy"] else {}, opciones, mapa=m)
        _mapas.clear() if len(_mapas) > 200 else None
        _mapas[clave] = {"campos": {k: [a / m["alto"], b / m["alto"]] for k, (a, b) in m.get("campos", {}).items()}}
    if clave not in _mapas:
        din = json.loads(r["filas"])
        copy = json.loads(r["copy"]) if r["copy"] else IA.vacio("mail", len(din))
        m: dict = {}
        W.mail_png(copy, din, f"Mail · {r['hoja']}", _diag_de(r, defectos), m)
        alto = m["alto"]
        _mapas.clear() if len(_mapas) > 200 else None
        _mapas[clave] = {"portada": [m["portada"][0] / alto, m["portada"][1] / alto], "bloques": [[a / alto, b / alto] for a, b in m["bloques"]],
                         "cierre": [m["cierre"][0] / alto, m["cierre"][1] / alto]}
    return _mapas[clave]


def exportar(pid: int, por: str = "") -> Path:
    """Arma el Excel con el copy elegido de cada pieza tal como está ahora (incluidas las ediciones y los ajustes con IA)."""
    with db() as c:
        p = _plan_row(c, pid)
        filas = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,)).fetchall()
        defectos = _defectos(c, pid)
    if _meta(p).get("biblia") == "tarjeta":
        raise ErrorPlan("El Excel de las dinámicas de Tarjeta se descarga desde su generación. Aquí se arma la PPT.", 404)
    if not any(r["copy"] for r in filas if r["tipo"] in X.CON_COPY) and any(r["tipo"] in X.CON_COPY for r in filas):
        raise ErrorPlan("Primero genera las propuestas de copy.")
    piezas = _piezas_de_salida(filas, defectos)
    destino = config.EXPORTS / f"plan-{pid}.xlsx"   # un solo archivo por plan: volver a armar lo reemplaza
    if _meta(p).get("biblia") in CM.BIBLIAS_CM:     # el cuadro y el mailing: una fila por texto de cada formato, para pasarlos a la pauta
        CM.excel({**OPCIONES_DEFECTO, **_meta(p).get("opciones", {}), "marca": p["cliente"]}, piezas, destino)
    else:
        XE.construir({"meta": _meta(p), "nombre": p["nombre"], "marca": p["cliente"]}, piezas, destino)
    with db() as c:
        c.execute("UPDATE plan SET archivo_export=?, exportado_en=? WHERE id=?", (destino.name, time.time(), pid))
    _aprender(pid, piezas, por)
    return destino


# ---------------------------------------------------------------------------- el check y la PPT
def _aprobacion(c, p) -> dict | None:
    """{por, en, vigente}. Vigente quiere decir que nada cambió en las piezas después del check."""
    a = _meta(p).get("aprobado")
    if not a:
        return None
    ult = c.execute("SELECT MAX(actualizado) FROM plan_pieza WHERE plan_id=?", (p["id"],)).fetchone()[0] or 0
    return {"por": a.get("por", ""), "en": a["en"], "vigente": a["en"] >= ult}


def aprobar(pid: int, nombre: str):
    with db() as c:
        p = _plan_row(c, pid)
        filas = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,)).fetchall()
        faltan = [r for r in filas if r["tipo"] in X.CON_COPY and not r["copy"]]
        if not any(r["tipo"] in X.CON_COPY for r in filas) or p["estado"] in ("limpio", "generando"):
            raise ErrorPlan("Primero genera las propuestas de copy y revísalas.", 409)
        if faltan:
            raise ErrorPlan(f"Hay {len(faltan)} pieza(s) sin texto. Regenéralas antes de dar el check.", 409)
        defectos = _defectos(c, pid)
    piezas = _piezas_de_salida(filas, defectos)
    _aprender(pid, piezas, nombre)
    with db() as c:
        m = _meta(_plan_row(c, pid))
        m["aprobado"] = {"por": nombre, "en": time.time()}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def quitar_aprobacion(pid: int):
    with db() as c:
        m = _meta(_plan_row(c, pid))
        m.pop("aprobado", None)
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def ppt(pid: int, formatos: list[str] | None = None, con_look: bool = False) -> tuple[bytes, str]:
    """La PPT del plan, armada ahora con lo último de cada pieza. Solo existe después del check.
    Con `con_look`, el fondo de las láminas es el que subió el Equipo Creativo (solo planes de Tarjeta)."""
    with db() as c:
        p = _plan_row(c, pid)
        a = _aprobacion(c, p)
        if not a:
            raise ErrorPlan("Primero da el check: la PPT se arma con el plan aprobado.", 409)
        if not a["vigente"]:
            raise ErrorPlan("Cambiaste algo después del check. Revisa y vuelve a darlo para que la PPT lleve lo último.", 409)
        filas = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? ORDER BY orden", (pid,)).fetchall()
        defectos = _defectos(c, pid)
    m = _meta(p)
    opc = {**OPCIONES_DEFECTO, **m.get("opciones", {})}
    if m.get("biblia") == "tarjeta":
        if con_look and not _hay_fondos(pid):
            raise ErrorPlan("Primero sube el fondo: la PPT con look lleva de fondo en cada caja el diseño del Equipo Creativo.", 409)
        datos = PPTT.construir({"nombre": p["nombre"], "campana": opc["campana"], "aprobado": a, "referencias": _referencias_para_ppt(pid, m),
                                "capturas": str(config.UPLOADS / "plan-tarjeta" / str(pid)), "generaciones": m.get("generaciones", []),
                                "formatos": formatos or ["historia", "post"],
                                "cajas": lambda pz, fm: _caja(pid, pz, fm, con_look)},         # las cajas salen de la caché; las que faltan se dibujan de a una
                               _piezas_de_salida(filas, defectos))
        return datos, PPTT.nombre_descarga(p["nombre"], con_look)
    if con_look:
        raise ErrorPlan("El look solo aplica a la PPT de ofertas de Tarjeta.", 404)
    if m.get("biblia") in CM.BIBLIAS_CM and p["cliente"] == "easy":     # Easy: su formato de PPT, sobre la plantilla del equipo
        from . import plan_ppt_cm_easy as PPTE
        mail = m.get("biblia") == ML.BIBLIA
        datos = PPTE.construir({"nombre": p["nombre"], "campana": opc["campana"], "campana_excel": m.get("campana_excel", ""), "instrucciones": opc["instrucciones"],
                                "duracion_spot": opc["duracion_spot"], "duracion_cuna": opc["duracion_cuna"], "mailing": mail}, _piezas_de_salida(filas, defectos))
        return datos, PPTE.nombre_descarga(opc["campana"] or m.get("campana_excel") or Path(p["nombre"]).stem, mail)
    if m.get("biblia") == CM.BIBLIA:
        from . import plan_ppt_cm as PPTCM
        datos = PPTCM.construir({"nombre": p["nombre"], "marca": p["cliente"], "campana": opc["campana"], "campana_excel": m.get("campana_excel", ""),
                                 "duracion_spot": opc["duracion_spot"]}, _piezas_de_salida(filas, defectos))
        return datos, PPTCM.nombre_descarga(m.get("campana_excel") or p["nombre"], p["cliente"])
    datos = PPT.construir({"nombre": p["nombre"], "marca": p["cliente"], "biblia": m.get("biblia", "electro"), "campana": opc["campana"], "duracion_spot": opc["duracion_spot"],
                           "duracion_cuna": opc["duracion_cuna"], "aprobado": a, "referencias": _referencias_para_ppt(pid, m)}, _piezas_de_salida(filas, defectos))
    return datos, PPT.nombre_descarga(p["nombre"], m.get("biblia", "electro"), p["cliente"])


# ---------------------------------------------------------------------------- Equipo Creativo: el fondo de las cajas de la PPT de Tarjeta
def _carpeta_look(pid: int) -> Path:
    return config.UPLOADS / "plan-tarjeta" / str(pid)


def _archivo_look(pid: int, cual, formato: str) -> Path:
    """El fondo de una caja: `cual` es None para el general (todas las dinámicas) o el id de la pieza que tiene el suyo."""
    return _carpeta_look(pid) / (f"look-general-{formato}.jpg" if cual is None else f"look-p{cual}-{formato}.jpg")


def _plan_tarjeta(c, pid: int):
    p = _plan_row(c, pid)
    if p["cliente"] != "tarjeta":
        raise ErrorPlan("No encuentro esa PPT.", 404)
    return p


def _creativo_json(c, p) -> dict:
    m = _meta(p)
    a = _aprobacion(c, p)
    look = m.get("look") or {}
    hay_general = bool(look.get("general")) and _archivo_look(p["id"], None, "historia").exists()
    piezas = []
    arte = m.get("arte") or {}
    for r in c.execute("SELECT id, tipo, filas, hoja FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada') ORDER BY orden", (p["id"],)):
        din = json.loads(r["filas"])
        propio = (look.get("piezas") or {}).get(str(r["id"]))
        mios = arte.get(str(r["id"])) or {}
        piezas.append({"id": r["id"], "tipo": r["tipo"], "cadena": (din[0][0].get("cadena") or "") if r["tipo"] == "tarjeta" else "",
                       "nomenclatura": (din[0][0].get("nomenclatura") or "") if r["tipo"] == "tarjeta" else "",
                       "titulo": _titulo(din, r["tipo"], r["hoja"]), "propio": {"nombre": propio["nombre"], "por": propio["por"], "ts": propio["ts"]}
                       if propio and _archivo_look(p["id"], r["id"], "historia").exists() else None,
                       "arte": {f: ({"nombre": mios[f]["nombre"], "por": mios[f]["por"], "ts": mios[f]["ts"]} if mios.get(f) and _archivo_arte(p["id"], r["id"], f).exists() else None)
                                for f in WT.FORMATOS}})
    n = sum(1 for z in piezas if z["tipo"] == "tarjeta")
    return {"id": p["id"], "nombre": p["nombre"], "autor": p["autor"], "creado_en": p["creado_en"], "dinamicas": n,
            "generaciones": [{"id": g["id"], "cadena": g["cadena"], "dinamicas": g["dinamicas"]} for g in m.get("generaciones", [])],
            "aprobado": a, "piezas": piezas, "armado": _armado(m, piezas),
            "look": {"nombres": look["general"]["nombres"], "por": look["general"]["por"], "ts": look["general"]["ts"]} if hay_general else None}


def creativo_lista() -> list[dict]:
    """Las PPT que Cuentas ya aprobó (con el check): las que Creativo puede vestir con su look."""
    with db() as c:
        ps = c.execute("SELECT p.*, u.nombre AS autor FROM plan p LEFT JOIN usuario u ON u.id=p.creado_por WHERE p.cliente='tarjeta' ORDER BY p.creado_en DESC LIMIT 100").fetchall()
        out = []
        for p in ps:
            j = _creativo_json(c, p)
            if j["aprobado"]:
                j["con_fondos"] = bool(j["look"]) or any(z["propio"] for z in j["piezas"])
                j["con_arte"] = sum(1 for z in j["piezas"] if z["tipo"] == "tarjeta" and (z["arte"]["historia"] or z["arte"]["post"]))
                out.append(j)
        return out


def creativo_detalle(pid: int, calentando: bool = False) -> dict:
    """El detalle de una PPT para Creativo. Con `calentando`, además deja en marcha el dibujo de las cajas que falten y dice cómo van."""
    with db() as c:
        d = _creativo_json(c, _plan_tarjeta(c, pid))
    if calentando:
        pr = progreso_cajas(pid)
        if not pr["listo"]:
            calentar(pid)
            pr["trabajando"] = True
        d["cajas"] = pr
    return d


def _guardar_fondos(pid: int, cual, imagenes: dict[str, bytes]):
    carpeta = _carpeta_look(pid)
    carpeta.mkdir(parents=True, exist_ok=True)
    for k, b in imagenes.items():
        _archivo_look(pid, cual, k).write_bytes(b)


def guardar_look(pid: int, archivos: list[tuple[str, bytes]], nombre: str) -> dict:
    """El fondo general: sirve para todas las dinámicas que no tengan el suyo."""
    with db() as c:
        _plan_tarjeta(c, pid)
    try:
        imagenes = LK.procesar(archivos)
    except LK.ErrorLook as e:
        raise ErrorPlan(str(e), 422)
    _guardar_fondos(pid, None, imagenes)
    calentar(pid)
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        look = m.setdefault("look", {})
        look["general"] = {"nombres": [Path(n or "fondo").name[:120] for n, _ in archivos], "por": nombre, "ts": time.time()}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return creativo_detalle(pid, calentando=True)


def guardar_look_pieza(pid: int, zid: int, archivo: str, contenido: bytes, nombre: str) -> dict:
    """El fondo propio de una dinámica (o de la portada): manda sobre el general."""
    with db() as c:
        _plan_tarjeta(c, pid)
        if not c.execute("SELECT 1 FROM plan_pieza WHERE id=? AND plan_id=? AND tipo IN ('tarjeta','tarjeta_portada')", (zid, pid)).fetchone():
            raise ErrorPlan("No encuentro esa dinámica.", 404)
    try:
        imagenes = LK.procesar([(archivo, contenido)])
    except LK.ErrorLook as e:
        raise ErrorPlan(str(e), 422)
    _guardar_fondos(pid, zid, imagenes)
    calentar(pid)
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        m.setdefault("look", {}).setdefault("piezas", {})[str(zid)] = {"nombre": Path(archivo or "fondo").name[:120], "por": nombre, "ts": time.time()}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return creativo_detalle(pid, calentando=True)


def quitar_look(pid: int, zid: int | None = None) -> dict:
    """Quita el fondo general (zid None) o el propio de una dinámica."""
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        look = m.get("look") or {}
        if zid is None:
            look.pop("general", None)
        else:
            (look.get("piezas") or {}).pop(str(zid), None)
        m["look"] = look
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    for k in WT.FORMATOS:
        _archivo_look(pid, zid, k).unlink(missing_ok=True)
    calentar(pid)
    return creativo_detalle(pid, calentando=True)


def look_miniatura(pid: int, cual: str) -> bytes:
    """El fondo general de la historia o del post, en chico, para que Creativo vea qué quedó puesto."""
    if cual not in WT.FORMATOS:
        raise ErrorPlan("Ese fondo no existe.", 404)
    with db() as c:
        _plan_tarjeta(c, pid)
    f = _archivo_look(pid, None, cual)
    if not f.exists():
        raise ErrorPlan("Todavía no hay fondo.", 404)
    from PIL import Image
    with Image.open(f) as im:
        im.thumbnail((360, 640))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=82)
        return b.getvalue()


# ---------------------------------------------------------------------------- Equipo Creativo: los PNG finales y la PPT para el cliente
# Creativo sube el arte final de cada dinámica (historia y post) y la plataforma arma con ellos la PPT para el cliente, sin capturas ni bocetos.
ARMADO_DEFECTO = {"portada": True, "legales": True, "portada_campana": True, "divisores": True, "gracias": True, "pie": False,
                  "por_lamina": 3, "distribucion": "por_formato", "orden": {}, "excluidas": []}


def _archivo_arte(pid: int, zid: int, formato: str) -> Path:
    return _carpeta_look(pid) / f"arte-p{zid}-{formato}.jpg"


def _armado(m: dict, piezas: list[dict]) -> dict:
    """Las opciones de la PPT para el cliente, con lo que falta puesto por defecto y el orden de cada cadena completo (lo guardado primero)."""
    a = {**ARMADO_DEFECTO, **(m.get("armado") or {})}
    ids = {z["id"] for z in piezas}
    orden = {}
    for cadena in PT.CADENAS:
        propios = [z["id"] for z in piezas if z["tipo"] == "tarjeta" and z["cadena"] == cadena]
        guardado = [i for i in (a.get("orden") or {}).get(cadena, []) if i in propios]
        orden[cadena] = guardado + [i for i in propios if i not in guardado]
    a["orden"] = orden
    a["excluidas"] = [i for i in a.get("excluidas", []) if i in ids]
    return a


def guardar_armado(pid: int, d: dict) -> dict:
    """Guarda cómo quiere Creativo la PPT para el cliente: qué láminas lleva, qué dinámicas entran, en qué orden y cuántas piezas por lámina."""
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        ids = {r["id"]: r["tipo"] for r in c.execute("SELECT id, tipo FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada')", (pid,))}
        nuevo = {}
        for k in ("portada", "legales", "portada_campana", "divisores", "gracias", "pie"):
            if k in d:
                if not isinstance(d[k], bool):
                    raise ErrorPlan(f"«{k}» debe ser sí o no.")
                nuevo[k] = d[k]
        if "por_lamina" in d:
            if not isinstance(d["por_lamina"], int) or isinstance(d["por_lamina"], bool) or not 1 <= d["por_lamina"] <= 4:
                raise ErrorPlan("Las piezas por lámina van de 1 a 4.")
            nuevo["por_lamina"] = d["por_lamina"]
        if "distribucion" in d:
            if d["distribucion"] not in ("por_formato", "por_dinamica"):
                raise ErrorPlan("Esa distribución no existe.")
            nuevo["distribucion"] = d["distribucion"]
        if "orden" in d:
            if not isinstance(d["orden"], dict):
                raise ErrorPlan("El orden no llegó bien.")
            nuevo["orden"] = {k: [i for i in dict.fromkeys(v) if ids.get(i) == "tarjeta"] for k, v in d["orden"].items() if k in PT.CADENAS and isinstance(v, list)}
        if "excluidas" in d:
            if not isinstance(d["excluidas"], list):
                raise ErrorPlan("Las dinámicas que no entran no llegaron bien.")
            nuevo["excluidas"] = [i for i in dict.fromkeys(d["excluidas"]) if i in ids]
        m["armado"] = {**(m.get("armado") or {}), **nuevo}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return creativo_detalle(pid)


def _id_texto(t) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(t or "").upper())


def _formato_de(nombre: str, w: int, h: int) -> str | None:
    n = _id_texto(nombre)
    if re.search(r"HISTORIA|STORY|STORIES|9X16|VERTICAL|REEL", n):
        return "historia"
    if re.search(r"POST|FEED|1X1|CUADRAD|SQUARE", n):
        return "post"
    r = w / h
    return "historia" if r < 0.8 else "post" if 0.85 <= r <= 1.2 else None


def _guardar_arte_archivo(pid: int, zid: int, formato: str, im) -> None:
    from PIL import ImageOps
    destino = _archivo_arte(pid, zid, formato)
    destino.parent.mkdir(parents=True, exist_ok=True)
    b = io.BytesIO()
    ImageOps.fit(im, LK.FORMATOS[formato], LK.Image.LANCZOS).save(b, "JPEG", quality=92)
    destino.write_bytes(b.getvalue())


def _anotar_arte(pid: int, puestos: list[tuple[int, str, str]], nombre: str):
    """Deja en el plan quién subió cada arte y cuándo."""
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        arte = m.setdefault("arte", {})
        for zid, formato, archivo in puestos:
            arte.setdefault(str(zid), {})[formato] = {"nombre": Path(archivo or "arte").name[:120], "por": nombre, "ts": time.time()}
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))


def guardar_arte(pid: int, archivos: list[tuple[str, bytes]], nombre: str) -> dict:
    """Recibe varios PNG finales y los asigna a su dinámica y formato por el nombre del archivo (la nomenclatura) y por la forma de la imagen.
    Lo que no se pueda asignar se devuelve con el motivo, para que Creativo lo suba en su lugar."""
    with db() as c:
        _plan_tarjeta(c, pid)
        rs = c.execute("SELECT id, tipo, filas, hoja FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada') ORDER BY orden", (pid,)).fetchall()
    piezas = []
    for r in rs:
        din = json.loads(r["filas"])
        piezas.append({"id": r["id"], "tipo": r["tipo"], "nom": _id_texto(din[0][0].get("nomenclatura")) if r["tipo"] == "tarjeta" else "", "titulo": _titulo(din, r["tipo"], r["hoja"])})
    puestos, asignados, sin = [], [], []
    for archivo, contenido in archivos:
        with _DIBUJO:                                    # de a un archivo: abrir y ajustar una imagen grande usa memoria
            try:
                im = LK._abrir(archivo, contenido)
            except LK.ErrorLook as e:
                sin.append({"archivo": archivo, "motivo": str(e)})
                continue
            n = _id_texto(Path(archivo or "").stem)
            if re.search(r"PORTADA|COVER", n) and not any(p["nom"] and p["nom"] in n for p in piezas):
                z = next((p for p in piezas if p["tipo"] == "tarjeta_portada"), None)
            else:
                cand = [p for p in piezas if p["nom"] and p["nom"] in n]
                z = max(cand, key=lambda p: len(p["nom"])) if cand else None
            if not z:
                sin.append({"archivo": archivo, "motivo": "No encontré a qué dinámica pertenece: el nombre del archivo debe llevar su nomenclatura (por ejemplo FAJ-MIJ-260831-066)."})
                continue
            fm = _formato_de(archivo, *im.size)
            if not fm:
                sin.append({"archivo": archivo, "motivo": "No sé si es historia o post: pon «historia» o «post» en el nombre, o usa la medida de cada una (1080x1920 y 1080x1080)."})
                continue
            _guardar_arte_archivo(pid, z["id"], fm, im)
        puestos.append((z["id"], fm, archivo))
        asignados.append({"archivo": archivo, "pieza": z["titulo"], "formato": fm})
    if puestos:
        _anotar_arte(pid, puestos, nombre)
    return {"asignados": asignados, "sin_asignar": sin, "detalle": creativo_detalle(pid)}


def guardar_arte_pieza(pid: int, zid: int, formato: str, archivo: str, contenido: bytes, nombre: str) -> dict:
    if formato not in LK.FORMATOS:
        raise ErrorPlan("Ese formato no existe.", 404)
    with db() as c:
        _plan_tarjeta(c, pid)
        if not c.execute("SELECT 1 FROM plan_pieza WHERE id=? AND plan_id=? AND tipo IN ('tarjeta','tarjeta_portada')", (zid, pid)).fetchone():
            raise ErrorPlan("No encuentro esa dinámica.", 404)
    try:
        with _DIBUJO:
            _guardar_arte_archivo(pid, zid, formato, LK._abrir(archivo, contenido))
    except LK.ErrorLook as e:
        raise ErrorPlan(str(e), 422)
    _anotar_arte(pid, [(zid, formato, archivo)], nombre)
    return creativo_detalle(pid)


def quitar_arte(pid: int, zid: int, formato: str | None = None) -> dict:
    with db() as c:
        p = _plan_tarjeta(c, pid)
        m = _meta(p)
        mios = (m.get("arte") or {}).get(str(zid), {})
        for f in ([formato] if formato else list(LK.FORMATOS)):
            mios.pop(f, None)
            _archivo_arte(pid, zid, f).unlink(missing_ok=True)
        c.execute("UPDATE plan SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False, default=str), pid))
    return creativo_detalle(pid)


def arte_miniatura(pid: int, zid: int, formato: str, ancho: int = 240) -> bytes:
    if formato not in LK.FORMATOS:
        raise ErrorPlan("Ese formato no existe.", 404)
    with db() as c:
        _plan_tarjeta(c, pid)
    f = _archivo_arte(pid, zid, formato)
    if not f.exists():
        raise ErrorPlan("Todavía no hay arte.", 404)
    return _reducir(f.read_bytes(), max(60, min(int(ancho), 720)))


def ppt_cliente(pid: int) -> tuple[bytes, str]:
    """La PPT para el cliente: la estructura de la PPT del equipo, con el arte final de Creativo en cada lámina."""
    with db() as c:
        p = _plan_tarjeta(c, pid)
        if not _aprobacion(c, p):
            raise ErrorPlan("Cuentas todavía no da el check a esta PPT.", 409)
        rs = c.execute("SELECT * FROM plan_pieza WHERE plan_id=? AND tipo IN ('tarjeta','tarjeta_portada') ORDER BY orden", (pid,)).fetchall()
        j = _creativo_json(c, p)
    m = _meta(p)
    armado = j["armado"]
    excluidas = set(armado["excluidas"])
    por_id = {z["id"]: z for z in j["piezas"]}
    filas = [json.loads(r["filas"])[0][0] for r in rs if r["tipo"] == "tarjeta"]

    def leer(zid, f):
        a = _archivo_arte(pid, zid, f)
        return a.read_bytes() if a.exists() else None
    secciones = []
    for cadena in PT.CADENAS:
        piezas = []
        for zid in armado["orden"].get(cadena, []):
            if zid in excluidas:
                continue
            h, po = leer(zid, "historia"), leer(zid, "post")
            if h or po:
                piezas.append({"titulo": por_id[zid]["titulo"], "nomenclatura": por_id[zid]["nomenclatura"], "historia": h, "post": po})
        if piezas:
            secciones.append({"cadena": cadena, "piezas": piezas})
    pz_portada = next((z for z in j["piezas"] if z["tipo"] == "tarjeta_portada" and z["id"] not in excluidas), None)
    portada = {"historia": leer(pz_portada["id"], "historia"), "post": leer(pz_portada["id"], "post")} if pz_portada else None
    if not secciones and not (portada and (portada["historia"] or portada["post"])):
        raise ErrorPlan("Todavía no hay PNG finales: sube el arte de las dinámicas para armar la PPT del cliente.", 409)
    opc = {**OPCIONES_DEFECTO, **m.get("opciones", {})}
    datos = PPTC.construir({"nombre": p["nombre"], "campana": opc["campana"], "filas": filas}, secciones, portada, armado)
    return datos, PPTC.nombre_descarga(p["nombre"])


def planes_de_generaciones(ids: list[int]) -> list[dict]:
    """Las PPT de Tarjeta armadas con alguna de estas generaciones (para encontrar la de una campaña)."""
    quiero = {i for i in ids if i}
    with db() as c:
        out = []
        for p in c.execute("SELECT * FROM plan WHERE cliente='tarjeta' ORDER BY creado_en DESC LIMIT 200"):
            gens = {g["id"] for g in _meta(p).get("generaciones", [])}
            if gens & quiero:
                out.append({"id": p["id"], "nombre": p["nombre"], "creado_en": p["creado_en"], "aprobado": bool((_aprobacion(c, p) or {}).get("vigente")),
                            "exacto": gens == quiero})
        return out


def _excel_desactualizado(c, p) -> bool:
    """¿Alguna pieza cambió (copy, ajuste, opción elegida, diagramación) después de armar el Excel?"""
    ult = c.execute("SELECT MAX(actualizado) FROM plan_pieza WHERE plan_id=?", (p["id"],)).fetchone()[0] or 0
    return ult > (p["exportado_en"] or 0)


def ruta_excel(pid: int, por: str = "") -> tuple[Path, str]:
    with db() as c:
        p = _plan_row(c, pid)
    if _meta(p).get("biblia") == "tarjeta":
        raise ErrorPlan("El Excel de las dinámicas de Tarjeta se descarga desde su generación. Aquí se arma la PPT.", 404)
    if _meta(p).get("biblia") in CM.BIBLIAS_CM:   # el de los copys del cuadro y del mailing se arma siempre con lo último
        return exportar(pid, por), CM.nombre_excel(_meta(p).get("opciones", {}).get("campana") or _meta(p).get("campana_excel") or Path(p["nombre"]).stem, p["cliente"])
    with db() as c:
        viejo = bool(p["archivo_export"]) and _excel_desactualizado(c, p)
    if not p["archivo_export"]:
        return exportar(pid, por), XE.nombre_descarga(p["nombre"], p["cliente"])      # nunca se armó (o pasó al backup): se arma ahora, con lo último
    ruta = config.EXPORTS / Path(p["archivo_export"]).name
    if viejo or not ruta.exists():
        # lo que se descarga siempre es lo último que se ve en pantalla: si algo cambió después de armarlo, se arma de nuevo
        if ruta.exists() or not p["archivado_en"]:
            ruta = exportar(pid, por)
    return ruta, XE.nombre_descarga(p["nombre"], p["cliente"])


def resumen_aprendizaje(cliente: str) -> dict:
    with db() as c:
        return AP.resumen(c, cliente)


def bitacora(cliente: str, clase: str = "todo", tipo: str = "", desplazar: int = 0) -> dict:
    """La bitácora de aprendizaje de una marca, lista para pintar: cada texto aprobado con sus campos con nombre."""
    with db() as c:
        d = AP.bitacora(c, cliente, clase, tipo, desplazar)
    for e in d["entradas"]:
        if e["copy"]:
            e["campos"] = [{"etiqueta": f["etiqueta"], "texto": str(e["copy"].get(f["clave"], "")).strip()}
                           for f in IA.campos_de(e["tipo"], _bloques_de(e["tipo"], e["copy"])) if str(e["copy"].get(f["clave"], "")).strip()]
        e["tipo_nombre"] = X.TIPOS.get(e["tipo"], e["tipo"])
    d["hay_llave"] = bool(IA.clave())
    return d


def bitacora_poner(cliente: str, eid: int, activo: bool, por: str):
    with db() as c:
        if not AP.poner_activo(c, cliente, eid, activo, por):
            raise ErrorPlan("No encuentro esa entrada de la bitácora.", 404)


def bitacora_olvidar_diag(cliente: str, tipo: str, campana: str, diag: int):
    with db() as c:
        if not AP.olvidar_diag(c, cliente, tipo, campana, diag):
            raise ErrorPlan("Esa diagramación ya no está en la bitácora.", 404)


def olvidar_aprendizaje(cliente: str):
    with db() as c:
        AP.olvidar(c, cliente)
        c.execute("UPDATE plan SET meta=json_remove(meta, '$.pref_contado') WHERE cliente=? AND json_extract(meta, '$.pref_contado') IS NOT NULL", (cliente,))


# ---------------------------------------------------------------------------- Word del spot
def word_spot(pid: int, zid: int) -> tuple[bytes, str]:
    with db() as c:
        p = _plan_row(c, pid)
        r = c.execute("SELECT * FROM plan_pieza WHERE id=? AND plan_id=?", (zid, pid)).fetchone()
        opciones = {**OPCIONES_DEFECTO, **_meta(p).get("opciones", {})}
    if not r or r["tipo"] not in ("spot", "cuna"):
        raise ErrorPlan("El Word solo existe para spots y cuñas.", 404)
    copy = json.loads(r["copy"]) if r["copy"] else {}
    if not (copy.get("locucion") or "").strip():
        raise ErrorPlan("Esta pieza todavía no tiene locución.")
    g = json.loads(r["filas"])[0]
    b = g[0]
    ref = ("LLAMADO: " + re.sub(r"\s+", " ", b["texto_llamado"]).strip()) if b["llamado"] else W._nombre(g)
    ref = ref.upper()
    ref = ref[:70].rstrip() + "…" if len(ref) > 70 else ref
    productos = [f["desc_sistema"] or f["desc_folleto"] for f in g] if not b["llamado"] else ["Llamado multimarca"]
    unidades = " ".join(t for t in (f"{b['unidades']} unidades" if str(b["unidades"]).strip() not in ("", "None") else "",) if t)
    if b["garantia"]:
        unidades = (unidades + "\n" if unidades else "") + "Garantía: " + b["garantia"].lower()
    tipo = r["tipo"]
    seg = int(opciones["duracion_spot" if tipo == "spot" else "duracion_cuna"])
    if p["cliente"] == "metro":
        return _word_metro(p, g, b, tipo, seg, copy["locucion"])
    datos = WD.spot_docx(medio="SPOT TV" if tipo == "spot" else "CUÑA RADIO", ref=ref, segundos=seg, locucion=copy["locucion"],
                         productos=productos, vigencia=(b["vigencia"] or "").upper(), unidades=unidades)
    base = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", " ", W._nombre(g) if not b["llamado"] else "Llamado", flags=re.U)).strip()[:50] or "pieza"
    return datos, f"{'Spot' if tipo == 'spot' else 'Cuña'} {PM.de(p['cliente'])['nombre']} - {base}.docx"


def _word_metro(p, g: list[dict], b: dict, tipo: str, seg: int, locucion: str) -> tuple[bytes, str]:
    """El Word de Metro, con la plantilla de su equipo (otra distinta a la de Jumbo)."""
    promo = re.sub(r"\s+", " ", b["texto_llamado"]).strip() if b["llamado"] else " / ".join(dict.fromkeys(f["desc_folleto"] or f["desc_sistema"] for f in g))
    extras = b.get("extras") if isinstance(b.get("extras"), dict) else {}
    ref = WD.referencia_corta(promo) if b["llamado"] else re.sub(r"\s+", " ", W._nombre(g)).strip().upper().split(",")[0][:40].strip()
    anio = time.localtime(p["creado_en"]).tm_year
    u = re.sub(r"\D", "", str(b.get("unidades") or ""))
    legales = extras.get("Legales") or (WD.LEGAL_ESTANDAR.format(u=f"{int(u):,}".replace(",", ".")) if u else "")
    try:
        sale = date.fromisoformat(extras.get("Sale el") or "")
    except ValueError:
        sale = None
    layout = re.sub(r"^look\s+", "", (extras.get("Referencia comercial") or "").strip(), flags=re.I).upper().replace("GENERICO", "GENÉRICO")
    datos = WD.metro_docx(spot=tipo == "spot", ref=ref, segundos=seg, locucion=locucion, promo=promo, vigencia=(b["vigencia"] or ""), anio=anio,
                          url=PM.de("metro")["url"].removeprefix("www."), legales=legales, franja=extras.get("Franja", ""), layout=layout or "GENÉRICO",
                          sale=sale, salida=extras.get("Salida al aire", ""))
    ini, _ = WD.fechas_de(b["vigencia"] or "", anio)
    dia = sale or ini
    fecha = f"{dia.day} DE {WD.MESES[dia.month - 1]}" if dia else WD.fecha_texto()
    base = re.sub(r"[\\/:*?\"<>|]+", " ", f"METRO_{'SPOT' if tipo == 'spot' else 'CUÑA'}_{ref}_{fecha}").strip()
    return datos, base + ".docx"


# ---------------------------------------------------------------------------- backup de los Excel
def _meses_dir(ts: float) -> str:
    return time.strftime("%Y-%m", time.localtime(ts))


def _por_mover(c, dias: int) -> list:
    """Planes con más de `dias` días que todavía tienen algún archivo fuera del backup: el Excel armado, o el original si no se movió.
    Un plan archivado al que se le vuelve a armar el Excel vuelve a quedar pendiente (solo se mueve el archivo nuevo)."""
    return c.execute("""SELECT id, ruta, archivo_export, creado_en FROM plan
                        WHERE cliente IN ('jumbo', 'metro') AND creado_en<? AND estado!='generando' AND (archivo_export IS NOT NULL OR ruta NOT LIKE '%/backup/plan/%')""",
                     (time.time() - dias * 86400,)).fetchall()


def pendientes_backup(dias: int) -> int:
    if dias <= 0:
        return 0
    with db() as c:
        return len(_por_mover(c, dias))


def mover_a_backup(dias: int) -> dict:
    """Pasa a data/backup/plan/AAAA-MM/plan-N los archivos de los planes con más de `dias` días: el Excel que subió el cliente
    y el que armó la plataforma. No se borra nada. El plan sigue abierto (vive en la base) y el Excel se puede volver a armar."""
    import shutil
    if dias <= 0:
        return {"planes": 0, "archivos": 0}
    raiz = config.DATA / "backup" / "plan"
    n_planes = n_archivos = 0
    with db() as c:
        viejos = _por_mover(c, dias)
    for p in viejos:
        if p["id"] in _vivos:
            continue
        carpeta = raiz / _meses_dir(p["creado_en"]) / f"plan-{p['id']}"
        carpeta.mkdir(parents=True, exist_ok=True)
        nueva_ruta = p["ruta"]
        for origen in (Path(p["ruta"]), (config.EXPORTS / Path(p["archivo_export"]).name) if p["archivo_export"] else None):
            if origen and origen.exists() and raiz not in origen.parents:   # lo que ya está en el backup no se vuelve a mover
                destino = carpeta / origen.name
                if destino.exists():
                    destino = carpeta / f"{int(time.time())}-{origen.name}"
                shutil.move(str(origen), str(destino))
                n_archivos += 1
                if str(origen) == p["ruta"]:
                    nueva_ruta = str(destino)
        with db() as c:
            c.execute("UPDATE plan SET ruta=?, archivo_export=NULL, archivado_en=? WHERE id=?", (nueva_ruta, time.time(), p["id"]))
        n_planes += 1
    return {"planes": n_planes, "archivos": n_archivos}


def resumen_backup(dias: int) -> dict:
    with db() as c:
        archivados = c.execute("SELECT COUNT(*) FROM plan WHERE archivado_en IS NOT NULL").fetchone()[0]
    return {"dias": dias, "carpeta": "data/backup/plan", "pendientes": pendientes_backup(dias), "archivados": archivados}
