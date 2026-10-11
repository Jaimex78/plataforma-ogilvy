"""Login, sesiones por token firmado (sin cookies), roles y auditoría."""
from __future__ import annotations
import contextvars
import hashlib
import secrets
import threading
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .. import ajustes, clientes, config
from ..db.conexion import db

ip_actual: contextvars.ContextVar = contextvars.ContextVar("ip_actual", default=None)
_ph = PasswordHasher()
_ser = URLSafeTimedSerializer(config.clave_secreta(), salt="pp-sesion")


def ip_real(request: Request) -> str | None:
    """La IP de quien hace la petición. El proceso solo recibe conexiones de Apache (127.0.0.1),
    así que lo que llegue en estas cabeceras lo puso el proxy, no quien pide. Cloudflare pone
    CF-Connecting-IP y no se puede falsificar pasando por ahí; si no está, se usa X-Forwarded-For.
    Esto deja de ser confiable si el servidor queda alcanzable saltándose Cloudflare: ese acceso
    directo por IP hay que cerrarlo aparte (firewall del servidor)."""
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else None


# ---------- intentos de login por IP (frena probar muchas cuentas desde la misma conexión) ----------
_intentos_ip: dict[str, list[float]] = {}
_lock_ip = threading.Lock()


def _ip_bloqueada() -> bool:
    ip = ip_actual.get()
    if not ip:
        return False
    maximo, ventana = ajustes.obtener("ip_intentos_max"), ajustes.obtener("ip_ventana_min")
    ahora = time.time()
    with _lock_ip:
        vivos = [t for t in _intentos_ip.get(ip, []) if ahora - t < ventana * 60]
        _intentos_ip[ip] = vivos
        return len(vivos) >= maximo


def _registrar_fallo_ip():
    ip = ip_actual.get()
    if not ip:
        return
    with _lock_ip:
        _intentos_ip.setdefault(ip, []).append(time.time())


# ---------- contraseñas ----------
def hashear(clave: str) -> str:
    return _ph.hash(clave)


def verificar(clave: str, h: str) -> bool:
    try:
        return _ph.verify(h, clave)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validar_clave_nueva(clave: str):
    minimo = ajustes.obtener("clave_min")
    if len(clave) < minimo:
        raise HTTPException(422, f"La contraseña debe tener al menos {minimo} caracteres.")
    if clave.lower() == clave or clave.upper() == clave or not any(c.isdigit() for c in clave):
        raise HTTPException(422, "Usa mayúsculas, minúsculas y al menos un número.")


# ---------- auditoría ----------
def auditar(usuario: dict | None, accion: str, objeto: str = "", detalle: str = ""):
    with db() as c:
        c.execute("INSERT INTO auditoria(ts,usuario_id,usuario,accion,objeto,detalle,ip) VALUES(?,?,?,?,?,?,?)",
                  (time.time(), usuario["id"] if usuario else None, usuario["usuario"] if usuario else None,
                   accion, objeto, detalle, ip_actual.get()))


# ---------- usuarios ----------
def crear_usuario(usuario: str, nombre: str, rol: str, clave: str, debe_cambiar=True) -> int:
    with db() as c:
        cur = c.execute("INSERT INTO usuario(usuario,nombre,clave_hash,rol,debe_cambiar,creado_en) VALUES(?,?,?,?,?,?)",
                        (usuario.strip().lower(), nombre.strip(), hashear(clave), rol, int(debe_cambiar), time.time()))
        return cur.lastrowid


# ---------- invitaciones: el enlace para que la persona cree su propia contraseña ----------
INVITACION_DIAS = 7


def _huella(token: str) -> str:
    return hashlib.sha256((token or "").encode()).hexdigest()


def clave_inutilizable() -> str:
    """Una contraseña al azar que nadie conoce: la cuenta no puede entrar hasta que la persona cree la suya con el enlace."""
    return secrets.token_urlsafe(24) + "aA1"


