"""Plataforma Tarjeta Cencosud · servidor FastAPI."""
from __future__ import annotations
import hashlib
import json
import time
from functools import lru_cache
from pathlib import Path

import pymupdf
import uvicorn
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import ajustes, clientes, config, respaldos
from .auth import seguridad as seg
from .core import biblioteca as bib
from .core import imagen, plan_servicio, servicio
from .core.texto import norm
from .api import campana as api_campana, dashboard as api_dashboard, licencias as api_licencias, plan as api_plan, puntos as api_puntos
from .db.conexion import db, iniciar

app = FastAPI(title="Plataforma Tarjeta Cencosud", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(api_plan.router)
app.include_router(api_campana.router)
app.include_router(api_dashboard.router)
app.include_router(api_puntos.router)
app.include_router(api_licencias.router)


def _ciclo_retencion():
    import threading

    def _tarea():
        while True:
            try:
                r = servicio.purgar(int(ajustes.obtener("retencion_dias")))
                if r["generaciones"] or r["excels"]:
                    seg.auditar(None, "retencion_automatica", "", json.dumps(r))
                b = plan_servicio.mover_a_backup(int(ajustes.obtener("plan_backup_dias")))
                if b["planes"]:
                    seg.auditar(None, "plan_backup_automatico", "", json.dumps(b))
            except Exception:
                pass
            time.sleep(6 * 3600)
    threading.Thread(target=_tarea, daemon=True).start()


@app.on_event("startup")
def _arranque():
    iniciar()
    _ciclo_retencion()
    respaldos.ciclo()
    f = seg.bootstrap_admin()
    if f:
        print(f"\n  Primer arranque: usuario 'admin'. La contraseña temporal quedó en:\n  {f}\n")


MAX_CUERPO = 200 * 1024 * 1024  # ningún archivo que se sube aquí (capturas, PDF, matrices) debería pesar más


@app.middleware("http")
async def _cabeceras(request: Request, call_next):
    seg.ip_actual.set(seg.ip_real(request))
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_CUERPO:
        resp = JSONResponse({"detail": "El archivo es demasiado grande (máximo 200 MB)."}, status_code=413)
    else:
        resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    # El sitio ya solo se sirve por https (Apache redirige http -> https): decirle al navegador que
    # lo recuerde. Si por algo llegara a ir por http, el navegador ignora esta cabecera (así es HSTS).
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    # Todo lo que carga la página es propio (sin CDN ni scripts de terceros): una política estricta
    # no rompe nada y frena de raíz cualquier script inyectado. 'unsafe-inline' solo para estilos,
    # porque los colores de cada cliente se pintan con style="" inline. 'blob:' en imágenes: las capturas y
    # recortes se piden con fetch (Authorization) y se muestran desde un blob; sin esto salen rotas.
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; font-src 'self'; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- sesión
class Login(BaseModel):
    usuario: str
    clave: str


class CambioClave(BaseModel):
    actual: str
    nueva: str


@app.post("/api/login", dependencies=[Depends(seg.anti_csrf)])
def login(d: Login):
    u = seg.intentar_login(d.usuario, d.clave)
    return {**_yo(u), "token": seg.emitir_token(u["id"])}


@app.post("/api/logout", dependencies=[Depends(seg.anti_csrf)])
def logout():
    return {"ok": True}   # el token vive en la pestaña del navegador: salir es borrarlo allá


def _yo(u: dict) -> dict:
    """La persona y los clientes que ve, cada uno con su logo, sus colores y solo sus módulos."""
    return {**u, "clientes": clientes.vista_para(u["rol"], u["acceso"])}


@app.get("/api/yo")
def yo(u: dict = Depends(seg.usuario_actual)):
    return _yo(u)


@app.post("/api/cambiar-clave", dependencies=[Depends(seg.anti_csrf)])
def cambiar_clave(d: CambioClave, u: dict = Depends(seg.usuario_actual)):
    with db() as c:
        r = c.execute("SELECT clave_hash FROM usuario WHERE id=?", (u["id"],)).fetchone()
        if not seg.verificar(d.actual, r["clave_hash"]):
            raise HTTPException(401, "La contraseña actual no es correcta.")
        seg.validar_clave_nueva(d.nueva)
        if d.nueva == d.actual:
            raise HTTPException(422, "La nueva contraseña debe ser distinta.")
        c.execute("UPDATE usuario SET clave_hash=?, debe_cambiar=0 WHERE id=?", (seg.hashear(d.nueva), u["id"]))
    seg.auditar(u, "cambio_clave")
    return {"ok": True, "token": seg.emitir_token(u["id"])}


# -------------------------------------------------------------- usuarios
class NuevoUsuario(BaseModel):
    usuario: str
    nombre: str
    clave: str = ""               # vacía (lo normal): la persona crea su contraseña con un enlace. Con valor: contraseña temporal, como antes
    cargo: str = ""
    correo: str = ""
    rol: str = "usuario"          # 'admin' | 'usuario' (también 'tarjeta' y 'catalogos', de versiones anteriores)
    acceso: dict[str, list[str]] | None = None   # {cliente: [módulos]}; vacío = según el rol


class EdicionUsuario(BaseModel):
    nombre: str
    cargo: str = ""
    correo: str = ""
    rol: str = "usuario"
    acceso: dict[str, list[str]] = {}


def _correo_ok(c: str) -> bool:
    import re
    return not c or bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", c))


@app.get("/api/usuarios")
def usuarios(u: dict = Depends(seg.requiere_rol())):
    with db() as c:
        filas = c.execute("SELECT id,usuario,nombre,rol,activo,debe_cambiar,ultimo_ingreso,acceso,cargo,correo FROM usuario ORDER BY id").fetchall()
        pendientes = {r["usuario_id"]: r["v"] for r in c.execute("SELECT usuario_id, MAX(vence_en) AS v FROM invitacion WHERE usada_en IS NULL GROUP BY usuario_id")}
    ahora = time.time()
    return [{**{k: r[k] for k in ("id", "usuario", "nombre", "rol", "activo", "debe_cambiar", "ultimo_ingreso")},
             "cargo": r["cargo"] or "", "correo": r["correo"] or "", "acceso": clientes.acceso_de(r["rol"], r["acceso"]),
             # enlace sin usar: la persona todavía no creó su contraseña (y si ya venció, hay que hacer otro)
             "invitacion": {"vence_en": pendientes[r["id"]], "vencida": pendientes[r["id"]] < ahora} if r["id"] in pendientes else None} for r in filas]


@app.post("/api/usuarios", dependencies=[Depends(seg.anti_csrf)])
def crear_usuario(d: NuevoUsuario, u: dict = Depends(seg.requiere_rol())):
    if d.rol not in ("admin", "usuario", "tarjeta", "catalogos"):
        raise HTTPException(422, "Rol no válido.")
    if not d.usuario.strip() or not d.nombre.strip():
        raise HTTPException(422, "Falta el usuario o el nombre.")
    if not _correo_ok(d.correo.strip()):
        raise HTTPException(422, "El correo no es válido.")
    con_enlace = not d.clave.strip()
    if not con_enlace:
        seg.validar_clave_nueva(d.clave)
    acceso = json.dumps(clientes.validar_acceso(d.acceso)) if d.acceso is not None and d.rol != "admin" else None
    try:
        nid = seg.crear_usuario(d.usuario, d.nombre, d.rol, seg.clave_inutilizable() if con_enlace else d.clave)
        with db() as c:
            c.execute("UPDATE usuario SET acceso=?, cargo=?, correo=? WHERE id=?", (acceso, d.cargo.strip()[:80] or None, d.correo.strip()[:120] or None, nid))
    except Exception:
        raise HTTPException(409, "Ese usuario ya existe.")
    seg.auditar(u, "crear_usuario", d.usuario, d.rol + (" · " + acceso if acceso else "") + (" · con enlace" if con_enlace else ""))
    if not con_enlace:
        return {"id": nid}
    return {"id": nid, "invitacion": seg.crear_invitacion(nid, u["id"])}


@app.put("/api/usuarios/{uid}", dependencies=[Depends(seg.anti_csrf)])
def editar_usuario(uid: int, d: EdicionUsuario, u: dict = Depends(seg.requiere_rol())):
    """Nombre, cargo, correo y acceso de una persona. Solo administración."""
    if d.rol not in ("admin", "usuario"):
        raise HTTPException(422, "Rol no válido.")
    if not d.nombre.strip():
        raise HTTPException(422, "Falta el nombre.")
    if not _correo_ok(d.correo.strip()):
        raise HTTPException(422, "El correo no es válido.")
    if uid == u["id"] and d.rol != "admin":
        raise HTTPException(422, "No puedes quitarte a ti mismo la administración.")
    acceso = json.dumps(clientes.validar_acceso(d.acceso)) if d.rol != "admin" else None
    with db() as c:
        if not c.execute("SELECT 1 FROM usuario WHERE id=?", (uid,)).fetchone():
            raise HTTPException(404, "No encontré a esa persona.")
        c.execute("UPDATE usuario SET nombre=?, cargo=?, correo=?, rol=?, acceso=? WHERE id=?",
                  (d.nombre.strip()[:80], d.cargo.strip()[:80] or None, d.correo.strip()[:120] or None, d.rol, acceso, uid))
    seg.auditar(u, "editar_usuario", str(uid), d.nombre.strip() + " · " + d.rol + (" · " + acceso if acceso else ""))
    return {"ok": True}


@app.delete("/api/usuarios/{uid}", dependencies=[Depends(seg.anti_csrf)])
def eliminar_usuario(uid: int, u: dict = Depends(seg.requiere_rol())):
    if uid == u["id"]:
        raise HTTPException(422, "No puedes eliminar tu propia cuenta.")
    with db() as c:
        r = c.execute("SELECT usuario,rol FROM usuario WHERE id=?", (uid,)).fetchone()
        if not r:
            raise HTTPException(404, "No encontré a esa persona.")
        if r["rol"] == "admin" and c.execute("SELECT COUNT(*) FROM usuario WHERE rol='admin' AND activo=1 AND id<>?", (uid,)).fetchone()[0] == 0:
            raise HTTPException(422, "Debe quedar al menos una persona administradora.")
        c.execute("DELETE FROM usuario WHERE id=?", (uid,))
    seg.auditar(u, "eliminar_usuario", r["usuario"])
    return {"ok": True}


class CambioAcceso(BaseModel):
    rol: str = "usuario"
    acceso: dict[str, list[str]] = {}


@app.put("/api/usuarios/{uid}/acceso", dependencies=[Depends(seg.anti_csrf)])
def cambiar_acceso(uid: int, d: CambioAcceso, u: dict = Depends(seg.requiere_rol())):
    if d.rol not in ("admin", "usuario"):
        raise HTTPException(422, "Rol no válido.")
    if uid == u["id"] and d.rol != "admin":
        raise HTTPException(422, "No puedes quitarte a ti mismo la administración.")
    acceso = json.dumps(clientes.validar_acceso(d.acceso))
    with db() as c:
        if not c.execute("SELECT 1 FROM usuario WHERE id=?", (uid,)).fetchone():
            raise HTTPException(404, "No encontré a esa persona.")
        c.execute("UPDATE usuario SET rol=?, acceso=? WHERE id=?", (d.rol, acceso, uid))
    seg.auditar(u, "cambiar_acceso", str(uid), d.rol + " · " + acceso)
    return {"ok": True}


class Restablecer(BaseModel):
    clave: str


@app.post("/api/usuarios/{uid}/invitacion", dependencies=[Depends(seg.anti_csrf)])
def invitar(uid: int, u: dict = Depends(seg.requiere_rol())):
    """Un enlace nuevo para que la persona cree su contraseña (olvidó la suya, o el primero venció). Su contraseña de antes deja de servir."""
    with db() as c:
        r = c.execute("SELECT activo FROM usuario WHERE id=?", (uid,)).fetchone()
        if not r:
            raise HTTPException(404, "No encontré a esa persona.")
        if not r["activo"]:
            raise HTTPException(409, "Esa persona está desactivada. Actívala primero.")
        c.execute("UPDATE usuario SET clave_hash=?, debe_cambiar=1, intentos=0, bloqueado_hasta=NULL, sesion_version=sesion_version+1 WHERE id=?",
                  (seg.hashear(seg.clave_inutilizable()), uid))
    seg.auditar(u, "invitacion_creada", str(uid))
    return {"invitacion": seg.crear_invitacion(uid, u["id"])}


class TokenInvitacion(BaseModel):
    token: str


class AceptaInvitacion(BaseModel):
    token: str
    clave: str


@app.post("/api/invitacion/ver", dependencies=[Depends(seg.anti_csrf)])
def invitacion_ver(d: TokenInvitacion):
    return seg.ver_invitacion(d.token)


@app.post("/api/invitacion/aceptar", dependencies=[Depends(seg.anti_csrf)])
def invitacion_aceptar(d: AceptaInvitacion):
    u = seg.aceptar_invitacion(d.token, d.clave)
    return {**_yo(u), "token": seg.emitir_token(u["id"])}


@app.post("/api/usuarios/{uid}/restablecer", dependencies=[Depends(seg.anti_csrf)])
def restablecer(uid: int, d: Restablecer, u: dict = Depends(seg.requiere_rol())):
    seg.validar_clave_nueva(d.clave)
    with db() as c:
        c.execute("UPDATE usuario SET clave_hash=?, debe_cambiar=1, intentos=0, bloqueado_hasta=NULL, sesion_version=sesion_version+1 WHERE id=?",
                  (seg.hashear(d.clave), uid))
    seg.auditar(u, "restablecer_clave", str(uid))
    return {"ok": True}


@app.post("/api/usuarios/{uid}/activo", dependencies=[Depends(seg.anti_csrf)])
def activo(uid: int, d: dict, u: dict = Depends(seg.requiere_rol())):
    if uid == u["id"]:
        raise HTTPException(422, "No puedes desactivar tu propia cuenta.")
    with db() as c:
        c.execute("UPDATE usuario SET activo=? WHERE id=?", (1 if d.get("activo") else 0, uid))
    seg.auditar(u, "activar_usuario" if d.get("activo") else "desactivar_usuario", str(uid))
    return {"ok": True}


def _consulta_auditoria(usuario: str = "", accion: str = "", limite: int = 300):
    q, args = "SELECT * FROM auditoria WHERE 1=1", []
    if usuario:
        q += " AND usuario=?"
        args.append(usuario)
    if accion:
        q += " AND accion LIKE ?"
        args.append(accion + "%")
    q += " ORDER BY id DESC LIMIT ?"
    args.append(min(limite, 5000))
    with db() as c:
        return [dict(r) for r in c.execute(q, args)]


@app.get("/api/auditoria")
def auditoria(usuario: str = "", accion: str = "", u: dict = Depends(seg.requiere_rol())):
    return _consulta_auditoria(usuario, accion)


@app.get("/api/auditoria.csv")
def auditoria_csv(usuario: str = "", accion: str = "", u: dict = Depends(seg.requiere_rol())):
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["fecha", "usuario", "accion", "objeto", "detalle", "ip"])
    for a in _consulta_auditoria(usuario, accion, 5000):
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(a["ts"])), a["usuario"], a["accion"], a["objeto"], a["detalle"], a["ip"]])
    seg.auditar(u, "exportar_actividad")
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=actividad.csv"})


