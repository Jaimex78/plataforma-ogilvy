"""Orquesta una campaña: guarda archivos, ejecuta el cruce y exporta el Excel."""
from __future__ import annotations
import hashlib
import io
import json
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

import cv2
import yaml

from .. import ajustes, config
from ..db.conexion import db
from . import cruce, imagen, matriz, ocr, pdfs, ubicar
from .texto import norm, porcentajes

EXT_IMG = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


class OtroPaso(ValueError):
    """El archivo es válido, pero va en el otro paso (PDF en capturas, o imágenes en PDF)."""


CADENAS = ("jumbo", "metro")


def carpeta(campana_id: int, sub: str = "") -> Path:
    p = config.UPLOADS / str(campana_id) / sub
    p.mkdir(parents=True, exist_ok=True)
    return p


def nombre_seguro(n: str) -> str:
    return re.sub(r"[^\w\s.\-()áéíóúñÁÉÍÓÚÑ]", "_", Path(n).name)[:150]


# ---------------------------------------------------------------- capturas
MAX_DESCOMPRIMIDO = 1_500_000_000  # tope de lo que un .zip puede expandir (evita zips bomba)


def _es_zip(nombre: str, datos: bytes) -> bool:
    return nombre.lower().endswith(".zip") or datos[:4] == b"PK\x03\x04"


def _es_pdf(nombre: str, datos: bytes) -> bool:
    return nombre.lower().endswith(".pdf") or datos[:5] == b"%PDF-"


def _abrir_zip(nombre: str, datos: bytes):
    try:
        return zipfile.ZipFile(io.BytesIO(datos))
    except zipfile.BadZipFile:
        raise ValueError(f"'{nombre}' no se pudo abrir como .zip. Vuelve a comprimirlo.")


def _entradas_zip(nombre: str, datos: bytes, nivel: int = 0):
    """Recorre un .zip (también con carpetas y .zip dentro de otro) y entrega (nombre, bytes) de cada archivo útil."""
    with _abrir_zip(nombre, datos) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO:
            raise ValueError(f"'{nombre}' pesa demasiado al descomprimirse.")
        for info in z.infolist():
            n = info.filename
            if info.is_dir() or "__MACOSX" in n or Path(n).name.startswith(".") or not info.file_size:
                continue
            b = z.read(info)
            if _es_zip(n, b) and nivel < 2:
                yield from _entradas_zip(n, b, nivel + 1)
            else:
                yield Path(n).name, b


def _nombre_imagen(nombre: str, ext: str) -> str:
    """Deja el nombre con la extensión real de la imagen: sin extensión, con la equivocada o en un formato convertido."""
    base = Path(nombre).stem if Path(nombre).suffix and len(Path(nombre).suffix) <= 6 else Path(nombre).name
    return (base or "captura") + ext


