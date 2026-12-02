"""Wireframes del cuadro de materiales de Easy: bocetos en grises con la estructura de las piezas finales del equipo
(«EASY I CM BLACK NOV»), los copys puestos donde van y los elementos fijos de la marca (el logo de Easy) en color.

La pieza de producto de Easy es siempre la misma estructura, acomodada a cada proporción:
  logo de la campaña arriba · franja con la frase de la campaña · foto del producto sobre su base · nombre y SKU ·
  caja del precio (ANTES tachado / AHORA, y arriba el precio pagando con Tarjeta Cencosud si lo hay) ·
  «COMPRA EN TIENDA O EN easy.com.co» · vigencia y legales al pie.
La pieza general (sin producto) lleva el bodegón de productos y el sello «HASTA 50% DTO.» del llamado general.
Los videos van en tres escenas (apertura, oferta, cierre) en su proporción, con las zonas seguras de los verticales.
Los productos y precios salen de la hoja LLAMADOS del Excel, tal cual; los textos, del copy de la pieza."""
from __future__ import annotations
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from .. import config
from . import plan_cm as CM
from .plan_wire import C, Lienzo, S
from .texto import norm

LOGO = Path(__file__).resolve().parent.parent / "assets" / "easy_cm" / "logo.png"
ANCHO = 960
M = 28                 # margen de la hoja
ROJO = "#E30613"
CTA = "COMPRA EN TIENDA O EN easy.com.co"
FONDO_PIEZA = "#DADDE2"


def _foto(L: Lienzo, x, y, w, h, rotulo: str):
    """La foto (con sus diagonales); el rótulo solo si cabe en el ancho."""
    L.foto(x, y, w, h, rotulo if L.ancho_texto(rotulo, 11, 700) + 24 < w and h > 30 else "", fill=C["caja"])


@lru_cache(maxsize=8)
def _logo(lado: int) -> Image.Image:
    return Image.open(LOGO).convert("RGBA").resize((lado, lado), Image.LANCZOS)


def _pegar_logo(L: Lienzo, cx, cy, d):
    """El logo de Easy en color: es un elemento fijo de la marca."""
    if L.seco or d < 6 or not LOGO.exists():
        return
    lado = int(d * S)
    L.im.paste(_logo(lado), (int((cx - d / 2) * S), int((cy - d / 2) * S)), _logo(lado))


def _px(L: Lienzo, t: str, ancho, alto, maximo, minimo=7, peso=700, mayus=False) -> float:
    """El tamaño de letra más grande con el que el texto cabe en la caja."""
    t = (t or "").upper() if mayus else (t or "")
    px = maximo
    while px > minimo and L.alto_texto(t, px, peso, ancho) > alto:
        px -= 1
    return px


def _caja_texto(L: Lienzo, x, y, w, h, t, maximo, minimo=7, peso=700, fill=C["texto"], mayus=False, align="center"):
    if not (t or "").strip():
        return
    px = _px(L, t, w, h, maximo, minimo, peso, mayus)
    alto = L.alto_texto(t.upper() if mayus else t, px, peso, w)
    L.texto(x, y + max(0, (h - alto) / 2), t, px, peso, fill, ancho=w, align=align, mayus=mayus)


# ---------------------------------------------------------------------------- datos de la pieza
def _productos(fila: dict) -> list[dict]:
    return ((fila.get("llamados") or {}).get("productos") or [])


def _sello(fila: dict) -> str:
    """«HASTA 50% DTO.» si el llamado general lo dice."""
    m = re.search(r"hasta\s*(\d{1,2})\s*%", norm((fila.get("llamados") or {}).get("general", "")))
    return f"HASTA {m.group(1)}% DTO." if m else ""


def _campana(fila: dict, opciones: dict) -> str:
    """El nombre del logo de la campaña: «Black Easy» → «BLACK» (el logo de Easy va aparte, en color)."""
    c = (opciones.get("campana") or fila.get("campana") or "").strip()
    return re.sub(r"\s+", " ", re.sub(r"(?i)\beasy\b", "", c)).strip().upper()


def _vigencia(copy: dict, opciones: dict) -> str:
    for v in list(copy.values()) + [opciones.get("instrucciones") or ""]:
        m = re.search(r"((?:v[aá]lido|vigencia|vigente)[^.\n]{4,90})", v or "", re.I)
        if m:
            return m.group(1).strip().rstrip(".") + "."
    return "Vigencia y legales"


# ---------------------------------------------------------------------------- piezas
def _logo_campana(L: Lienzo, x, y, w, h, nombre: str):
    """El logo de la campaña: su nombre (en gris, es arte de la campaña) sobre el logo de Easy (en color)."""
    if nombre:
        L.rect(x, y, w, h * 0.5, line=C["linea"], r=6)
        _caja_texto(L, x + 4, y, w - 8, h * 0.5, nombre, 40, 8, 800, C["oscuro"])
        _pegar_logo(L, x + w / 2, y + h * 0.5 + h * 0.25, h * 0.48)
    else:
        _pegar_logo(L, x + w / 2, y + h / 2, min(w, h))