# ------------------------------------------------------------ biblioteca
CATALOGOS = seg.requiere_modulo("biblioteca", cliente="tarjeta")


@app.get("/api/biblioteca")
def biblioteca(cadena: str = "", u: dict = Depends(seg.operador)):
    return bib.listar(cadena or None)


@app.post("/api/biblioteca/analizar", dependencies=[Depends(seg.anti_csrf)])
async def biblioteca_analizar(archivo: UploadFile = File(...), u: dict = Depends(CATALOGOS)):
    try:
        return bib.analizar(await archivo.read(), archivo.filename)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "No pude leer ese archivo. ¿Es un .xlsx o .ods con la matriz?")


@app.post("/api/biblioteca/libro/analizar", dependencies=[Depends(seg.anti_csrf)])
async def biblioteca_libro_analizar(archivo: UploadFile = File(...), u: dict = Depends(CATALOGOS)):
    """Un libro con varias hojas: cada hoja es una matriz. Devuelve la vista previa, sin guardar nada."""
    try:
        return bib.analizar_libro(await archivo.read(), archivo.filename)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "No pude leer ese archivo. ¿Es un libro .xlsx o .ods con las matrices en sus hojas?")


@app.post("/api/biblioteca/libro", dependencies=[Depends(seg.anti_csrf)])
async def biblioteca_libro_subir(archivo: UploadFile = File(...), hojas: str = Form(""), aprobada: str = Form("0"),
                                 u: dict = Depends(CATALOGOS)):
    if aprobada != "1":
        raise HTTPException(422, "Confirma que son las matrices que el equipo debe usar.")
    if not archivo.filename.lower().endswith((".xlsx", ".ods")):
        raise HTTPException(422, "El libro debe ser un .xlsx o un .ods.")
    try:
        elegidas = json.loads(hojas) if hojas else None
        r = bib.guardar_libro(await archivo.read(), archivo.filename, u["id"], elegidas)
    except (ValueError, json.JSONDecodeError) as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "biblioteca_libro", archivo.filename,
                f"{len(r['nuevas'])} nuevas, {len(r['actualizadas'])} actualizadas, {len(r['renombradas'])} con nombre completo, {len(r['sin_cambios'])} sin cambios")
    return r


