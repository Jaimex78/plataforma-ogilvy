"""Rutas del plan de medios (Jumbo y Metro) y de la configuración de la IA."""
from __future__ import annotations
import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import ajustes, clientes
from ..auth import seguridad as seg
from ..db.conexion import db
from ..core import plan_cm as CM, plan_ia as IA, plan_marca as PM, plan_plantillas as PL, plan_servicio as S

router = APIRouter()
# Cada plan es de un cliente: el plan de medios es de Jumbo o de Metro y la PPT de ofertas es de Tarjeta Cencosud. Quien entra a un plan necesita
# el módulo de ese cliente (plan de medios en Jumbo o en Metro, generar en Tarjeta). Administración siempre pasa.
MODULO_DE_CLIENTE = {**{m: "plan_medios" for m in PM.CON_PLAN}, "tarjeta": "generar"}


# ?modulo=cuadro o ?modulo=mailing en la lista y la subida: el cuadro de materiales y los mailings tienen su propio módulo
BIBLIA_DE_MODULO = {"cuadro": CM.BIBLIA, "mailing": "mailing"}


def PLAN(request: Request, u: dict = Depends(seg.operador)) -> dict:
    """El cuadro de materiales usa el mismo motor, pero su módulo es otro: un plan cuya biblia es el cuadro (o la lista y la subida con
    ?modulo=cuadro) pide el módulo del cuadro de esa marca, no el del plan de medios."""
    pid = request.path_params.get("pid")
    cliente = request.query_params.get("cliente", "jumbo")
    biblia = BIBLIA_DE_MODULO.get(request.query_params.get("modulo", ""), "")
    if pid is not None:
        with db() as c:
            r = c.execute("SELECT cliente, meta FROM plan WHERE id=?", (pid,)).fetchone()
        cliente = r["cliente"] if r else "jumbo"
        biblia = json.loads(r["meta"] or "{}").get("biblia", "") if r else ""
    modulo = CM.modulo_de(biblia, cliente) if biblia in CM.BIBLIAS_CM else MODULO_DE_CLIENTE.get(cliente)
    if not modulo:
        raise HTTPException(422, "Cliente no válido.")
    if u["admin"] or clientes.puede(u["acceso"], modulo, cliente):
        return u
    raise HTTPException(403, "No tienes permiso para esto.")


TARJETA = seg.requiere_modulo("generar", cliente="tarjeta")
ADMIN = seg.requiere_rol()
CSRF = [Depends(seg.anti_csrf)]


def _err(e: S.ErrorPlan):
    raise HTTPException(e.codigo, str(e))


def _quien(u: dict) -> str:
    """Cómo se llama quien hace algo, para que la bitácora diga quién lo hizo."""
    return u.get("nombre") or u.get("usuario") or ""


class TipoHoja(BaseModel):
    hoja: str
    tipo: str


class Fechas(BaseModel):
    desde: str = ""
    hasta: str = ""


class Opciones(BaseModel):
    duracion_spot: int
    duracion_cuna: int
    tono: str | None = None
    tono_texto: str | None = None
    instrucciones: str | None = None
    n_copys: dict[str, int] | None = None
    campana: str | None = None


class Edicion(BaseModel):
    campos: dict[str, str]


class Regenerar(BaseModel):
    indicacion: str = ""


class Generar(BaseModel):
    incluir_editadas: bool = False


@router.get("/api/plan")
def lista(cliente: str = "jumbo", modulo: str = "", u: dict = Depends(PLAN)):
    return S.listar(cliente, BIBLIA_DE_MODULO.get(modulo, ""))


class PlanTarjeta(BaseModel):
    campana_id: int
    otra_id: int | None = None