def guardar_capturas(campana_id: int, nombre: str, datos: bytes, usuario_id: int, cadena: str = "") -> list[dict]:
    """Acepta una imagen en cualquier formato (con o sin extensión) o un .zip de imágenes, también con carpetas.
    Toda imagen se reconoce por su contenido y queda como PNG o JPG que el navegador y el OCR leen.
    Si lo que llega son PDF, levanta OtroPaso para que el servidor lo mande al paso de PDF."""
    dest = carpeta(campana_id, "capturas")
    items: list[tuple[str, bytes, bool]] = []  # (nombre final, bytes, fue convertida)
    pdfs_vistos = 0
    omitidos: list[str] = []
    if not datos:
        raise ValueError(f"'{nombre}' llegó vacío. Puede ser una carpeta: arrastra los archivos, no la carpeta.")

    def sumar(n: str, b: bytes):
        data, ext = imagen.normalizar(b)
        items.append((_nombre_imagen(n, ext), data, data is not b))

    if _es_zip(nombre, datos):
        for n, b in _entradas_zip(nombre, datos):
            if _es_pdf(n, b):
                pdfs_vistos += 1
                continue
            try:
                sumar(n, b)
            except ValueError:
                omitidos.append(n)
        if not items:
            if pdfs_vistos:
                raise OtroPaso(f"'{nombre}' trae PDF, no imágenes.")
            raise ValueError(f"El .zip '{nombre}' no trae imágenes que pueda leer"
                             + (f" (omití: {', '.join(omitidos[:4])})." if omitidos else "."))
    elif _es_pdf(nombre, datos):
        raise OtroPaso(f"'{nombre}' es un PDF.")
    else:
        try:
            sumar(nombre, datos)
        except ValueError as e:
            raise ValueError(f"'{nombre}': {e}. Súbela como imagen (.png, .jpg, .webp) o dentro de un .zip.")
    creadas = []
    with db() as c:
        existentes = {r["hash"]: r["id"] for r in c.execute("SELECT id,hash FROM captura WHERE campana_id=?", (campana_id,))}
        for n, b, conv in items:
            h = hashlib.sha1(b).hexdigest()
            n = nombre_seguro(n)
            ruta = dest / n
            k = 1
            while ruta.exists():
                ruta = dest / f"{Path(n).stem}_{k}{Path(n).suffix}"
                k += 1
            ruta.write_bytes(b)
            cur = c.execute("INSERT INTO archivo(campana_id,tipo,cadena,nombre,ruta,subido_por,subido_en) VALUES(?,?,?,?,?,?,?)",
                            (campana_id, "captura", cadena, ruta.name, str(ruta), usuario_id, time.time()))
            dup = existentes.get(h)
            cur2 = c.execute("INSERT INTO captura(campana_id,archivo_id,nombre,cadena,hash,duplicada_de) VALUES(?,?,?,?,?,?)",
                             (campana_id, cur.lastrowid, ruta.name, cadena, h, dup))
            existentes.setdefault(h, cur2.lastrowid)
            creadas.append({"id": cur2.lastrowid, "nombre": ruta.name, "cadena": cadena, "duplicada": bool(dup), "convertida": conv})
    return creadas


# --------------------------------------------------------------------- PDF
def guardar_pdf(campana_id: int, nombre: str, datos: bytes, cadena: str, usuario_id: int) -> dict:
    cadena = cadena or pdfs.cadena_de_nombre(nombre)
    if cadena not in CADENAS:
        raise ValueError("No pude saber si el archivo es de Jumbo o de Metro. Indícalo.")
    dest = carpeta(campana_id, f"pdf/{cadena}")
    n = nombre_seguro(nombre)
    if _es_zip(nombre, datos):
        tmp = dest / f"_{int(time.time()*1000)}.zip"
        tmp.write_bytes(datos)
        try:
            lista = pdfs.descomprimir(tmp, dest)
        except zipfile.BadZipFile:
            raise ValueError(f"'{nombre}' no se pudo abrir como .zip. Vuelve a comprimirlo.")
        finally:
            tmp.unlink(missing_ok=True)
        if not lista:
            if any(imagen.es_imagen(b) for _, b in _entradas_zip(nombre, datos)):
                raise OtroPaso(f"'{nombre}' trae imágenes, no PDF.")
            raise ValueError("El .zip no trae PDF.")
    elif _es_pdf(nombre, datos):
        if not n.lower().endswith(".pdf"):
            n += ".pdf"
        (dest / n).write_bytes(datos)
        lista = [dest / n]
    elif imagen.es_imagen(datos):
        raise OtroPaso(f"'{nombre}' es una imagen.")
    else:
        raise ValueError(f"'{nombre}' no es un PDF ni un .zip.")
    with db() as c:
        c.execute("INSERT INTO archivo(campana_id,tipo,cadena,nombre,ruta,meta,subido_por,subido_en) VALUES(?,?,?,?,?,?,?,?)",
                  (campana_id, "pdf", cadena, n, str(dest), json.dumps({"paginas": len(lista)}), usuario_id, time.time()))
    return {"cadena": cadena, "paginas": len(lista), "archivo": n}


# ------------------------------------------------------------------ matriz
def filas_matriz(campana_id: int, cadena: str) -> list[dict]:
    with db() as c:
        r = c.execute("SELECT filas FROM matriz WHERE campana_id=? AND cadena=?", (campana_id, cadena)).fetchone()
    return json.loads(r["filas"]) if r else []


# ------------------------------------------------------------------- cruce
def _vigencia_captura(texto: str) -> str:
    t = norm(texto)
    m = re.search(r"valid[oa]s?\s+(?:el|del|para el|para)?\s*([^|]{4,60}?20\d\d)", t)
    return m.group(1).strip() if m else ""


def _dias(s: str) -> set:
    return {int(x) for x in re.findall(r"\b(\d{1,2})\b", s) if 1 <= int(x) <= 31}


