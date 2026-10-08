"""Biblioteca de matrices aprobadas: se suben una vez y el equipo de Tarjeta las elige, agrupadas por año y mes."""
from __future__ import annotations
import difflib
import hashlib
import json
import re
import tempfile
import time
from collections import Counter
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


# ------------------------------------------------------------- libros: cada hoja es una matriz
# Cada matriz se llama como su hoja del libro, tal cual («Hoja 317», «Jumbo Matriz Electro Biblia Ini»). La plataforma no inventa
# nombres. Hasta el 2026-10-08 el nombre se armaba con el prefijo de la nomenclatura y la vigencia («FAJ · 03 al 20 diciembre»);
# ese armado vive solo en _nombre_automatico_antiguo, para reconocer y corregir las que ya quedaron así.
TIPOS_ANTIGUOS = {"ELE": "Electro"}


def _mes_en_orden(texto: str) -> int | None:
    """Primer mes que aparece en el texto, en el orden en que se lee ('24 de septiembre al 18 de octubre' -> 9).
    Tolera errores de tipeo ('octurbe', 'septimbre')."""
    for tok in re.findall(r"[a-z]+", norm(texto)):
        if len(tok) < 5:
            continue
        if tok in MESES:
            return MESES.index(tok) + 1
        cerca = difflib.get_close_matches(tok, MESES, n=1, cutoff=0.8)
        if cerca:
            return MESES.index(cerca[0]) + 1
    return None