@app.post("/api/biblioteca", dependencies=[Depends(seg.anti_csrf)])
async def biblioteca_subir(archivo: UploadFile = File(...), cadena: str = Form(...), mes: int = Form(...),
                           anio: int = Form(...), aprobada: str = Form("0"), u: dict = Depends(CATALOGOS)):
    if cadena not in servicio.CADENAS:
        raise HTTPException(422, "Elige Jumbo o Metro.")
    if not 1 <= mes <= 12 or not 2020 <= anio <= 2100:
        raise HTTPException(422, "Mes o año no válidos.")
    if aprobada != "1":
        raise HTTPException(422, "Confirma que es la matriz aprobada.")
    if not archivo.filename.lower().endswith((".xlsx", ".ods")):
        raise HTTPException(422, "La matriz debe ser un .xlsx o un .ods.")
    try:
        bid = bib.guardar(await archivo.read(), archivo.filename, cadena, mes, anio, u["id"])
    except ValueError as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "biblioteca_subir", str(bid), f"{archivo.filename} · {cadena} · {mes}/{anio}")
    return {"id": bid}


def _mia(bid: int, u: dict) -> dict:
    """Catalogos edita lo que subió. El administrador edita todo."""
    m = bib.obtener(bid)
    if not m:
        raise HTTPException(404, "Esa matriz ya no está en la biblioteca.")
    if u["rol"] != "admin" and m["subido_por"] != u["id"]:
        raise HTTPException(403, "Solo puedes editar las matrices que subiste tú.")
    return m


class EdicionMatriz(BaseModel):
    nombre: str
    mes: int
    anio: int