def diferencias(fila: dict | None, lectura: dict, zona: str, ocr_txt: str) -> list[dict]:
    """Compara lo que se lee en la captura con la fila. Solo avisa cuando un dato de la matriz no aparece."""
    if not fila:
        return []
    out = []
    todo = f"{zona} {ocr_txt}"
    leidos = {int(n) for n in re.findall(r"\b(\d{2})\b", norm(zona))} | porcentajes(todo)
    dto = cruce.descuentos_fila(fila)
    faltan = sorted(n for n in dto if n not in leidos | porcentajes(ocr_txt) | {int(x) for x in re.findall(r"\b(\d{2})\b", norm(ocr_txt))})
    if faltan:
        out.append({"campo": "descuento", "matriz": ", ".join(f"{n}%" for n in sorted(dto)),
                    "captura": ", ".join(f"{n}%" for n in sorted(x for x in leidos if 5 <= x <= 90)) or "no legible"})
    cant = cruce.cantidad_fila(fila)
    if cant and cant not in norm(todo).replace(",", "."):
        m = re.search(r"([\d.]{3,7})\s*(kilogramos|unidades|kg)", norm(todo).replace(",", "."))
        out.append({"campo": "cantidad", "matriz": str(fila.get("unidades")), "captura": m.group(0) if m else "no legible"})
    vc = _vigencia_captura(todo)
    vm = str(fila.get("vigencia") or "")
    if vc and vm and _dias(vc) and not _dias(vc) <= _dias(vm):
        out.append({"campo": "vigencia", "matriz": vm, "captura": vc})
    return out


def _recorte(pag: dict, bbox, destino: Path):
    x0, y0, x1, y1 = bbox
    pad = 6
    import pymupdf
    clip = pymupdf.Rect(max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad)
    pix = pag["_page"].get_pixmap(dpi=150, clip=clip)
    pix.save(str(destino))


_sugeridas: dict = {}


def sugerir_matriz(campana_id: int, cadena: str) -> dict | None:
    """La matriz de la biblioteca que corresponde a los PDF de esta generación, o None si no hay una clara. Nunca rompe la pantalla."""
    try:
        import pymupdf
        from . import biblioteca as bib, sugerir
        d = config.UPLOADS / str(campana_id) / "pdf" / cadena
        archivos = sorted(d.glob("*.pdf")) if d.exists() else []
        if not archivos:
            return None
        clave = (campana_id, tuple((a.name, a.stat().st_mtime_ns) for a in archivos))
        if clave not in _sugeridas:
            texto = ""
            try:
                with pymupdf.open(archivos[0]) as doc:
                    texto = doc[0].get_text()[:600] if len(doc) else ""
            except Exception:
                pass
            _sugeridas.clear() if len(_sugeridas) > 100 else None
            _sugeridas[clave] = sugerir.sugerir([a.name for a in archivos], texto, [{"id": m["id"], "nombre": m["nombre"], "vigencias": m["vigencias"]} for m in bib.listar(cadena)])
        return _sugeridas[clave]
    except Exception:
        return None


def _estado(campana_id, progreso=None, mensaje=None, estado=None):
    with db() as c:
        if progreso is not None:
            c.execute("UPDATE campana SET progreso=? WHERE id=?", (progreso, campana_id))
        if mensaje is not None:
            c.execute("UPDATE campana SET mensaje=? WHERE id=?", (mensaje, campana_id))
        if estado is not None:
            c.execute("UPDATE campana SET estado=? WHERE id=?", (estado, campana_id))