def _sin_decimales_de_mas(v):
    """Para comparar, no para guardar. 30.0 y 30 son el mismo dato, y 809.2857142857143 (16 cifras, como lo escribe el .xlsx de Google) y
    809.285714285714 (15 cifras, como lo escribe su .ods) también: un archivo los guarda de una forma y otro de otra."""
    if isinstance(v, str):
        return v if v.strip() else None      # un texto vacío y una celda vacía son lo mismo
    if isinstance(v, float):
        v = float(f"{v:.12g}")
        return int(v) if v.is_integer() and abs(v) < 1e15 else v
    if isinstance(v, dict):
        return {k: _sin_decimales_de_mas(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_sin_decimales_de_mas(x) for x in v]
    return v


def _nombre_automatico_antiguo(filas: list[dict]) -> str:
    """El nombre que la plataforma armaba antes («FAJ · 03 al 20 diciembre 2026»). Ya no se usa para nombrar: sirve para saber
    si una matriz publicada todavía tiene ese nombre armado (y se puede cambiar por el de su hoja) o si alguien la renombró."""
    vig = Counter(re.sub(r"\s+", " ", str(f["vigencia"]).strip()).lower() for f in filas if f.get("vigencia"))
    vigencia = vig.most_common(1)[0][0] if vig else ""
    pref = Counter(str(f["nomenclatura"]).split("-")[0].upper() for f in filas).most_common(1)[0][0]
    fecha = re.search(r"-(\d{2})(\d{2})(\d{2})-", str(filas[0]["nomenclatura"]))
    tipo = TIPOS_ANTIGUOS.get(pref, pref)
    if vigencia:
        return f"{tipo} · {vigencia}"[:150]
    if fecha:
        return f"{tipo} · creada el {fecha.group(3)}/{fecha.group(2)}/20{fecha.group(1)}"[:150]
    return tipo[:150]


def _datos_hoja(h: dict, libro: str) -> dict:
    """Nombre (el de la hoja), mes y año sugeridos para una hoja. El mes y el año salen de la vigencia y se pueden editar."""
    filas = h["filas"]
    vig = Counter(re.sub(r"\s+", " ", str(f["vigencia"]).strip()).lower() for f in filas if f.get("vigencia"))
    vigencia = vig.most_common(1)[0][0] if vig else ""
    pref = Counter(str(f["nomenclatura"]).split("-")[0].upper() for f in filas).most_common(1)[0][0]
    nom_ini = str(filas[0]["nomenclatura"])
    fecha = re.search(r"-(\d{2})(\d{2})(\d{2})-", nom_ini)
    mes = _mes_en_orden(vigencia) or (int(fecha.group(2)) if fecha and 1 <= int(fecha.group(2)) <= 12 else None) or date.today().month
    y = re.search(r"\b(20\d\d)\b", " ".join(vig))
    anio = int(y.group(1)) if y else (2000 + int(fecha.group(1)) if fecha else date.today().year)
    nombre = str(h["hoja"]).strip() or "Hoja sin nombre"
    # La huella que reconoce «es la misma matriz y no cambió» ignora si un número se guardó como 30 o como 30.0. Las matrices publicadas
    # antes de ese cambio guardaron la huella anterior: se sigue reconociendo (hash_antiguo).
    clave = hashlib.sha1(json.dumps(_sin_decimales_de_mas(filas), default=str, sort_keys=True).encode()).hexdigest()
    clave_antigua = hashlib.sha1(json.dumps(filas, default=str, sort_keys=True).encode()).hexdigest()
    vigencias = sorted({str(f["vigencia"]) for f in filas if f.get("vigencia")})[:6]
    return {"hoja": h["hoja"], "cadena": h["cadena"], "nombre": nombre[:150], "mes": mes, "anio": anio, "filas": len(filas),
            "vigencias": vigencias, "tiene_estatus": h["tiene_estatus"], "nom_ini": nom_ini, "hash": clave, "hash_antiguo": clave_antigua, "codigo": pref,
            "meta": {"archivo": libro, "libro": libro, "hoja": h["hoja"], "total_filas": len(filas), "vigencias": vigencias,
                     "tiene_estatus": h["tiene_estatus"], "nom_ini": nom_ini, "hash": clave}}


def _filas_en_biblioteca() -> list[dict]:
    """Las matrices de libros que ya están publicadas, con lo que hace falta para reconocerlas al volver a subir un libro."""
    with db() as c:
        rows = c.execute("SELECT id,cadena,nombre,meta,filas FROM biblioteca WHERE activa=1").fetchall()
    out = []
    for r in rows:
        m = json.loads(r["meta"])
        if m.get("hoja") and m.get("nom_ini"):
            # La huella comparable se calcula de lo guardado, no de la huella anotada: así se reconoce también lo publicado antes de que
            # la comparación fuera tolerante.
            h_norm = hashlib.sha1(json.dumps(_sin_decimales_de_mas(json.loads(r["filas"])), default=str, sort_keys=True).encode()).hexdigest()
            out.append({"id": r["id"], "cadena": r["cadena"], "nombre": r["nombre"], "hoja": m["hoja"], "nom_ini": m["nom_ini"], "hash": m.get("hash"),
                        "hash_norm": h_norm, "filas": m.get("total_filas")})
    return out


def _emparejar(datos: list[dict]) -> dict[str, dict]:
    """A cada hoja del libro que se sube, la matriz publicada que le corresponde (hoja -> fila de la biblioteca).
    Pasadas, de la más segura a la menos, y en cada una solo se empareja lo que no deja duda:
      1. misma cadena, nombre de hoja y primera nomenclatura;
      2. mismo contenido (aunque la hoja se llame distinto): así un libro .ods, con los nombres completos, reconoce las matrices que se
         subieron desde un .xlsx con nombres cortados («Hoja 270») y no las duplica;
      3. misma primera nomenclatura y misma cantidad de filas (hojas copiadas que empiezan con el mismo código, pero de distinto tamaño);
      4. misma primera nomenclatura, si hay una sola candidata y una sola hoja que la reclama.
    Lo que sigue sin pareja se publica como matriz nueva."""
    ya = _filas_en_biblioteca()
    res, tomadas = {}, set()
    exacto = {(x["cadena"], x["hoja"], x["nom_ini"]): x for x in ya}
    for d in datos:
        x = exacto.get((d["cadena"], d["hoja"], d["nom_ini"]))
        if x:
            res[d["hoja"]] = x
            tomadas.add(x["id"])

    def pasada(clave_hoja, clave_fila, solo_uno_a_uno: bool):
        grupos_h: dict[tuple, list] = {}
        for d in datos:
            if d["hoja"] not in res and d["cadena"]:
                grupos_h.setdefault((d["cadena"], *clave_hoja(d)), []).append(d)
        grupos_x: dict[tuple, list] = {}
        for x in ya:
            if x["id"] not in tomadas:
                grupos_x.setdefault((x["cadena"], *clave_fila(x)), []).append(x)
        for k, hs in grupos_h.items():
            xs = sorted(grupos_x.get(k, []), key=lambda x: x["id"])
            if xs and len(xs) == len(hs) and (len(xs) == 1 or not solo_uno_a_uno):
                for d, x in zip(hs, xs):          # hojas de contenido idéntico: en el orden del libro
                    res[d["hoja"]] = x
                    tomadas.add(x["id"])

    pasada(lambda d: (d["hash"],), lambda x: (x["hash_norm"],), solo_uno_a_uno=False)
    pasada(lambda d: (d["nom_ini"], d["filas"]), lambda x: (x["nom_ini"], x["filas"]), solo_uno_a_uno=True)
    pasada(lambda d: (d["nom_ini"],), lambda x: (x["nom_ini"],), solo_uno_a_uno=True)
    return res


def _parece_cortado(hoja: str) -> bool:
    """Nombres que delatan un .xlsx descargado de Google Sheets: cortados a 31 letras o reemplazados por «Hoja 270»."""
    return len(hoja) == 31 or bool(re.fullmatch(r"Hoja \d+", hoja))


def _nombre_nuevo(previo: dict, d: dict) -> tuple[str, str]:
    """(nombre, hoja) que quedan para una matriz ya publicada cuando llega su hoja otra vez.
    El nombre que una persona puso a mano no se toca. Un nombre mejor reemplaza a uno peor («Metro Matriz Biblia Inicial Octavilla 18 al 20
    Septiembre 2026» reemplaza a «Hoja 270»), pero uno cortado o genérico nunca reemplaza a uno completo."""
    actual, hoja_vieja, hoja_nueva = previo["nombre"], previo["hoja"], d["hoja"]
    editado = re.sub(r" \(\d+\)$", "", actual) != hoja_vieja[:150]
    peor = (bool(re.fullmatch(r"Hoja \d+", hoja_nueva)) and not re.fullmatch(r"Hoja \d+", hoja_vieja)) \
        or (len(hoja_nueva) == 31 and hoja_vieja != hoja_nueva and hoja_vieja.startswith(hoja_nueva))
    if peor:
        return actual, hoja_vieja
    if not editado and re.sub(r" \(\d+\)$", "", actual) == d["nombre"]:
        return actual, hoja_nueva              # ya es ese nombre; el « (2)» es solo la marca de que otra matriz se llamaba igual
    return (actual if editado else d["nombre"]), hoja_nueva


def _accion(previo: dict | None, d: dict) -> str:
    if not previo:
        return "nueva"
    if previo["hash_norm"] == d["hash"] or previo["hash"] in (d["hash"], d["hash_antiguo"]):
        return "igual" if _nombre_nuevo(previo, d)[0] == previo["nombre"] else "renombra"
    return "actualiza"


def _leer_libro(datos: bytes, nombre: str) -> tuple[list[dict], str]:
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / re.sub(r"[^\w.\- ]", "_", Path(nombre).name)
        ruta.write_bytes(datos)
        formato = "ods" if matriz.ods.es_ods(ruta) else "xlsx"
        hojas = matriz.leer_libro(ruta)
    if not hojas:
        raise ValueError("No encontré hojas con las columnas 'nomenclatura' y 'producto'.")
    return hojas, formato


def analizar_libro(datos: bytes, nombre: str) -> dict:
    """Vista previa de un libro: cada hoja con el nombre, mes y año que tendría y qué pasaría con ella."""
    hojas, formato = _leer_libro(datos, nombre)
    todos = [_datos_hoja(h, nombre) for h in hojas]
    emp = _emparejar(todos)
    out = []
    for d in todos:
        previo = emp.get(d["hoja"])
        d["accion"] = _accion(previo, d)
        if previo:
            nuevo = _nombre_nuevo(previo, d)[0]
            d["antes"] = previo["nombre"] if nuevo != previo["nombre"] else None
            d["nombre"] = nuevo
        else:
            d["antes"] = None
        d.pop("meta")
        out.append(d)
    cortados = [d["hoja"] for d in out if _parece_cortado(d["hoja"])] if formato == "xlsx" else []
    return {"libro": nombre, "formato": formato, "hojas": out, "sin_cadena": [d["hoja"] for d in out if not d["cadena"]], "nombres_cortados": cortados}


def guardar_libro(datos: bytes, nombre: str, usuario_id: int, hojas_elegidas: list[str] | None = None) -> dict:
    """Publica cada hoja del libro como una matriz propia. Si la hoja ya estaba (misma hoja y primera nomenclatura, o la misma primera
    nomenclatura con otro nombre de hoja), se actualiza su contenido y su nombre si ahora es mejor, y se respeta el nombre, mes y año que
    le puso una persona; si no cambió nada, se deja igual."""
    hojas, _ = _leer_libro(datos, nombre)
    nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(nombre).name)[:150]
    dest = config.BIBLIOTECA / f"{int(time.time()*1000)}_{nombre}"
    dest.write_bytes(datos)
    todos = [_datos_hoja(h, nombre) for h in hojas]
    emp = _emparejar(todos)
    with db() as c:
        usados = {(r["cadena"], r["nombre"]) for r in c.execute("SELECT cadena, nombre FROM biblioteca WHERE activa=1")}
    res = {"nuevas": [], "actualizadas": [], "renombradas": [], "sin_cambios": [], "omitidas": []}
    for h, d in zip(hojas, todos):
        if hojas_elegidas is not None and h["hoja"] not in hojas_elegidas:
            res["omitidas"].append({"hoja": h["hoja"], "motivo": "no la elegiste"})
            continue
        if not d["cadena"]:
            res["omitidas"].append({"hoja": h["hoja"], "motivo": "no pude saber si es de Jumbo o de Metro"})
            continue
        previo = emp.get(d["hoja"])
        filas = json.dumps(h["filas"], default=str)
        accion = _accion(previo, d)
        with db() as c:
            if accion == "igual":
                res["sin_cambios"].append(previo["nombre"])
            elif previo:
                nuevo, hoja_meta = _nombre_nuevo(previo, d)
                if nuevo != previo["nombre"]:   # el nombre nuevo no puede chocar con otra matriz de la misma cadena
                    base, k = nuevo, 2
                    while (d["cadena"], nuevo) in usados:
                        nuevo, k = f"{base} ({k})", k + 1
                    usados.discard((d["cadena"], previo["nombre"]))
                    usados.add((d["cadena"], nuevo))
                meta = {**d["meta"], "hoja": hoja_meta}
                c.execute("UPDATE biblioteca SET archivo=?, ruta=?, filas=?, meta=?, nombre=? WHERE id=?",
                          (nombre, str(dest), filas, json.dumps(meta), nuevo, previo["id"]))
                res["renombradas" if accion == "renombra" else "actualizadas"].append(nuevo)
            else:
                n, k = d["nombre"], 2
                while (d["cadena"], n) in usados:  # otra matriz de la misma cadena ya se llama así (otro libro con la misma hoja)
                    n, k = f"{d['nombre']} ({k})", k + 1
                usados.add((d["cadena"], n))
                c.execute("""INSERT INTO biblioteca(cadena,anio,mes,nombre,archivo,ruta,filas,meta,subido_por,subido_en)
                             VALUES(?,?,?,?,?,?,?,?,?,?)""",
                          (d["cadena"], d["anio"], d["mes"], n, nombre, str(dest), filas, json.dumps(d["meta"]), usuario_id, time.time()))
                res["nuevas"].append(n)
    if not (res["nuevas"] or res["actualizadas"] or res["renombradas"]):
        dest.unlink(missing_ok=True)
    return res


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
                    "hoja": meta.get("hoja") if meta.get("libro") else None, "libro": meta.get("libro"),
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


