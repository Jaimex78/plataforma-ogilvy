"""Cuadro de materiales de Puntos Cencosud: sube el Excel del cliente, responde qué KV lleva (la plantilla de la plataforma, los suyos o ninguno) y baja la PPT con los wireframes y el .zip con las imágenes."""
from __future__ import annotations
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..auth import seguridad as seg
from ..core import puntos_servicio as S

router = APIRouter()
PUNTOS = seg.requiere_modulo("cuadro_materiales", cliente="puntos")
CSRF = [Depends(seg.anti_csrf)]
TIPOS = {"ppt": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "zip": "application/zip"}


def _err(e: S.ErrorCuadro):
    raise HTTPException(e.codigo, str(e))


@router.get("/api/puntos/cuadros")
def lista(u: dict = Depends(PUNTOS)):
    return S.listar()


@router.post("/api/puntos/cuadros", dependencies=CSRF)
async def subir(archivo: UploadFile = File(...), u: dict = Depends(PUNTOS)):
    datos = await archivo.read(S.LIMITE_MB * 1024 * 1024 + 1)
    try:
        cid = await run_in_threadpool(S.crear, archivo.filename or "pauta.xlsx", datos, u["id"])
    except S.ErrorCuadro as e:
        _err(e)
    seg.auditar(u, "cuadro_subir", str(cid), (archivo.filename or "")[:120])
    return {"id": cid}


class Asignacion(BaseModel):
    """A qué pieza va cada KV. Los números son los ids de los KV subidos (0 = la plantilla de la plataforma, solo para la portada y las dinámicas); null deja esa pieza con el fondo liso."""
    portada: int | None = None
    cierre: int | None = None
    dinamicas: dict[str, int | None] = {}


@router.post("/api/puntos/cuadros/{cid}/kv", dependencies=CSRF)
async def responder_kv(cid: int, kv: list[UploadFile] = File(default=[]), sin_kv: str = Form(""), plantilla: str = Form(""), u: dict = Depends(PUNTOS)):
    """Responde la pregunta del KV que sigue a la subida del Excel. «Usar la plantilla» arma de una vez con la plantilla limpia de Mi Promo y «Sin KV», con el
    fondo liso de siempre. Con archivos (imágenes sueltas y/o .zip) se validan y se devuelve el cuadro con la asignación propuesta, para confirmarla en
    `/kv/asignar`. Se puede volver a subir mientras se asigna."""
    con_archivos = any(f.filename for f in kv)
    elegidas = sum([con_archivos, sin_kv == "1", plantilla == "1"])
    if elegidas != 1:
        raise HTTPException(422, "Elige una sola cosa: la plantilla, tus KV o «Sin KV»." if elegidas > 1 else "Elige la plantilla, sube los KV (imágenes o un .zip) o marca «Sin KV».")
    if plantilla == "1":
        try:
            await run_in_threadpool(S.usar_plantilla, cid)
        except S.ErrorCuadro as e:
            _err(e)
        seg.auditar(u, "puntos_kv", str(cid), "plantilla Mi Promo")
        return {"ok": True}
    if sin_kv == "1":
        try:
            await run_in_threadpool(S.sin_kv, cid)
        except S.ErrorCuadro as e:
            _err(e)
        seg.auditar(u, "puntos_kv", str(cid), "sin KV")
        return {"ok": True}
    tope = max(S.LIMITE_KV_MB, S.LIMITE_ZIP_MB) * 1024 * 1024 + 1
    archivos, total = [], 0
    for f in kv:
        if not f.filename:
            continue
        datos = await f.read(tope)
        total += len(datos)
        if total > 1.5 * S.LIMITE_ZIP_MB * 1024 * 1024:
            raise HTTPException(422, "Lo que subiste pesa demasiado en total. Sube los KV de este cuadro nada más.")
        archivos.append((f.filename, datos))
    try:
        await run_in_threadpool(S.subir_kvs, cid, archivos)
    except S.ErrorCuadro as e:
        _err(e)
    seg.auditar(u, "puntos_kv", str(cid), f"{len(archivos)} archivo{'s' if len(archivos) != 1 else ''} de KV")
    return S.ver(cid)


@router.post("/api/puntos/cuadros/{cid}/kv/asignar", dependencies=CSRF)
async def asignar_kv(cid: int, a: Asignacion, u: dict = Depends(PUNTOS)):
    try:
        await run_in_threadpool(S.asignar_kvs, cid, a.portada, a.cierre, a.dinamicas)
    except S.ErrorCuadro as e:
        _err(e)
    seg.auditar(u, "puntos_kv", str(cid), "asignó los KV")
    return {"ok": True}


@router.get("/api/puntos/plantillas")
def bajar_plantillas(u: dict = Depends(PUNTOS)):
    """Las plantillas limpias de Mi Promo (piezas y portada) en un .zip, por si se quieren usar fuera de la plataforma."""
    if not S.plantilla_disponible():
        raise HTTPException(404, "La plantilla no está en el servidor.")
    nombre = "Plantillas Mi Promo.zip"
    return Response(S.plantillas_zip(), media_type="application/zip", headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre), "X-Content-Type-Options": "nosniff"})


@router.get("/api/puntos/plantilla/{clave}")
def ver_plantilla(clave: str, u: dict = Depends(PUNTOS)):
    """La vista previa de la plantilla de Mi Promo («piezas» o «portada»), para mostrarla antes de elegirla."""
    try:
        return Response(S.miniatura_plantilla(clave), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
    except S.ErrorCuadro as e:
        _err(e)


@router.get("/api/puntos/cuadros/{cid}/kv/{kid}")
def ver_kv(cid: int, kid: int, u: dict = Depends(PUNTOS)):
    try:
        return Response(S.miniatura_kv(cid, kid), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
    except S.ErrorCuadro as e:
        _err(e)


@router.get("/api/puntos/cuadros/{cid}")
def ver(cid: int, u: dict = Depends(PUNTOS)):
    try:
        return S.ver(cid)
    except S.ErrorCuadro as e:
        _err(e)


@router.get("/api/puntos/cuadros/{cid}/estado")
def estado(cid: int, u: dict = Depends(PUNTOS)):
    try:
        return S.estado(cid)
    except S.ErrorCuadro as e:
        _err(e)


@router.get("/api/puntos/cuadros/{cid}/miniatura/{n}/{orden}")
def miniatura(cid: int, n: int, orden: int, u: dict = Depends(PUNTOS)):
    try:
        return Response(S.miniatura(cid, n, orden), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
    except S.ErrorCuadro as e:
        _err(e)


@router.get("/api/puntos/cuadros/{cid}/{tipo}")
def bajar(cid: int, tipo: str, u: dict = Depends(PUNTOS)):
    if tipo not in TIPOS:
        raise HTTPException(404)
    try:
        ruta, nombre = S.archivo(cid, tipo)
    except S.ErrorCuadro as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return FileResponse(ruta, media_type=TIPOS[tipo], headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre), "X-Content-Type-Options": "nosniff"})