def ejecutar_cruce(campana_id: int):
    try:
        _estado(campana_id, 0, "Leyendo los PDF…", "cruzando")
        with db() as c:
            c.execute("UPDATE campana SET iniciada_en=?, terminada_en=NULL WHERE id=?", (time.time(), campana_id))
            job = dict(c.execute("SELECT * FROM campana WHERE id=?", (campana_id,)).fetchone())
        cadena = job["cadena"]
        d = config.UPLOADS / str(campana_id) / "pdf" / cadena
        paginas = pdfs.cargar_paginas(sorted(d.glob("*.pdf")), cadena) if d.exists() else []
        filas = filas_matriz(campana_id, cadena)
        por_nom = {f["nomenclatura"]: f for f in filas}
        rec = carpeta(campana_id, "recortes")
        with db() as c:
            caps = [dict(r) for r in c.execute(
                "SELECT * FROM captura WHERE campana_id=? AND duplicada_de IS NULL ORDER BY id", (campana_id,))]
            dups = [dict(r) for r in c.execute(
                "SELECT * FROM captura WHERE campana_id=? AND duplicada_de IS NOT NULL", (campana_id,))]
            rutas = {r["id"]: r["ruta"] for r in c.execute("SELECT id,ruta FROM archivo WHERE campana_id=? AND tipo='captura'", (campana_id,))}
            c.execute("UPDATE captura SET estado='pendiente', decision=NULL WHERE campana_id=?", (campana_id,))
        total = max(1, len(caps))
        for i, cap in enumerate(caps):
            _estado(campana_id, i / total, f"Leyendo la dinámica {i+1} de {len(caps)}")
            ruta = rutas[cap["archivo_id"]]
            img = ubicar.cargar_captura(ruta)
            ubic = ubicar.ubicar(img, paginas) if paginas else []
            lineas = ocr.leer(ruta)
            mejor = ubic[0] if ubic else None
            pag = next((p for p in paginas if mejor and p["pagina"] == mejor["pagina"] and p["archivo"] == mejor.get("archivo")), None)       # por archivo: dos PDF no son la misma página
            fiable = bool(pag and mejor["puntaje"] >= 0.5)
            zona = pdfs.texto_en_zona(pag, mejor["bbox_pts"]) if fiable else ""
            lect = cruce.lectura_de(" ".join(lineas), zona)
            cands = cruce.candidatas(filas, lect, mejor["pagina"] if fiable else None, n=5)
            conf = cruce.confianza(cands, ajustes.obtener("umbral_seguro"), ajustes.obtener("margen_seguro"))
            difs = diferencias(por_nom.get(cands[0]["nomenclatura"]) if cands else None, lect, zona, " ".join(lineas))
            if conf == "alta" and difs:
                conf = "media"
            if fiable:
                _recorte(pag, mejor["bbox_pts"], rec / f"{cap['id']}.png")
            estado, decision = "pendiente", None
            # La plataforma solo pregunta cuando no está segura.
            if conf == "alta" and not difs and cands:
                estado = "confirmada"
                decision = json.dumps({"filas": [cands[0]["nomenclatura"]], "ajustes": {}, "nota": "", "estado": "confirmada", "auto": True})
            with db() as c:
                c.execute("""UPDATE captura SET cadena=?, ubicacion=?, lectura=?, candidatas=?, confianza=?, diferencias=?,
                             estado=?, decision=? WHERE id=?""",
                          (cadena, json.dumps(mejor), json.dumps({"ocr": lineas, "zona": zona}), json.dumps(cands),
                           conf, json.dumps(difs), estado, decision, cap["id"]))
        # las duplicadas heredan el resultado de su original
        with db() as c:
            for dd in dups:
                o = c.execute("SELECT * FROM captura WHERE id=?", (dd["duplicada_de"],)).fetchone()
                if o:
                    c.execute("""UPDATE captura SET cadena=?, ubicacion=?, lectura=?, candidatas=?, confianza=?, diferencias=?,
                                 estado=?, decision=? WHERE id=?""",
                              (o["cadena"], o["ubicacion"], o["lectura"], o["candidatas"], o["confianza"], o["diferencias"],
                               o["estado"], o["decision"], dd["id"]))
        _estado(campana_id, 1, "Listo", "revision")
        with db() as c:
            c.execute("UPDATE campana SET terminada_en=? WHERE id=?", (time.time(), campana_id))
    except Exception as e:  # el error llega a la pantalla, no se pierde en la terminal
        _estado(campana_id, None, f"Error: {e}", "error")
        raise


def lanzar_cruce(campana_id: int):
    t = threading.Thread(target=_seguro, args=(campana_id,), daemon=True)
    t.start()


def _seguro(campana_id):
    try:
        ejecutar_cruce(campana_id)
    except Exception:
        import traceback
        (config.LOGS / "errores.log").open("a").write(f"{time.ctime()} campana {campana_id}\n{traceback.format_exc()}\n")


# ------------------------------------------------------------------ export
def plantilla(cadena: str) -> list[str]:
    """Columnas de salida según la cadena. El administrador las edita en Configuración; por defecto salen de
    config/plantilla_jumbo.yaml o plantilla_metro.yaml."""
    return ajustes.columnas(cadena)


