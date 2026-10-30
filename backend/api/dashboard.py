"""Dashboard de administración: cómo usa la plataforma el equipo, leído de la actividad que ya se registra (tabla auditoria).

Solo cuenta lo que hace el equipo. Lo que hace la administración (crear usuarios, configurar, respaldar, probar) no entra,
ni tampoco los intentos de ingreso fallidos o las solicitudes de acceso, que no tienen persona detrás."""
from __future__ import annotations
import time

from fastapi import APIRouter, Depends

from .. import clientes
from ..auth import seguridad as seg
from ..db.conexion import db

router = APIRouter()
ADMIN = seg.requiere_rol()

TZ = -5 * 3600                      # Bogotá no cambia de hora: los días se cuentan a la hora de quien usa la plataforma
DIAS_VALIDOS = (1, 7, 30, 90)
MAX_RECIENTE = 150

AREAS_FIJAS = {"campanas": "Campañas de Tarjeta", "creativo": "Equipo Creativo", "matrices": "Matrices aprobadas", "cuadro": "Cuadro de materiales · Puntos",
               "descargas": "Descargas"}
_CAMPANAS = {"iniciar_campana", "iniciar_generacion", "subir_capturas", "subir_zip", "elegir_matriz", "generar", "verificar_dinamica",
             "generar_excel", "plan_tarjeta_crear"}


def area_de(accion: str, objeto: str = "", planes: dict | None = None) -> str | None:
    """A qué parte de la plataforma pertenece una acción; None si no es trabajo (ingresar, cambiar la contraseña...).
    El plan de medios es de Jumbo y de Metro (cada uno es su propia área); la PPT de ofertas de Tarjeta se cuenta con las campañas de Tarjeta."""
    if accion == "descargar":
        return "descargas"
    if accion in _CAMPANAS or accion.startswith("enlace_json"):
        return "campanas"
    if accion.startswith("creativo_"):
        return "creativo"
    if accion.startswith("cuadro_"):
        return "cuadro"
    if accion.startswith("biblioteca_"):
        return "matrices"
    if accion.startswith("plan_"):
        cli = (planes or {}).get((objeto or "").split("/")[0])
        return "campanas" if cli == "tarjeta" else f"plan_{cli}" if cli else "plan"
    return None


def _dia(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts + TZ))


