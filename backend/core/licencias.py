"""Licencias para plugins externos (Illustrator, InDesign...): la plataforma guarda las claves y el plugin pregunta
por HTTP si la suya sigue vigente antes de funcionar.

Una licencia es de una persona y de una aplicación (una sola por pareja). La clave tiene la forma
PREFIJO-XXXX-XXXX-XXXX-XXXX y siempre se guarda y se compara en mayúsculas.

El contrato hacia afuera (rutas y nombres de los campos en JSON) es el mismo del sistema de licencias de TaskBoard,
para que los plugins que ya hablan con aquel funcionen aquí sin cambios. Por eso el JSON va en inglés y la base en español."""
from __future__ import annotations
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from ..db.conexion import db
from .texto import norm, quitar_tildes

# creada_por queda en NULL si se elimina a quien la creó: borrar a una persona administradora no debe tumbar licencias ajenas.
ESQUEMA = """
CREATE TABLE IF NOT EXISTS licencia(
  id TEXT PRIMARY KEY, clave TEXT NOT NULL UNIQUE, aplicacion TEXT NOT NULL, aplicacion_norm TEXT NOT NULL,
  usuario_id INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
  activa INTEGER NOT NULL DEFAULT 1, vence_en REAL, notas TEXT,
  creada_por INTEGER REFERENCES usuario(id) ON DELETE SET NULL,
  ultima_consulta REAL, consultas INTEGER NOT NULL DEFAULT 0,
  creada_en REAL NOT NULL, actualizada_en REAL NOT NULL,
  UNIQUE(usuario_id, aplicacion_norm));
CREATE INDEX IF NOT EXISTS ix_licencia_aplicacion ON licencia(aplicacion_norm);
"""

PREDEFINIDAS = ["Illustrator", "InDesign", "Photoshop", "Premiere Pro", "After Effects"]
RE_CLAVE = re.compile(r"^[A-Z0-9]{3,6}(-[A-Z0-9]{4}){4}$")
ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
NOTAS_MAX = 500
BOGOTA = timezone(timedelta(hours=-5))      # Bogotá no cambia de hora


# ---------- aplicación y clave ----------
def norm_app(nombre: str) -> str:
    """Cómo se compara el nombre de una aplicación: sin mayúsculas, sin acentos y con un solo espacio entre palabras."""
    return " ".join(norm(nombre).split())


def prefijo(aplicacion: str) -> str:
    """De 3 a 6 letras o dígitos sacados del nombre: Illustrator -> ILLUS, InDesign -> INDES."""
    p = re.sub(r"[^A-Z0-9]", "", quitar_tildes(aplicacion).upper())[:5]
    return p.ljust(3, "X") if p else "LIC"


def generar_clave(aplicacion: str) -> str:
    grupos = ["".join(secrets.choice(ALFABETO) for _ in range(4)) for _ in range(4)]
    return prefijo(aplicacion) + "-" + "-".join(grupos)


def _clave_libre(c, aplicacion: str) -> str:
    """Una clave que no exista ya. Que dos coincidan por azar es casi imposible; aun así se intenta hasta 5 veces."""
    for _ in range(5):
        clave = generar_clave(aplicacion)
        if not c.execute("SELECT 1 FROM licencia WHERE clave=?", (clave,)).fetchone():
            return clave
    raise HTTPException(500, "No pude generar una clave única. Inténtalo de nuevo.")


def aplicaciones(c) -> list[str]:
    """Las predefinidas y, después, las que ya se han usado en alguna licencia."""
    vistas = {norm_app(a) for a in PREDEFINIDAS}
    otras = []
    for r in c.execute("SELECT aplicacion, aplicacion_norm FROM licencia ORDER BY aplicacion COLLATE NOCASE"):
        if r["aplicacion_norm"] not in vistas:
            vistas.add(r["aplicacion_norm"])
            otras.append(r["aplicacion"])
    return PREDEFINIDAS + otras


