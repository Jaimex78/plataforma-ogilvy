"""La campaña de Tarjeta Cencosud (Jumbo y Metro juntas) y el trabajo del Equipo Creativo sobre su PPT.

Equipo de Cuentas: una campaña junta las generaciones de Jumbo y de Metro en un solo flujo (capturas, .zip y matriz de cada cadena),
con un Excel por cadena y una sola PPT. Detrás de cada cadena sigue habiendo una generación de siempre, con su propio Excel.

Equipo Creativo: toma la PPT que Cuentas aprobó, sube el look (el fondo diseñado) y baja la PPT con ese fondo detrás de las dinámicas."""
from __future__ import annotations
import json
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from pydantic import BaseModel

from .. import clientes
from ..auth import seguridad as seg
from ..core import enlaces, plan_servicio as S
from ..db.conexion import db

router = APIRouter()
CUENTAS = seg.requiere_modulo("generar", cliente="tarjeta")
CREATIVO = seg.requiere_modulo("creativo", cliente="tarjeta")
AMBOS = seg.requiere_modulo("generar", "creativo", cliente="tarjeta")        # los enlaces los ven y los crean las dos áreas
CSRF = [Depends(seg.anti_csrf)]


def _err(e: S.ErrorPlan):
    raise HTTPException(e.codigo, str(e))


# ---------------------------------------------------------------------------- campañas (Cuentas)
def _cadena(c, tid):
    if not tid:
        return None
    r = c.execute("""SELECT c.id, c.estado, c.archivo_export, c.matriz_id,
        (SELECT COUNT(*) FROM captura WHERE campana_id=c.id AND duplicada_de IS NULL) AS capturas FROM campana c WHERE c.id=?""", (tid,)).fetchone()
    return dict(r) if r else None


def _grupo(c, g) -> dict:
    return {"id": g["id"], "nombre": g["nombre"], "creada_en": g["creada_en"], "autor": g["autor"], "jumbo_id": g["jumbo_id"], "metro_id": g["metro_id"],
            "jumbo": _cadena(c, g["jumbo_id"]), "metro": _cadena(c, g["metro_id"])}


@router.post("/api/campanas", dependencies=CSRF)
def crear(u: dict = Depends(CUENTAS)):
    """Una campaña nueva: queda lista para cargar Jumbo y Metro, cada una con su generación."""
    ahora = time.time()
    with db() as c:
        ids = {}
        for cadena in ("jumbo", "metro"):
            ids[cadena] = c.execute("INSERT INTO campana(nombre,tipo,cadena,creada_por,creada_en) VALUES(?,?,?,?,?)",
                                    (f"{cadena.capitalize()} · {time.strftime('%d/%m/%Y %H:%M', time.localtime(ahora))}", "general", cadena, u["id"], ahora)).lastrowid
        gid = c.execute("INSERT INTO campana_grupo(nombre,creada_por,creada_en,jumbo_id,metro_id) VALUES(?,?,?,?,?)",
                        (f"Campaña · {time.strftime('%d/%m/%Y %H:%M', time.localtime(ahora))}", u["id"], ahora, ids["jumbo"], ids["metro"])).lastrowid
    seg.auditar(u, "iniciar_campana", str(gid), f"jumbo {ids['jumbo']} y metro {ids['metro']}")
    return {"id": gid, "jumbo_id": ids["jumbo"], "metro_id": ids["metro"]}


@router.get("/api/campanas")
def lista(u: dict = Depends(CUENTAS)):
    with db() as c:
        gs = c.execute("SELECT g.*, u.nombre AS autor FROM campana_grupo g LEFT JOIN usuario u ON u.id=g.creada_por ORDER BY g.id DESC LIMIT 25").fetchall()
        return [_grupo(c, g) for g in gs]


@router.get("/api/campanas/{gid}")
def ver(gid: int, u: dict = Depends(CUENTAS)):
    with db() as c:
        g = c.execute("SELECT g.*, u.nombre AS autor FROM campana_grupo g LEFT JOIN usuario u ON u.id=g.creada_por WHERE g.id=?", (gid,)).fetchone()
        if not g:
            raise HTTPException(404, "No encuentro esa campaña.")
        out = _grupo(c, g)
    out["ppt"] = S.planes_de_generaciones([out["jumbo_id"], out["metro_id"]])
    return out


# ---------------------------------------------------------------------------- enlace .json para Illustrator
class Renovar(BaseModel):
    renovar: bool = False