def _inicio_de_hoy(ahora: float) -> float:
    """Epoch de las 00:00 de hoy en Bogotá."""
    return (int(ahora + TZ) // 86400) * 86400 - TZ


def _kpis(filas: list) -> dict:
    return {"personas": len({f["usuario_id"] for f in filas}),
            "ingresos": sum(1 for f in filas if f["accion"] == "login"),
            "campanas": sum(1 for f in filas if f["accion"] in ("iniciar_campana", "iniciar_generacion")),
            "planes": sum(1 for f in filas if f["accion"] == "plan_subir"),
            "descargas": sum(1 for f in filas if f["accion"] == "descargar")}


@router.get("/api/dashboard")
def dashboard(dias: int = 30, u: dict = Depends(ADMIN)):
    dias = dias if dias in DIAS_VALIDOS else 30
    ahora = time.time()
    hoy0 = _inicio_de_hoy(ahora)
    desde = hoy0 - (dias - 1) * 86400
    ant_desde = desde - dias * 86400

    with db() as c:
        gente = [dict(r) for r in c.execute(
            "SELECT id, usuario, nombre, cargo, rol, acceso, ultimo_ingreso FROM usuario WHERE activo=1 AND rol!='admin' ORDER BY nombre")]
        # Solo personas del equipo: sin la administración y sin eventos sin persona (ingresos fallidos, solicitudes de acceso)
        todas = [dict(r) for r in c.execute(
            """SELECT a.id, a.ts, a.usuario_id, a.usuario, a.accion, a.objeto, a.detalle, u.nombre
               FROM auditoria a LEFT JOIN usuario u ON u.id=a.usuario_id
               WHERE a.usuario_id IS NOT NULL AND COALESCE(u.rol,'')!='admin' AND a.ts>=?
               ORDER BY a.ts DESC LIMIT 200000""", (ant_desde,))]
        nombres_cli = {k["slug"]: k["nombre"] for k in clientes.listar(solo_activos=False)}
        con_plan = [k for k in clientes.listar() if "plan_medios" in k["modulos"]]
        planes = {str(r["id"]): r["cliente"] for r in c.execute("SELECT id, cliente FROM plan")}
    nombres_area = {"campanas": AREAS_FIJAS["campanas"], **{f"plan_{k['slug']}": f"{clientes.nombre_modulo(k['slug'], 'plan_medios')} · {k['nombre']}" for k in con_plan},
                    "creativo": AREAS_FIJAS["creativo"], "matrices": AREAS_FIJAS["matrices"], "cuadro": AREAS_FIJAS["cuadro"], "descargas": AREAS_FIJAS["descargas"]}
    area = lambda f: area_de(f["accion"], f["objeto"], planes)

    def nombre_area(a: str) -> str:
        return nombres_area.get(a) or (f"{clientes.nombre_modulo(a[5:], 'plan_medios')} · " + nombres_cli.get(a[5:], a[5:]) if a.startswith("plan_") else "Plan de medios")

    filas = [f for f in todas if f["ts"] >= desde]
    previas = [f for f in todas if f["ts"] < desde]

    # --- por día (todos los días del período, aunque no haya actividad)
    por_dia = {}
    for i in range(dias):
        d = _dia(desde + i * 86400 + 43200)
        por_dia[d] = {"dia": d, "acciones": 0, "ingresos": 0, "gente": set()}
    for f in filas:
        d = por_dia.get(_dia(f["ts"]))
        if not d:
            continue
        d["gente"].add(f["usuario_id"])
        if f["accion"] == "login":
            d["ingresos"] += 1
        if area(f):
            d["acciones"] += 1
    serie = [{"dia": d["dia"], "acciones": d["acciones"], "ingresos": d["ingresos"], "personas": len(d["gente"])} for d in por_dia.values()]

    # --- por área
    areas = {k: {"area": k, "nombre": n, "acciones": 0, "gente": set()} for k, n in nombres_area.items()}
    for f in filas:
        a = area(f)
        if a:
            areas.setdefault(a, {"area": a, "nombre": nombre_area(a), "acciones": 0, "gente": set()})
            areas[a]["acciones"] += 1
            areas[a]["gente"].add(f["usuario_id"])
    por_area = sorted(({"area": a["area"], "nombre": a["nombre"], "acciones": a["acciones"], "personas": len(a["gente"])} for a in areas.values()),
                      key=lambda a: -a["acciones"])

    # --- por persona (incluye a quien todavía no ha entrado)
    por_p: dict[int, dict] = {}
    for f in filas:
        p = por_p.setdefault(f["usuario_id"], {"ingresos": 0, "acciones": 0, "areas": {}, "ultima": None})
        if f["accion"] == "login":
            p["ingresos"] += 1
        a = area(f)
        if a:
            p["acciones"] += 1
            p["areas"][a] = p["areas"].get(a, 0) + 1
        if p["ultima"] is None and a:                        # las filas vienen de la más nueva a la más vieja; ingresar no cuenta como trabajo
            p["ultima"] = {"ts": f["ts"], "accion": f["accion"], "detalle": f["detalle"] or f["objeto"] or ""}
    ultima_vez: dict[int, float] = {}
    for f in todas:                                          # última actividad vista en la ventana (por si no hay ultimo_ingreso)
        ultima_vez.setdefault(f["usuario_id"], f["ts"])
    personas = []
    for g in gente:
        ac = clientes.acceso_de(g["rol"], g["acceso"])
        p = por_p.get(g["id"], {"ingresos": 0, "acciones": 0, "areas": {}, "ultima": None})
        visto = max(filter(None, [g["ultimo_ingreso"], ultima_vez.get(g["id"])]), default=None)
        if not g["ultimo_ingreso"] and not visto:
            estado = "nunca"
        elif visto >= hoy0:
            estado = "hoy"
        elif visto >= hoy0 - 6 * 86400:
            estado = "semana"
        else:
            estado = "antes"
        personas.append({"id": g["id"], "usuario": g["usuario"], "nombre": g["nombre"], "cargo": g["cargo"] or "",
                         "accesos": [nombres_cli.get(s, s) for s in ac], "visto": visto, "estado": estado,
                         "ingresos": p["ingresos"], "acciones": p["acciones"], "areas": p["areas"], "ultima": p["ultima"]})
    orden_estado = {"hoy": 0, "semana": 1, "antes": 2, "nunca": 3}
    personas.sort(key=lambda p: (p["estado"] == "nunca", -p["acciones"], orden_estado[p["estado"]], p["nombre"].lower()))

    reciente = [{"ts": f["ts"], "usuario": f["usuario"], "nombre": f["nombre"] or f["usuario"], "usuario_id": f["usuario_id"], "accion": f["accion"],
                 "area": area(f), "detalle": f["detalle"] or f["objeto"] or ""}
                for f in filas if area(f)][:MAX_RECIENTE]          # solo trabajo: ingresar o cambiar la contraseña no cuenta

    subidos = [planes.get((f["objeto"] or "").split("/")[0]) for f in filas if f["accion"] == "plan_subir"]
    planes_cliente = [{"slug": k["slug"], "nombre": k["nombre"], "n": sum(1 for x in subidos if x == k["slug"])} for k in con_plan]
    return {"dias": dias, "desde": desde, "ahora": ahora, "planes_cliente": planes_cliente,
            "equipo": {"con_acceso": len(gente), "activos": len({f["usuario_id"] for f in filas}),
                       "hoy": sum(1 for p in personas if p["estado"] == "hoy"), "nunca": sum(1 for p in personas if p["estado"] == "nunca")},
            "kpis": _kpis(filas), "anterior": _kpis(previas), "serie": serie, "areas": por_area, "personas": personas, "reciente": reciente}