def _franja(L: Lienzo, x, y, w, h, t: str):
    L.rect(x, y, w, h, fill=C["claro"], line=C["oscuro"], r=h / 2, ancho=1.2)
    _caja_texto(L, x + h * 0.4, y + 1, w - h * 0.8, h - 2, t or "Frase de la campaña", 14, 5, 700, C["texto"], mayus=True)


def _precio(L: Lienzo, x, y, w, h, p: dict):
    """La caja del precio como la arma el equipo: con Tarjeta Cencosud arriba si lo hay; si no, ANTES tachado y AHORA."""
    L.rect(x, y, w, h, fill=C["blanco"], line=C["oscuro"], r=8, ancho=1.5)
    filas = []
    if p.get("ahora_tcm"):
        filas = [(CM.pesos(p["ahora_tcm"]), "Pagando con Tarjeta Cencosud", False), (CM.pesos(p.get("ahora_omp")), "AHORA", False),
                 (f"ANTES: {CM.pesos(p['antes'])}" if p.get("antes") else "", "", True)]
    else:
        filas = [(CM.pesos(p.get("antes")), "ANTES", True), (CM.pesos(p.get("ahora_omp")), "AHORA", False)]
    filas = [f for f in filas if f[0]]
    alto = h / max(len(filas), 1)
    for i, (valor, rotulo, tachado) in enumerate(filas):
        yy = y + i * alto
        if i:
            L.linea(x + 6, yy, x + w - 6, yy, C["linea"], 1)
        arriba = rotulo in ("ANTES", "AHORA")                    # el rótulo va encima del valor
        abajo = rotulo == "Pagando con Tarjeta Cencosud"         # el sello de la tarjeta va debajo
        px_r = max(5, min(alto * 0.2, 11))
        espacio = alto * 0.86 - (px_r * 1.3 if arriba or abajo else 0)
        px = min(_px(L, valor, w - 12, espacio, espacio * 0.78, 5, 800), (w - 12) / max(len(valor) * 0.62, 1))
        bloque = px * 1.2 + (px_r * 1.3 if arriba or abajo else 0)
        vy = yy + (alto - bloque) / 2
        if arriba:
            L.texto(x, vy, rotulo, px_r, 700, C["suave"], ancho=w, align="center")
            vy += px_r * 1.3
        L.texto(x + 6, vy, valor, px, 800 if not tachado else 600, C["texto"], ancho=w - 12, align="center", tachado=tachado)
        if abajo:
            sw = min(w * 0.86, L.ancho_texto(rotulo, px_r, 600) + 10)
            L.rect(x + (w - sw) / 2, vy + px * 1.2, sw, px_r * 1.3, fill=C["caja"], r=3)
            L.texto(x + (w - sw) / 2, vy + px * 1.2 + px_r * 0.12, rotulo, px_r, 600, C["oscuro"], ancho=sw, align="center")


def _producto(L: Lienzo, x, y, w, nombre_h, p: dict):
    nombre = (p.get("nombre") or "").upper()
    px = _px(L, nombre, w, nombre_h * 0.7, nombre_h * 0.32, 6, 800)
    L.texto(x, y, nombre, px, 800, C["texto"], ancho=w, align="center", max_lineas=2)
    L.texto(x, y + min(L.alto_texto(nombre, px, 800, w, max_lineas=2), nombre_h * 0.7) + 1, p.get("sku") or "", max(6, px * 0.85), 500, C["suave"], ancho=w, align="center")


