"""Clientes (espacios), módulos y quién ve qué.

La plataforma ya no es de un solo cliente. Cada cliente tiene su nombre, su logo, sus colores y los módulos
que tiene activos. Cada persona tiene un acceso por cliente y por módulo. Las personas administradoras ven todo."""
from __future__ import annotations
import json
import re
import time

from .db.conexion import db

# Catálogo de módulos que existen en la plataforma. Un cliente sin módulos aparece como "En proceso".
MODULOS = {
    "generar":         {"nombre": "Generar matrices",   "grupo": "Equipo de Cuentas", "icono": "mas", "vista": "#/",            "listo": True},
    "reportes":        {"nombre": "Reportes",           "grupo": "Seguimiento", "icono": "reportes",  "vista": "#/reportes",    "listo": True},
    "historial":       {"nombre": "Historial",          "grupo": "Seguimiento", "icono": "historial", "vista": "#/historial",   "listo": True},
    "biblioteca":      {"nombre": "Matrices aprobadas", "grupo": "Biblioteca",  "icono": "matrices",  "vista": "#/matrices",    "listo": True},
    "plan_medios":     {"nombre": "Plan de medios",     "grupo": "Generar",     "icono": "plan",      "vista": "#/plan",        "listo": True},
    # Los Excel que la plataforma sabe leer (Electro, Food y calendario del mes), listos para bajar y llenar.
    "plantillas":      {"nombre": "Plantillas",         "grupo": "Generar",     "icono": "plantillas", "vista": "#/plantillas", "listo": True},
    "creativo":        {"nombre": "PNG finales y PPT",  "grupo": "Equipo Creativo", "icono": "plan",  "vista": "#/creativo",    "listo": True},
    "cuadro_materiales": {"nombre": "Cuadro de materiales", "grupo": "Generar", "icono": "plan",     "vista": "#/cuadro",      "listo": True},
    # El cuadro de materiales de Jumbo: del Excel de formatos a la propuesta de copy de cada uno (el motor del plan de medios, ver plan_cm).
    "cuadro_jumbo":    {"nombre": "Cuadro de materiales", "grupo": "Generar", "icono": "plan",     "vista": "#/cm", "listo": True},
    # El de Easy: el mismo motor, con radio, vallas, mailing, los llamados del Excel y la PPT en el formato del equipo de Easy.
    "cuadro_easy":     {"nombre": "Cuadro de materiales", "grupo": "Generar", "icono": "plan",     "vista": "#/cm", "listo": True},
    # Los mailings de Easy: llegan en un Word por mailing (no por el cuadro). El mismo motor, solo la pieza del mail (ver plan_mailing).
    "mailing_easy":    {"nombre": "Mailings", "grupo": "Generar", "icono": "plan",     "vista": "#/ml", "listo": True},
}

# Nombre propio de un módulo dentro de un cliente: el menú, las tarjetas y los accesos lo muestran así. El mismo módulo
# puede llamarse distinto en otro cliente (Metro sigue con «Plan de medios»). Sin entrada vale el nombre del catálogo.
NOMBRES_POR_CLIENTE = {"jumbo": {"plan_medios": "Dinámicas FDS"}}


def nombre_modulo(cliente: str | None, modulo: str) -> str:
    return NOMBRES_POR_CLIENTE.get(cliente or "", {}).get(modulo) or MODULOS.get(modulo, {}).get("nombre", modulo)

# Quien se creó con un rol de las versiones anteriores conserva lo que veía.
LEGADO = {"tarjeta": {"tarjeta": ["generar", "reportes", "historial"]},
          "catalogos": {"tarjeta": ["biblioteca"]}}