def _nombre_canonico(c, aplicacion: str) -> str:
    """«illustrator» o «ILLUSTRATOR» quedan como «Illustrator»: el nombre que ya existe manda sobre cómo se escribió."""
    limpio = " ".join((aplicacion or "").split())
    if not 2 <= len(limpio) <= 40:
        raise HTTPException(422, "El nombre de la aplicación debe tener entre 2 y 40 caracteres.")
    n = norm_app(limpio)
    return next((a for a in aplicaciones(c) if norm_app(a) == n), limpio)


# ---------- fechas: en la base, segundos; hacia afuera, ISO en UTC ----------
def a_iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def de_iso(valor) -> float | None:
    """Vacío = no vence. Una fecha sola (2027-01-31) vale hasta el final de ese día en Colombia; con hora, se respeta la hora."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    try:
        if not isinstance(valor, str):
            raise ValueError
        v = valor.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return datetime.fromisoformat(v).replace(hour=23, minute=59, second=59, tzinfo=BOGOTA).timestamp()
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError, OverflowError, OSError):
        raise HTTPException(422, "La fecha de vencimiento no es válida.")


def _notas(valor) -> str | None:
    t = (valor or "").strip()
    if len(t) > NOTAS_MAX:
        raise HTTPException(422, f"Las notas pueden tener hasta {NOTAS_MAX} caracteres.")
    return t or None


# ---------- consulta pública ----------
def verificar(clave: str, aplicacion: str = "") -> dict:
    """Lo que el plugin necesita saber de una clave. Nunca falla: siempre devuelve el mismo formato.
    Consultar una clave que existe deja anotado cuándo fue y suma una consulta, sirva o no la licencia."""
    clave = (clave or "").strip().upper()
    if not RE_CLAVE.match(clave):
        return {"exists": False, "active": False, "reason": "invalid_key"}
    ahora = time.time()
    with db() as c:
        r = c.execute("""SELECT l.*, u.nombre AS u_nombre, u.activo AS u_activo
                         FROM licencia l JOIN usuario u ON u.id=l.usuario_id WHERE l.clave=?""", (clave,)).fetchone()
        if not r:
            return {"exists": False, "active": False, "reason": "not_found"}
        c.execute("UPDATE licencia SET ultima_consulta=?, consultas=consultas+1 WHERE id=?", (ahora, r["id"]))
    if not r["activa"]:
        motivo = "inactive"
    elif r["vence_en"] is not None and r["vence_en"] <= ahora:
        motivo = "expired"
    elif not r["u_activo"]:
        motivo = "user_inactive"
    elif aplicacion.strip() and norm_app(aplicacion) != r["aplicacion_norm"]:
        motivo = "wrong_app"
    else:
        motivo = None
    return {"exists": True, "active": motivo is None, "reason": motivo, "application": r["aplicacion"],
            "user": r["u_nombre"], "expiresAt": a_iso(r["vence_en"])}


# ---------- administración ----------
_SELECT = """SELECT l.*, u.nombre AS u_nombre, u.usuario AS u_usuario, u.correo AS u_correo, u.activo AS u_activo,
                    k.nombre AS k_nombre
             FROM licencia l JOIN usuario u ON u.id=l.usuario_id LEFT JOIN usuario k ON k.id=l.creada_por"""


def _publica(r, ahora: float) -> dict:
    vencida = r["vence_en"] is not None and r["vence_en"] <= ahora
    estado = "inactive" if not r["activa"] else "expired" if vencida else "user_inactive" if not r["u_activo"] else "active"
    return {"id": r["id"], "key": r["clave"], "application": r["aplicacion"], "userId": r["usuario_id"],
            "isActive": bool(r["activa"]), "expiresAt": a_iso(r["vence_en"]), "notes": r["notas"] or "",
            "createdById": r["creada_por"], "lastCheckedAt": a_iso(r["ultima_consulta"]), "checks": r["consultas"],
            "createdAt": a_iso(r["creada_en"]), "updatedAt": a_iso(r["actualizada_en"]),
            "expired": vencida, "status": estado,
            "user": {"id": r["usuario_id"], "name": r["u_nombre"], "username": r["u_usuario"], "email": r["u_correo"] or "",
                     "isActive": bool(r["u_activo"])},
            "createdBy": {"id": r["creada_por"], "name": r["k_nombre"]} if r["k_nombre"] else None}


def _una(c, lid: str) -> dict:
    r = c.execute(_SELECT + " WHERE l.id=?", (lid,)).fetchone()
    if not r:
        raise HTTPException(404, "No encontré esa licencia.")
    return _publica(r, time.time())


def listar() -> dict:
    ahora = time.time()
    with db() as c:
        filas = c.execute(_SELECT + " ORDER BY l.creada_en DESC").fetchall()
        return {"licenses": [_publica(r, ahora) for r in filas], "applications": aplicaciones(c)}


def crear(usuario_id: int, aplicacion: str, vence, notas, creada_por: int) -> dict:
    vence_en, notas = de_iso(vence), _notas(notas)
    ahora = time.time()
    with db() as c:
        persona = c.execute("SELECT nombre FROM usuario WHERE id=?", (usuario_id,)).fetchone()
        if not persona:
            raise HTTPException(404, "No encontré a esa persona.")
        app = _nombre_canonico(c, aplicacion)
        if c.execute("SELECT 1 FROM licencia WHERE usuario_id=? AND aplicacion_norm=?", (usuario_id, norm_app(app))).fetchone():
            raise HTTPException(409, f"{persona['nombre']} ya tiene una licencia de {app}. Edita esa o elimínala antes de crear otra.")
        lid = secrets.token_hex(12)
        try:
            c.execute("""INSERT INTO licencia(id,clave,aplicacion,aplicacion_norm,usuario_id,vence_en,notas,creada_por,creada_en,actualizada_en)
                         VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (lid, _clave_libre(c, app), app, norm_app(app), usuario_id, vence_en, notas, creada_por, ahora, ahora))
        except sqlite3.IntegrityError:      # dos personas crearon la misma a la vez
            raise HTTPException(409, f"{persona['nombre']} ya tiene una licencia de {app}.")
        return _una(c, lid)


