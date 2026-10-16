"""PPT de Tarjeta Cencosud: de una o dos generaciones (Jumbo y Metro) a las láminas de historias y posts con sus textos.

Aquí no se redacta nada ni se usa IA. Cada dinámica confirmada de una generación se vuelve una pieza con cuatro textos que salen de la matriz:
el porcentaje (o la oferta, de las columnas de descuento), la descripción que va debajo del producto (la columna «producto», tal cual: es el
mismo texto que trae la captura), el «¡Combínalos como quieras!» cuando aplica y la vigencia. Además va una portada de la campaña («Hasta 50%»)
con el descuento más alto y la vigencia más repetida. La persona puede editar cualquier texto a mano."""
from __future__ import annotations
import re
from collections import Counter

from .texto import norm

TIPOS = ("tarjeta", "tarjeta_portada")
CADENAS = ("jumbo", "metro")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
COMBINALOS = "¡Combínalos como quieras!"


def _num(v):
    try:
        x = float(v)
        return int(x) if x == int(x) else x
    except (TypeError, ValueError):
        return None


def _miles(v) -> str:
    return f"{int(round(float(v))):,}".replace(",", ".")


def anio_de(fila: dict) -> int:
    """El año de la dinámica: de su nomenclatura (…-260831-009 es 2026) o, si no la trae, el del día."""
    m = re.search(r"-(\d{2})\d{4}-", str(fila.get("nomenclatura") or ""))
    if m:
        return 2000 + int(m.group(1))
    import time
    return time.localtime().tm_year


# ---------------------------------------------------------------------------- vigencia
_RANGO = re.compile(r"(\d{1,2})\s*(al|a|y|-)\s*(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]+)(?:\s+(?:de\s+)?(\d{4}))?", re.I)
_UNO = re.compile(r"(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]+)(?:\s+(?:de\s+)?(\d{4}))?", re.I)


def partir_vigencia(v, anio: int | None = None) -> dict | None:
    """'18 AL 20 SEPTIEMBRE' -> {dias: [18, 20], union: 'al', mes: 'septiembre', anio: 2026}. None si no la entiendo."""
    t = norm(str(v or "")).strip()
    if not t or t == "none":
        return None
    m = _RANGO.search(t)
    if m and m.group(4) in MESES:
        union = "y" if m.group(2) == "y" else "al"
        return {"dias": [int(m.group(1)), int(m.group(3))], "union": union, "mes": m.group(4), "anio": int(m.group(5)) if m.group(5) else anio}
    m = _UNO.search(t)
    if m and m.group(2) in MESES:
        return {"dias": [int(m.group(1))], "union": "", "mes": m.group(2), "anio": int(m.group(3)) if m.group(3) else anio}
    return None


def _texto_de(p: dict) -> str:
    fin = f" de {p['mes']}" + (f" {p['anio']}" if p["anio"] else "")
    d = p["dias"]
    if len(d) == 2 and p["union"] == "al":
        return f"Válido del {d[0]} al {d[1]}{fin}"
    if len(d) == 2:
        return f"Válido el {d[0]} y {d[1]}{fin}"
    return f"Válido el {d[0]}{fin}"


def vigencia_texto(v, anio: int | None = None) -> str:
    """Como lo escribe la pieza: «Válido del 18 al 20 de septiembre 2026», «Válido el 19 de septiembre 2026»."""
    p = partir_vigencia(v, anio)
    if not p:
        t = str(v or "").strip()
        return f"Válido {t.lower()}" if t and t.lower() != "none" else ""
    return _texto_de(p)


def vigencia_comun(filas: list[dict]) -> dict | None:
    """La vigencia que más se repite entre las dinámicas, de preferencia la que es un rango (18 al 20)."""
    ps = [(partir_vigencia(f.get("vigencia"), anio_de(f))) for f in filas]
    ps = [p for p in ps if p]
    if not ps:
        return None
    rangos = [p for p in ps if len(p["dias"]) == 2 and p["union"] == "al"] or ps
    clave = Counter((tuple(p["dias"]), p["union"], p["mes"], p["anio"]) for p in rangos).most_common(1)[0][0]
    return next(p for p in rangos if (tuple(p["dias"]), p["union"], p["mes"], p["anio"]) == clave)


def titulo_portada(filas: list[dict]) -> tuple[str, str]:
    """Las dos líneas de la portada: «OFERTAS FDS 18 AL 20» y «SEPTIEMBRE»."""
    p = vigencia_comun(filas)
    if not p:
        return "OFERTAS FDS", ""
    d = p["dias"]
    linea = f"OFERTAS FDS {d[0]} AL {d[1]}" if len(d) == 2 and p["union"] == "al" else f"OFERTAS FDS {d[0]} Y {d[1]}" if len(d) == 2 else f"OFERTAS {d[0]}"
    return linea, p["mes"].upper()


# ---------------------------------------------------------------------------- textos base de una dinámica
def porcentaje_de(f: dict) -> str:
    pct, pg, ll = _num(f.get("tmc_dto")), _num(f.get("pague_tmc")), _num(f.get("lleve_tmc"))
    if pg and ll:
        return f"PAGA {pg} LLEVA {ll}"
    if pct:
        return f"{pct}%"
    for k in ("pvp_tmc", "pvp_folleto"):
        if _num(f.get(k)):
            return f"${_miles(f[k])}"
    return ""


def descripcion_base(f: dict) -> str:
    """La descripción de la pieza es la columna «producto» de la matriz, tal cual: es el mismo texto que trae la captura de la oferta."""
    return re.sub(r"\s+", " ", str(f.get("producto") or "")).strip()


def combinalos_de(f: dict) -> str:
    if re.search(r"combin", norm(str(f.get("observaciones") or ""))) or (_num(f.get("pague_tmc")) and _num(f.get("lleve_tmc"))):
        return COMBINALOS
    return ""


def base_dinamica(f: dict) -> dict:
    return {"porcentaje": porcentaje_de(f), "descripcion": descripcion_base(f), "combinalos": combinalos_de(f),
            "vigencia": vigencia_texto(f.get("vigencia"), anio_de(f))}


def maximo_descuento(filas: list[dict]) -> int | None:
    xs = [_num(f.get("tmc_dto")) for f in filas]
    xs = [int(x) for x in xs if x]
    return max(xs) if xs else None


def base_portada(filas: list[dict]) -> dict:
    h = maximo_descuento(filas)
    p = vigencia_comun(filas)
    return {"hasta": f"Hasta {h}%" if h else "", "vigencia": _texto_de(p) if p else ""}


def cadenas_nombres(cadenas) -> str:
    n = [c.capitalize() for c in CADENAS if c in set(cadenas)]
    return " y ".join(n)
