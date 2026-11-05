"""Cuadro de materiales de Puntos Cencosud: del Excel del cliente a la PPT con wireframes y el .zip con las imágenes.

Una «cuadro» es una subida. Al subir el Excel se valida al instante (si no sirve, se dice por qué) y queda esperando una respuesta: ¿lleva KV?
(estado «kv»). Si no lleva («Sin KV») se arma de una vez. Si lleva, se suben los KV (imágenes sueltas y/o .zip), el servidor los valida y propone
a qué pieza va cada uno (estado «asignar»); con la asignación confirmada corre el resto en segundo plano: descargar las imágenes de los links,
armar el .zip, armar la PPT. El estado y el avance se guardan para que la pantalla los muestre.

La plataforma lleva su propia plantilla limpia de KV (el fondo de Mi Promo, hecho con los píxeles de las piezas reales del equipo: ver tools/crear_plantilla_kv.py).
Funciona como un KV más, con el id 0: se elige de una vez («Usar la plantilla»), o aparece en el selector de cada pieza, y es lo que llevan las
piezas que quedan sin KV al subir los de la persona. El cierre no la lleva: su fondo es otro."""
from __future__ import annotations
import io
import json
import re
import shutil
import threading
import time
import traceback
import unicodedata
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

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
LIMITE_KV_MB = 25                 # un KV exportado para pantalla pesa de 1 a 10 MB; hasta 25 MB por si viene en alta
LIMITE_KV_PIXELES = 40_000_000    # se mira el encabezado antes de decodificar: una imagen enorme no debe tumbar el servidor
KV_FORMATOS = {"JPEG", "PNG", "WEBP"}
KV_LADO_MAX = 2160                # el lienzo de la pieza es de 1080 x 566: con el doble sobra para recortar
KV_MAX = 40                       # cuántos KV caben en un cuadro (el ejemplo trae 8)
LIMITE_ZIP_MB = 100               # lo que puede pesar un .zip de KV (8 piezas de 1080 x 1080 pesan unos 4 MB)
ZIP_ENTRADAS_MAX = 300
ZIP_DESCOMPRIMIDO_MB = 300        # suma de lo que declara el .zip: protege de un zip «bomba»
EXT_KV = (".jpg", ".jpeg", ".png", ".webp")
PIEZA_ANCHO, PIEZA_ALTO = 1080, 565
RAIZ = config.UPLOADS / "puntos"
PLANTILLA_ID = 0                  # la plantilla de la plataforma, en el lugar de un KV subido
PLANTILLA_NOMBRE = "Plantilla Mi Promo"
_ASSETS_KV = Path(__file__).resolve().parent.parent / "assets" / "puntos" / "kv"
_PLANTILLAS = {"bodegon": "mi-promo-bodegon.jpg", "portada": "mi-promo-portada.jpg"}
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


def _solo_plantilla(m: dict) -> bool:
    """True si todo el fondo del cuadro es la plantilla de la plataforma (ningún KV de la persona)."""
    a = m.get("asignacion") or {}
    ids = [x for x in [a.get("portada"), a.get("cierre"), *(a.get("dinamicas") or {}).values()] if x is not None]
    return bool(m.get("con_kv")) and bool(ids) and all(x == PLANTILLA_ID for x in ids)


def _fila(r) -> dict:
    m = json.loads(r["meta"] or "{}")
    return {"id": r["id"], "nombre": r["nombre"], "archivo": r["archivo"], "creado_en": r["creado_en"], "creado_por": r["creado_por"],
            "autor": r["autor"] if "autor" in r.keys() else None, "estado": r["estado"], "progreso": r["progreso"], "mensaje": r["mensaje"],
            "resumen": m.get("resumen"), "mes": m.get("mes", ""), "lectura": m.get("lectura"), "kv": bool(m.get("con_kv")),
            "solo_plantilla": _solo_plantilla(m)}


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
    d["kvs"] = m.get("kvs", [])              # los KV que se subieron: [{id, nombre, ancho, alto, avisos}]
    d["asignacion"] = m.get("asignacion")    # {portada, cierre, dinamicas: {n: id}}; los ids son de «kvs»
    d["avisos_kv"] = m.get("avisos_kv", [])  # lo que se ignoró al abrir los .zip o no se pudo usar
    d["con_kv"] = bool(m.get("con_kv"))
    d["plantilla"] = {"id": PLANTILLA_ID, "nombre": PLANTILLA_NOMBRE, "ancho": PIEZA_ANCHO, "alto": PIEZA_ALTO, "avisos": []} if plantilla_disponible() else None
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