def filas_confirmadas(campana_id: int) -> tuple[dict, list[tuple[dict, dict, str]], list[dict]]:
    """Las dinámicas confirmadas de una generación, listas para salir: [(captura, fila, ruta de la captura)] ordenadas por página y
    nomenclatura, con los ajustes que hizo la persona y la descripción armada. Devuelve también las capturas sin cruce.
    Lo usan el Excel y la PPT de Tarjeta: las dos salen de las mismas filas."""
    with db() as c:
        camp = c.execute("SELECT * FROM campana WHERE id=?", (campana_id,)).fetchone()
        caps = [dict(r) for r in c.execute("SELECT * FROM captura WHERE campana_id=? ORDER BY id", (campana_id,))]
    mats = {ch: {f["nomenclatura"]: f for f in filas_matriz(campana_id, ch)} for ch in CADENAS}
    ruta_cap = {}
    with db() as c:
        for r in c.execute("SELECT id,ruta FROM archivo WHERE campana_id=? AND tipo='captura'", (campana_id,)):
            ruta_cap[r["id"]] = r["ruta"]

    filas_out, sin = [], []
    vistos = set()
    for cap in caps:
        if cap["duplicada_de"]:
            continue
        dec = json.loads(cap["decision"]) if cap["decision"] else None
        if cap["estado"] != "confirmada" or not dec:
            sin.append(cap)
            continue
        difs = json.loads(cap["diferencias"] or "[]")
        for nom in dec.get("filas", []):
            fila = dict(mats.get(cap["cadena"], {}).get(nom) or {})
            if not fila or (cap["cadena"], nom) in vistos:
                continue
            vistos.add((cap["cadena"], nom))
            aj = (dec.get("ajustes") or {}).get(nom) or {}
            nota = []
            for k, v in aj.items():
                if str(fila.get(k)) != str(v):
                    nota.append(f"{k}: matriz {fila.get(k)}, usado {v}")
                    fila[k] = v
            if difs and not aj:
                nota.append("; ".join(f"{d['campo']}: matriz {d['matriz']} / captura {d['captura']}" for d in difs))
            if dec.get("nota"):
                nota.append(dec["nota"])
            fila = armar_salida(fila, ajustes.obtener("etiqueta_medio"))
            fila.update({"captura": "", "nota_diferencia": " | ".join(nota)})
            filas_out.append((cap, fila, ruta_cap.get(cap["archivo_id"], "")))
    filas_out.sort(key=lambda t: (int(t[1].get("pagina") or 0), str(t[1].get("nomenclatura"))))
    return dict(camp), filas_out, sin


def exportar(campana_id: int) -> Path:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XImg
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    camp, filas_out, sin = filas_confirmadas(campana_id)
    filas_out = [(cap, fila) for cap, fila, _ in filas_out]
    cols = plantilla(camp["cadena"])
    ruta_cap = {}
    with db() as c:
        for r in c.execute("SELECT id,ruta FROM archivo WHERE campana_id=? AND tipo='captura'", (campana_id,)):
            ruta_cap[r["id"]] = r["ruta"]

    wb = Workbook()
    ws = wb.active
    ws.title = f"Matriz {camp['cadena'].capitalize()}"
    negro = PatternFill("solid", fgColor="0A0A0A")
    fino = Side(style="thin", color="C7C7C7")
    for j, col in enumerate(cols, 1):
        cel = ws.cell(row=1, column=j, value=col)
        cel.font = Font(bold=True, color="FFFFFF", name="Arial", size=10)
        cel.fill = negro
        cel.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 24
    for i, (cap, fila) in enumerate(filas_out, 2):
        for j, col in enumerate(cols, 1):
            v = fila.get(col)
            cel = ws.cell(row=i, column=j, value=v if v not in ("",) else None)
            cel.border = Border(bottom=fino)
            cel.alignment = Alignment(vertical="center", wrap_text=col in ("producto", "producto_2", "legales", "nota_diferencia", "descripcion_folleto"))
            cel.font = Font(name="Arial", size=10)
            if col in ("omp_dto", "tmc_dto", "puntos_dto") and fila.get(col) and col in (fila.get("_aj") or {}):
                cel.font = Font(name="Arial", size=10, color="EF3B3A", bold=True)
        ws.row_dimensions[i].height = 54
        if "captura" in cols:
            try:
                img = XImg(ruta_cap[cap["archivo_id"]])
                h = 66
                img.width, img.height = img.width * h / img.height, h
                ws.add_image(img, f"{get_column_letter(cols.index('captura') + 1)}{i}")
            except Exception:
                ws.cell(row=i, column=cols.index("captura") + 1, value=cap["nombre"])
    anchos = {"captura": 18, "pagina": 8, "nomenclatura": 22, "producto": 46, "descripcion_folleto": 54, "producto_2": 30, "legales": 40, "nota_diferencia": 40}
    for j, col in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(j)].width = anchos.get(col, 11)
    ws.freeze_panes = "A2"

    if sin:
        w2 = wb.create_sheet("Sin cruce")
        for j, h in enumerate(["captura", "cadena", "estado", "motivo"], 1):
            cel = w2.cell(row=1, column=j, value=h)
            cel.font = Font(bold=True, color="FFFFFF", name="Arial", size=10)
            cel.fill = negro
        for i, cap in enumerate(sin, 2):
            w2.cell(row=i, column=1, value=cap["nombre"])
            w2.cell(row=i, column=2, value=camp["cadena"].capitalize())
            w2.cell(row=i, column=3, value="sin cruce" if cap["estado"] == "sin_cruce" else "pendiente de revisar")
            w2.cell(row=i, column=4, value=(json.loads(cap["decision"]).get("nota") if cap["decision"] else "") or "")
        for j, w in enumerate([28, 10, 22, 50], 1):
            w2.column_dimensions[get_column_letter(j)].width = w

    nombre = re.sub(r"[^\w\-]+", "_", camp["nombre"]).strip("_") or f"generacion_{campana_id}"
    out = config.EXPORTS / f"Matriz_Tarjeta_{nombre}_{time.strftime('%Y%m%d-%H%M%S')}.xlsx"
    wb.save(out)
    return out