def renombrar_a_hoja(aplicar: bool = False) -> dict:
    """Pone a cada matriz de un libro el nombre de su hoja, si todavía tiene el nombre que la plataforma le armaba solita.
    Las que una persona renombró a mano no se tocan. Sin `aplicar` solo dice qué haría."""
    with db() as c:
        rows = c.execute("SELECT id,cadena,nombre,meta,filas FROM biblioteca WHERE activa=1 ORDER BY id").fetchall()
    usados = {(r["cadena"], r["nombre"]) for r in rows}
    res = {"renombradas": [], "ya_estaban": [], "editadas_a_mano": [], "sin_hoja": []}
    for r in rows:
        meta = json.loads(r["meta"])
        hoja = str(meta.get("hoja") or "").strip()
        if not (hoja and meta.get("libro")):
            res["sin_hoja"].append({"id": r["id"], "nombre": r["nombre"]})
            continue
        if r["nombre"] == hoja[:150]:
            res["ya_estaban"].append({"id": r["id"], "nombre": r["nombre"]})
            continue
        base = re.sub(r" \(\d+\)$", "", r["nombre"])
        if base != _nombre_automatico_antiguo(json.loads(r["filas"])):
            res["editadas_a_mano"].append({"id": r["id"], "nombre": r["nombre"], "hoja": hoja})
            continue
        nuevo, k = hoja[:150], 2
        while (r["cadena"], nuevo) in usados:
            nuevo, k = f"{hoja[:140]} ({k})", k + 1
        usados.discard((r["cadena"], r["nombre"]))
        usados.add((r["cadena"], nuevo))
        res["renombradas"].append({"id": r["id"], "cadena": r["cadena"], "antes": r["nombre"], "despues": nuevo})
    if aplicar and res["renombradas"]:
        with db() as c:
            for x in res["renombradas"]:
                c.execute("UPDATE biblioteca SET nombre=? WHERE id=?", (x["despues"], x["id"]))
    return res
