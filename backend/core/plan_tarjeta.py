"""PPT de Tarjeta Cencosud: de una o dos generaciones (Jumbo y Metro) a las láminas de historias y posts con sus textos.

Cada dinámica confirmada de una generación se vuelve una pieza con cuatro textos: el porcentaje (o la oferta), la descripción que va
debajo del producto, el «¡Combínalos como quieras!» cuando aplica y la vigencia. La plataforma ya sabe armarlos con los datos de la
matriz: aquí quedan como punto de partida y la IA reescribe solo la descripción, con el tono que pidan.

Además de las dinámicas hay una portada de la campaña («Hasta 50%») y los textos complementarios de la pauta (texto principal,
títulos y descripciones con límite de caracteres)."""
from __future__ import annotations
import re
from collections import Counter

from .texto import norm

TIPOS = ("tarjeta", "tarjeta_portada", "tarjeta_textos")
CADENAS = ("jumbo", "metro")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
COMBINALOS = "¡Combínalos como quieras!"
LIMITES_TEXTOS = {"principal": 125, "titulo": 40, "desc": 90}   # los de la pauta del cliente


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


def es_segunda(f: dict) -> bool:
    return bool(re.search(r"\b2\s?da\b|\bsegunda\b", norm(str(f.get("descripcion_folleto") or ""))))


def _minuscula(t: str) -> str:
    return t[:1].lower() + t[1:] if t and not t[:2].isupper() else t


def descripcion_base(f: dict) -> str:
    prod = re.sub(r"\s+", " ", str(f.get("producto") or "")).strip()
    if not prod:
        return ""
    sin_en = re.sub(r"^en\s+", "", prod, flags=re.I)
    if es_segunda(f):
        return f"En la segunda unidad de {_minuscula(sin_en)}"
    if _num(f.get("tmc_dto")) or (_num(f.get("pague_tmc")) and _num(f.get("lleve_tmc"))):
        return prod if re.match(r"en\b", prod, re.I) else f"En {_minuscula(prod)}"
    return prod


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


def base_textos(datos: dict) -> dict:
    """Los textos complementarios de ejemplo, con la forma de los que ya entregan (sin IA, sirven para ver el flujo)."""
    h = datos.get("hasta")
    cad = cadenas_nombres(datos.get("cadenas", [])) or "Jumbo y Metro"
    hasta = f"hasta {h}% de descuento" if h else "descuentos"
    return {
        "principal_1": f"Disfruta de {hasta} en {cad} pagando con tu Tarjeta Cencosud. ¡Aprovecha por pocos días!",
        "principal_2": f"Compra tus favoritos con {'hasta ' + str(h) + '% OFF' if h else 'descuentos'} pagando con tu Tarjeta Cencosud en {cad}.",
        "titulo_1": f"{h}% off con Tarjeta Cencosud" if h else "Ofertas con Tarjeta Cencosud",
        "titulo_2": f"{h}% dto este fin de semana" if h else "Ofertas este fin de semana",
        "titulo_3": f"{h}% dto con tu Tarjeta Cencosud" if h else "Ahorra con tu Tarjeta Cencosud",
        "desc_1": f"Más ahorro para ti. Disfruta {hasta} con tu Tarjeta Cencosud.",
        "desc_2": f"Este finde aprovecha ofertas en {cad} pagando con tu Tarjeta Cencosud.",
        "desc_3": f"Ahorra este fin de semana en {cad} con tu Tarjeta Cencosud.",
        "desc_4": f"Ofertas imperdibles en {cad} pagando con tu Tarjeta Cencosud.",
        "desc_5": f"Ofertas de fin de semana en {cad} con tu Tarjeta Cencosud.",
    }


# ---------------------------------------------------------------------------- lo que ve la IA
def datos_ia(grupo: list[dict]) -> dict:
    """Los datos de una dinámica para el prompt, en limpio y sin campos vacíos. La IA no ve nada más."""
    f = grupo[0]
    out: dict = {"cadena": str(f.get("cadena") or "").capitalize()}
    prods = [str(f.get(k)).strip() for k in ("producto", "producto_2", "producto_3", "producto_4") if f.get(k)]
    if prods:
        out["productos_o_categorias"] = prods
    if es_segunda(f):
        out["es_segunda_unidad"] = True
    for k, rot in (("tmc_dto", "descuento_tarjeta_cencosud_pct"), ("pague_tmc", "paga"), ("lleve_tmc", "lleva")):
        if _num(f.get(k)):
            out[rot] = _num(f[k])
    if _num(f.get("pvp_tmc")):
        out["precio_con_tarjeta"] = f"${_miles(f['pvp_tmc'])}"
    if f.get("observaciones"):
        out["observaciones_de_la_matriz"] = str(f["observaciones"]).strip()
    if f.get("unidades"):
        out["unidades"] = str(f["unidades"]).strip()
    if f.get("legales"):
        out["legales_de_la_dinamica"] = str(f["legales"]).strip()
    out["texto_actual_de_la_plataforma"] = base_dinamica(f)["descripcion"]
    return out


def datos_ia_textos(grupo: list[dict]) -> dict:
    d = grupo[0]
    out = {"cadenas": cadenas_nombres(d.get("cadenas", [])) or "Jumbo y Metro", "dinamicas": d.get("n"), "vigencia": d.get("vigencia_texto", "")}
    if d.get("hasta"):
        out["descuento_maximo_con_tarjeta_pct"] = d["hasta"]
    return out