@app.put("/api/biblioteca/{bid}", dependencies=[Depends(seg.anti_csrf)])
def biblioteca_editar(bid: int, d: EdicionMatriz, u: dict = Depends(CATALOGOS)):
    m = _mia(bid, u)
    if not 1 <= d.mes <= 12 or not 2020 <= d.anio <= 2100:
        raise HTTPException(422, "Mes o año no válidos.")
    try:
        bib.actualizar(bid, d.nombre, d.mes, d.anio)
    except ValueError as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "biblioteca_editar", str(bid), f"{m['nombre']} -> {d.nombre} · {d.mes}/{d.anio}")
    return {"ok": True}


@app.post("/api/biblioteca/{bid}/reemplazar", dependencies=[Depends(seg.anti_csrf)])
async def biblioteca_reemplazar(bid: int, archivo: UploadFile = File(...), u: dict = Depends(CATALOGOS)):
    _mia(bid, u)
    if not archivo.filename.lower().endswith((".xlsx", ".ods")):
        raise HTTPException(422, "La matriz debe ser un .xlsx o un .ods.")
    try:
        bib.reemplazar(bid, await archivo.read(), archivo.filename)
    except ValueError as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "biblioteca_reemplazar", str(bid), archivo.filename)
    return {"ok": True}


@app.delete("/api/biblioteca/{bid}", dependencies=[Depends(seg.anti_csrf)])
def biblioteca_quitar(bid: int, u: dict = Depends(CATALOGOS)):
    m = _mia(bid, u)
    with db() as c:
        c.execute("UPDATE biblioteca SET activa=0 WHERE id=?", (bid,))
    seg.auditar(u, "biblioteca_quitar", str(bid), m["archivo"])
    return {"ok": True}


# ----------------------------------------------------------- generaciones
TARJETA = seg.requiere_modulo("generar", cliente="tarjeta")
REPORTES = seg.requiere_modulo("reportes", cliente="tarjeta")
HISTORIAL = seg.requiere_modulo("historial", cliente="tarjeta")
DESCARGA = seg.requiere_modulo("generar", "historial", cliente="tarjeta")


class NuevoTrabajo(BaseModel):
    cadena: str


def _trabajo(c, tid: int):
    r = c.execute("SELECT * FROM campana WHERE id=?", (tid,)).fetchone()
    if not r:
        raise HTTPException(404, "No encontré esa generación.")
    return r


@app.get("/api/trabajos")
def trabajos(u: dict = Depends(TARJETA)):
    with db() as c:
        rows = c.execute("""SELECT c.id,c.nombre,c.cadena,c.estado,c.creada_en,c.archivo_export,c.matriz_id,u.nombre AS autor,
            (SELECT COUNT(*) FROM captura WHERE campana_id=c.id AND duplicada_de IS NULL) AS capturas
            FROM campana c JOIN usuario u ON u.id=c.creada_por ORDER BY c.id DESC LIMIT 25""").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/trabajos", dependencies=[Depends(seg.anti_csrf)])
def crear_trabajo(d: NuevoTrabajo, u: dict = Depends(TARJETA)):
    if d.cadena not in servicio.CADENAS:
        raise HTTPException(422, "Elige Jumbo o Metro.")
    nombre = f"{d.cadena.capitalize()} · {time.strftime('%d/%m/%Y %H:%M')}"
    with db() as c:
        cur = c.execute("INSERT INTO campana(nombre,tipo,cadena,creada_por,creada_en) VALUES(?,?,?,?,?)",
                        (nombre, "general", d.cadena, u["id"], time.time()))
    seg.auditar(u, "iniciar_generacion", str(cur.lastrowid), d.cadena)
    return {"id": cur.lastrowid}


@app.get("/api/trabajos/{tid}")
def trabajo(tid: int, u: dict = Depends(TARJETA)):
    with db() as c:
        r = dict(_trabajo(c, tid))
        caps = [dict(x) for x in c.execute("SELECT id,nombre,duplicada_de,estado,confianza FROM captura WHERE campana_id=? ORDER BY id", (tid,))]
        pdf = sum(json.loads(a["meta"] or "{}").get("paginas", 0)
                  for a in c.execute("SELECT meta FROM archivo WHERE campana_id=? AND tipo='pdf'", (tid,)))
        mat = None
        if r["matriz_id"]:
            m = c.execute("SELECT nombre,anio,mes FROM biblioteca WHERE id=?", (r["matriz_id"],)).fetchone()
            mat = dict(m) if m else None
    reales = [x for x in caps if not x["duplicada_de"]]
    r.update({"paginas_pdf": pdf, "matriz": mat, "capturas": caps, "sugerida": servicio.sugerir_matriz(tid, r["cadena"]) if pdf else None,
              "pendientes": sum(1 for x in reales if x["estado"] == "pendiente")})
    return r


@app.post("/api/trabajos/{tid}/capturas", dependencies=[Depends(seg.anti_csrf)])
async def subir_capturas(tid: int, archivos: list[UploadFile] = File(...), u: dict = Depends(TARJETA)):
    with db() as c:
        cad = _trabajo(c, tid)["cadena"]
    creadas, errores, redirigidos = [], [], []
    for f in archivos:
        datos = await f.read()
        try:
            creadas += servicio.guardar_capturas(tid, f.filename, datos, u["id"], cad)
        except servicio.OtroPaso:
            # un PDF (o un .zip de PDF) soltado en el paso de capturas: va al paso de PDF, sin hacer repetir nada
            try:
                r = servicio.guardar_pdf(tid, f.filename, datos, cad, u["id"])
                redirigidos.append({"archivo": f.filename, "paginas": r["paginas"], "paso": "pdf"})
            except Exception as e:
                errores.append({"archivo": f.filename, "error": str(e)})
        except Exception as e:
            errores.append({"archivo": f.filename, "error": str(e)})
    seg.auditar(u, "subir_capturas", str(tid), f"{len(creadas)} imágenes: " + ", ".join(c["nombre"] for c in creadas[:8])
                + (f" · {len(redirigidos)} fueron al paso de PDF" if redirigidos else "")
                + (f" · errores: " + "; ".join(f"{e['archivo']}: {e['error']}" for e in errores[:4]) if errores else ""))
    return {"creadas": creadas, "errores": errores, "redirigidos": redirigidos}