def miniatura_kv(cid: int, kid: int) -> bytes:
    if kid == PLANTILLA_ID:                              # la plantilla no se sube: es de la plataforma
        if not plantilla_disponible():
            raise ErrorCuadro("La plantilla no está en el servidor.", 404)
        return _plantilla_miniatura()
    with db() as c:
        r = c.execute("SELECT ruta FROM cuadro WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    f = Path(r["ruta"]) / "kv" / f"{int(kid)}-min.jpg"
    if not f.exists():
        raise ErrorCuadro("No hay ese KV.", 404)
    return f.read_bytes()


# ---------------------------------------------------------------------------- la plantilla de la plataforma
@lru_cache(maxsize=4)
def _plantilla_bytes(clave: str) -> bytes | None:
    f = _ASSETS_KV / _PLANTILLAS[clave]
    return f.read_bytes() if f.is_file() else None


def plantilla(destino) -> tuple[bytes, str] | None:
    """(imagen, nombre) de la plantilla para esa pieza: la de la portada, o la de los bodegones para las dinámicas. El cierre no lleva plantilla."""
    if destino == "cierre":
        return None
    datos = _plantilla_bytes("portada" if destino == "portada" else "bodegon")
    return (datos, PLANTILLA_NOMBRE) if datos else None


def plantilla_disponible() -> bool:
    return all(_plantilla_bytes(k) for k in _PLANTILLAS)


@lru_cache(maxsize=4)
def _plantilla_miniatura(clave: str = "bodegon") -> bytes:
    with Image.open(io.BytesIO(_plantilla_bytes(clave) or b"")) as im:
        im = im.convert("RGB")
        im.thumbnail((520, 520), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)
        return b.getvalue()


def miniatura_plantilla(clave: str) -> bytes:
    """La vista previa de la plantilla: «piezas» (las dinámicas) o «portada»."""
    clave = {"piezas": "bodegon", "portada": "portada"}.get(clave)
    if not clave or not plantilla_disponible():
        raise ErrorCuadro("Esa plantilla no existe.", 404)
    return _plantilla_miniatura(clave)


def plantillas_zip() -> bytes:
    """Las dos plantillas en un .zip, para quien las quiera usar fuera de la plataforma."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_STORED) as z:
        for clave, nombre in (("bodegon", "Plantilla Mi Promo, piezas.jpg"), ("portada", "Plantilla Mi Promo, portada.jpg")):
            if _plantilla_bytes(clave):
                z.writestr(nombre, _plantilla_bytes(clave))
    return b.getvalue()


def _con_plantilla(asg: dict) -> dict:
    """Lo que la propuesta deja sin KV (portada y dinámicas, no el cierre) lleva la plantilla: es el fondo genérico."""
    if not plantilla_disponible():
        return asg
    return {"portada": PLANTILLA_ID if asg["portada"] is None else asg["portada"], "cierre": asg["cierre"],
            "dinamicas": {n: (PLANTILLA_ID if kid is None else kid) for n, kid in asg["dinamicas"].items()}}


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
    # Lo que se leyó, para que la pantalla lo diga mientras pregunta por el KV
    lectura = {"dinamicas": len(filas), "imagenes": sum(len(d.links) for d in filas), "mes": PP.mes_principal(filas), "con_avisos": sum(1 for d in filas if d.avisos),
               "lista": [{"n": d.n, "sector": d.sector, "seccion": d.seccion, "productos": d.productos or d.descripcion} for d in filas]}
    with db() as c:
        cid = c.execute("INSERT INTO cuadro(nombre,archivo,ruta,creado_por,creado_en,estado,mensaje,meta) VALUES(?,?,?,?,?,?,?,?)",
                        (_nombre_de(nombre_archivo), Path(nombre_archivo).name[:200], "", usuario_id, time.time(), "kv",
                         "Falta decidir si lleva KV.", json.dumps({"lectura": lectura}, ensure_ascii=False))).lastrowid
        carpeta = RAIZ / str(cid)
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "original.xlsx").write_bytes(datos)
        c.execute("UPDATE cuadro SET ruta=? WHERE id=?", (str(carpeta), cid))
    return cid                                         # no se arma nada hasta que se responda lo del KV (decidir_kv)


def _nombre_seguro(nombre: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "", Path((nombre or "KV").replace("\\", "/")).name).strip()[:120] or "KV"


def _preparar_kv(datos: bytes) -> tuple[bytes, bytes, int, int, list[str]]:
    """Valida el KV y lo deja listo. Devuelve (JPEG normalizado, miniatura, ancho y alto originales, avisos). Todo en memoria: si falla, no queda nada."""
    if len(datos) > LIMITE_KV_MB * 1024 * 1024:
        raise ErrorCuadro(f"El KV pesa más de {LIMITE_KV_MB} MB. Expórtalo más liviano (.jpg) y súbelo otra vez.")
    try:
        with Image.open(io.BytesIO(datos)) as im:
            if im.format not in KV_FORMATOS:
                raise ErrorCuadro("El KV tiene que ser una imagen .jpg, .png o .webp.")
            ancho, alto = im.size
            if ancho * alto > LIMITE_KV_PIXELES:
                raise ErrorCuadro(f"El KV mide {ancho} x {alto} px: es demasiado grande. Redúcelo a unos 4000 px de ancho y súbelo otra vez.")
            im = ImageOps.exif_transpose(im)               # respeta la orientación de las fotos de celular
            im.load()
            if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
                sobre = im.convert("RGBA")                 # un fondo con transparencia se aplana sobre blanco
                im = Image.new("RGB", sobre.size, "white")
                im.paste(sobre, mask=sobre.getchannel("A"))
            else:
                im = im.convert("RGB")
    except ErrorCuadro:
        raise
    except Exception:
        raise ErrorCuadro("No pude abrir ese archivo como imagen. Sube el KV en .jpg, .png o .webp.")
    avisos = []
    if ancho < PIEZA_ANCHO or alto < PIEZA_ALTO:
        avisos.append(f"Más chico que la pieza ({ancho} x {alto} px, la pieza es de {PIEZA_ANCHO} x {PIEZA_ALTO}): se agranda y puede verse borroso.")
    if abs((ancho / alto) / (PIEZA_ANCHO / PIEZA_ALTO) - 1) > 0.12:
        avisos.append(f"Otra proporción que la pieza ({PIEZA_ANCHO} x {PIEZA_ALTO}): se centra y se recorta lo que sobre.")
    im.thumbnail((KV_LADO_MAX, KV_LADO_MAX), Image.LANCZOS)
    grande = io.BytesIO()
    im.save(grande, "JPEG", quality=92)
    mini = im.copy()
    mini.thumbnail((480, 480), Image.LANCZOS)
    chico = io.BytesIO()
    mini.save(chico, "JPEG", quality=82)
    return grande.getvalue(), chico.getvalue(), ancho, alto, avisos


def _extraer_zip(nombre: str, datos: bytes) -> tuple[list[tuple[str, bytes]], list[str]]:
    """Las imágenes de un .zip de KV, en memoria: nada se escribe en disco con el nombre que trae el zip (un nombre como «../../x» no hace nada).
    Se ignoran las carpetas, los archivos de sistema (__MACOSX, ._x, .DS_Store) y lo que no es .jpg, .png o .webp."""
    if len(datos) > LIMITE_ZIP_MB * 1024 * 1024:
        raise ErrorCuadro(f"«{nombre}» pesa más de {LIMITE_ZIP_MB} MB.")
    try:
        z = zipfile.ZipFile(io.BytesIO(datos))
        infos = z.infolist()
    except Exception:
        raise ErrorCuadro(f"No pude abrir «{nombre}» como .zip. Vuelve a comprimirlo, o sube las imágenes sueltas.")
    if len(infos) > ZIP_ENTRADAS_MAX:
        raise ErrorCuadro(f"«{nombre}» trae {len(infos)} archivos: demasiados para ser KV (máximo {ZIP_ENTRADAS_MAX}).")
    if sum(i.file_size for i in infos) > ZIP_DESCOMPRIMIDO_MB * 1024 * 1024:
        raise ErrorCuadro(f"«{nombre}» pesa demasiado al descomprimirse (más de {ZIP_DESCOMPRIMIDO_MB} MB).")
    imagenes, otros = [], 0
    for i in infos:
        ruta = i.filename.replace("\\", "/")
        base = ruta.rsplit("/", 1)[-1]
        if i.is_dir() or not base or base.startswith("._") or base in (".DS_Store", "Thumbs.db") or "__MACOSX" in ruta.split("/"):
            continue
        if not base.lower().endswith(EXT_KV):
            otros += 1
            continue
        if i.flag_bits & 0x1:
            raise ErrorCuadro(f"«{nombre}» tiene contraseña: quítasela y vuelve a subirlo.")
        try:
            with z.open(i) as f:
                imagenes.append((_nombre_seguro(base), f.read(LIMITE_KV_MB * 1024 * 1024 + 1)))      # el tope evita que un zip mentiroso llene la memoria
        except Exception:
            otros += 1
    avisos = [f"En «{nombre}» ignoré {otros} archivo{'s' if otros != 1 else ''} que no {'son imágenes' if otros != 1 else 'es una imagen'} (.jpg, .png o .webp)."] if otros else []
    return imagenes, avisos


# ---- a qué pieza va cada KV
_VACIAS = {"de", "del", "la", "el", "los", "las", "para", "con", "por", "una", "uno", "sus", "mas"}
_RUIDO = {"kv", "fondo", "fondos", "limpio", "limpia", "final", "copia", "png", "jpg", "jpeg", "webp", "promo", "general", "generico", "base", "comun", "todas", "todos",
          "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"}


def _raiz(w: str) -> str:
    for suf in ("es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            w = w[:-len(suf)]
            break
    return w[:-1] if w.endswith(("e", "a", "o")) and len(w) >= 5 else w


def _palabras(texto: str) -> set[str]:
    """Las palabras que sirven para reconocer una pieza: sin tildes, sin plurales, sin relleno («Disfraces para Mascotas» ~ «Disfraces mascota»)."""
    t = "".join(ch for ch in unicodedata.normalize("NFKD", (texto or "").lower()) if not unicodedata.combining(ch))
    t = re.sub(r"\.(jpe?g|png|webp)$", "", t)
    return {_raiz(w) for w in re.findall(r"[a-z0-9]+", t)
            if len(w) >= 3 and w not in _VACIAS and w not in _RUIDO and not re.fullmatch(r"\d+(x\d+)?(px)?", w)}


def proponer(kvs: list[dict], dinamicas: list[dict]) -> dict:
    """La asignación que se le propone a la persona (ella la confirma o la cambia): {portada, cierre, dinamicas: {n: id}}.
    «Portada» y «Cierre» por el nombre; cada KV a la dinámica con la que comparte más palabras (sin repetir); un KV sin palabras que lo distingan
    (o el único que no coincide con nada) es general y sirve a todas las dinámicas que queden sin el suyo y a la portada. El cierre solo lleva KV si
    alguno se llama «Cierre»: no es un bodegón."""
    asg = {"portada": None, "cierre": None, "dinamicas": {str(d["n"]): None for d in dinamicas}}
    resto = []
    for k in kvs:
        norm = "".join(ch for ch in unicodedata.normalize("NFKD", k["nombre"].lower()) if not unicodedata.combining(ch))
        if "portada" in norm and asg["portada"] is None:
            asg["portada"] = k["id"]
        elif "cierre" in norm and asg["cierre"] is None:
            asg["cierre"] = k["id"]
        else:
            resto.append(k)
    pares = []
    for k in resto:
        pk = _palabras(k["nombre"])
        for d in dinamicas:
            comunes = len(pk & (_palabras(d["productos"]) | _palabras(d["seccion"])))
            if comunes:
                pares.append((-comunes, -comunes / len(pk), d["n"], k["id"]))
    usados, ocupadas = set(), set()
    for _, _, n, kid in sorted(pares):
        if n not in ocupadas and kid not in usados:
            asg["dinamicas"][str(n)] = kid
            usados.add(kid)
            ocupadas.add(n)
    sueltos = [k for k in resto if k["id"] not in usados]
    generales = [k for k in sueltos if not _palabras(k["nombre"])] or (sueltos if len(resto) == 1 else [])
    if generales:
        g = generales[0]["id"]
        asg["dinamicas"] = {n: (kid if kid is not None else g) for n, kid in asg["dinamicas"].items()}
        if asg["portada"] is None:
            asg["portada"] = g
    return asg


_cerrojo = threading.Lock()


def _cargar_para_decidir(cid: int):
    with db() as c:
        r = c.execute("SELECT ruta, estado, meta FROM cuadro WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ErrorCuadro("No encuentro ese cuadro.", 404)
    if r["estado"] not in ("kv", "asignar"):
        raise ErrorCuadro("Este cuadro ya se está armando o ya está listo: lo del KV ya se respondió.", 409)
    return Path(r["ruta"]), json.loads(r["meta"] or "{}")


def _arrancar(cid: int, meta: dict):
    """Deja el cuadro «procesando» con la decisión ya guardada y lanza el armado en segundo plano."""
    with db() as c:                                    # el primero que responde se queda con el cuadro; el segundo recibe un 409
        n = c.execute("UPDATE cuadro SET estado='procesando', progreso=0, mensaje='Leyendo el Excel…', meta=? WHERE id=? AND estado IN ('kv','asignar')",
                      (json.dumps(meta, ensure_ascii=False), cid)).rowcount
    if n != 1:
        raise ErrorCuadro("Este cuadro ya se está armando o ya está listo: lo del KV ya se respondió.", 409)
    _vivos.add(cid)
    threading.Thread(target=_correr, args=(cid,), daemon=True).start()


def sin_kv(cid: int) -> None:
    """«Sin KV»: se arma con el fondo genérico de siempre (y se descartan los KV que se hubieran subido)."""
    with _cerrojo:
        carpeta, meta = _cargar_para_decidir(cid)
        for k in ("kvs", "asignacion", "avisos_kv"):
            meta.pop(k, None)
        meta["con_kv"] = False
        shutil.rmtree(carpeta / "kv", ignore_errors=True)
        _arrancar(cid, meta)


def usar_plantilla(cid: int) -> None:
    """«Usar la plantilla»: la portada y todas las dinámicas llevan la plantilla limpia de Mi Promo; el cierre, el fondo de siempre (se descartan los KV
    que se hubieran subido)."""
    if not plantilla_disponible():
        raise ErrorCuadro("La plantilla no está en el servidor: avisa a quien administra.", 500)
    with _cerrojo:
        carpeta, meta = _cargar_para_decidir(cid)
        for k in ("kvs", "avisos_kv"):
            meta.pop(k, None)
        validas = sorted({str(d["n"]) for d in (meta.get("lectura") or {}).get("lista", [])}, key=int)
        meta["asignacion"] = {"portada": PLANTILLA_ID, "cierre": None, "dinamicas": {n: PLANTILLA_ID for n in validas}}
        meta["con_kv"] = True
        shutil.rmtree(carpeta / "kv", ignore_errors=True)
        _arrancar(cid, meta)


def subir_kvs(cid: int, archivos: list[tuple[str, bytes]]) -> None:
    """Recibe los KV (imágenes sueltas y/o .zip), los valida y los deja con una asignación propuesta. No arma nada: queda en «asignar» hasta que
    se confirme. Se puede volver a subir mientras tanto: el juego nuevo reemplaza al anterior."""
    candidatos, avisos = [], []
    for nombre, datos in archivos:
        nombre = _nombre_seguro(nombre)
        if not datos:
            avisos.append(f"«{nombre}» está vacío y no se tomó.")
        elif nombre.lower().endswith(".zip") or datos[:4] == b"PK\x03\x04":
            imgs, av = _extraer_zip(nombre, datos)
            candidatos += imgs
            avisos += av
        else:
            candidatos.append((nombre, datos))
    if not candidatos:
        raise ErrorCuadro(" ".join(avisos) or "No encontré imágenes (.jpg, .png o .webp) en lo que subiste.")
    if len(candidatos) > KV_MAX:
        raise ErrorCuadro(f"Son {len(candidatos)} KV y el máximo es {KV_MAX}. Sube solo los de este cuadro.")
    kvs, listos, vistos = [], [], {}
    for nombre, datos in candidatos:
        try:
            grande, mini, ancho, alto, av = _preparar_kv(datos)
        except ErrorCuadro as e:
            avisos.append(f"No pude usar «{nombre}»: {e}")
            continue
        vistos[nombre] = vistos.get(nombre, 0) + 1
        etiqueta = nombre if vistos[nombre] == 1 else re.sub(r"(\.[^.]+)?$", lambda m: f" ({vistos[nombre]}){m.group(0) or ''}", nombre, count=1)
        kvs.append({"id": len(kvs) + 1, "nombre": etiqueta, "ancho": ancho, "alto": alto, "avisos": av})
        listos.append((grande, mini))
    if not kvs:
        raise ErrorCuadro(" ".join(avisos[:3]))
    with _cerrojo:
        carpeta, meta = _cargar_para_decidir(cid)
        shutil.rmtree(carpeta / "kv", ignore_errors=True)
        (carpeta / "kv").mkdir(parents=True, exist_ok=True)
        for k, (grande, mini) in zip(kvs, listos):
            (carpeta / "kv" / f"{k['id']}.jpg").write_bytes(grande)
            (carpeta / "kv" / f"{k['id']}-min.jpg").write_bytes(mini)
        meta.update(kvs=kvs, avisos_kv=avisos, asignacion=_con_plantilla(proponer(kvs, (meta.get("lectura") or {}).get("lista", []))))
        with db() as c:
            n = c.execute("UPDATE cuadro SET estado='asignar', mensaje='Falta confirmar a qué pieza va cada KV.', meta=? WHERE id=? AND estado IN ('kv','asignar')",
                          (json.dumps(meta, ensure_ascii=False), cid)).rowcount
        if n != 1:
            raise ErrorCuadro("Este cuadro ya se está armando o ya está listo: lo del KV ya se respondió.", 409)


def asignar_kvs(cid: int, portada: int | None, cierre: int | None, dinamicas: dict) -> None:
    """Confirma a qué pieza va cada KV y arranca el armado. Los ids son los de los KV subidos; None = esa pieza queda con el fondo genérico."""
    with _cerrojo:
        carpeta, meta = _cargar_para_decidir(cid)
        kvs = {k["id"] for k in meta.get("kvs", [])}
        if not kvs:
            raise ErrorCuadro("Primero sube los KV (o elige «Sin KV»).", 409)
        validas = {str(d["n"]) for d in (meta.get("lectura") or {}).get("lista", [])}
        con_plantilla = kvs | {PLANTILLA_ID} if plantilla_disponible() else kvs               # la plantilla vale para la portada y las dinámicas
        malas = [x for x in [portada, *dinamicas.values()] if x is not None and x not in con_plantilla] + [x for x in [cierre] if x is not None and x not in kvs]
        if malas or set(dinamicas) - validas:
            raise ErrorCuadro("La asignación no es válida: hay un KV o una dinámica que no existe. Recarga la página y vuelve a elegir.")
        asg = {"portada": portada, "cierre": cierre, "dinamicas": {n: dinamicas.get(n) for n in sorted(validas, key=int)}}
        meta["asignacion"] = asg
        meta["con_kv"] = any(x is not None for x in [portada, cierre, *asg["dinamicas"].values()])
        _arrancar(cid, meta)


def _guardar(cid: int, **campos):
    sets = ", ".join(f"{k}=?" for k in campos)
    with db() as c:
        c.execute(f"UPDATE cuadro SET {sets} WHERE id=?", (*campos.values(), cid))


def _fondos_de(carpeta: Path, meta: dict) -> dict:
    """Los KV de cada destino, leídos de disco: {"portada": (bytes, nombre), "cierre": ..., n de la dinámica: ...}."""
    asg, por_id = meta.get("asignacion") or {}, {k["id"]: k for k in meta.get("kvs", [])}
    destinos = {"portada": asg.get("portada"), "cierre": asg.get("cierre"), **{int(n): kid for n, kid in (asg.get("dinamicas") or {}).items()}}
    cache, out = {}, {}
    for destino, kid in destinos.items():
        if kid == PLANTILLA_ID and destino != "cierre":
            p = plantilla(destino)
            if p:
                out[destino] = p
            continue
        if kid is None or kid not in por_id:
            continue
        if kid not in cache:
            f = carpeta / "kv" / f"{kid}.jpg"
            cache[kid] = (f.read_bytes(), por_id[kid]["nombre"]) if f.exists() else None
        if cache[kid]:
            out[destino] = cache[kid]
    return out


def _correr(cid: int):
    try:
        with db() as c:
            r = c.execute("SELECT ruta, nombre, meta FROM cuadro WHERE id=?", (cid,)).fetchone()
        carpeta, nombre = Path(r["ruta"]), r["nombre"]
        meta0 = json.loads(r["meta"] or "{}")
        fondos = _fondos_de(carpeta, meta0)                         # {destino: (bytes del KV, nombre)}; vacío = sin KV, el fondo genérico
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
        ppt_bytes = PP.construir(filas, resultados, indice, kvs=fondos or None)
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
        meta = {"dinamicas": por_dinamica, "avisos": avisos, "mes": mes, "con_kv": bool(fondos),
                "kvs": meta0.get("kvs", []) if fondos else [], "asignacion": meta0.get("asignacion") if fondos else None, "avisos_kv": meta0.get("avisos_kv", []) if fondos else [],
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
