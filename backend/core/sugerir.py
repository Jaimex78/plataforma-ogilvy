"""Qué matriz de la biblioteca corresponde a los PDF que se subieron.

Un volante no se cruza con la matriz de la octavilla de la misma semana: las dinámicas no coinciden y ninguna captura se reconoce. Para no
llegar a eso sin aviso, se compara el nombre de los PDF (y la fecha de su primera página) con el de las matrices de la cadena: la misma fecha
(«22 al 25») y las mismas palabras que distinguen una matriz de otra («Volante», «Octavilla», «Electro»...)."""
from __future__ import annotations
import re

from .texto import norm

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
# palabras que no distinguen una matriz de otra (cadenas, meses, relleno de los nombres de archivo)
RUIDO = {"matriz", "biblia", "inicial", "jumbo", "metro", "tiro", "retiro", "copia", "copy", "para", "como", "pdf", "final", "sept", "octu", "novi", "dici",
         "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre", "pagina", "page"}
_PAR = re.compile(r"(?<!\d)(\d{1,2})\s*(?:al|a|-|–|y)\s*(\d{1,2})(?!\d)")


def _pares(texto: str) -> set[tuple[int, int]]:
    return {(int(a), int(b)) for a, b in _PAR.findall(norm(texto)) if 1 <= int(a) <= 31 and 1 <= int(b) <= 31 and int(a) < int(b)}


def _palabras(texto: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", norm(texto)) if len(w) >= 4 and w not in RUIDO}


def _meses(texto: str) -> set[str]:
    n = norm(texto)
    return {m for m in MESES if m in n}


def sugerir(nombres_pdf: list[str], texto_pdf: str, candidatas: list[dict]) -> dict | None:
    """candidatas: matrices de la cadena [{id, nombre, vigencias}]. Devuelve {id, nombre, motivo} solo si una sola corresponde con claridad."""
    fuente = " ".join(nombres_pdf) + " " + (texto_pdf or "")[:600]
    pares = _pares(fuente)
    if not pares or not candidatas:
        return None
    cand = [c for c in candidatas if pares & _pares(c["nombre"] + " " + " ".join(c.get("vigencias") or []))]
    if not cand:
        return None
    pal_pdf = _palabras(fuente)
    meses_pdf = _meses(fuente)
    propias = [_palabras(c["nombre"]) for c in cand]
    comunes = set.intersection(*propias) if len(cand) > 1 else set()
    puntos = []
    for c, pal in zip(cand, propias):
        distintivas = pal - comunes
        s = 3 + 2 * len(distintivas & pal_pdf) - len(distintivas - pal_pdf) + (1 if meses_pdf & _meses(c["nombre"]) else 0)
        puntos.append((s, c, sorted(distintivas & pal_pdf)))
    puntos.sort(key=lambda x: -x[0])
    mejor = puntos[0]
    segundo = puntos[1][0] if len(puntos) > 1 else -99
    if mejor[0] < 5 or mejor[0] - segundo < 2:
        return None
    par = sorted(pares & _pares(mejor[1]["nombre"] + " " + " ".join(mejor[1].get("vigencias") or [])))[0]
    claves = ", ".join(f"«{p.capitalize()}»" for p in mejor[2])
    return {"id": mejor[1]["id"], "nombre": mejor[1]["nombre"], "motivo": f"{claves + ' y ' if claves else ''}del {par[0]} al {par[1]}"}