@app.post("/api/trabajos/{tid}/pdf", dependencies=[Depends(seg.anti_csrf)])
async def subir_pdf(tid: int, archivos: list[UploadFile] = File(...), u: dict = Depends(TARJETA)):
    with db() as c:
        cad = _trabajo(c, tid)["cadena"]
    res, errores, redirigidos, creadas = [], [], [], []
    for f in archivos:
        datos = await f.read()
        try:
            res.append(servicio.guardar_pdf(tid, f.filename, datos, cad, u["id"]))
        except servicio.OtroPaso:
            # imágenes (o un .zip de imágenes) soltadas en el paso de PDF: van al paso de capturas
            try:
                nuevas = servicio.guardar_capturas(tid, f.filename, datos, u["id"], cad)
                creadas += nuevas
                redirigidos.append({"archivo": f.filename, "capturas": len(nuevas), "paso": "capturas"})
            except Exception as e:
                errores.append({"archivo": f.filename, "error": str(e)})
        except Exception as e:
            errores.append({"archivo": f.filename, "error": str(e)})
    seg.auditar(u, "subir_zip", str(tid), ", ".join(r["archivo"] for r in res)
                + (f" · {len(redirigidos)} fueron al paso de capturas" if redirigidos else "")
                + (f" · errores: " + "; ".join(f"{e['archivo']}: {e['error']}" for e in errores[:4]) if errores else ""))
    return {"cargados": res, "errores": errores, "redirigidos": redirigidos, "creadas": creadas}


class EligeMatriz(BaseModel):
    matriz_id: int


@app.put("/api/trabajos/{tid}/matriz", dependencies=[Depends(seg.anti_csrf)])
def elegir_matriz(tid: int, d: EligeMatriz, u: dict = Depends(TARJETA)):
    with db() as c:
        t = _trabajo(c, tid)
    m = bib.obtener(d.matriz_id)
    if not m:
        raise HTTPException(404, "Esa matriz ya no está en la biblioteca.")
    if m["cadena"] != t["cadena"]:
        raise HTTPException(422, f"Esa matriz es de {m['cadena'].capitalize()}.")
    nombre = f"{t['cadena'].capitalize()} · {m['nombre']}"
    with db() as c:
        c.execute("INSERT OR REPLACE INTO matriz(campana_id,cadena,archivo_id,filas,meta,aprobada_confirmada) VALUES(?,?,NULL,?,?,1)",
                  (tid, t["cadena"], m["filas"], m["meta"]))
        c.execute("UPDATE campana SET matriz_id=?, nombre=? WHERE id=?", (d.matriz_id, nombre, tid))
    seg.auditar(u, "elegir_matriz", str(tid), m["nombre"])
    return {"ok": True}


@app.post("/api/trabajos/{tid}/generar", dependencies=[Depends(seg.anti_csrf)])
def generar(tid: int, u: dict = Depends(TARJETA)):
    with db() as c:
        r = _trabajo(c, tid)
        if r["estado"] == "cruzando":
            raise HTTPException(409, "Ya se está generando.")
        n = c.execute("SELECT COUNT(*) FROM captura WHERE campana_id=?", (tid,)).fetchone()[0]
        z = c.execute("SELECT COUNT(*) FROM archivo WHERE campana_id=? AND tipo='pdf'", (tid,)).fetchone()[0]
    if not n:
        raise HTTPException(422, "Sube primero las capturas.")
    if not z:
        raise HTTPException(422, "Sube el .zip con los PDF de las páginas.")
    if not r["matriz_id"]:
        raise HTTPException(422, "Elige la matriz.")
    seg.auditar(u, "generar", str(tid), f"{r['cadena']} · {n} capturas")
    servicio.lanzar_cruce(tid)
    return {"ok": True}


@app.get("/api/trabajos/{tid}/estado")
def estado(tid: int, u: dict = Depends(TARJETA)):
    with db() as c:
        r = _trabajo(c, tid)
    return {"estado": r["estado"], "progreso": r["progreso"], "mensaje": r["mensaje"]}


def _cap_json(r, filas):
    d = dict(r)
    for k in ("ubicacion", "lectura", "candidatas", "diferencias", "decision"):
        d[k] = json.loads(d[k]) if d.get(k) else None
    for c_ in d["candidatas"] or []:
        c_["fila"] = filas.get(c_["nomenclatura"])
    if d["decision"]:
        d["decision"]["filas_datos"] = [filas.get(n) for n in d["decision"].get("filas", [])]
    return d


@app.get("/api/trabajos/{tid}/capturas")
def capturas(tid: int, u: dict = Depends(TARJETA)):
    with db() as c:
        t = _trabajo(c, tid)
        rows = c.execute("SELECT * FROM captura WHERE campana_id=? ORDER BY id", (tid,)).fetchall()
    filas = {f["nomenclatura"]: f for f in servicio.filas_matriz(tid, t["cadena"])}
    return [_cap_json(r, filas) for r in rows]


@app.get("/api/trabajos/{tid}/capturas/{xid}/imagen")
def imagen_captura(tid: int, xid: int, u: dict = Depends(TARJETA)):
    with db() as c:
        r = c.execute("""SELECT a.ruta FROM captura x JOIN archivo a ON a.id=x.archivo_id
                         WHERE x.id=? AND x.campana_id=?""", (xid, tid)).fetchone()
    if not r:
        raise HTTPException(404)
    ruta = Path(r["ruta"])
    if not ruta.exists():
        raise HTTPException(404)
    cab = {"Cache-Control": "private, max-age=3600"}
    ini = ruta.read_bytes()[:12] if ruta.stat().st_size else b""
    tipo = "image/png" if ini[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg" if ini[:3] == b"\xff\xd8\xff" else None
    if tipo:
        return FileResponse(ruta, media_type=tipo, headers=cab)
    # capturas guardadas antes de normalizar (HEIC, WEBP, sin extensión...): se convierten al vuelo para que se vean
    try:
        datos, ext = imagen.normalizar(ruta.read_bytes())
    except ValueError:
        raise HTTPException(415, "Este archivo no se puede mostrar como imagen.")
    return Response(datos, media_type="image/png" if ext == ".png" else "image/jpeg", headers=cab)


@app.get("/api/trabajos/{tid}/capturas/{xid}/recorte")
def recorte(tid: int, xid: int, u: dict = Depends(TARJETA)):
    p = config.UPLOADS / str(tid) / "recortes" / f"{xid}.png"
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "private, max-age=3600"})


class Decision(BaseModel):
    filas: list[str] = []
    ajustes: dict = {}
    nota: str = ""
    estado: str = "confirmada"  # confirmada | sin_cruce | pendiente