class Armado(BaseModel):
    portada: bool | None = None
    legales: bool | None = None
    portada_campana: bool | None = None
    divisores: bool | None = None
    gracias: bool | None = None
    pie: bool | None = None
    por_lamina: int | None = None
    distribucion: str | None = None
    orden: dict[str, list[int]] | None = None
    excluidas: list[int] | None = None


@router.get("/api/trabajos/{tid}/enlace")
def enlace_ver(tid: int, u: dict = Depends(AMBOS)):
    try:
        return enlaces.obtener(tid)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.post("/api/trabajos/{tid}/enlace", dependencies=CSRF)
def enlace_crear(tid: int, d: Renovar | None = None, u: dict = Depends(AMBOS)):
    """Crea el enlace de la cadena (o devuelve el que ya tiene). Renovarlo, que deja de servir el anterior, es de Cuentas."""
    renovar = bool(d and d.renovar)
    if renovar and not (u["admin"] or clientes.puede(u["acceso"], "generar", "tarjeta")):
        raise HTTPException(403, "Renovar el enlace es de Cuentas: el anterior dejaría de servirle a todo el equipo.")
    try:
        out = enlaces.crear(tid, u["id"], renovar)
    except LookupError as e:
        raise HTTPException(404, str(e))
    seg.auditar(u, "enlace_json_renovado" if renovar else "enlace_json_creado", str(tid))
    return out


@router.delete("/api/trabajos/{tid}/enlace", dependencies=CSRF)
def enlace_quitar(tid: int, u: dict = Depends(CUENTAS)):
    enlaces.quitar(tid)
    seg.auditar(u, "enlace_json_quitado", str(tid))
    return {"ok": True}