def pieza(L: Lienzo, x, y, w, h, fila: dict, copy: dict, opciones: dict, p: dict | None = None, etiqueta: str = ""):
    """Una pieza fija de Easy en la proporción del marco (w x h): de producto si hay `p`, general si no."""
    L.rect(x, y, w, h, fill=FONDO_PIEZA, line=C["linea"])
    horizontal, vertical = w / h > 1.3, h / w > 1.15
    nombre = _campana(fila, opciones)
    franja = copy.get("i_titular") or copy.get("v1") or ""
    vig = _vigencia(copy, opciones)
    sello = _sello(fila)
    if horizontal:
        _logo_campana(L, x + w * 0.05, y + h * 0.06, w * 0.36, h * 0.36, nombre)
        _franja(L, x + w * 0.04, y + h * 0.46, w * 0.4, h * 0.09, franja)
        _foto(L, x + w * 0.05, y + h * 0.6, w * 0.38, h * 0.34, "FOTO DEL PRODUCTO" if p else "BODEGÓN")
        cx, cw = x + w * 0.56, w * 0.38
        if p:
            _producto(L, cx, y + h * 0.06, cw, h * 0.2, p)
            _precio(L, cx + cw * 0.1, y + h * 0.3, cw * 0.8, h * 0.42, p)
        elif sello:
            L.rect(cx + cw * 0.15, y + h * 0.25, cw * 0.7, h * 0.3, fill=C["blanco"], line=C["oscuro"], r=8, ancho=1.5)
            _caja_texto(L, cx + cw * 0.15, y + h * 0.25, cw * 0.7, h * 0.3, sello, 30, 7, 800)
        _caja_texto(L, cx, y + h * 0.75, cw, h * 0.11, CTA, 14, 5, 700, C["oscuro"], mayus=False)
        L.texto(x + w * 0.5, y + h * 0.9, vig, max(5, h * 0.035), 500, C["suave"], ancho=w * 0.46, align="right", max_lineas=1)
    elif vertical:
        _logo_campana(L, x + w * 0.2, y + h * 0.03, w * 0.6, h * 0.17, nombre)
        _franja(L, x + w * 0.1, y + h * 0.215, w * 0.8, h * 0.045, franja)
        _foto(L, x + w * 0.12, y + h * 0.28, w * 0.76, h * (0.34 if p else 0.42), "FOTO DEL PRODUCTO" if p else "BODEGÓN")
        if p:
            _producto(L, x + w * 0.1, y + h * 0.635, w * 0.8, h * 0.07, p)
            _precio(L, x + w * 0.27, y + h * 0.71, w * 0.46, h * 0.16, p)
        elif sello:
            L.rect(x + w * 0.3, y + h * 0.72, w * 0.4, h * 0.12, fill=C["blanco"], line=C["oscuro"], r=8, ancho=1.5)
            _caja_texto(L, x + w * 0.3, y + h * 0.72, w * 0.4, h * 0.12, sello, 30, 7, 800)
        _caja_texto(L, x + w * 0.05, y + h * 0.885, w * 0.9, h * 0.045, CTA, 14, 5, 700, C["oscuro"])
        L.texto(x, y + h * 0.95, vig, max(5, h * 0.018), 500, C["suave"], ancho=w, align="center", max_lineas=1)
    else:
        _logo_campana(L, x + w * 0.24, y + h * 0.03, w * 0.52, h * 0.24, nombre)
        _franja(L, x + w * 0.14, y + h * 0.29, w * 0.72, h * 0.065, franja)
        if p:
            _foto(L, x + w * 0.04, y + h * 0.4, w * 0.5, h * 0.52, "FOTO DEL PRODUCTO")
            _producto(L, x + w * 0.58, y + h * 0.4, w * 0.38, h * 0.13, p)
            _precio(L, x + w * 0.6, y + h * 0.55, w * 0.34, h * 0.26, p)
            _caja_texto(L, x + w * 0.56, y + h * 0.82, w * 0.4, h * 0.08, CTA, 12, 5, 700, C["oscuro"])
        else:
            _foto(L, x + w * 0.1, y + h * 0.39, w * 0.8, h * 0.36, "BODEGÓN DE PRODUCTOS")
            if sello:
                L.rect(x + w * 0.36, y + h * 0.66, w * 0.28, h * 0.14, fill=C["blanco"], line=C["oscuro"], r=8, ancho=1.5)
                _caja_texto(L, x + w * 0.36, y + h * 0.66, w * 0.28, h * 0.14, sello, 26, 6, 800)
            _caja_texto(L, x + w * 0.1, y + h * 0.82, w * 0.8, h * 0.07, CTA, 14, 5, 700, C["oscuro"])
        L.texto(x, y + h * 0.935, vig, max(5, h * 0.026), 500, C["suave"], ancho=w, align="center", max_lineas=1)
    if etiqueta:
        L.texto(x, y + h + 5, etiqueta, 10, 700, C["suave"], ancho=w, align="center")


def _zonas_seguras(L: Lienzo, x, y, w, h, plataforma: str):
    """En los verticales la interfaz tapa arriba y abajo: TikTok ~10 % y ~20 %, Meta ~14 % y ~14 %."""
    arriba, abajo = (0.10, 0.20) if "tiktok" in norm(plataforma) else (0.14, 0.14)
    for yy, hh in ((y, h * arriba), (y + h * (1 - abajo), h * abajo)):
        for k in range(0, int(w + hh), 8):            # rayado en diagonal, recortado al ancho de la escena
            x1, y1, x2, y2 = x + k - hh, yy + hh, x + k, yy
            if x1 < x:
                y1, x1 = y1 - (x - x1), x
            if x2 > x + w:
                y2, x2 = y2 + (x2 - x - w), x + w
            if x1 <= x2:
                L.linea(x1, y1, x2, y2, "#C3C7CE", 0.8)
    L.texto(x + 4, y + h * arriba - 13, "zona segura", 8, 600, C["suave"])