@app.put("/api/trabajos/{tid}/capturas/{xid}/decision", dependencies=[Depends(seg.anti_csrf)])
def decidir(tid: int, xid: int, d: Decision, u: dict = Depends(TARJETA)):
    if d.estado not in ("confirmada", "sin_cruce", "pendiente"):
        raise HTTPException(422, "Estado no válido.")
    if d.estado == "confirmada" and not d.filas:
        raise HTTPException(422, "Elige al menos una fila.")
    with db() as c:
        t = _trabajo(c, tid)
        x = c.execute("SELECT id FROM captura WHERE id=? AND campana_id=?", (xid, tid)).fetchone()
        if not x:
            raise HTTPException(404)
        validas = {f["nomenclatura"] for f in servicio.filas_matriz(tid, t["cadena"])}
        mal = [n for n in d.filas if n not in validas]
        if mal:
            raise HTTPException(422, f"Filas que no existen en la matriz: {', '.join(mal)}")
        dec = json.dumps(d.model_dump()) if d.estado != "pendiente" else None
        c.execute("UPDATE captura SET estado=?, decision=?, decidido_por=?, decidido_en=? WHERE id=? OR (campana_id=? AND duplicada_de=?)",
                  (d.estado, dec, u["id"], time.time(), xid, tid, xid))
    seg.auditar(u, "verificar_dinamica", f"{tid}/{xid}", f"{d.estado} {','.join(d.filas)}")
    return {"ok": True}


@app.get("/api/trabajos/{tid}/filas")
def buscar_filas(tid: int, q: str = "", u: dict = Depends(TARJETA)):
    with db() as c:
        t = _trabajo(c, tid)
    filas = servicio.filas_matriz(tid, t["cadena"])
    k = norm(q)
    if k:
        filas = [f for f in filas if k in norm(f"{f.get('nomenclatura')} {f.get('producto')} {f.get('producto_2') or ''}")]
    return filas[:40]


@app.post("/api/trabajos/{tid}/exportar", dependencies=[Depends(seg.anti_csrf)])
def exportar(tid: int, u: dict = Depends(TARJETA)):
    out = servicio.exportar(tid)
    with db() as c:
        c.execute("UPDATE campana SET estado='exportada', exportada_en=?, archivo_export=? WHERE id=?", (time.time(), out.name, tid))
    seg.auditar(u, "generar_excel", str(tid), out.name)
    return {"archivo": out.name}


@app.get("/api/descargas/{nombre}")
def descargar(nombre: str, u: dict = Depends(DESCARGA)):
    p = (config.EXPORTS / Path(nombre).name)
    if not p.exists():
        raise HTTPException(404)
    seg.auditar(u, "descargar", p.name)
    return FileResponse(p, filename=p.name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------------------------------------- historial y reportes
def _desde(rango: str) -> float:
    ahora = time.localtime()
    if rango == "mes":
        return time.mktime((ahora.tm_year, ahora.tm_mon, 1, 0, 0, 0, 0, 0, -1))
    if rango == "90":
        return time.time() - 90 * 86400
    if rango == "anio":
        return time.mktime((ahora.tm_year, 1, 1, 0, 0, 0, 0, 0, -1))
    return 0.0


_CONTEO = """(SELECT COUNT(*) FROM captura x WHERE x.campana_id=c.id AND x.duplicada_de IS NULL{w})"""


@app.get("/api/historial")
def historial(q: str = "", cadena: str = "", estado: str = "", usuario: str = "", rango: str = "todo",
              limite: int = 100, offset: int = 0, u: dict = Depends(HISTORIAL)):
    where, args = ["c.creada_en>=?"], [_desde(rango)]
    if cadena in servicio.CADENAS:
        where.append("c.cadena=?"); args.append(cadena)
    if estado:
        where.append("c.estado=?"); args.append(estado)
    if usuario:
        where.append("u.usuario=?"); args.append(usuario)
    if q.strip():
        where.append("c.nombre LIKE ?"); args.append(f"%{q.strip()}%")
    cond = " AND ".join(where)
    with db() as c:
        total = c.execute(f"SELECT COUNT(*) FROM campana c JOIN usuario u ON u.id=c.creada_por WHERE {cond}", args).fetchone()[0]
        rows = c.execute(f"""SELECT c.id,c.nombre,c.cadena,c.estado,c.creada_en,c.archivo_export,c.matriz_id,c.iniciada_en,c.terminada_en,
            u.nombre AS autor,u.usuario AS usuario,
            {_CONTEO.format(w="")} AS capturas,
            {_CONTEO.format(w=" AND x.estado='confirmada' AND json_extract(x.decision,'$.auto')=1")} AS auto,
            {_CONTEO.format(w=" AND x.estado='confirmada' AND COALESCE(json_extract(x.decision,'$.auto'),0)!=1")} AS verificadas,
            {_CONTEO.format(w=" AND x.estado='sin_cruce'")} AS sin_cruce
            FROM campana c JOIN usuario u ON u.id=c.creada_por WHERE {cond}
            ORDER BY c.id DESC LIMIT ? OFFSET ?""", args + [min(limite, 500), max(offset, 0)]).fetchall()
        usuarios = [r["usuario"] for r in c.execute("SELECT DISTINCT u.usuario FROM campana c JOIN usuario u ON u.id=c.creada_por ORDER BY 1")]
    items = []
    for r in rows:
        d = dict(r)
        d["duracion"] = round(d["terminada_en"] - d["iniciada_en"]) if d["terminada_en"] and d["iniciada_en"] else None
        items.append(d)
    return {"items": items, "total": total, "usuarios": usuarios}


@app.get("/api/reportes")
def reportes(rango: str = "mes", cadena: str = "", u: dict = Depends(REPORTES)):
    desde = _desde(rango)
    filtro, args = "c.creada_en>=? AND c.estado IN ('revision','exportada')", [desde]
    if cadena in servicio.CADENAS:
        filtro += " AND c.cadena=?"; args.append(cadena)
    with db() as c:
        jobs = [dict(r) for r in c.execute(f"""SELECT c.id,c.cadena,c.creada_en,c.creada_por,c.iniciada_en,c.terminada_en,u.nombre AS autor
            FROM campana c JOIN usuario u ON u.id=c.creada_por WHERE {filtro}""", args)]
        caps = [dict(r) for r in c.execute(f"""SELECT x.campana_id AS j, x.estado, json_extract(x.decision,'$.auto') AS auto
            FROM captura x JOIN campana c ON c.id=x.campana_id WHERE x.duplicada_de IS NULL AND {filtro}""", args)]
        qd = "SELECT usuario_id, objeto FROM auditoria WHERE accion='descargar' AND ts>=?"
        descargas = [dict(r) for r in c.execute(qd, [desde])]
    por_job = {j["id"]: j for j in jobs}
    est = {"auto": 0, "verificadas": 0, "sin_cruce": 0, "pendientes": 0}
    din_job, auto_job = {}, {}
    for x in caps:
        din_job[x["j"]] = din_job.get(x["j"], 0) + 1
        if x["estado"] == "confirmada" and x["auto"] == 1:
            est["auto"] += 1; auto_job[x["j"]] = auto_job.get(x["j"], 0) + 1
        elif x["estado"] == "confirmada":
            est["verificadas"] += 1
        elif x["estado"] == "sin_cruce":
            est["sin_cruce"] += 1
        else:
            est["pendientes"] += 1
    if cadena:
        descargas = [d for d in descargas if f"Tarjeta_{cadena.capitalize()}_" in (d["objeto"] or "")]
    tiempos = [j["terminada_en"] - j["iniciada_en"] for j in jobs if j["terminada_en"] and j["iniciada_en"]]
    # por mes (últimos 6 si el rango es largo)
    meses = {}
    for j in jobs:
        k = time.strftime("%Y-%m", time.localtime(j["creada_en"]))
        m = meses.setdefault(k, {"mes": k, "jumbo": 0, "metro": 0, "dinamicas": 0})
        m[j["cadena"]] += 1
        m["dinamicas"] += din_job.get(j["id"], 0)
    serie = sorted(meses.values(), key=lambda m: m["mes"])[-6:]
    por_cadena = {}
    for ch in servicio.CADENAS:
        js = [j for j in jobs if j["cadena"] == ch]
        d = sum(din_job.get(j["id"], 0) for j in js)
        a = sum(auto_job.get(j["id"], 0) for j in js)
        por_cadena[ch] = {"generaciones": len(js), "dinamicas": d, "auto": a}
    por_usuario = []
    if u["rol"] == "admin":
        us = {}
        for j in jobs:
            r = us.setdefault(j["autor"], {"usuario": j["autor"], "generaciones": 0, "dinamicas": 0, "descargas": 0, "_id": j["creada_por"]})
            r["generaciones"] += 1; r["dinamicas"] += din_job.get(j["id"], 0)
        for d in descargas:
            for r in us.values():
                if r["_id"] == d["usuario_id"]:
                    r["descargas"] += 1
        por_usuario = sorted(({k: v for k, v in r.items() if k != "_id"} for r in us.values()), key=lambda r: -r["generaciones"])
    total_din = sum(est.values())
    return {"kpis": {"generaciones": len(jobs), "dinamicas": total_din, "auto": est["auto"], "descargas": len(descargas),
                     "pct_auto": round(100 * est["auto"] / total_din) if total_din else None,
                     "tiempo_prom": round(sum(tiempos) / len(tiempos)) if tiempos else None},
            "estados": est, "por_mes": serie, "por_cadena": por_cadena, "por_usuario": por_usuario}


# ---------------------------------------------------------- configuración
ADMIN = seg.requiere_rol()


@app.get("/api/configuracion")
def configuracion(u: dict = Depends(ADMIN)):
    a = ajustes.todo()
    a["columnas_jumbo"] = ajustes.columnas("jumbo")
    a["columnas_metro"] = ajustes.columnas("metro")
    return {"ajustes": a, "limites": ajustes.LIMITES, "columnas_disponibles": ajustes.COLUMNAS_DISPONIBLES,
            "defecto": {"jumbo": __import__("yaml").safe_load((config.CONFIG / "plantilla_jumbo.yaml").read_text())["columnas"],
                        "metro": __import__("yaml").safe_load((config.CONFIG / "plantilla_metro.yaml").read_text())["columnas"]}}


@app.put("/api/configuracion", dependencies=[Depends(seg.anti_csrf)])
def guardar_configuracion(d: dict, u: dict = Depends(ADMIN)):
    try:
        res = ajustes.guardar(d)
    except ValueError as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "configuracion", "", ", ".join(d.keys()))
    return res


