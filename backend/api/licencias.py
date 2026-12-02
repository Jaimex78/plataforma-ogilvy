"""Licencias de plugins: la consulta pública que hace el plugin y las rutas de administración.

Las rutas y los campos en JSON son los mismos del sistema de licencias de TaskBoard (ver backend/core/licencias.py)."""
from __future__ import annotations
import threading
import time
from collections import deque

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..auth import seguridad as seg
from ..core import licencias as lic

router = APIRouter()
ADMIN = seg.requiere_rol()

# ---------- límite de la consulta pública: frena adivinar claves probando muchas desde la misma conexión ----------
CONSULTAS_MAX = 60
VENTANA_S = 60
_consultas: dict[str, deque] = {}
_lock = threading.Lock()


def _dentro_del_limite(ip: str | None) -> bool:
    ahora, ip = time.time(), ip or "?"
    with _lock:
        if len(_consultas) > 5000:      # conexiones que ya no consultan: no se guardan para siempre
            for k in [k for k, v in _consultas.items() if not v or ahora - v[-1] >= VENTANA_S]:
                del _consultas[k]
        cola = _consultas.setdefault(ip, deque())
        while cola and ahora - cola[0] >= VENTANA_S:
            cola.popleft()
        if len(cola) >= CONSULTAS_MAX:
            return False
        cola.append(ahora)
        return True


@router.get("/api/licenses/verify")
def verificar(request: Request, key: str = "", app: str = ""):
    """Sin sesión: la usa el plugin. Siempre responde 200 con el mismo formato, salvo al pasarse del límite."""
    if not _dentro_del_limite(seg.ip_real(request)):
        return JSONResponse({"error": "Demasiadas consultas, inténtalo en un minuto"}, status_code=429)
    return lic.verificar(key, app)


# ---------- administración ----------
class NuevaLicencia(BaseModel):
    userId: int
    application: str
    expiresAt: str | None = None
    notes: str | None = None


class CambiosLicencia(BaseModel):
    isActive: bool | None = None
    expiresAt: str | None = None
    notes: str | None = None


@router.get("/api/licenses")
def listar(u: dict = Depends(ADMIN)):
    return lic.listar()


@router.post("/api/licenses", dependencies=[Depends(seg.anti_csrf)])
def crear(d: NuevaLicencia, u: dict = Depends(ADMIN)):
    nueva = lic.crear(d.userId, d.application, d.expiresAt, d.notes, u["id"])
    seg.auditar(u, "licencia_crear", nueva["application"], nueva["user"]["username"])
    return nueva


@router.patch("/api/licenses/{lid}", dependencies=[Depends(seg.anti_csrf)])
def editar(lid: str, d: CambiosLicencia, u: dict = Depends(ADMIN)):
    cambios = {k: getattr(d, k) for k in d.model_fields_set}       # solo lo que vino: expiresAt en null quita el vencimiento
    if cambios.get("isActive", True) is None:
        cambios.pop("isActive")
    r = lic.editar(lid, cambios)
    if cambios:
        que = [("activó" if cambios["isActive"] else "desactivó")] if "isActive" in cambios else []
        que += [n for k, n in (("expiresAt", "vencimiento"), ("notes", "notas")) if k in cambios]
        seg.auditar(u, "licencia_editar", r["application"], r["user"]["username"] + " · " + ", ".join(que))
    return r


@router.post("/api/licenses/{lid}/regenerate", dependencies=[Depends(seg.anti_csrf)])
def regenerar(lid: str, u: dict = Depends(ADMIN)):
    r = lic.regenerar(lid)
    seg.auditar(u, "licencia_regenerar", r["application"], r["user"]["username"])
    return r


@router.delete("/api/licenses/{lid}", dependencies=[Depends(seg.anti_csrf)])
def eliminar(lid: str, u: dict = Depends(ADMIN)):
    r = lic.eliminar(lid)
    seg.auditar(u, "licencia_eliminar", r["application"], r["user"]["username"])
    return {"ok": True}
