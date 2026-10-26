"""Cuadro de materiales de Puntos Cencosud: sube el Excel del cliente y baja la PPT con los wireframes y el .zip con las imágenes."""
from __future__ import annotations
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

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