CLIENTES_INICIALES = [
    {"slug": "tarjeta", "nombre": "Tarjeta Cencosud", "logo": "/assets/tc/logo-tarjeta-cencosud.png",
     "primario": "#EF7D00", "secundario": "#491F7B", "modulos": ["generar", "creativo", "reportes", "historial", "biblioteca"], "orden": 1},
    {"slug": "jumbo", "nombre": "Jumbo", "logo": "/assets/tc/logo-jumbo.png",
     "primario": "#00A651", "secundario": "#8DC63F", "modulos": ["plan_medios", "cuadro_jumbo"], "orden": 2},
    # Rojo EE3124 de la guía de identidad de Metro. El secundario es el rojo oscuro del «SÍ» de la firma y no el amarillo:
    # la interfaz pone texto blanco sobre el secundario (botones) y en amarillo no se leería.
    {"slug": "metro", "nombre": "Metro", "logo": "/assets/tc/logo-metro.png",
     "primario": "#EE3124", "secundario": "#CA202B", "modulos": ["plan_medios", "plantillas"], "orden": 3},
    # Morado del círculo de Puntos (#873894, de su logo). El secundario es un turquesa oscuro, el de «Mi promo» pero con el contraste
    # que pide el texto blanco de los botones.
    {"slug": "puntos", "nombre": "Puntos", "logo": "/assets/tc/logo-puntos.png",
     "primario": "#873894", "secundario": "#0E7C8C", "modulos": ["cuadro_materiales"], "orden": 4},
    # Rojo E30613 de la PPT del equipo de Easy (el del logo es FF010B). El secundario es un rojo más oscuro: la interfaz pone texto blanco encima.
    {"slug": "easy", "nombre": "Easy", "logo": "/assets/tc/logo-easy.png",
     "primario": "#E30613", "secundario": "#B1040F", "modulos": ["cuadro_easy", "mailing_easy"], "orden": 5},
]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cliente(
  id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, logo TEXT,
  primario TEXT NOT NULL DEFAULT '#007AFF', secundario TEXT NOT NULL DEFAULT '#5856D6',
  modulos TEXT NOT NULL DEFAULT '[]', activo INTEGER NOT NULL DEFAULT 1, orden INTEGER NOT NULL DEFAULT 99, creado_en REAL);
CREATE TABLE IF NOT EXISTS solicitud(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, nombre TEXT NOT NULL, correo TEXT NOT NULL, cliente TEXT, mensaje TEXT,
  estado TEXT NOT NULL DEFAULT 'nueva', ip TEXT);