@app.post("/api/configuracion/purgar", dependencies=[Depends(seg.anti_csrf)])
def purgar_ahora(u: dict = Depends(ADMIN)):
    dias = int(ajustes.obtener("retencion_dias"))
    if not dias:
        raise HTTPException(422, "La retención está en 0 (no borrar). Define los días primero.")
    r = servicio.purgar(dias)
    seg.auditar(u, "retencion_manual", "", json.dumps(r))
    return r


@app.get("/api/sistema")
def sistema(u: dict = Depends(ADMIN)):
    import shutil as sh
    def peso(p):
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0
    with db() as c:
        n = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("usuario", "campana", "captura", "biblioteca")}
    return {"conteos": n, "uploads_mb": round(peso(config.UPLOADS) / 1e6, 1), "exports_mb": round(peso(config.EXPORTS) / 1e6, 1),
            "biblioteca_mb": round(peso(config.BIBLIOTECA) / 1e6, 1), "disco_libre_gb": round(sh.disk_usage(config.DATA).free / 1e9, 1),
            "ocr": __import__("backend.core.ocr", fromlist=["DISPONIBLE"]).DISPONIBLE, "https": False}


@app.get("/api/respaldos")
def respaldos_lista(u: dict = Depends(ADMIN)):
    return {"items": respaldos.listar(), "auto_horas": int(ajustes.obtener("respaldo_auto_horas")), "maximo": int(ajustes.obtener("respaldos_max"))}


@app.post("/api/respaldos", dependencies=[Depends(seg.anti_csrf)])
def respaldos_crear(u: dict = Depends(ADMIN)):
    r = respaldos.crear()
    seg.auditar(u, "respaldo_manual", r["nombre"])
    return r


@app.get("/api/respaldos/{nombre}")
def respaldos_bajar(nombre: str, u: dict = Depends(ADMIN)):
    p = respaldos.ruta(nombre)
    if not p:
        raise HTTPException(404, "No encontré ese respaldo.")
    seg.auditar(u, "respaldo_descargado", nombre)
    return FileResponse(p, filename=p.name)


# ---------------------------------------------------------------- clientes y módulos
class DatosCliente(BaseModel):
    nombre: str
    slug: str | None = None
    primario: str = "#007AFF"
    secundario: str = "#5856D6"
    modulos: list[str] = []
    activo: bool = True


def _slug(t: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:30] or "cliente"