def editar(lid: str, cambios: dict) -> dict:
    """cambios trae solo lo que se quiere cambiar: isActive, expiresAt (None = no vence) y notes."""
    campos, valores = [], []
    if "isActive" in cambios:
        if not isinstance(cambios["isActive"], bool):
            raise HTTPException(422, "isActive debe ser verdadero o falso.")
        campos.append("activa=?")
        valores.append(int(cambios["isActive"]))
    if "expiresAt" in cambios:
        campos.append("vence_en=?")
        valores.append(de_iso(cambios["expiresAt"]))
    if "notes" in cambios:
        campos.append("notas=?")
        valores.append(_notas(cambios["notes"]))
    with db() as c:
        _una(c, lid)
        if campos:
            c.execute(f"UPDATE licencia SET {', '.join(campos)}, actualizada_en=? WHERE id=?", (*valores, time.time(), lid))
        return _una(c, lid)


def regenerar(lid: str) -> dict:
    """Clave nueva: la anterior deja de servir desde ya, y la cuenta de consultas empieza de cero."""
    with db() as c:
        actual = _una(c, lid)
        c.execute("UPDATE licencia SET clave=?, ultima_consulta=NULL, consultas=0, actualizada_en=? WHERE id=?",
                  (_clave_libre(c, actual["application"]), time.time(), lid))
        return _una(c, lid)


def eliminar(lid: str) -> dict:
    with db() as c:
        actual = _una(c, lid)
        c.execute("DELETE FROM licencia WHERE id=?", (lid,))
    return actual