@router.get("/matriz/{token}/{archivo}")
def datos_publicos(token: str, archivo: str):
    """El .json de una cadena. Sin sesión (Illustrator no inicia sesión): el código de la dirección es la llave."""
    if not archivo.endswith(".json"):
        raise HTTPException(404)
    d = enlaces.datos(token)
    if d is None:
        raise HTTPException(404)
    return Response(json.dumps(d, ensure_ascii=False, default=str), media_type="application/json; charset=utf-8",
                    headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


# ---------------------------------------------------------------------------- Equipo Creativo
@router.get("/api/creativo")
def creativo_lista(u: dict = Depends(CREATIVO)):
    return S.creativo_lista()


@router.get("/api/creativo/{pid}")
def creativo_ver(pid: int, u: dict = Depends(CREATIVO)):
    """El detalle de la PPT. Deja en marcha el dibujo de las cajas que falten y dice cuántas van (`cajas`)."""
    try:
        return S.creativo_detalle(pid, calentando=True)
    except S.ErrorPlan as e:
        _err(e)


@router.post("/api/creativo/{pid}/look", dependencies=CSRF)
async def creativo_subir(pid: int, archivos: list[UploadFile] = File(...), u: dict = Depends(CREATIVO)):
    crudos = []
    for f in archivos:
        crudos.append((f.filename or "look", await f.read()))
    try:
        d = await run_in_threadpool(S.guardar_look, pid, crudos, u["nombre"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_look", str(pid), ", ".join(n for n, _ in crudos)[:200])
    return d


@router.delete("/api/creativo/{pid}/look", dependencies=CSRF)
def creativo_quitar(pid: int, u: dict = Depends(CREATIVO)):
    try:
        d = S.quitar_look(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_look_quitado", str(pid))
    return d


@router.post("/api/creativo/{pid}/piezas/{zid}/look", dependencies=CSRF)
async def creativo_subir_pieza(pid: int, zid: int, archivo: UploadFile = File(...), u: dict = Depends(CREATIVO)):
    """El fondo propio de una dinámica: manda sobre el general."""
    contenido = await archivo.read()
    try:
        d = await run_in_threadpool(S.guardar_look_pieza, pid, zid, archivo.filename or "fondo", contenido, u["nombre"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_look", f"{pid}/{zid}", (archivo.filename or "")[:200])
    return d


@router.delete("/api/creativo/{pid}/piezas/{zid}/look", dependencies=CSRF)
def creativo_quitar_pieza(pid: int, zid: int, u: dict = Depends(CREATIVO)):
    try:
        d = S.quitar_look(pid, zid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_look_quitado", f"{pid}/{zid}")
    return d


# ---- los PNG finales de cada dinámica y la PPT para el cliente
MAX_POR_ENVIO = 12            # el servidor tiene poca memoria: el navegador manda los archivos de a pocos


@router.post("/api/creativo/{pid}/arte", dependencies=CSRF)
async def creativo_subir_arte(pid: int, archivos: list[UploadFile] = File(...), u: dict = Depends(CREATIVO)):
    """Varios PNG finales a la vez: cada uno se asigna a su dinámica por la nomenclatura del nombre del archivo y a su formato por la medida."""
    if len(archivos) > MAX_POR_ENVIO:
        raise HTTPException(422, f"Sube hasta {MAX_POR_ENVIO} archivos por vez.")
    crudos = [(f.filename or "arte", await f.read()) for f in archivos]
    try:
        d = await run_in_threadpool(S.guardar_arte, pid, crudos, u["nombre"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_arte", str(pid), f"{len(d['asignados'])} asignados, {len(d['sin_asignar'])} sin asignar")
    return d


@router.post("/api/creativo/{pid}/piezas/{zid}/arte/{formato}", dependencies=CSRF)
async def creativo_subir_arte_pieza(pid: int, zid: int, formato: str, archivo: UploadFile = File(...), u: dict = Depends(CREATIVO)):
    contenido = await archivo.read()
    try:
        d = await run_in_threadpool(S.guardar_arte_pieza, pid, zid, formato, archivo.filename or "arte", contenido, u["nombre"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_arte", f"{pid}/{zid}/{formato}", (archivo.filename or "")[:200])
    return d


@router.delete("/api/creativo/{pid}/piezas/{zid}/arte", dependencies=CSRF)
@router.delete("/api/creativo/{pid}/piezas/{zid}/arte/{formato}", dependencies=CSRF)
def creativo_quitar_arte(pid: int, zid: int, formato: str | None = None, u: dict = Depends(CREATIVO)):
    try:
        d = S.quitar_arte(pid, zid, formato)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_arte_quitado", f"{pid}/{zid}/{formato or 'todo'}")
    return d


@router.get("/api/creativo/{pid}/piezas/{zid}/arte/{formato}")
def creativo_arte(pid: int, zid: int, formato: str, ancho: int = 240, v: int = 0, u: dict = Depends(CREATIVO)):
    try:
        img = S.arte_miniatura(pid, zid, formato, ancho)
    except S.ErrorPlan as e:
        _err(e)
    return Response(img, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@router.put("/api/creativo/{pid}/armado", dependencies=CSRF)
def creativo_armado(pid: int, d: Armado, u: dict = Depends(CREATIVO)):
    """Cómo quiere Creativo la PPT para el cliente: qué láminas lleva, qué dinámicas entran, en qué orden y cuántas piezas por lámina."""
    try:
        out = S.guardar_armado(pid, d.model_dump(exclude_none=True))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "creativo_armado", str(pid))
    return out


@router.get("/api/creativo/{pid}/ppt-cliente")
def creativo_ppt_cliente(pid: int, u: dict = Depends(CREATIVO)):
    """La PPT para el cliente, armada con los PNG finales de Creativo (sin capturas ni bocetos)."""
    try:
        datos, nombre = S.ppt_cliente(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre)})


@router.get("/api/creativo/{pid}/piezas/{zid}/wireframe.png")
def creativo_caja(pid: int, zid: int, formato: str = "historia", v: int = 0, ancho: int = 0, u: dict = Depends(CREATIVO)):
    """La caja de una dinámica con el fondo de Creativo puesto, para ver cómo queda. Con `ancho` sale chica y en JPEG (para la cuadrícula)."""
    try:
        S.creativo_detalle(pid)
        img = S.wireframe(pid, zid, formato, con_look=True, ancho=ancho)
    except S.ErrorPlan as e:
        _err(e)
    return Response(img, media_type="image/jpeg" if img[:2] == b"\xff\xd8" else "image/png", headers={"Cache-Control": "private, max-age=300"})


@router.get("/api/creativo/{pid}/look/{cual}")
def creativo_miniatura(pid: int, cual: str, v: int = 0, u: dict = Depends(CREATIVO)):
    try:
        return Response(S.look_miniatura(pid, cual), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})
    except S.ErrorPlan as e:
        _err(e)


@router.get("/api/creativo/{pid}/ppt")
def creativo_ppt(pid: int, formatos: str = "historia,post", con_look: int = 1, u: dict = Depends(CREATIVO)):
    """La PPT de Cuentas con el look puesto de fondo (o sin él, si Creativo quiere ver la de Cuentas tal cual)."""
    try:
        creativo = S.creativo_detalle(pid)
        if not creativo["aprobado"]:
            raise S.ErrorPlan("Cuentas todavía no da el check a esta PPT.", 409)
        datos, nombre = S.ppt(pid, [f for f in formatos.split(",") if f in ("historia", "post")] or ["historia", "post"], con_look=bool(con_look))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre)})
