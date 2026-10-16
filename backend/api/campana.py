"""La campaña de Tarjeta Cencosud (Jumbo y Metro juntas) y el trabajo del Equipo Creativo sobre su PPT.

Equipo de Cuentas: una campaña junta las generaciones de Jumbo y de Metro en un solo flujo (capturas, .zip y matriz de cada cadena),
con un Excel por cadena y una sola PPT. Detrás de cada cadena sigue habiendo una generación de siempre, con su propio Excel.

Equipo Creativo: toma la PPT que Cuentas aprobó, sube el look (el fondo diseñado) y baja la PPT con ese fondo detrás de las dinámicas."""
from __future__ import annotations
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from ..auth import seguridad as seg
from ..core import plan_servicio as S
from ..db.conexion import db

router = APIRouter()
CUENTAS = seg.requiere_modulo("generar", cliente="tarjeta")
CREATIVO = seg.requiere_modulo("creativo", cliente="tarjeta")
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


# ---------------------------------------------------------------------------- Equipo Creativo
@router.get("/api/creativo")
def creativo_lista(u: dict = Depends(CREATIVO)):
    return S.creativo_lista()


@router.get("/api/creativo/{pid}")
def creativo_ver(pid: int, u: dict = Depends(CREATIVO)):
    try:
        return S.creativo_detalle(pid)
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