def crear_invitacion(usuario_id: int, creada_por: int | None) -> dict:
    """Un enlace de un solo uso. Los anteriores de esa persona que no se usaron dejan de valer."""
    token = secrets.token_urlsafe(32)
    ahora = time.time()
    vence = ahora + INVITACION_DIAS * 86400
    with db() as c:
        c.execute("DELETE FROM invitacion WHERE usuario_id=? AND usada_en IS NULL", (usuario_id,))
        c.execute("INSERT INTO invitacion(usuario_id,token_hash,creada_en,vence_en,creada_por) VALUES(?,?,?,?,?)",
                  (usuario_id, _huella(token), ahora, vence, creada_por))
    return {"token": token, "vence_en": vence}


def _invitacion_vigente(c, token: str):
    """La invitación de ese enlace junto con su persona, o 410 si no existe, ya se usó, venció o la cuenta está inactiva.
    Todos los fallos dicen lo mismo: no se deja saber si el enlace existió."""
    if _ip_bloqueada():
        raise HTTPException(429, "Demasiados intentos desde tu conexión. Espera unos minutos.")
    r = c.execute("SELECT i.id AS inv_id, i.vence_en, i.usada_en, u.* FROM invitacion i JOIN usuario u ON u.id=i.usuario_id WHERE i.token_hash=?",
                  (_huella(token),)).fetchone()
    if not r or r["usada_en"] or r["vence_en"] < time.time() or not r["activo"]:
        _registrar_fallo_ip()
        raise HTTPException(410, "Este enlace ya se usó o venció. Pídele a quien administra uno nuevo.")
    return r


def ver_invitacion(token: str) -> dict:
    with db() as c:
        r = _invitacion_vigente(c, token)
    return {"usuario": r["usuario"], "nombre": r["nombre"], "vence_en": r["vence_en"], "clave_min": ajustes.obtener("clave_min")}


def aceptar_invitacion(token: str, clave: str) -> dict:
    """La persona elige su contraseña con el enlace. Si la contraseña no cumple, el enlace no se gasta."""
    with db() as c:
        r = _invitacion_vigente(c, token)
        validar_clave_nueva(clave)
        if c.execute("UPDATE invitacion SET usada_en=? WHERE id=? AND usada_en IS NULL", (time.time(), r["inv_id"])).rowcount != 1:
            raise HTTPException(410, "Este enlace ya se usó o venció. Pídele a quien administra uno nuevo.")
        c.execute("UPDATE usuario SET clave_hash=?, debe_cambiar=0, intentos=0, bloqueado_hasta=NULL, ultimo_ingreso=? WHERE id=?",
                  (hashear(clave), time.time(), r["id"]))
        u = _publico(c.execute("SELECT * FROM usuario WHERE id=?", (r["id"],)).fetchone())
    auditar(u, "invitacion_aceptada")
    return u


def bootstrap_admin() -> str | None:
    """Si no hay usuarios, crea 'admin' con clave temporal y la deja en data/ADMIN-INICIAL.txt."""
    with db() as c:
        n = c.execute("SELECT COUNT(*) FROM usuario").fetchone()[0]
    if n:
        return None
    clave = secrets.token_urlsafe(9) + "A1"
    crear_usuario("admin", "Administrador", "admin", clave, debe_cambiar=True)
    f = config.DATA / "ADMIN-INICIAL.txt"
    f.write_text(f"Usuario: admin\nContraseña temporal: {clave}\n\nSe pide cambiarla al primer ingreso. Borra este archivo después.\n")
    f.chmod(0o600)
    return str(f)


def _publico(r) -> dict:
    acc = clientes.acceso_de(r["rol"], r["acceso"] if "acceso" in r.keys() else None)
    return {"id": r["id"], "usuario": r["usuario"], "nombre": r["nombre"], "rol": r["rol"],
            "debe_cambiar": bool(r["debe_cambiar"]), "activo": bool(r["activo"]), "admin": r["rol"] == "admin", "acceso": acc,
            "cargo": (r["cargo"] if "cargo" in r.keys() else None) or "", "correo": (r["correo"] if "correo" in r.keys() else None) or ""}