"""

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def sembrar(c):
    if c.execute("SELECT COUNT(*) FROM cliente").fetchone()[0]:
        # Jumbo estaba «En proceso» sin módulos: desde que se definió el plan de medios, lo trae. Si alguien ya le puso
        # otros módulos, no se toca.
        c.execute("UPDATE cliente SET modulos='[\"plan_medios\"]' WHERE slug='jumbo' AND (modulos='[]' OR modulos LIKE '%tableros%')")
        # El cuadro de materiales de Jumbo es un módulo nuevo (en proceso): se agrega una sola vez a lo que ya tenía.
        if not c.execute("SELECT 1 FROM ajuste WHERE clave='jumbo_cuadro_sembrado'").fetchone():
            r = c.execute("SELECT modulos FROM cliente WHERE slug='jumbo'").fetchone()
            if r:
                mods = json.loads(r["modulos"] or "[]")
                if "cuadro_jumbo" not in mods:
                    c.execute("UPDATE cliente SET modulos=? WHERE slug='jumbo'", (json.dumps(mods + ["cuadro_jumbo"]),))
            c.execute("INSERT OR IGNORE INTO ajuste(clave,valor) VALUES('jumbo_cuadro_sembrado','1')")
        # El Equipo Creativo (PPT con el look) es un módulo nuevo de Tarjeta Cencosud: se agrega sin tocar lo que ya tenía.
        r = c.execute("SELECT modulos FROM cliente WHERE slug='tarjeta'").fetchone()
        if r and "creativo" not in json.loads(r["modulos"] or "[]"):
            mods = json.loads(r["modulos"] or "[]")
            c.execute("UPDATE cliente SET modulos=? WHERE slug='tarjeta'", (json.dumps(mods[:1] + ["creativo"] + mods[1:] if mods[:1] == ["generar"] else mods + ["creativo"]),))
        # Metro llegó después con su plan de medios: se crea una sola vez. Si ya existe, sus módulos son los que dejó administración.
        if not c.execute("SELECT 1 FROM cliente WHERE slug='metro'").fetchone():
            _insertar(c, next(k for k in CLIENTES_INICIALES if k["slug"] == "metro"))
        # Puntos llegó con el cuadro de materiales: igual, se crea una sola vez y después manda lo que deje administración.
        if not c.execute("SELECT 1 FROM cliente WHERE slug='puntos'").fetchone():
            _insertar(c, next(k for k in CLIENTES_INICIALES if k["slug"] == "puntos"))
        # Easy llegó con su cuadro de materiales: igual, una sola vez.
        if not c.execute("SELECT 1 FROM cliente WHERE slug='easy'").fetchone():
            _insertar(c, next(k for k in CLIENTES_INICIALES if k["slug"] == "easy"))
        # Los mailings de Easy llegaron después: se suman una sola vez a Easy y a quien ya tiene su cuadro de materiales.
        if not c.execute("SELECT 1 FROM ajuste WHERE clave='easy_mailing_sembrado'").fetchone():
            _sembrar_modulo(c, "easy", "mailing_easy", "cuadro_easy", "easy_mailing_sembrado")
        # Las plantillas de Excel llegaron después a Metro: se agregan una sola vez a sus módulos y a quienes ya tenían su plan de medios
        # (después, quien administra decide a quién se las da o se las quita).
        if not c.execute("SELECT 1 FROM ajuste WHERE clave='metro_plantillas_sembrado'").fetchone():
            _sembrar_plantillas_metro(c)
        return
    for k in CLIENTES_INICIALES:
        _insertar(c, k)
    c.execute("INSERT OR IGNORE INTO ajuste(clave,valor) VALUES('metro_plantillas_sembrado','1')")      # una base nueva ya nace con ellas
    c.execute("INSERT OR IGNORE INTO ajuste(clave,valor) VALUES('easy_mailing_sembrado','1')")


def _sembrar_plantillas_metro(c):
    r = c.execute("SELECT modulos FROM cliente WHERE slug='metro'").fetchone()
    if r:
        mods = json.loads(r["modulos"] or "[]")
        if "plantillas" not in mods:
            c.execute("UPDATE cliente SET modulos=? WHERE slug='metro'", (json.dumps(mods + ["plantillas"]),))
        for u in c.execute("SELECT id, acceso FROM usuario WHERE acceso IS NOT NULL AND rol!='admin'").fetchall():
            try:
                acceso = json.loads(u["acceso"])
            except ValueError:
                continue
            if "plan_medios" in acceso.get("metro", []) and "plantillas" not in acceso["metro"]:
                acceso["metro"] = acceso["metro"] + ["plantillas"]
                c.execute("UPDATE usuario SET acceso=? WHERE id=?", (json.dumps(acceso), u["id"]))
    c.execute("INSERT OR IGNORE INTO ajuste(clave,valor) VALUES('metro_plantillas_sembrado','1')")


def _sembrar_modulo(c, cliente: str, modulo: str, si_tiene: str, marca: str):
    """Suma un módulo nuevo a un cliente y a las personas que ya tienen otro módulo suyo (`si_tiene`). Una sola vez: después manda administración."""
    r = c.execute("SELECT modulos FROM cliente WHERE slug=?", (cliente,)).fetchone()
    if r:
        mods = json.loads(r["modulos"] or "[]")
        if modulo not in mods:
            c.execute("UPDATE cliente SET modulos=? WHERE slug=?", (json.dumps(mods + [modulo]), cliente))
        for u in c.execute("SELECT id, acceso FROM usuario WHERE acceso IS NOT NULL AND rol!='admin'").fetchall():
            try:
                acceso = json.loads(u["acceso"])
            except ValueError:
                continue
            if si_tiene in acceso.get(cliente, []) and modulo not in acceso[cliente]:
                acceso[cliente] = acceso[cliente] + [modulo]
                c.execute("UPDATE usuario SET acceso=? WHERE id=?", (json.dumps(acceso), u["id"]))
    c.execute("INSERT OR IGNORE INTO ajuste(clave,valor) VALUES(?, '1')", (marca,))


def _insertar(c, k: dict):
    c.execute("INSERT INTO cliente(slug,nombre,logo,primario,secundario,modulos,orden,creado_en) VALUES(?,?,?,?,?,?,?,?)",
              (k["slug"], k["nombre"], k["logo"], k["primario"], k["secundario"], json.dumps(k["modulos"]), k["orden"], time.time()))


def _cli(r) -> dict:
    return {"id": r["id"], "slug": r["slug"], "nombre": r["nombre"], "logo": r["logo"] or "",
            "primario": r["primario"], "secundario": r["secundario"], "modulos": json.loads(r["modulos"] or "[]"),
            "activo": bool(r["activo"]), "orden": r["orden"], "nombres_modulos": NOMBRES_POR_CLIENTE.get(r["slug"], {})}


def listar(solo_activos=True) -> list[dict]:
    with db() as c:
        q = "SELECT * FROM cliente" + (" WHERE activo=1" if solo_activos else "") + " ORDER BY orden, nombre"
        return [_cli(r) for r in c.execute(q)]


def por_slug(slug: str) -> dict | None:
    with db() as c:
        r = c.execute("SELECT * FROM cliente WHERE slug=?", (slug,)).fetchone()
    return _cli(r) if r else None


def acceso_de(rol: str, acceso_json: str | None) -> dict[str, list[str]]:
    """Mapa cliente -> módulos que la persona puede usar. Administración: todos los de cada cliente."""
    cl = listar()
    if rol == "admin":
        # un módulo que este código no conoce (la base quedó de una versión más nueva) se ignora: si no, nadie de administración entra
        return {k["slug"]: [m for m in k["modulos"] if m in MODULOS] for k in cl}
    if acceso_json:
        try:
            crudo = json.loads(acceso_json)
        except ValueError:
            crudo = {}
    else:
        crudo = LEGADO.get(rol, {})
    out = {}
    for k in cl:
        mods = [m for m in crudo.get(k["slug"], []) if m in k["modulos"] and m in MODULOS]
        if mods:
            out[k["slug"]] = mods
    return out


def puede(acceso: dict[str, list[str]], modulo: str, cliente: str | None = None) -> bool:
    if cliente:
        return modulo in acceso.get(cliente, [])
    return any(modulo in m for m in acceso.values())


def vista_para(rol: str, acceso: dict[str, list[str]]) -> list[dict]:
    """Los clientes que la persona ve, con solo los módulos a los que tiene acceso."""
    out = []
    for k in listar():
        mods = acceso.get(k["slug"])
        if not mods and not (rol == "admin"):     # administración ve también los clientes aún sin módulos ("En proceso")
            continue
        out.append({**k, "modulos": [{"id": m, **MODULOS[m], "nombre": nombre_modulo(k["slug"], m)} for m in (mods or [])]})
    return out


def validar_acceso(acceso: dict) -> dict[str, list[str]]:
    limpio = {}
    clientes = {k["slug"]: k for k in listar()}
    for slug, mods in (acceso or {}).items():
        if slug not in clientes:
            continue
        ok = [m for m in dict.fromkeys(mods or []) if m in MODULOS and m in clientes[slug]["modulos"]]
        if ok:
            limpio[slug] = ok
    return limpio


def color_valido(v: str, defecto: str) -> str:
    return v if isinstance(v, str) and _HEX.match(v) else defecto