# ------------------------------------------------------- salida en Tarjeta Cencosud
def _num(v):
    try:
        x = float(v)
        return int(x) if x == int(x) else x
    except (TypeError, ValueError):
        return None


def _miles(v) -> str:
    return f"{int(round(float(v))):,}".replace(",", ".")


def describir(f: dict, original: str = "", etiqueta: str = "Tarjeta Cencosud") -> str:
    """Arma la dinámica completa como debe verse en la pieza: «40% Tarjeta Cencosud En pollo fresco y congelado»."""
    prod = str(f.get("producto") or "").strip()
    pct, pg, ll = _num(f.get("tmc_dto")), _num(f.get("pague_tmc")), _num(f.get("lleve_tmc"))
    segunda = bool(re.search(r"\b2\s?da\b|\bsegunda\b", norm(original)))
    if pg and ll:
        pref = f"Lleva {ll} paga {pg} {etiqueta}"
    elif pct:
        pref = f"{pct}% {etiqueta}" + (" 2da unidad" if segunda else "")
    elif _num(f.get("pvp_tmc")):
        pref = f"${_miles(f['pvp_tmc'])} con {etiqueta}"
    else:
        pref = ""
    return f"{pref} {prod}".strip()


def armar_salida(fila: dict, etiqueta: str = "Tarjeta Cencosud") -> dict:
    """Deja la fila como la usa Tarjeta Cencosud: los datos TMC de la matriz y la descripción armada."""
    f = dict(fila)
    f["descripcion_folleto"] = describir(f, str(f.get("descripcion_folleto") or ""), etiqueta)
    return f


# --------------------------------------------------------------- retención
def purgar(dias: int) -> dict:
    """Borra del disco los archivos de generaciones y Excel con más de `dias` días. 0 = no hace nada."""
    if not dias:
        return {"generaciones": 0, "excels": 0}
    corte = time.time() - dias * 86400
    gen = ex = 0
    with db() as c:
        viejas = c.execute("SELECT id FROM campana WHERE creada_en<? AND estado!='cruzando' AND (mensaje IS NULL OR mensaje NOT LIKE 'Archivos eliminados%')", (corte,)).fetchall()
        for r in viejas:
            d = config.UPLOADS / str(r["id"])
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                gen += 1
            c.execute("UPDATE campana SET mensaje='Archivos eliminados por retención' WHERE id=?", (r["id"],))
    for f in config.EXPORTS.glob("*.xlsx"):
        if f.stat().st_mtime < corte:
            f.unlink(missing_ok=True)
            ex += 1
    return {"generaciones": gen, "excels": ex}
