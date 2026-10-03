"""Utilidades de texto: normalización y similitud, sin dependencias externas."""
import re
import unicodedata

STOP = set("""
las los del por con para una que dto omp tmc puntos pagando tarjeta cencosud
unidades unidad kilogramos kg und segunda combinalos como quieras valido
septiembre octubre noviembre diciembre enero febrero marzo abril mayo junio julio agosto
sus mas muy sin sobre entre desde hasta cada todo toda todos todas este esta estos estas
""".split())


def quitar_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def norm(s) -> str:
    return quitar_tildes(s or "").lower().replace("\xa0", " ")


def tokens(s, minimo=3) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", norm(s)) if len(t) >= minimo and t not in STOP}


def porcentajes(s) -> set:
    """Números que acompañan un % en el texto, p. ej. '30% o 40%' -> {30, 40}."""
    out = set()
    for m in re.finditer(r"(\d{1,2})\s*%", norm(s)):
        out.add(int(m.group(1)))
    return out


def numeros(s) -> set:
    """Enteros sueltos de 2 dígitos (el OCR a veces separa '30' de '%')."""
    return {int(x) for x in re.findall(r"\b(\d{2})\b", norm(s))}


def cobertura(a: set, b: set) -> float:
    """Fracción de a que aparece en b."""
    return len(a & b) / len(a) if a else 0.0