def escena(L: Lienzo, x, y, w, h, n: int, fila: dict, copy: dict, opciones: dict, tipo: str):
    """Una escena del video: 1 apertura (logo de la campaña y el gancho), 2 la oferta (producto o bodegón con el sello), 3 el cierre."""
    clave = ("s" if tipo == "cm_spot" else "v") + str(n)
    texto = copy.get(clave, "")
    nombre = _campana(fila, opciones)
    vertical = h / w > 1.15
    L.rect(x, y, w, h, fill=FONDO_PIEZA, line=C["linea"])
    prods = _productos(fila)
    consideracion = "consider" in norm(fila.get("objetivo", ""))
    if n == 1:
        L.foto(x, y, w, h, "", fill=FONDO_PIEZA)
        _logo_campana(L, x + w * 0.25, y + h * (0.22 if vertical else 0.12), w * 0.5, h * (0.2 if vertical else 0.38), nombre)
        _caja_texto(L, x + w * 0.08, y + h * (0.48 if vertical else 0.56), w * 0.84, h * 0.2, texto, 22, 7, 800)
    elif n == 2:
        _caja_texto(L, x + w * 0.06, y + h * (0.16 if vertical else 0.05), w * 0.88, h * 0.14, texto, 18, 7, 800)
        if prods and consideracion:
            p = prods[0]
            fx, fy, fw, fh = (x + w * 0.1, y + h * 0.32, w * 0.8, h * 0.28) if vertical else (x + w * 0.05, y + h * 0.24, w * 0.48, h * 0.68)
            L.foto(fx, fy, fw, fh, "PRODUCTO", fill=C["caja"])
            if vertical:
                _producto(L, x + w * 0.08, y + h * 0.61, w * 0.84, h * 0.06, p)
                _precio(L, x + w * 0.25, y + h * 0.67, w * 0.5, h * 0.12, p)
            else:
                _producto(L, x + w * 0.56, y + h * 0.24, w * 0.4, h * 0.2, p)
                _precio(L, x + w * 0.6, y + h * 0.46, w * 0.32, h * 0.42, p)
        else:
            fy = y + h * (0.32 if vertical else 0.22)
            L.foto(x + w * 0.08, fy, w * 0.84, h * (0.36 if vertical else 0.5), "BODEGÓN DE PRODUCTOS", fill=C["caja"])
            sello = _sello(fila)
            if sello:
                sw, sh = w * 0.36, h * (0.1 if vertical else 0.2)
                L.rect(x + (w - sw) / 2, y + h * (0.7 if vertical else 0.74), sw, sh, fill=C["blanco"], line=C["oscuro"], r=6, ancho=1.3)
                _caja_texto(L, x + (w - sw) / 2, y + h * (0.7 if vertical else 0.74), sw, sh, sello, 20, 6, 800)
    else:
        _logo_campana(L, x + w * 0.28, y + h * (0.2 if vertical else 0.08), w * 0.44, h * (0.18 if vertical else 0.34), nombre)
        _caja_texto(L, x + w * 0.08, y + h * (0.42 if vertical else 0.46), w * 0.84, h * 0.16, texto, 18, 7, 800)
        _caja_texto(L, x + w * 0.08, y + h * (0.6 if vertical else 0.66), w * 0.84, h * 0.1, CTA, 13, 5, 700, C["oscuro"])
        L.texto(x, y + h * (0.76 if vertical else 0.88), _vigencia(copy, opciones), max(5, h * 0.025), 500, C["suave"], ancho=w, align="center", max_lineas=1)
    if vertical and tipo != "cm_spot":
        _zonas_seguras(L, x, y, w, h, fila.get("medio", ""))
    L.texto(x, y + h + 5, f"{'Frame' if tipo == 'cm_spot' else 'Escena'} {n} · {('apertura', 'oferta', 'cierre')[n - 1]}", 10, 700, C["suave"], ancho=w, align="center")


# ---------------------------------------------------------------------------- textos de la plataforma
def _plataforma(L: Lienzo, y, tipo: str, fila: dict, copy: dict) -> int:
    """Los textos que van fuera de la pieza (el caption, los títulos de Google, el headline de YouTube), en una tarjeta como la del anuncio."""
    items = [(c["etiqueta"], copy.get(c["clave"], "")) for c in CM.campos_pieza(tipo, fila) if c["clave"].startswith("p_") and (copy.get(c["clave"]) or "").strip()]
    if not items:
        return y
    w = ANCHO - 2 * M
    col = 150
    alto = 46 + sum(max(15, L.alto_texto(v, 12, 500, w - 60 - col)) + 7 for _, v in items)
    L.rect(M, y, w, alto, fill=C["blanco"], line=C["trazo"], r=10)
    _pegar_logo(L, M + 24, y + 22, 26)
    L.texto(M + 44, y + 10, f"Easy Colombia · {fila.get('medio', '')}", 12, 700, C["texto"])
    L.texto(M + 44, y + 25, "Textos de la plataforma (van fuera de la pieza)", 9, 500, C["suave"])
    yy = y + 46
    for et, v in items:
        L.texto(M + 44, yy + 2, et.upper(), 8.5, 700, C["suave"], ancho=col - 10)
        yy += max(15, L.texto(M + 44 + col, yy, v, 12, 500, C["texto"], ancho=w - 60 - col)) + 7
    return y + alto + 14


def _locucion(L: Lienzo, y, texto: str) -> int:
    if not (texto or "").strip():
        return y
    w = ANCHO - 2 * M
    alto = 36 + L.alto_texto(texto, 13, 500, w - 30)
    L.rect(M, y, w, alto, fill=C["blanco"], line=C["trazo"], r=10)
    L.texto(M + 15, y + 10, "LOCUCIÓN", 9, 700, C["suave"])
    L.texto(M + 15, y + 26, texto, 13, 500, C["texto"], ancho=w - 30)
    return y + alto + 14


def _cabecera(L: Lienzo, fila: dict, detalle: str = "") -> int:
    L.texto(M, 18, fila.get("nomenclatura", ""), 15, 800, C["texto"], ancho=ANCHO - 2 * M)
    sub = " · ".join(x for x in (fila.get("medio", ""), fila.get("formato", ""), (fila.get("objetivo") or "").lower(), fila.get("ratio", ""), detalle) if x)
    L.texto(M, 40, sub, 11, 500, C["suave"], ancho=ANCHO - 2 * M)
    return 66


