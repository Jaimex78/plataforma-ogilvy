"""Cruce de una captura con las filas de la matriz. Determinista y explicable."""
from __future__ import annotations
import re
from .texto import tokens, porcentajes, numeros, cobertura, norm

PESOS = {"pagina": 0.20, "texto": 0.40, "porcentaje": 0.32, "cantidad": 0.08}
COLS_DTO = ("omp_dto", "tmc_dto", "puntos_dto")
COLS_PAGUE = ("pague_omp", "pague_tmc", "pague_puntos")
COLS_LLEVE = ("lleve_omp", "lleve_tmc", "lleve_puntos")


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def descuentos_fila(fila: dict) -> set:
    return {n for n in (_num(fila.get(c)) for c in COLS_DTO) if n}


def dinamica_fila(fila: dict) -> set:
    """Marcas de la dinámica de la fila: descuentos ('d30') y pague/lleve ('p2', 'l3')."""
    out = {f"d{n}" for n in descuentos_fila(fila)}
    out |= {f"p{n}" for n in (_num(fila.get(c)) for c in COLS_PAGUE) if n}
    out |= {f"l{n}" for n in (_num(fila.get(c)) for c in COLS_LLEVE) if n}
    return out


def dinamica_texto(lectura: dict) -> set:
    """Las mismas marcas, vistas en el texto leído de la captura (tolera errores de OCR)."""
    t = norm(lectura["texto"])
    out = {f"d{n}" for n in lectura["porcentajes"] | lectura["numeros"]}
    out |= {f"p{n}" for n in re.findall(r"pa[gq]a\w*\s*(\d)", t)}
    out |= {f"l{n}" for n in re.findall(r"lle[vy]a\w*\s*(\d)", t)}
    return {x if not x[1:].isdigit() else x for x in out}


def cantidad_fila(fila: dict) -> str:
    m = re.search(r"([\d.]+)", str(fila.get("unidades") or ""))
    return m.group(1) if m else ""


def puntuar(fila: dict, lectura: dict, pagina: int | None) -> tuple[float, list[str], dict]:
    """lectura = {texto: str, porcentajes: set, numeros: set}. Devuelve (puntaje, motivos, parciales)."""
    motivos = []
    nombre = f"{fila.get('producto') or ''} {fila.get('producto_2') or ''}"
    tok_fila = tokens(nombre)
    tok_txt = tokens(lectura["texto"])

    # 1. Página
    p_pag = 1.0 if (pagina is not None and _num(fila.get("pagina")) == pagina) else 0.0
    if p_pag:
        motivos.append(f"misma página ({pagina})")

    # 2. Texto: cuánto del nombre de la fila aparece en la captura y viceversa
    cob = cobertura(tok_fila, tok_txt)
    inv = cobertura(tok_txt, tok_fila)
    p_txt = 0.7 * cob + 0.3 * inv
    comunes = sorted(tok_fila & tok_txt)
    if comunes:
        motivos.append("coincide: " + ", ".join(comunes[:5]))

    # 3. Dinámica: descuentos y pague/lleve
    dto = dinamica_fila(fila)
    vistos = dinamica_texto(lectura)
    if dto:
        p_pct = len(dto & vistos) / len(dto)
        hit = dto & vistos
        d = sorted(int(x[1:]) for x in hit if x[0] == "d")
        if d:
            motivos.append("descuentos " + " y ".join(f"{n}%" for n in d))
        pl = sorted((x for x in hit if x[0] in "pl"))
        if pl:
            motivos.append("paga/lleva " + " ".join(f"{'paga' if x[0]=='p' else 'lleva'} {x[1:]}" for x in pl))
    else:
        p_pct = 0.0

    # 4. Cantidad
    cant = cantidad_fila(fila)
    p_can = 1.0 if cant and cant in norm(lectura["texto"]).replace(",", ".") else 0.0
    if p_can:
        motivos.append(f"cantidad {cant}")

    total = (PESOS["pagina"] * p_pag + PESOS["texto"] * p_txt +
             PESOS["porcentaje"] * p_pct + PESOS["cantidad"] * p_can)
    # Una fila sin descuentos (producto suelto) no es una dinámica: se penaliza levemente
    if not dto:
        total *= 0.85
    return round(total, 3), motivos, {"pagina": p_pag, "texto": round(p_txt, 2), "porcentaje": round(p_pct, 2), "cantidad": p_can}


def candidatas(filas: list[dict], lectura: dict, pagina: int | None, n: int = 3) -> list[dict]:
    res = []
    for f in filas:
        pt, mot, parc = puntuar(f, lectura, pagina)
        res.append({"nomenclatura": f["nomenclatura"], "puntaje": pt, "motivos": mot, "parciales": parc})
    res.sort(key=lambda r: -r["puntaje"])
    return res[:n]


def confianza(cands: list[dict], umbral: float = 0.70, margen_min: float = 0.12) -> str:
    if not cands:
        return "sin_cruce"
    top = cands[0]["puntaje"]
    margen = top - (cands[1]["puntaje"] if len(cands) > 1 else 0)
    if top >= umbral and margen >= margen_min:
        return "alta"
    if top >= 0.45:
        return "media"
    return "baja"


def lectura_de(texto_ocr: str, texto_pdf: str) -> dict:
    texto = f"{texto_ocr} {texto_pdf}".strip()
    return {"texto": texto, "porcentajes": porcentajes(texto), "numeros": numeros(texto)}