@app.get("/api/modulos")
def modulos_catalogo(u: dict = Depends(seg.requiere_rol())):
    return [{"id": k, **v} for k, v in clientes.MODULOS.items()]


@app.get("/api/clientes")
def clientes_lista(u: dict = Depends(seg.requiere_rol())):
    return clientes.listar(solo_activos=False)


@app.post("/api/clientes", dependencies=[Depends(seg.anti_csrf)])
def cliente_crear(d: DatosCliente, u: dict = Depends(seg.requiere_rol())):
    if not d.nombre.strip():
        raise HTTPException(422, "Falta el nombre del cliente.")
    slug = _slug(d.slug or d.nombre)
    mods = [m for m in dict.fromkeys(d.modulos) if m in clientes.MODULOS]
    with db() as c:
        if c.execute("SELECT 1 FROM cliente WHERE slug=?", (slug,)).fetchone():
            raise HTTPException(409, "Ya hay un cliente con ese nombre.")
        orden = (c.execute("SELECT COALESCE(MAX(orden),0) FROM cliente").fetchone()[0] or 0) + 1
        cur = c.execute("INSERT INTO cliente(slug,nombre,primario,secundario,modulos,orden,creado_en) VALUES(?,?,?,?,?,?,?)",
                        (slug, d.nombre.strip(), clientes.color_valido(d.primario, "#007AFF"), clientes.color_valido(d.secundario, "#5856D6"),
                         json.dumps(mods), orden, time.time()))
    seg.auditar(u, "crear_cliente", slug, d.nombre)
    return {"id": cur.lastrowid, "slug": slug}


@app.put("/api/clientes/{cid}", dependencies=[Depends(seg.anti_csrf)])
def cliente_editar(cid: int, d: DatosCliente, u: dict = Depends(seg.requiere_rol())):
    mods = [m for m in dict.fromkeys(d.modulos) if m in clientes.MODULOS]
    with db() as c:
        r = c.execute("SELECT slug FROM cliente WHERE id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "No encontré ese cliente.")
        c.execute("UPDATE cliente SET nombre=?,primario=?,secundario=?,modulos=?,activo=? WHERE id=?",
                  (d.nombre.strip(), clientes.color_valido(d.primario, "#007AFF"), clientes.color_valido(d.secundario, "#5856D6"),
                   json.dumps(mods), 1 if d.activo else 0, cid))
    seg.auditar(u, "editar_cliente", r["slug"], d.nombre)
    return {"ok": True}


@app.post("/api/clientes/{cid}/logo", dependencies=[Depends(seg.anti_csrf)])
async def cliente_logo(cid: int, archivo: UploadFile = File(...), u: dict = Depends(seg.requiere_rol())):
    import base64
    datos = await archivo.read()
    tipo = ("image/png" if datos[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg" if datos[:3] == b"\xff\xd8\xff"
            else "image/webp" if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP" else None)
    if not tipo:
        raise HTTPException(422, "El logo debe ser PNG, JPG o WebP.")
    if len(datos) > 400_000:
        raise HTTPException(422, "El logo pesa más de 400 KB. Usa uno más liviano.")
    url = f"data:{tipo};base64," + base64.b64encode(datos).decode()
    with db() as c:
        r = c.execute("SELECT slug FROM cliente WHERE id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "No encontré ese cliente.")
        c.execute("UPDATE cliente SET logo=? WHERE id=?", (url, cid))
    seg.auditar(u, "logo_cliente", r["slug"])
    return {"ok": True, "logo": url}


# ---------------------------------------------------------------- solicitudes de acceso
class Solicitud(BaseModel):
    nombre: str
    correo: str
    cliente: str = ""
    mensaje: str = ""


@app.post("/api/solicitud", dependencies=[Depends(seg.anti_csrf)])
def solicitar_acceso(d: Solicitud, request: Request):
    import re
    if len(d.nombre.strip()) < 3 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", d.correo.strip()):
        raise HTTPException(422, "Escribe tu nombre y un correo válido.")
    ip = request.client.host if request.client else ""
    with db() as c:
        n = c.execute("SELECT COUNT(*) FROM solicitud WHERE ip=? AND ts>?", (ip, time.time() - 3600)).fetchone()[0]
        if n >= 5:
            raise HTTPException(429, "Ya enviaste varias solicitudes. Espera un rato.")
        c.execute("INSERT INTO solicitud(ts,nombre,correo,cliente,mensaje,ip) VALUES(?,?,?,?,?,?)",
                  (time.time(), d.nombre.strip()[:80], d.correo.strip()[:120], d.cliente.strip()[:60], d.mensaje.strip()[:500], ip))
    seg.auditar(None, "solicitud_acceso", d.correo.strip()[:60])
    return {"ok": True}


@app.get("/api/solicitudes")
def solicitudes(u: dict = Depends(seg.requiere_rol())):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,ts,nombre,correo,cliente,mensaje,estado FROM solicitud ORDER BY estado='nueva' DESC, id DESC LIMIT 100")]


@app.post("/api/solicitudes/{sid}/atendida", dependencies=[Depends(seg.anti_csrf)])
def solicitud_atendida(sid: int, u: dict = Depends(seg.requiere_rol())):
    with db() as c:
        c.execute("UPDATE solicitud SET estado='atendida' WHERE id=?", (sid,))
    seg.auditar(u, "solicitud_atendida", str(sid))
    return {"ok": True}


# -------------------------------------------------------------- interfaz
app.mount("/assets", StaticFiles(directory=config.FRONTEND / "assets"), name="assets")


@lru_cache(maxsize=1)
def _version_interfaz() -> str:
    """Huella del contenido de los JS y el CSS. Va en la URL (app.js?v=...): cada despliegue la cambia y ninguna caché
    (la del navegador ni la de Cloudflare, que guarda los .js 4 horas) puede servir una versión vieja."""
    h = hashlib.sha1()
    base = config.FRONTEND / "assets"
    for f in sorted([*base.glob("js/*.js"), base / "styles.css"]):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:10]


@app.get("/{ruta:path}")
def spa(ruta: str):
    if ruta.startswith("api/"):
        raise HTTPException(404)
    v = _version_interfaz()
    html = (config.FRONTEND / "index.html").read_text(encoding="utf-8")
    html = html.replace('/assets/styles.css"', f'/assets/styles.css?v={v}"').replace('/assets/js/app.js"', f'/assets/js/app.js?v={v}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="127.0.0.1", port=config.PUERTO, reload=False)