@router.post("/api/plan/tarjeta", dependencies=CSRF)
def crear_tarjeta(d: PlanTarjeta, u: dict = Depends(TARJETA)):
    try:
        pid = S.crear_tarjeta(d.campana_id, d.otra_id, u["id"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_tarjeta_crear", str(pid), f"generaciones {d.campana_id}" + (f" y {d.otra_id}" if d.otra_id else ""))
    return S.detalle(pid)


@router.post("/api/plan", dependencies=CSRF)
async def subir(archivo: UploadFile = File(...), biblia: str = Form("electro"), desde: str = Form(""), hasta: str = Form(""), cliente: str = "jumbo",
                modulo: str = "", u: dict = Depends(PLAN)):
    # `cliente` y `modulo` van en la URL (?cliente=metro, ?modulo=cuadro): son los valores con los que PLAN revisó el permiso
    if biblia != BIBLIA_DE_MODULO.get(modulo, biblia) or (biblia in CM.BIBLIAS_CM and modulo not in BIBLIA_DE_MODULO):
        raise HTTPException(422, "El cuadro de materiales y los mailings se suben desde su módulo.")
    datos = await archivo.read()
    try:
        pid = await run_in_threadpool(S.crear, archivo.filename or "plan.xlsx", datos, u["id"], biblia, cliente, desde, hasta)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_subir", str(pid), f"{cliente} {biblia}: " + (archivo.filename or "") + (f" ({desde or 'hoy'} a {hasta or 'el final'})" if biblia == "mes" else ""))
    return S.detalle(pid)


@router.get("/api/plan/{pid}")
def ver(pid: int, u: dict = Depends(PLAN)):
    try:
        return S.detalle(pid)
    except S.ErrorPlan as e:
        _err(e)


@router.put("/api/plan/{pid}/hojas", dependencies=CSRF)
def tipo_hoja(pid: int, d: TipoHoja, u: dict = Depends(PLAN)):
    try:
        S.cambiar_tipo(pid, d.hoja, d.tipo)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_tipo_hoja", str(pid), f"{d.hoja} -> {d.tipo}")
    return S.detalle(pid)


@router.put("/api/plan/{pid}/fechas", dependencies=CSRF)
def fechas(pid: int, d: Fechas, u: dict = Depends(PLAN)):
    try:
        S.cambiar_fechas(pid, d.desde, d.hasta)
        det = S.detalle(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_fechas", str(pid), f"{d.desde or 'hoy'} a {d.hasta or 'el final'}")
    return det


@router.put("/api/plan/{pid}/opciones", dependencies=CSRF)
def opciones(pid: int, d: Opciones, u: dict = Depends(PLAN)):
    try:
        S.cambiar_opciones(pid, d.duracion_spot, d.duracion_cuna, d.tono, d.tono_texto, d.instrucciones, d.n_copys, d.campana)
    except S.ErrorPlan as e:
        _err(e)
    if d.tono is not None or d.instrucciones is not None:
        seg.auditar(u, "plan_estilo", str(pid), f"tono {d.tono or '-'} · {len(d.instrucciones or '')} letras de instrucciones")
    if d.n_copys is not None:
        seg.auditar(u, "plan_opciones_copy", str(pid), " · ".join(f"{k} {v}" for k, v in d.n_copys.items())[:120])
    return {"ok": True}


@router.post("/api/plan/{pid}/branding", dependencies=CSRF)
async def subir_branding(pid: int, archivo: UploadFile = File(...), u: dict = Depends(PLAN)):
    datos = await archivo.read(S.B.MAX_BYTES + 1)
    try:
        await run_in_threadpool(S.guardar_branding, pid, archivo.filename or "branding", datos)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_branding", str(pid), (archivo.filename or "")[:120])
    return S.detalle(pid)


@router.delete("/api/plan/{pid}/branding", dependencies=CSRF)
def quitar_branding(pid: int, u: dict = Depends(PLAN)):
    try:
        S.quitar_branding(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_branding_quitado", str(pid))
    return S.detalle(pid)


@router.post("/api/plan/{pid}/referencias", dependencies=CSRF)
async def subir_referencias(pid: int, archivos: list[UploadFile] = File(...), u: dict = Depends(PLAN)):
    leidos = [(a.filename or "archivo", await a.read(S.RF.MAX_BYTES + 1)) for a in archivos]
    try:
        await run_in_threadpool(S.agregar_referencias, pid, leidos, u.get("nombre") or u.get("usuario") or "")
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_referencia", str(pid), ", ".join(n for n, _ in leidos)[:200])
    return S.detalle(pid)


@router.get("/api/plan/{pid}/referencias/{rid}")
def bajar_referencia(pid: int, rid: str, u: dict = Depends(PLAN)):
    try:
        ruta, nombre, tipo = S.ruta_referencia(pid, rid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return FileResponse(ruta, filename=nombre, media_type="application/octet-stream", headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/api/plan/{pid}/referencias/{rid}", dependencies=CSRF)
def quitar_referencia(pid: int, rid: str, u: dict = Depends(PLAN)):
    try:
        S.quitar_referencia(pid, rid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_referencia_quitada", f"{pid}/{rid}")
    return S.detalle(pid)


@router.post("/api/plan/{pid}/generar", dependencies=CSRF)
def generar(pid: int, d: Generar | None = None, u: dict = Depends(PLAN)):
    try:
        S.lanzar(pid, bool(d and d.incluir_editadas))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_generar", str(pid), "con IA" if IA.clave() else "copy de muestra")
    return {"ok": True}


@router.post("/api/plan/{pid}/compaginada", dependencies=CSRF)
async def subir_compaginada(pid: int, archivo: UploadFile = File(...), u: dict = Depends(PLAN)):
    datos = await archivo.read(S.LIMITE_MB * 1024 * 1024 + 1)
    try:
        r = await run_in_threadpool(S.cargar_compaginada, pid, archivo.filename or "compaginada.xlsx", datos)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_compaginada", str(pid), (archivo.filename or "")[:120])
    return r


@router.delete("/api/plan/{pid}/compaginada", dependencies=CSRF)
def quitar_compaginada(pid: int, u: dict = Depends(PLAN)):
    try:
        r = S.quitar_compaginada(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_compaginada_quitada", str(pid))
    return r


@router.get("/api/plan/{pid}/estado")
def estado(pid: int, u: dict = Depends(PLAN)):
    try:
        return S.estado(pid)
    except S.ErrorPlan as e:
        _err(e)


@router.put("/api/plan/{pid}/piezas/{zid}", dependencies=CSRF)
def editar(pid: int, zid: int, d: Edicion, u: dict = Depends(PLAN)):
    try:
        r = S.guardar_copy(pid, zid, d.campos, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_editar", f"{pid}/{zid}", ", ".join(d.campos.keys())[:200])
    return r


@router.post("/api/plan/{pid}/piezas/{zid}/regenerar", dependencies=CSRF)
def regenerar(pid: int, zid: int, d: Regenerar | None = None, u: dict = Depends(PLAN)):
    try:
        r = S.regenerar(pid, zid, d.indicacion if d else "", _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_regenerar", f"{pid}/{zid}", (d.indicacion if d else "")[:200])
    return r


class Opcion(BaseModel):
    slot: int


class AjusteCampo(BaseModel):
    campo: str
    indicacion: str


class Diagramacion(BaseModel):
    diag: int | None = None      # sin número = la siguiente


@router.post("/api/plan/{pid}/piezas/{zid}/opcion", dependencies=CSRF)
def elegir_opcion(pid: int, zid: int, d: Opcion, u: dict = Depends(PLAN)):
    try:
        r = S.elegir_opcion(pid, zid, d.slot)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_opcion", f"{pid}/{zid}", str(d.slot + 1))
    return r


@router.post("/api/plan/{pid}/piezas/{zid}/ajustar", dependencies=CSRF)
def ajustar(pid: int, zid: int, d: AjusteCampo, u: dict = Depends(PLAN)):
    try:
        r = S.ajustar_campo(pid, zid, d.campo, d.indicacion, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_ajustar", f"{pid}/{zid}", f"{d.campo}: {d.indicacion}"[:200])
    return r


@router.post("/api/plan/{pid}/piezas/{zid}/diagramacion", dependencies=CSRF)
def diagramacion(pid: int, zid: int, d: Diagramacion | None = None, u: dict = Depends(PLAN)):
    try:
        r = S.cambiar_diagramacion(pid, zid, d.diag if d else None)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_diagramacion", f"{pid}/{zid}", str(r.get("diag")))
    return r


class Restaurar(BaseModel):
    n: int


@router.post("/api/plan/{pid}/piezas/{zid}/restaurar", dependencies=CSRF)
def restaurar(pid: int, zid: int, d: Restaurar, u: dict = Depends(PLAN)):
    try:
        r = S.restaurar(pid, zid, d.n)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_restaurar", f"{pid}/{zid}", str(d.n))
    return r


@router.get("/api/plan/{pid}/piezas/{zid}/wireframe.png")
def wireframe(pid: int, zid: int, v: int = 0, formato: str = "historia", ancho: int = 0, u: dict = Depends(PLAN)):
    """El boceto de la pieza. Con `ancho` (solo las cajas de Tarjeta) sale chico y en JPEG, de la caché: es lo que usan las pantallas."""
    try:
        img = S.wireframe(pid, zid, formato, ancho=ancho)
    except S.ErrorPlan as e:
        _err(e)
    tipo = "image/jpeg" if img[:2] == b"\xff\xd8" else "image/png"
    return Response(img, media_type=tipo, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/api/plan/{pid}/piezas/{zid}/wireframe-mapa")
def wireframe_mapa(pid: int, zid: int, v: int = 0, u: dict = Depends(PLAN)):
    try:
        return S.mapa_mail(pid, zid)
    except S.ErrorPlan as e:
        _err(e)


@router.get("/api/plan/{pid}/piezas/{zid}/word")
def word(pid: int, zid: int, u: dict = Depends(PLAN)):
    try:
        datos, nombre = S.word_spot(pid, zid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre)})


@router.post("/api/plan/{pid}/exportar", dependencies=CSRF)
def exportar(pid: int, u: dict = Depends(PLAN)):
    try:
        ruta = S.exportar(pid, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_excel", str(pid), ruta.name)
    return {"ok": True}


@router.post("/api/plan/{pid}/aprobar", dependencies=CSRF)
def aprobar(pid: int, u: dict = Depends(PLAN)):
    try:
        S.aprobar(pid, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_aprobar", str(pid))
    return S.detalle(pid)


@router.delete("/api/plan/{pid}/aprobar", dependencies=CSRF)
def quitar_aprobacion(pid: int, u: dict = Depends(PLAN)):
    try:
        S.quitar_aprobacion(pid)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_aprobar_quitado", str(pid))
    return S.detalle(pid)


@router.get("/api/plan/{pid}/ppt")
def ppt(pid: int, formatos: str = "historia,post", u: dict = Depends(PLAN)):
    try:
        datos, nombre = S.ppt(pid, [f for f in formatos.split(",") if f in ("historia", "post")] or ["historia", "post"])
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre)})


@router.get("/api/plan/{pid}/excel")
def excel(pid: int, u: dict = Depends(PLAN)):
    try:
        ruta, nombre = S.ruta_excel(pid, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "descargar", nombre)
    return FileResponse(ruta, filename=nombre, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class Ocultar(BaseModel):
    oculto: bool = True


@router.post("/api/plan/{pid}/ocultar", dependencies=CSRF)
def ocultar(pid: int, d: Ocultar, u: dict = Depends(ADMIN)):
    """Solo administración: saca de la lista un plan de prueba (no se borra; con oculto=false vuelve)."""
    try:
        S.ocultar(pid, d.oculto)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_ocultar" if d.oculto else "plan_mostrar", str(pid), "")
    return {"ok": True}


# ---------------------------------------------------------------- configuración de la IA (solo administración)
class ConfigIA(BaseModel):
    clave: str | None = None       # None = no tocar; "" = borrar
    modelo: str | None = None
    guia: str | None = None
    cliente: str = "jumbo"         # de qué marca es la guía: la llave y el modelo son uno solo para todas


def _marca(cliente: str) -> dict:
    if cliente not in PM.MARCAS:
        raise HTTPException(422, "Ese cliente no tiene plan de medios.")
    return PM.de(cliente)


@router.get("/api/ia")
def ia_estado(u: dict = Depends(ADMIN), consultar: bool = True, cliente: str = "jumbo"):
    a, M = ajustes.todo(), _marca(cliente)
    return {**ajustes.estado_clave_openai(), "modelo": a["openai_modelo"], "guia": a[M["ajuste_guia"]], "guia_defecto": IA.GUIAS[M["slug"]],
            "marca": M["nombre"], "modelos": IA.modelos_disponibles(consultar)}


@router.put("/api/ia", dependencies=CSRF)
def ia_guardar(d: ConfigIA, u: dict = Depends(ADMIN)):
    M = _marca(d.cliente)
    try:
        cambios = {}
        if d.modelo is not None:
            cambios["openai_modelo"] = d.modelo
        if d.guia is not None:
            cambios[M["ajuste_guia"]] = d.guia
        if cambios:
            ajustes.guardar(cambios)
        if d.clave is not None:
            ajustes.guardar_clave_openai(d.clave)
            IA.olvidar_modelos()
    except ValueError as e:
        raise HTTPException(422, str(e))
    # En la auditoría queda qué se cambió, nunca la llave.
    seg.auditar(u, "configuracion", "", "ia: " + ", ".join(k for k, v in (("llave", d.clave), ("modelo", d.modelo), ("guia " + M["slug"], d.guia)) if v is not None))
    return ia_estado(u, consultar=False, cliente=M["slug"])


@router.post("/api/ia/probar", dependencies=CSRF)
def ia_probar(u: dict = Depends(ADMIN)):
    try:
        return IA.probar_conexion()
    except IA.ErrorIA as e:
        raise HTTPException(502, str(e))


# ---------------------------------------------------------------- lo que el plan ha aprendido (solo administración)
@router.get("/api/plan-aprendizaje")
def aprendizaje(u: dict = Depends(ADMIN), cliente: str = "jumbo"):
    return S.resumen_aprendizaje(_marca(cliente)["slug"])


@router.delete("/api/plan-aprendizaje", dependencies=CSRF)
def aprendizaje_olvidar(u: dict = Depends(ADMIN), cliente: str = "jumbo"):
    slug = _marca(cliente)["slug"]
    S.olvidar_aprendizaje(slug)
    seg.auditar(u, "configuracion", "", f"plan {slug}: se borró lo aprendido")
    return S.resumen_aprendizaje(slug)


# ---------------------------------------------------------------- la bitácora de aprendizaje (todo el equipo de la marca)
# Lo que se aprueba y se cambia en los textos queda a la vista del equipo; quien tiene el plan de medios de esa marca puede quitar lo que no quiere que se aprenda.
CLASES_BITACORA = ("todo", "aprobado", "editado", "ajuste", "quitado")


class EstadoEntrada(BaseModel):
    activo: bool


class DiagOlvidar(BaseModel):
    tipo: str
    campana: str = ""
    diag: int


@router.get("/api/plan-bitacora")
def bitacora(cliente: str = "jumbo", clase: str = "todo", tipo: str = "", desplazar: int = 0, u: dict = Depends(PLAN)):
    if cliente not in PM.MARCAS:
        raise HTTPException(422, "Cliente no válido.")
    if clase not in CLASES_BITACORA:
        raise HTTPException(422, "Esa vista de la bitácora no existe.")
    return S.bitacora(cliente, clase, tipo if tipo in S.TIPOS_COPY else "", desplazar)


@router.put("/api/plan-bitacora/{eid}", dependencies=CSRF)
def bitacora_estado(eid: int, d: EstadoEntrada, cliente: str = "jumbo", u: dict = Depends(PLAN)):
    if cliente not in PM.MARCAS:
        raise HTTPException(422, "Cliente no válido.")
    try:
        S.bitacora_poner(cliente, eid, d.activo, _quien(u))
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_bitacora_poner" if d.activo else "plan_bitacora_quitar", str(eid), cliente)
    return {"ok": True}


@router.post("/api/plan-bitacora/diagramacion/olvidar", dependencies=CSRF)
def bitacora_olvidar_diag(d: DiagOlvidar, cliente: str = "jumbo", u: dict = Depends(PLAN)):
    if cliente not in PM.MARCAS:
        raise HTTPException(422, "Cliente no válido.")
    try:
        S.bitacora_olvidar_diag(cliente, d.tipo, d.campana, d.diag)
    except S.ErrorPlan as e:
        _err(e)
    seg.auditar(u, "plan_bitacora_quitar", f"{d.tipo}/{d.diag}", f"{cliente}: diagramación de «{d.campana or 'sin tipo de campaña'}»")
    return {"ok": True}


# ---------------------------------------------------------------- plantillas de Excel (módulo «Plantillas» de la marca)
def PLANTILLAS(request: Request, u: dict = Depends(seg.operador)) -> dict:
    cliente = request.query_params.get("cliente", "metro")
    if cliente not in PM.MARCAS:
        raise HTTPException(422, "Cliente no válido.")
    if u["admin"] or clientes.puede(u["acceso"], "plantillas", cliente):
        return u
    raise HTTPException(403, "No tienes permiso para esto.")


@router.get("/api/plan-plantillas")
def plantillas(cliente: str = "metro", u: dict = Depends(PLANTILLAS)):
    return PL.disponibles(cliente)


@router.get("/api/plan-plantillas/{clave}")
def plantilla(clave: str, cliente: str = "metro", ejemplo: bool = False, u: dict = Depends(PLANTILLAS)):
    try:
        datos = PL.construir(clave, cliente, ejemplo)
    except ValueError:
        raise HTTPException(404, "Esa plantilla no existe.")
    nombre = PL.nombre_archivo(clave, cliente, ejemplo)
    seg.auditar(u, "descargar", nombre)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(nombre)})


# ---------------------------------------------------------------- backup de los Excel del plan (solo administración)
class ConfigBackup(BaseModel):
    dias: int


@router.get("/api/plan-backup")
def backup_estado(u: dict = Depends(ADMIN)):
    return S.resumen_backup(int(ajustes.obtener("plan_backup_dias")))


@router.put("/api/plan-backup", dependencies=CSRF)
def backup_guardar(d: ConfigBackup, u: dict = Depends(ADMIN)):
    try:
        ajustes.guardar({"plan_backup_dias": d.dias})
    except ValueError as e:
        raise HTTPException(422, str(e))
    seg.auditar(u, "configuracion", "", f"plan_backup_dias={d.dias}")
    return S.resumen_backup(int(ajustes.obtener("plan_backup_dias")))


@router.post("/api/plan-backup/ejecutar", dependencies=CSRF)
def backup_ahora(u: dict = Depends(ADMIN)):
    dias = int(ajustes.obtener("plan_backup_dias"))
    if not dias:
        raise HTTPException(422, "El backup está en 0 días (apagado). Define los días primero.")
    r = S.mover_a_backup(dias)
    seg.auditar(u, "plan_backup_manual", "", f"{r['planes']} planes, {r['archivos']} archivos")
    return {**r, **S.resumen_backup(dias)}