def intentar_login(usuario: str, clave: str) -> dict:
    if _ip_bloqueada():
        raise HTTPException(429, "Demasiados intentos de ingreso desde tu conexión. Espera unos minutos.")
    with db() as c:
        r = c.execute("SELECT * FROM usuario WHERE usuario=?", (usuario.strip().lower(),)).fetchone()
        ahora = time.time()
        if not r or not r["activo"]:
            verificar(clave, hashear("x"))  # tiempo parecido, no delata si existe
            _registrar_fallo_ip()
            auditar(None, "login_fallido", usuario.strip().lower()[:40], "usuario desconocido o inactivo")
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        if r["bloqueado_hasta"] and r["bloqueado_hasta"] > ahora:
            mins = int((r["bloqueado_hasta"] - ahora) / 60) + 1
            raise HTTPException(429, f"Cuenta bloqueada por intentos fallidos. Intenta en {mins} min.")
        if not verificar(clave, r["clave_hash"]):
            n = r["intentos"] + 1
            bloq = ahora + ajustes.obtener("bloqueo_min") * 60 if n >= ajustes.obtener("intentos_max") else None
            c.execute("UPDATE usuario SET intentos=?, bloqueado_hasta=? WHERE id=?", (0 if bloq else n, bloq, r["id"]))
            c.commit()
            _registrar_fallo_ip()
            auditar(_publico(r), "login_fallido", detalle="clave incorrecta")
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        c.execute("UPDATE usuario SET intentos=0, bloqueado_hasta=NULL, ultimo_ingreso=? WHERE id=?", (ahora, r["id"]))
        u = _publico(r)
    auditar(u, "login")
    return u


# ---------- sesión ----------
def emitir_token(usuario_id: int) -> str:
    """Token firmado y con vencimiento. El navegador lo guarda en la pestaña y lo manda en Authorization: Bearer.
    No se usan cookies: así funciona igual por http, https o detrás de cualquier proxy."""
    with db() as c:
        r = c.execute("SELECT sesion_version FROM usuario WHERE id=?", (usuario_id,)).fetchone()
    return _ser.dumps({"u": usuario_id, "v": int(r["sesion_version"] or 0) if r else 0})


def usuario_actual(request: Request) -> dict:
    cab = request.headers.get("authorization", "")
    tok = cab[7:].strip() if cab.lower().startswith("bearer ") else ""
    if not tok:
        raise HTTPException(401, "Inicia sesión.")
    try:
        datos = _ser.loads(tok, max_age=int(ajustes.obtener("sesion_horas")) * 3600)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "Tu sesión terminó. Inicia sesión de nuevo.")
    with db() as c:
        r = c.execute("SELECT * FROM usuario WHERE id=?", (datos["u"],)).fetchone()
    if not r or not r["activo"]:
        raise HTTPException(401, "Inicia sesión.")
    if int(datos.get("v", 0)) != int(r["sesion_version"] or 0):      # se restableció su acceso: esta sesión es de antes
        raise HTTPException(401, "Tu sesión terminó. Inicia sesión de nuevo.")
    return _publico(r)


def operador(u: dict = Depends(usuario_actual)) -> dict:
    """Usuario que ya cambió su clave temporal."""
    if u["debe_cambiar"]:
        raise HTTPException(403, "Debes cambiar tu contraseña antes de continuar.")
    return u


def requiere_modulo(*modulos, cliente: str | None = None):
    """Permite pasar a quien tenga alguno de esos módulos (administración siempre pasa)."""
    def dep(u: dict = Depends(operador)) -> dict:
        if u["admin"] or any(clientes.puede(u["acceso"], m, cliente) for m in modulos):
            return u
        raise HTTPException(403, "No tienes permiso para esto.")
    return dep


def requiere_rol(*roles):
    def dep(u: dict = Depends(operador)) -> dict:
        if u["rol"] not in roles and u["rol"] != "admin":
            raise HTTPException(403, "No tienes permiso para esto.")
        return u
    return dep


def anti_csrf(request: Request):
    """Las escrituras exigen un encabezado propio que un formulario ajeno no puede enviar."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.headers.get("x-pp") != "1":
        raise HTTPException(403, "Solicitud no válida.")