# ---------------------------------------------------------------------------- por tipo
def _ratios_imagen(fila: dict) -> list[str]:
    """Las proporciones que se entregan: Google pide horizontal, cuadrada y vertical; «POST + STORIE», la 4:5 y su adaptación 9:16."""
    n, s = norm(f"{fila.get('medio', '')} {fila.get('formato', '')}"), norm(fila.get("especificaciones", ""))
    if re.search(r"google|demand gen|performance|pmax|visita a tienda", n):
        return ["1.91:1", "1:1", "4:5"]
    if "stor" in n and "+" in n:
        return [fila.get("ratio") or "4:5", "9:16"]
    return [fila.get("ratio") or "1:1"]


def _fila_marcos(ratios: list[str], alto_max: float) -> list[tuple[float, float]]:
    """Ancho y alto de cada marco para que entren en una fila a lo ancho de la hoja."""
    gap = 18
    props = [CM.proporcion(r) for r in ratios]
    h = min(alto_max, (ANCHO - 2 * M - gap * (len(props) - 1)) / sum(props))
    return [(h * p, h) for p in props]


def _tipo_imagen(L: Lienzo, y, fila, copy, opciones, grande=False) -> int:
    prods = _productos(fila)
    p = prods[0] if prods and ("consider" in norm(fila.get("objetivo", "")) or not _sello(fila)) else None
    marcos = _fila_marcos(_ratios_imagen(fila), 600 if grande else 420)
    x = M + (ANCHO - 2 * M - sum(w for w, _ in marcos) - 18 * (len(marcos) - 1)) / 2
    for (w, h), r in zip(marcos, _ratios_imagen(fila)):
        pieza(L, x, y, w, h, fila, copy, opciones, p, r)
        x += w + 18
    y += max(h for _, h in marcos) + 24
    if p and len(prods) > 1:
        L.texto(M, y, f"Una pieza por producto de los llamados ({len(prods)} productos). Aquí va el primero: {prods[0]['nombre']}.", 11, 600, C["suave"], ancho=ANCHO - 2 * M)
        y += 22
    return y


def _tipo_video(L: Lienzo, y, tipo, fila, copy, opciones, grande=False) -> int:
    r = CM.proporcion(fila.get("ratio") or "16:9")
    gap = 18
    h = min((620 if grande else 340) if r < 0.95 else 300, (ANCHO - 2 * M - 2 * gap) / 3 / r)
    w = h * r
    x0 = M + (ANCHO - 2 * M - 3 * w - 2 * gap) / 2
    for i in range(3):
        escena(L, x0 + i * (w + gap), y, w, h, i + 1, fila, copy, opciones, tipo)
    y += h + 30
    if tipo == "cm_spot":
        y = _locucion(L, y, copy.get("locucion", ""))
    return y


