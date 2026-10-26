"""Cuadro de materiales de Puntos Cencosud: del Excel del cliente a la PPT con wireframes y el .zip con las imágenes.

Una «cuadro» es una subida. Al subir el Excel se valida al instante (si no sirve, se dice por qué) y el resto corre en segundo plano:
descargar las imágenes de los links, armar el .zip, armar la PPT. El estado y el avance se guardan para que la pantalla los muestre."""
from __future__ import annotations
import io
import json
import re
import threading
import time
import traceback
from pathlib import Path

from PIL import Image

from .. import config
from ..db.conexion import db
from . import puntos_excel as PE, puntos_imagenes as PI, puntos_ppt as PP

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cuadro(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, archivo TEXT NOT NULL, ruta TEXT NOT NULL,
  creado_por INTEGER NOT NULL, creado_en REAL NOT NULL, estado TEXT NOT NULL DEFAULT 'procesando',
  progreso REAL NOT NULL DEFAULT 0, mensaje TEXT NOT NULL DEFAULT '', meta TEXT NOT NULL DEFAULT '{}');
"""
LIMITE_MB = 10
RAIZ = config.UPLOADS / "puntos"
_vivos: set[int] = set()


class ErrorCuadro(Exception):
    def __init__(self, msg: str, codigo: int = 422):
        super().__init__(msg)
        self.codigo = codigo


def al_arrancar(c):
    """Si el servidor se reinició mientras se procesaba, el hilo murió: no puede quedar «procesando» para siempre."""
    c.execute("UPDATE cuadro SET estado='error', progreso=1, mensaje='El proceso se interrumpió porque el servidor se reinició. Sube el Excel otra vez.' WHERE estado='procesando'")


def _nombre_de(archivo: str) -> str:
    base = re.sub(r"\.xlsx?$", "", Path(archivo or "pauta").name, flags=re.I)
    base = re.sub(r"\s*[\[(]\d+[\])]\s*$", "", base)               # «Pauta Mi Promo[58]» -> «Pauta Mi Promo»
    return re.sub(r"\s+", " ", base).strip()[:120] or "Pauta"


def _fila(r) -> dict:
    m = json.loads(r["meta"] or "{}")
    return {"id": r["id"], "nombre": r["nombre"], "archivo": r["archivo"], "creado_en": r["creado_en"], "creado_por": r["creado_por"],
            "autor": r["autor"] if "autor" in r.keys() else None, "estado": r["estado"], "progreso": r["progreso"], "mensaje": r["mensaje"],
            "resumen": m.get("resumen"), "mes": m.get("mes", "")}


def listar(limite: int = 30) -> list[dict]:
    with db() as c:
        return [_fila(r) for r in c.execute(
            "SELECT q.*, u.nombre AS autor FROM cuadro q LEFT JOIN usuario u ON u.id=q.creado_por ORDER BY q.id DESC LIMIT ?", (limite,))]


def ver(cid: int) -> dict:
    with db() as c:
        r = c.execute("SELECT q.*, u.nombre AS autor FROM cuadro q LEFT JOIN usuario u ON u.id=q.creado_por WHERE q.id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    d = _fila(r)
    m = json.loads(r["meta"] or "{}")
    d["dinamicas"] = m.get("dinamicas", [])
    d["avisos"] = m.get("avisos", [])
    d["archivos"] = {"ppt": (m.get("ppt") or {}).get("nombre"), "zip": (m.get("zip") or {}).get("nombre")}
    return d


def estado(cid: int) -> dict:
    with db() as c:
        r = c.execute("SELECT estado, progreso, mensaje FROM cuadro WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    return dict(r)


def archivo(cid: int, tipo: str) -> tuple[Path, str]:
    """(ruta en disco, nombre con el que se descarga). tipo: 'ppt' o 'zip'."""
    with db() as c:
        r = c.execute("SELECT ruta, estado, meta FROM cuadro WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    info = (json.loads(r["meta"] or "{}")).get(tipo)
    if r["estado"] != "listo" or not info:
        raise ErrorCuadro("Todavía no está listo.", 409)
    ruta = Path(r["ruta"]) / info["archivo"]
    if not ruta.exists():
        raise ErrorCuadro("El archivo ya no está en el servidor. Sube el Excel otra vez.", 410)
    return ruta, info["nombre"]


def miniatura(cid: int, n: int, orden: int) -> bytes:
    with db() as c:
        r = c.execute("SELECT ruta FROM cuadro WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    f = Path(r["ruta"]) / "min" / f"{int(n)}-{int(orden)}.jpg"
    if not f.exists():
        raise ErrorCuadro("No hay imagen.", 404)
    return f.read_bytes()


# ---------------------------------------------------------------------------- crear
def crear(nombre_archivo: str, datos: bytes, usuario_id: int) -> int:
    if len(datos) > LIMITE_MB * 1024 * 1024:
        raise ErrorCuadro(f"El archivo pesa más de {LIMITE_MB} MB.")
    if not re.search(r"\.xlsx$", nombre_archivo or "", re.I):
        raise ErrorCuadro("Sube el Excel en formato .xlsx. Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx.")
    try:
        filas, _ = PE.leer(datos)                      # falla al instante, con el motivo, si no es una pauta
    except PE.ErrorExcel as e:
        raise ErrorCuadro(str(e))
    with db() as c:
        cid = c.execute("INSERT INTO cuadro(nombre,archivo,ruta,creado_por,creado_en,mensaje) VALUES(?,?,?,?,?,?)",
                        (_nombre_de(nombre_archivo), Path(nombre_archivo).name[:200], "", usuario_id, time.time(), "Leyendo el Excel…")).lastrowid
        carpeta = RAIZ / str(cid)
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "original.xlsx").write_bytes(datos)
        c.execute("UPDATE cuadro SET ruta=? WHERE id=?", (str(carpeta), cid))
    _vivos.add(cid)
    threading.Thread(target=_correr, args=(cid,), daemon=True).start()
    return cid


def _guardar(cid: int, **campos):
    sets = ", ".join(f"{k}=?" for k in campos)
    with db() as c:
        c.execute(f"UPDATE cuadro SET {sets} WHERE id=?", (*campos.values(), cid))


def _correr(cid: int):
    try:
        with db() as c:
            r = c.execute("SELECT ruta, nombre FROM cuadro WHERE id=?", (cid,)).fetchone()
        carpeta, nombre = Path(r["ruta"]), r["nombre"]
        filas, avisos = PE.leer((carpeta / "original.xlsx").read_bytes())
        links = [l for d in filas for l in d.links]
        _guardar(cid, progreso=0.05, mensaje=f"Descargando {len(set(links))} imágenes…")

        def avance(hechas, total):
            _guardar(cid, progreso=0.05 + 0.7 * hechas / max(total, 1), mensaje=f"Descargando imágenes: {hechas} de {total}")
        resultados = PI.descargar_todas(links, avance)

        _guardar(cid, progreso=0.8, mensaje="Armando el .zip…")
        mes = PP.mes_principal(filas)
        sufijo = f" - {mes}" if mes else ""
        zip_bytes, indice = PI.armar_zip(filas, resultados, nombre)
        (carpeta / "imagenes.zip").write_bytes(zip_bytes)

        _guardar(cid, progreso=0.88, mensaje="Armando la PPT…")
        ppt_bytes = PP.construir(filas, resultados, indice)
        (carpeta / "cuadro.pptx").write_bytes(ppt_bytes)

        # miniaturas para la pantalla (la imagen entera no hace falta para verla)
        (carpeta / "min").mkdir(exist_ok=True)
        for d in filas:
            for i, l in enumerate(d.links, 1):
                res = resultados.get(l.strip())
                if res and res.ok:
                    with Image.open(io.BytesIO(res.datos)) as im:
                        im = im.convert("RGB")
                        im.thumbnail((220, 220))
                        im.save(carpeta / "min" / f"{d.n}-{i}.jpg", "JPEG", quality=80)

        por_dinamica = []
        for d in filas:
            imgs = []
            for i, l in enumerate(d.links, 1):
                res = resultados.get(l.strip())
                f = next((x for x in indice if x["n"] == d.n and x["orden"] == i), {})
                imgs.append({"orden": i, "ok": bool(res and res.ok), "archivo": f.get("archivo", ""), "error": "" if (res and res.ok) else (res.error if res else "sin respuesta"),
                             "ancho": res.ancho if res else 0, "alto": res.alto if res else 0, "link": l})
            por_dinamica.append({"n": d.n, "fila": d.fila, "hoja": d.hoja, "sector": d.sector, "seccion": d.seccion, "vigencia": d.vigencia,
                                 "hasta": d.hasta, "porcentaje": d.porcentaje, "productos": d.productos, "descripcion": d.descripcion,
                                 "legales": d.legales, "observaciones": d.observaciones, "avisos": d.avisos, "imagenes": imgs})
        ok = sum(1 for d in por_dinamica for i in d["imagenes"] if i["ok"])
        total = sum(len(d["imagenes"]) for d in por_dinamica)
        meta = {"dinamicas": por_dinamica, "avisos": avisos, "mes": mes,
                "resumen": {"dinamicas": len(filas), "imagenes": total, "descargadas": ok, "fallidas": total - ok,
                            "con_avisos": sum(1 for d in por_dinamica if d["avisos"])},
                "ppt": {"archivo": "cuadro.pptx", "nombre": f"CM OFERTAS CPI MI PROMO{sufijo}.pptx"},
                "zip": {"archivo": "imagenes.zip", "nombre": f"Imágenes Mi Promo{sufijo}.zip"}}
        _guardar(cid, estado="listo", progreso=1, mensaje="Listo.", meta=json.dumps(meta, ensure_ascii=False))
    except Exception as e:
        traceback.print_exc()
        _guardar(cid, estado="error", progreso=1, mensaje="No se pudo armar el cuadro: " + (str(e)[:200] or "error inesperado") + ". Sube el Excel otra vez; si se repite, avisa a quien administra.")
    finally:
        _vivos.discard(cid)