def _tipo_carrusel(L: Lienzo, y, fila, copy, opciones) -> int:
    """El carrusel: la primera tarjeta es la general (el equipo la anima) y las demás, un producto de los llamados cada una."""
    prods = _productos(fila)
    gap, por_fila = 16, 3
    lado = (ANCHO - 2 * M - gap * (por_fila - 1)) / por_fila
    claves = (["c_portada"] if fila.get("portada", True) else []) + [f"c{i}" for i in range(1, fila.get("tarjetas", 4) + 1)]
    pie = " · ".join(x for x in (copy.get("p_titulo", ""), copy.get("p_descripcion", "")) if x) or "Título y descripción de tarjeta"
    for i, k in enumerate(claves):
        x = M + (i % por_fila) * (lado + gap)
        yy = y + (i // por_fila) * (lado + 62)
        p = prods[i - 1] if i and i - 1 < len(prods) else None
        pieza(L, x, yy, lado, lado, fila, {**copy, "i_titular": copy.get(k, "") or f"Tarjeta {i + 1}"}, opciones, p)
        L.rect(x, yy + lado, lado, 40, fill=C["blanco"], line=C["trazo"])
        L.texto(x + 8, yy + lado + 5, pie, 10, 700, C["texto"], ancho=lado - 16, max_lineas=2)
        L.texto(x, yy + lado + 44, f"Tarjeta {i + 1}" + (" · la primera va animada" if i == 0 else f" · {p['nombre'][:28]}" if p else ""), 9.5, 700, C["suave"], ancho=lado, align="center")
    filas = (len(claves) + por_fila - 1) // por_fila
    return y + filas * (lado + 62) + 6


def _tipo_mail(L: Lienzo, y, fila, copy, opciones, mapa: dict | None = None) -> int:
    """El mail de Easy, como sus mails finales: la bandeja (asunto y preheader); la portada con el titular y su remate en cápsula, una raya,
    la línea de apoyo, la línea resaltada, la vigencia y el logo de Easy a la derecha; los productos de a dos, cada uno con la foto que vino
    en el Word y su tarjeta armada con los datos (nombre corto, SKU, precio, ANTES tachado y el de Tarjeta Cencosud si lo hay) o, sin productos,
    los bloques de colecciones; el cierre con sus palabras resaltadas, el botón en cápsula y los legales (los mandatorios de la solicitud).
    Ancho de 600, centrado. `mapa`, si se pasa, se llena con dónde queda cada texto ({"campos": {clave: [y0, y1]}}): el boceto sigue al texto."""
    W = 600
    x = (ANCHO - W) / 2
    zonas = mapa.setdefault("campos", {}) if mapa is not None else {}

    def marcar(claves, y0, y1):
        for k in claves:
            zonas[k] = [y0, y1]

    def up(k, defecto=""):
        return (copy.get(k) or defecto).strip().upper()

    # bandeja
    L.rect(x, y, W, 58, fill=C["claro"], line=C["trazo"], r=6)
    L.texto(x + 14, y + 10, copy.get("m_asunto") or "Asunto", 14, 700, C["texto"], ancho=W - 28, max_lineas=1)
    L.texto(x + 14, y + 32, copy.get("m_preheader") or "Preheader", 12, 500, C["suave"], ancho=W - 28, max_lineas=1)
    marcar(("m_asunto", "m_preheader"), y, y + 58)
    y += 70

    # portada: el texto a la izquierda y el logo a la derecha, sobre la banda (roja en el mail final)
    tw, tx = W - 200, x + 28
    titular, remate, apoyo, dest, vig = up("m_titular", "Titular"), up("m_remate"), up("m_apoyo", "Línea de apoyo"), up("m_destacado"), up("m_vigencia")
    h_tit = L.alto_texto(titular, 34, 800, tw, inter=1.08)
    w_rem = min(tw, L.ancho_texto(remate, 30, 800) + 30) if remate else 0
    h_apo = L.alto_texto(apoyo, 18, 800, tw, inter=1.15)
    h_des = L.alto_texto(dest, 18, 800, tw - 20, inter=1.15) + 10 if dest else 0
    h_vig = L.alto_texto(vig, 11, 600, tw) if vig else 0
    alto = 28 + h_tit + (52 if remate else 0) + 26 + h_apo + (h_des + 6 if dest else 0) + (h_vig + 12 if vig else 0) + 26
    L.rect(x, y, W, alto, fill=C["oscuro"])
    _pegar_logo(L, x + W - 92, y + alto / 2, 118)
    yy = y + 28
    L.texto(tx, yy, titular, 34, 800, C["blanco"], ancho=tw, inter=1.08)
    marcar(("m_titular",), yy - 6, yy + h_tit + 4)
    yy += h_tit + 6
    if remate:
        L.rect(tx, yy, w_rem, 44, fill=C["claro"], r=22)
        _caja_texto(L, tx + 12, yy, w_rem - 24, 44, remate, 30, 10, 800, C["texto"])
        marcar(("m_remate",), yy - 4, yy + 48)
        yy += 52
    L.linea(tx, yy + 6, tx + tw, yy + 6, C["claro"], 2)
    yy += 20
    L.texto(tx, yy, apoyo, 18, 800, C["blanco"], ancho=tw, inter=1.15)
    marcar(("m_apoyo",), yy - 4, yy + h_apo + 4)
    yy += h_apo + 6
    if dest:
        dw = min(tw, L.ancho_texto(dest, 18, 800) + 20) if h_des <= 18 * 1.15 + 11 else tw
        L.rect(tx, yy, dw, h_des, fill=C["claro"], r=3)
        L.texto(tx + 10, yy + 5, dest, 18, 800, C["texto"], ancho=tw - 20, inter=1.15)
        marcar(("m_destacado",), yy - 4, yy + h_des + 4)
        yy += h_des + 6
    if vig:
        yy += 6
        L.texto(tx, yy, vig, 11, 600, C["claro"], ancho=tw)
        marcar(("m_vigencia",), yy - 4, yy + h_vig + 4)
    y += alto + 16

    prods = _productos(fila) if fila.get("con_productos") else []
    if prods:
        # Los productos de a dos (el último, si queda solo, centrado) y cada nota del cliente («Hacer una minisección de esferas…»)
        # en su lugar, para el diseñador.
        notas: dict[int, list[str]] = {}
        for n in (fila.get("solicitud") or {}).get("notas") or []:
            notas.setdefault(n["antes"], []).append(n["texto"])
        gap = 12
        lado = (W - gap) / 2
        alto_foto = lado * 0.8
        alto_tarjeta = 132 + (28 if any(p.get("ahora_tcm") for p in prods) else 0)
        par: list[tuple[int, dict]] = []

        def vaciar(yy):
            if not par:
                return yy
            x0 = x if len(par) == 2 else x + (W - lado) / 2
            for j, (i, p) in enumerate(par):
                _tarjeta_producto(L, x0 + j * (lado + gap), yy, lado, alto_foto, alto_tarjeta, p, copy.get(f"m_p{i + 1}") or "")
                marcar((f"m_p{i + 1}",), yy, yy + alto_foto + alto_tarjeta)
            par.clear()
            return yy + alto_foto + alto_tarjeta + gap

        def poner_notas(yy, i):
            for nota in notas.get(i, []):
                h = L.alto_texto("Nota del cliente: " + nota, 11, 600, W - 30) + 16
                L.rect(x, yy, W, h, fill="#FFF6D6", line="#E5C766", r=6)
                L.texto(x + 15, yy + 8, "Nota del cliente: " + nota, 11, 600, C["oscuro"], ancho=W - 30)
                yy += h + 10
            return yy
        for i, p in enumerate(prods):
            if notas.get(i):
                y = poner_notas(vaciar(y), i)
            par.append((i, p))
            if len(par) == 2:
                y = vaciar(y)
        y = poner_notas(vaciar(y), len(prods))
    else:
        for i in (1, 2, 3):
            L.foto(x, y, W, 260, "", fill=C["caja"])
            ax = x + (W - 180 if i % 2 else 20)
            L.rect(ax, y + 50, 160, 190, fill=C["claro"], line=C["linea"], r=70, esquinas=(True, True, False, False))
            _caja_texto(L, ax + 10, y + 70, 140, 160, copy.get(f"m_b{i}") or f"Bloque {i}", 16, 8, 700)
            marcar((f"m_b{i}",), y, y + 260)
            y += 276

    # cierre: las palabras resaltadas en su propia línea, sobre la marca
    y0 = y
    y += 12
    cierre, cd = up("m_cierre", "Cierre"), up("m_cierre_destacado")
    partes = [(cierre, False)]
    if cd and cd in cierre:
        antes, despues = cierre.split(cd, 1)
        partes = [(antes.strip(), False), (cd, True), (despues.strip(), False)]
    for t, resaltado in partes:
        if not re.search(r"\w", t):         # lo que queda suelto después del resaltado («.») no va solo en una línea
            continue
        h = L.alto_texto(t, 22, 800, W - 100, inter=1.15)
        if resaltado:
            rw = min(W - 80, L.ancho_texto(t, 22, 800) + 24) if h <= 22 * 1.15 + 1 else W - 80
            L.rect(x + (W - rw) / 2, y - 2, rw, h + 8, fill=C["caja"], r=3)
            y += 2
        L.texto(x + 50, y, t, 22, 800, C["texto"], ancho=W - 100, align="center", inter=1.15)
        y += h + (10 if resaltado else 4)
    marcar(("m_cierre", "m_cierre_destacado"), y0, y + 6)
    y += 16
    cta = up("m_cta", "Botón")
    bw = min(W - 80, L.ancho_texto(cta, 16, 800) + 64)
    L.rect(x + (W - bw) / 2, y, bw, 46, fill=C["claro"], line=C["oscuro"], r=23, ancho=1.5)
    _caja_texto(L, x + (W - bw) / 2 + 12, y, bw - 24, 46, cta, 16, 8, 800, C["texto"])
    marcar(("m_cta",), y - 6, y + 52)
    y += 66

    # legales: los mandatorios de la solicitud van tal cual
    mand = ((fila.get("solicitud") or {}).get("mandatorios") or "").strip()
    if mand:
        h = L.alto_texto(mand, 9.5, 500, W - 60) + 24
        L.rect(x, y, W, h, fill=C["claro"], line=C["trazo"], r=6)
        L.texto(x + 30, y + 12, mand, 9.5, 500, C["suave"], ancho=W - 60, align="center")
        return y + h + 20
    for k in range(3):
        L.rect(x + 40, y + k * 10, (W - 80) * (1 if k < 2 else 0.6), 5, fill=C["caja"], r=2)
    L.texto(x, y + 34, "Legales", 10, 600, C["suave"], ancho=W, align="center")
    return y + 60


def _foto_producto(L: Lienzo, x, y, w, h, rel: str):
    """La foto del producto que vino en el Word (uploads/plan-mail), solo el producto, entera y centrada sobre blanco.
    Si no hay, el espacio de la foto con su equis."""
    base = (config.UPLOADS / "plan-mail").resolve()
    ruta = (base / rel).resolve() if rel else None
    if L.seco or not ruta or not ruta.is_file() or base not in ruta.parents:
        L.foto(x, y, w, h, "Foto del producto", fill=C["caja"])
        return
    L.rect(x, y, w, h, fill=C["blanco"])
    with Image.open(ruta) as im:
        im = ImageOps.pad(im.convert("RGB"), (int((w - 24) * S), int((h - 24) * S)), color="white")
    L.im.paste(im, (int((x + 12) * S), int((y + 12) * S)))
    L.rect(x, y, w, h, line=C["trazo"])


def _tarjeta_producto(L: Lienzo, px, y, w, alto_foto, alto_tarjeta, p: dict, corto: str):
    """Un producto del mail: la foto y debajo su tarjeta (roja en el mail final), armada con los datos del Word: el nombre corto que escribió la IA
    (o el del Word), el SKU, «AHORA» o «METRO CUADRADO A» si se vende por metro, el precio y el ANTES tachado; con Tarjeta Cencosud, su precio aparte."""
    _foto_producto(L, px, y, w, alto_foto, p.get("imagen", ""))
    cy = y + alto_foto
    L.rect(px, cy, w, alto_tarjeta, fill=C["oscuro"])
    ix, iw = px + 14, w - 28
    m2 = re.search(r"\bm2\b|m²|\bmt2\b|metro cuadrado", norm(p.get("nombre", "")))
    L.texto(ix, cy + 10, (corto or p.get("nombre") or "Producto").upper(), 13, 800, C["blanco"], ancho=iw, max_lineas=2, inter=1.15)
    if p.get("sku"):
        L.texto(ix, cy + 48, f"SKU {p['sku']}", 9, 500, C["caja"], ancho=iw)
    L.texto(ix, cy + 64, "METRO CUADRADO A" if m2 else "AHORA", 9, 700, C["caja"], ancho=iw)
    L.texto(ix, cy + 76, CM.pesos(p.get("ahora_omp") or p.get("ahora_tcm")), 26, 800, C["blanco"], ancho=iw)
    if p.get("antes"):
        L.texto(ix, cy + 110, f"ANTES{' M²' if m2 else ''}: {CM.pesos(p['antes'])}", 10, 600, C["caja"], ancho=iw, tachado=True)
    if p.get("ahora_tcm") and p.get("ahora_omp"):
        t = f"CON TARJETA CENCOSUD {CM.pesos(p['ahora_tcm'])}"
        L.rect(ix, cy + 130, min(iw, L.ancho_texto(t, 10, 700) + 20), 22, fill=C["claro"], r=11)
        L.texto(ix + 10, cy + 135, t, 10, 700, C["texto"], ancho=iw - 20, max_lineas=1)


def _tipo_valla(L: Lienzo, y, fila, copy, opciones) -> int:
    if fila.get("frames"):
        w, h = 270, 152
        x0 = M + (ANCHO - 2 * M - 3 * w - 36) / 2
        for i in range(3):
            x = x0 + i * (w + 18)
            L.rect(x - 4, y - 4, w + 8, h + 8, fill=C["oscuro"], r=4)
            L.foto(x, y, w, h, "", fill=FONDO_PIEZA)
            _pegar_logo(L, x + 32, y + 32, 48)
            _caja_texto(L, x + 66, y + 20, w - 80, h - 50, copy.get(f"o_f{i + 1}") or f"Frame {i + 1}", 22, 8, 800)
            if copy.get("o_vigencia") and i == 2:
                L.texto(x + 6, y + h - 16, copy["o_vigencia"], 8, 500, C["suave"], ancho=w - 12, align="center", max_lineas=1)
            L.texto(x, y + h + 8, f"Frame {i + 1}", 10, 700, C["suave"], ancho=w, align="center")
        return y + h + 34
    w = ANCHO - 2 * M - 80
    h = w / 3
    x = M + 40
    for px in (x + w * 0.3, x + w * 0.66):
        L.rect(px, y + h, 14, 120, fill=C["trazo"])
    L.rect(x - 6, y - 6, w + 12, h + 12, fill=C["oscuro"])
    L.foto(x, y, w, h, "IMAGEN", fill=FONDO_PIEZA)
    _pegar_logo(L, x + h * 0.42, y + h * 0.5, h * 0.66)          # el equipo pide el logo a la izquierda y visible
    _caja_texto(L, x + h * 0.9, y + h * 0.15, w - h * 1.0, h * 0.45, copy.get("o_titular") or "Copy de la valla", 40, 12, 800)
    if copy.get("o_cierre"):
        L.rect(x + h * 0.9, y + h * 0.66, 260, 44, fill=ROJO, r=22)
        _caja_texto(L, x + h * 0.9 + 10, y + h * 0.66, 240, 44, copy["o_cierre"], 18, 8, 800, C["blanco"])
    if copy.get("o_vigencia"):
        L.texto(x + 10, y + h - 18, copy["o_vigencia"], 9, 500, C["suave"], ancho=w - 20, align="right", max_lineas=1)
    return y + h + 140


def tiene(tipo: str) -> bool:
    return tipo in ("cm_spot", "cm_video", "cm_imagen", "cm_coleccion", "cm_mail", "cm_ooh")


def png(tipo: str, fila: dict, copy: dict, opciones: dict, completo: bool = True, mapa: dict | None = None) -> bytes:
    """El wireframe de un formato del cuadro de Easy, con la hoja del alto que necesite. Sin `completo` (para la PPT), solo la pieza:
    sin la cabecera ni los textos de la plataforma, que en la lámina ya van al lado. `mapa` (solo el mail): dónde queda cada texto y el alto."""
    def dibujar(L: Lienzo) -> int:
        y = _cabecera(L, fila) if completo else 16
        if tipo in ("cm_spot", "cm_video"):
            y = _tipo_video(L, y, tipo, fila, copy, opciones, not completo)      # en la PPT, las escenas más altas
        elif tipo == "cm_coleccion":
            y = _tipo_carrusel(L, y, fila, copy, opciones)
        elif tipo == "cm_mail":
            y = _tipo_mail(L, y, fila, copy, opciones, mapa)
        elif tipo == "cm_ooh":
            y = _tipo_valla(L, y, fila, copy, opciones)
        else:
            y = _tipo_imagen(L, y, fila, copy, opciones, not completo)
        return (_plataforma(L, y, tipo, fila, copy) if completo else y) + 10
    alto = dibujar(Lienzo(ANCHO, 4000, seco=True))      # primero se mide (sin dibujar) y después se dibuja en una hoja de ese alto
    alto = max(alto, dibujar(Lienzo(ANCHO, 4000, seco=True)))
    L = Lienzo(ANCHO, int(alto) + 10, C["pagina"])
    dibujar(L)
    if mapa is not None:
        mapa["alto"] = L.h
    return L.png()
