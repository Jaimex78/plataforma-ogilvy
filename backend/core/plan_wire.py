"""Wireframes en grises: la guía de armado con los copys ya puestos. No es diseño: marca dónde va cada cosa.

  digital_png  -> 3 pantallas verticales 9:16 (apertura, producto y oferta, cierre) lado a lado.
  mail_png     -> el mail completo en una sola imagen larga, con notas de armado a la izquierda.

Se dibuja con Pillow a doble resolución para que se vea nítido en pantalla y en el Excel. Los precios, la vigencia,
las unidades y la garantía salen del Excel del cliente; los textos de gancho salen del copy (IA o editado a mano)."""
from __future__ import annotations
import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import plan_excel as X

S = 2  # factor de resolución
FUENTE = Path(__file__).resolve().parent.parent / "assets" / "Inter-latin.ttf"

C = dict(
    pagina="#EEF0F3", blanco="#FFFFFF", panel="#E4E7EB", caja="#D3D7DD", linea="#9097A2", trazo="#B9BEC7",
    texto="#20242A", suave="#656C77", oscuro="#383D45", claro="#F7F8FA",
)


@lru_cache(maxsize=64)
def _fuente(px: int, peso: int):
    f = ImageFont.truetype(str(FUENTE), px)
    try:
        f.set_variation_by_axes([peso])
    except Exception:  # FreeType sin variaciones: queda el peso normal
        pass
    return f


class Lienzo:
    """Dibuja en coordenadas lógicas; internamente todo se multiplica por S."""

    def __init__(self, w: int, h: int, fondo: str = C["pagina"], seco: bool = False):
        self.w, self.h, self.seco = w, h, seco
        self.im = None if seco else Image.new("RGB", (w * S, h * S), fondo)
        self.d = None if seco else ImageDraw.Draw(self.im)   # seco: no dibuja, solo devuelve cuánto ocuparía cada texto

    # --- formas
    def rect(self, x, y, w, h, fill=None, line=None, r=0, ancho=1, esquinas=None):
        if self.seco:
            return
        box = [x * S, y * S, (x + w) * S - 1, (y + h) * S - 1]
        kw = dict(fill=fill, outline=line, width=int(ancho * S) if line else 0)
        if r:
            if esquinas:
                kw["corners"] = esquinas  # (arriba-izq, arriba-der, abajo-der, abajo-izq)
            self.d.rounded_rectangle(box, radius=r * S, **kw)
        else:
            self.d.rectangle(box, **kw)

    def circulo(self, cx, cy, r, fill=None, line=None, ancho=1):
        if self.seco:
            return
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill, outline=line,
                       width=int(ancho * S) if line else 0)

    def linea(self, x1, y1, x2, y2, fill=C["trazo"], ancho=1):
        if self.seco:
            return
        self.d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=fill, width=max(1, int(ancho * S)))

    def foto(self, x, y, w, h, etiqueta="", sub="", r=0, fill=C["caja"]):
        """Marcador de imagen: caja con las dos diagonales, como en cualquier wireframe."""
        self.rect(x, y, w, h, fill=fill, line=C["linea"], r=r)
        self.linea(x + 1, y + 1, x + w - 2, y + h - 2, C["trazo"])
        self.linea(x + w - 2, y + 1, x + 1, y + h - 2, C["trazo"])
        if etiqueta:
            tw = self.ancho_texto(etiqueta, 11, 700) + 16
            self.rect(x + (w - tw) / 2, y + h / 2 - 11, tw, 22 if not sub else 22, fill=C["claro"], r=4)
            self.texto(x + (w - tw) / 2, y + h / 2 - 7, etiqueta, 11, 700, C["suave"], ancho=tw, align="center")

    # --- texto
    def ancho_texto(self, t, px, peso):
        return _fuente(px * S, peso).getlength(t) / S

    def _lineas(self, t, px, peso, ancho):
        f = _fuente(px * S, peso)
        out = []
        for parrafo in str(t).split("\n"):
            palabras, actual = parrafo.split(), ""
            if not palabras:
                out.append("")
                continue
            for p in palabras:
                prueba = (actual + " " + p).strip()
                if f.getlength(prueba) / S <= ancho or not actual:
                    actual = prueba
                else:
                    out.append(actual)
                    actual = p
            out.append(actual)
        return out

    def alto_texto(self, t, px, peso, ancho, inter=1.28, max_lineas=None):
        n = len(self._lineas(t, px, peso, ancho)) if t else 0
        if max_lineas:
            n = min(n, max_lineas)
        return n * px * inter

    def texto(self, x, y, t, px, peso=500, fill=C["texto"], ancho=None, align="left", inter=1.28, max_lineas=None,
              tachado=False, mayus=False):
        """Escribe el texto con salto de línea automático. Devuelve el alto usado."""
        if not t:
            return 0
        t = str(t).upper() if mayus else str(t)
        f = _fuente(px * S, peso)
        ancho = ancho or self.w - x
        lineas = self._lineas(t, px, peso, ancho)
        if max_lineas and len(lineas) > max_lineas:
            lineas = lineas[:max_lineas]
            lineas[-1] = lineas[-1].rstrip(" .,;") + "…"
        if self.seco:
            return len(lineas) * px * inter
        yy = y
        for ln in lineas:
            tw = f.getlength(ln) / S
            xx = x if align == "left" else x + (ancho - tw) / 2 if align == "center" else x + ancho - tw
            self.d.text((xx * S, yy * S), ln, font=f, fill=fill)
            if tachado and ln:
                self.linea(xx, yy + px * 0.62, xx + tw, yy + px * 0.62, fill, 1.2)
            yy += px * inter
        return yy - y

    def etiqueta(self, x, y, t, fill=C["oscuro"], color=C["blanco"], px=10, peso=700, r=4):
        tw = self.ancho_texto(t, px, peso) + 12
        self.rect(x, y, tw, px + 9, fill=fill, r=r)
        self.texto(x + 6, y + 4, t, px, peso, color)
        return tw

    def png(self, recorte_alto: int | None = None) -> bytes:
        im = self.im if recorte_alto is None else self.im.crop((0, 0, self.w * S, min(self.h, recorte_alto) * S))
        buf = io.BytesIO()
        # Sin optimize: con optimize la compresión era el 70-80 % del tiempo de cada boceto (en el servidor, de un solo núcleo,
        # 1,6 s el digital y 3,6 s el mail) y el archivo solo bajaba un 2-4 %.
        im.save(buf, "PNG", compress_level=6)
        return buf.getvalue()


# ---------------------------------------------------------------------------- diagramaciones
# Cada pieza digital y cada mail se puede dibujar de más de una manera. Son solo bocetos en grises: cambian dónde va cada cosa,
# no el diseño. La plataforma propone una según la campaña y lo que el cliente ha ido eligiendo (ver plan_servicio).
DIAGRAMACIONES = {
    "digital": [
        ("Clásica", "Foto de ambientación con el titular arriba, el producto con sus precios y un cierre oscuro."),
        ("Foto protagonista", "La foto manda: el titular baja a una banda y el producto abre con su foto grande."),
        ("Precio primero", "El precio y la oferta abren la pantalla del producto; el cierre va en claro con la foto."),
    ],
    "mail": [
        ("Clásica", "Portada con foto de fondo y los bloques con la foto a la derecha."),
        ("Portada dividida", "Foto a la izquierda y titular a la derecha en la portada; los bloques con la foto a la izquierda."),
        ("Foto arriba", "Banda de titular sobre la foto de portada; en cada bloque la foto va arriba y el texto debajo."),
    ],
}


def n_diagramaciones(tipo: str) -> int:
    return len(DIAGRAMACIONES.get(tipo, [])) or 1


def nombre_diagramacion(tipo: str, i: int) -> tuple[str, str]:
    lista = DIAGRAMACIONES.get(tipo) or [("", "")]
    return lista[i % len(lista)]


# ---------------------------------------------------------------------------- utilidades de datos
def _bullets(grupo: list[dict], limite=6) -> list[str]:
    out = []
    for i, p in enumerate(grupo):
        for trozo in re.split(r"//|\n", p.get("caracteristicas", "") or ""):
            t = trozo.strip(" •-\t")
            if t:
                out.append(t)
        dim = (p.get("dimensiones") or "").strip()
        if dim and not re.search(r"no tiene", dim, re.I) and (i == 0 or dim not in out):
            out.append(dim)
    vistos, res = set(), []
    for b in out:
        if b.lower() not in vistos:
            vistos.add(b.lower())
            res.append(b)
    return res[:limite]


def _garantia(g: str) -> str:
    g = (g or "").strip().lower()
    if not g:
        return ""
    g = re.sub(r"\baños\b", "años", g)
    return g.replace("1 años", "1 año") + " de garantía" if "garant" not in g else g


def _unidades(u) -> str:
    return f"{u} unidades" if str(u).strip() not in ("", "None") else ""


def _pie_producto(nota: str, b: dict) -> str:
    """La nota del copy más las unidades y la garantía del Excel, sin repetir lo que la nota ya dice."""
    partes = [nota] if nota else []
    u, g = _unidades(b["unidades"]), _garantia(b["garantia"])
    if u and not re.search(r"\b" + re.escape(str(b["unidades"]).strip()) + r"\s+unidades", nota, re.I):
        partes.append(u)
    if g and "garant" not in nota.lower():
        partes.append(g)
    return " · ".join(partes)


def _nombre(grupo: list[dict]) -> str:
    b = grupo[0]
    return b["desc_folleto"] or b["desc_sistema"] if not b["llamado"] else (b["texto_llamado"] or "").split("\n")[0]


def _solo_tiendas(grupo: list[dict]) -> bool:
    return any(re.search(r"solo\s+v[aá]lido\s+en\s+tienda", (p.get("obs_agencia") or ""), re.I) for p in grupo)


def _nota_diseno(grupo: list[dict]) -> str:
    """Instrucciones del cliente para la agencia, menos la que ya se muestra como condición del precio."""
    n = (grupo[0].get("obs_agencia") or "").strip()
    return "" if re.fullmatch(r"precio\s+solo\s+v[aá]lido\s+en\s+tiendas?\.?", n, re.I) else n


# ---------------------------------------------------------------------------- DIGITAL
FW, FH = 360, 640


def _marco(L: Lienzo, x, y, n: int, titulo: str):
    L.circulo(x + 10, y + 10, 10, fill=C["oscuro"])
    L.texto(x, y + 3, str(n), 11, 800, C["blanco"], ancho=20, align="center")
    L.texto(x + 28, y + 2, titulo, 12, 800, C["oscuro"])


def _pantalla_apertura(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    L.rect(x, y, FW, FH, fill=C["panel"], line=C["linea"], r=14)
    L.foto(x + 1, y + 1, FW - 2, FH - 2, "FOTO DE AMBIENTACIÓN", r=14)
    t, a = copy.get("ap_titular", ""), copy.get("ap_apoyo", "")
    alto = L.alto_texto(t, 27, 800, FW - 80, max_lineas=4) + (L.alto_texto(a, 15, 500, FW - 80, max_lineas=3) + 8 if a else 0)
    L.rect(x + 22, y + 42, FW - 44, alto + 32, fill=C["blanco"], line=C["linea"], r=12)
    h = L.texto(x + 40, y + 58, t, 27, 800, C["texto"], ancho=FW - 80, align="center", max_lineas=4)
    if a:
        L.texto(x + 40, y + 58 + h + 8, a, 15, 500, C["suave"], ancho=FW - 80, align="center", max_lineas=3)
    # sello de campaña
    L.circulo(x + 62, y + FH - 62, 44, fill=C["oscuro"])
    L.texto(x + 22, y + FH - 82, "SELLO DE\nCAMPAÑA", 10, 800, C["blanco"], ancho=80, align="center", inter=1.3)


def _pantalla_producto(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["claro"], line=C["linea"], r=14)
    cy = y + 22
    marca = b["marca"] if b["marca"] and "multimarca" not in b["marca"].lower() else ""
    if marca:
        L.foto(x + 20, cy, 96, 28, f"LOGO {marca.upper()[:12]}", r=6)
        cy += 38
    cy += L.texto(x + 20, cy, copy.get("pr_titular", ""), 28, 800, C["texto"], ancho=FW - 40, align="center", inter=1.12, max_lineas=3) + 8
    if copy.get("pr_oferta"):
        h = L.alto_texto(copy["pr_oferta"], 15, 700, FW - 76, max_lineas=2)
        L.rect(x + 24, cy, FW - 48, h + 18, fill=C["oscuro"], r=10)
        L.texto(x + 38, cy + 9, copy["pr_oferta"], 15, 700, C["blanco"], ancho=FW - 76, align="center", max_lineas=2)
        cy += h + 28
    if b["pvp_oferta"] or b["pvp_tmc"]:
        # bloque de precios, igual que en las piezas de Jumbo: precio ahora, precio regular y precio con tarjeta
        L.rect(x + 20, cy, FW - 40, 98, fill=C["blanco"], line=C["trazo"], r=10)
        L.texto(x + 32, cy + 10, "Precio ahora", 11, 500, C["suave"])
        L.texto(x + 32, cy + 24, X.pesos(b["pvp_oferta"] or b["pvp_regular"]), 24, 800, C["texto"], ancho=160)
        if b["pvp_regular"] and b["pvp_oferta"]:
            L.texto(x + 32, cy + 56, "Precio regular", 10, 500, C["suave"])
            L.texto(x + 32, cy + 70, X.pesos(b["pvp_regular"]), 14, 600, C["suave"], tachado=True)
        if b["pvp_tmc"]:
            L.rect(x + FW - 160, cy + 16, 128, 66, fill=C["oscuro"], r=10)
            L.texto(x + FW - 160, cy + 24, X.pesos(b["pvp_tmc"]), 20, 800, C["blanco"], ancho=128, align="center")
            L.texto(x + FW - 156, cy + 54, "Pagando con\nTarjeta Cencosud", 9, 600, C["caja"], ancho=120, align="center", inter=1.2)
        cy += 110
    if copy.get("pr_detalle"):
        cy += L.texto(x + 24, cy, copy["pr_detalle"], 14, 600, C["oscuro"], ancho=FW - 48, align="center", max_lineas=5) + 8
    if not marca and not (b["pvp_oferta"] or b["pvp_tmc"]):
        # varias marcas: la fila de logos
        for i in range(8):
            L.foto(x + 24 + (i % 4) * 78, cy + (i // 4) * 32, 70, 26, "logo", r=5)
        cy += 70
    base = y + FH - 28 - 4
    extra = _pie_producto(copy.get("pr_nota", ""), b)
    if _solo_tiendas(grupo):
        base -= 16
        L.texto(x + 20, base + 2, "Precio solo válido en tiendas", 10, 600, C["suave"], ancho=FW - 40, align="center")
    if extra:
        base -= L.alto_texto(extra, 11, 600, FW - 40, max_lineas=2) + 8
        L.texto(x + 20, base + 4, extra, 11, 600, C["oscuro"], ancho=FW - 40, align="center", max_lineas=2)
    alto_foto = max(110, base - cy - 12)
    L.foto(x + 40, cy + 4, FW - 80, alto_foto - 22, "FOTO DEL PRODUCTO", r=10)
    L.rect(x + 56, cy + alto_foto - 14, FW - 112, 10, fill=C["trazo"], r=5)
    L.rect(x, y + FH - 28, FW, 28, fill=C["oscuro"], r=14, esquinas=(False, False, True, True))
    L.texto(x + 8, y + FH - 21, X.vigencia_franja(b["vigencia"]), 11, 800, C["blanco"], ancho=FW - 16, align="center")


def _pantalla_cierre(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["oscuro"], line=C["linea"], r=14)
    L.circulo(x + FW / 2, y + 170, 82, fill=C["caja"], line=C["linea"])
    L.texto(x + FW / 2 - 60, y + 160, "LOGO", 13, 800, C["suave"], ancho=120, align="center")
    h = L.texto(x + 24, y + 282, copy.get("ci_texto", ""), 19, 700, C["blanco"], ancho=FW - 48, align="center", max_lineas=3)
    url = copy.get("ci_url", "")
    if url:   # si la oferta es solo en tienda no hay botón: el texto de cierre invita a ir a la tienda
        L.rect(x + 28, y + 282 + h + 12, FW - 56, 44, fill=C["caja"], r=22)
        L.texto(x + 28, y + 282 + h + 25, url, 15, 800, C["texto"], ancho=FW - 56, align="center")
    ly = y + FH - 190
    L.texto(x + 24, ly - 18, "LEGALES · texto fijo del cliente", 9, 700, C["linea"])
    for i, w in enumerate((1, .96, 1, .9, .98, .7)):
        L.rect(x + 24, ly + i * 13, (FW - 48) * w, 6, fill=C["suave"], r=3)
    L.texto(x + 16, y + FH - 52, X.vigencia_franja(b["vigencia"]), 12, 800, C["blanco"], ancho=FW - 32, align="center")


def _precios(L: Lienzo, x, cy, b, grande=False) -> int:
    """Bloque de precios (ahora, regular y con tarjeta). Devuelve el alto usado."""
    if not (b["pvp_oferta"] or b["pvp_tmc"]):
        return 0
    alto = 118 if grande else 98
    L.rect(x + 20, cy, FW - 40, alto, fill=C["blanco"], line=C["trazo"], r=10)
    px = 27 if grande else 24
    L.texto(x + 32, cy + 10, "Precio ahora", 11, 500, C["suave"])
    L.texto(x + 32, cy + 24, X.pesos(b["pvp_oferta"] or b["pvp_regular"]), px, 800, C["texto"], ancho=150)
    if b["pvp_regular"] and b["pvp_oferta"]:
        L.texto(x + 32, cy + alto - 42, "Precio regular", 10, 500, C["suave"])
        L.texto(x + 32, cy + alto - 28, X.pesos(b["pvp_regular"]), 14, 600, C["suave"], tachado=True)
    if b["pvp_tmc"]:
        L.rect(x + FW - 160, cy + (alto - 66) / 2, 128, 66, fill=C["oscuro"], r=10)
        L.texto(x + FW - 160, cy + (alto - 66) / 2 + 8, X.pesos(b["pvp_tmc"]), 20, 800, C["blanco"], ancho=128, align="center")
        L.texto(x + FW - 156, cy + (alto - 66) / 2 + 38, "Pagando con\nTarjeta Cencosud", 9, 600, C["caja"], ancho=120, align="center", inter=1.2)
    return alto + 12


def _pie_pantalla(L: Lienzo, x, y, copy: dict, grupo: list[dict], cy_limite: int) -> int:
    """Condición de tiendas y nota al pie, de abajo hacia arriba. Devuelve la y donde termina el contenido libre."""
    b = grupo[0]
    base = y + FH - 28 - 4
    extra = _pie_producto(copy.get("pr_nota", ""), b)
    if _solo_tiendas(grupo):
        base -= 16
        L.texto(x + 20, base + 2, "Precio solo válido en tiendas", 10, 600, C["suave"], ancho=FW - 40, align="center")
    if extra:
        base -= L.alto_texto(extra, 11, 600, FW - 40, max_lineas=2) + 8
        L.texto(x + 20, base + 4, extra, 11, 600, C["oscuro"], ancho=FW - 40, align="center", max_lineas=2)
    L.rect(x, y + FH - 28, FW, 28, fill=C["oscuro"], r=14, esquinas=(False, False, True, True))
    L.texto(x + 8, y + FH - 21, X.vigencia_franja(b["vigencia"]), 11, 800, C["blanco"], ancho=FW - 16, align="center")
    return base


def _apertura_b(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Foto protagonista: la foto ocupa todo y el titular baja a una banda."""
    L.rect(x, y, FW, FH, fill=C["panel"], line=C["linea"], r=14)
    L.foto(x + 1, y + 1, FW - 2, FH - 2, "FOTO DE AMBIENTACIÓN", r=14)
    t, a = copy.get("ap_titular", ""), copy.get("ap_apoyo", "")
    alto = L.alto_texto(t, 26, 800, FW - 80, max_lineas=4) + (L.alto_texto(a, 15, 500, FW - 80, max_lineas=3) + 8 if a else 0)
    top = y + FH - alto - 74
    L.rect(x + 14, top, FW - 28, alto + 36, fill=C["blanco"], line=C["linea"], r=12)
    h = L.texto(x + 34, top + 16, t, 26, 800, C["texto"], ancho=FW - 68, align="left", max_lineas=4)
    if a:
        L.texto(x + 34, top + 16 + h + 8, a, 15, 500, C["suave"], ancho=FW - 68, align="left", max_lineas=3)
    L.circulo(x + FW - 56, y + 56, 40, fill=C["oscuro"])
    L.texto(x + FW - 96, y + 38, "SELLO DE\nCAMPAÑA", 10, 800, C["blanco"], ancho=80, align="center", inter=1.3)


def _apertura_c(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Precio primero: media pantalla de foto y debajo un panel oscuro con el titular."""
    L.rect(x, y, FW, FH, fill=C["oscuro"], line=C["linea"], r=14)
    L.foto(x + 1, y + 1, FW - 2, int(FH * 0.52), "FOTO DE AMBIENTACIÓN", r=14)
    t, a = copy.get("ap_titular", ""), copy.get("ap_apoyo", "")
    panel = FH - int(FH * 0.52)
    alto = L.alto_texto(t, 28, 800, FW - 56, inter=1.12, max_lineas=4) + (L.alto_texto(a, 15, 500, FW - 56, max_lineas=3) + 10 if a else 0)
    ty = y + int(FH * 0.52) + max(40, (panel - alto) / 2)       # centrado en el panel oscuro
    h = L.texto(x + 28, ty, t, 28, 800, C["blanco"], ancho=FW - 56, align="center", inter=1.12, max_lineas=4)
    if a:
        L.texto(x + 28, ty + h + 10, a, 15, 500, C["caja"], ancho=FW - 56, align="center", max_lineas=3)
    L.circulo(x + FW / 2, y + int(FH * 0.52), 38, fill=C["claro"], line=C["linea"])
    L.texto(x + FW / 2 - 40, y + int(FH * 0.52) - 14, "SELLO DE\nCAMPAÑA", 9, 800, C["oscuro"], ancho=80, align="center", inter=1.3)


def _producto_b(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Foto protagonista: la foto del producto abre la pantalla y debajo van el titular, la oferta y los precios."""
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["claro"], line=C["linea"], r=14)
    marca = b["marca"] if b["marca"] and "multimarca" not in b["marca"].lower() else ""
    L.foto(x + 1, y + 1, FW - 2, 250, "FOTO DEL PRODUCTO", r=14)
    if marca:
        L.foto(x + 14, y + 14, 90, 26, f"LOGO {marca.upper()[:10]}", r=6, fill=C["claro"])
    cy = y + 264
    cy += L.texto(x + 20, cy, copy.get("pr_titular", ""), 26, 800, C["texto"], ancho=FW - 40, align="center", inter=1.12, max_lineas=3) + 8
    if copy.get("pr_oferta"):
        h = L.alto_texto(copy["pr_oferta"], 14, 700, FW - 76, max_lineas=2)
        L.rect(x + 24, cy, FW - 48, h + 16, fill=C["oscuro"], r=10)
        L.texto(x + 38, cy + 8, copy["pr_oferta"], 14, 700, C["blanco"], ancho=FW - 76, align="center", max_lineas=2)
        cy += h + 26
    cy += _precios(L, x, cy, b)
    if copy.get("pr_detalle"):
        L.texto(x + 24, cy, copy["pr_detalle"], 13, 600, C["oscuro"], ancho=FW - 48, align="center", max_lineas=4)
    _pie_pantalla(L, x, y, copy, grupo, cy)


def _producto_c(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Precio primero: el precio grande arriba, luego la oferta y, al final, la foto."""
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["claro"], line=C["linea"], r=14)
    cy = y + 22
    marca = b["marca"] if b["marca"] and "multimarca" not in b["marca"].lower() else ""
    if marca:
        L.foto(x + FW / 2 - 48, cy, 96, 26, f"LOGO {marca.upper()[:10]}", r=6)
        cy += 38
    if b["pvp_oferta"] or b["pvp_tmc"]:
        cy += _precios(L, x, cy, b, grande=True)
    cy += L.texto(x + 20, cy, copy.get("pr_titular", ""), 24, 800, C["texto"], ancho=FW - 40, align="center", inter=1.12, max_lineas=3) + 8
    if copy.get("pr_oferta"):
        h = L.alto_texto(copy["pr_oferta"], 14, 700, FW - 76, max_lineas=2)
        L.rect(x + 24, cy, FW - 48, h + 16, fill=C["oscuro"], r=10)
        L.texto(x + 38, cy + 8, copy["pr_oferta"], 14, 700, C["blanco"], ancho=FW - 76, align="center", max_lineas=2)
        cy += h + 26
    base = _pie_pantalla(L, x, y, copy, grupo, cy)
    if copy.get("pr_detalle"):
        cy += L.texto(x + 24, cy, copy["pr_detalle"], 13, 600, C["oscuro"], ancho=FW - 48, align="center", max_lineas=4) + 8
    alto = max(90, base - cy - 10)
    L.foto(x + 28, cy + 2, FW - 56, alto - 6, "FOTO DEL PRODUCTO", r=10)


def _cierre_b(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Cierre en claro: logo pequeño, invitación y botón grande."""
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["claro"], line=C["linea"], r=14)
    L.circulo(x + FW / 2, y + 96, 52, fill=C["caja"], line=C["linea"])
    L.texto(x + FW / 2 - 50, y + 90, "LOGO", 11, 800, C["suave"], ancho=100, align="center")
    h = L.texto(x + 24, y + 190, copy.get("ci_texto", ""), 22, 800, C["texto"], ancho=FW - 48, align="center", max_lineas=4)
    if copy.get("ci_url"):
        L.rect(x + 36, y + 190 + h + 18, FW - 72, 52, fill=C["oscuro"], r=26)
        L.texto(x + 36, y + 190 + h + 34, copy["ci_url"], 15, 800, C["blanco"], ancho=FW - 72, align="center")
    ly = y + FH - 170
    L.texto(x + 24, ly - 18, "LEGALES · texto fijo del cliente", 9, 700, C["linea"])
    for i, w in enumerate((1, .96, 1, .9, .98, .7)):
        L.rect(x + 24, ly + i * 13, (FW - 48) * w, 6, fill=C["trazo"], r=3)
    L.rect(x, y + FH - 28, FW, 28, fill=C["oscuro"], r=14, esquinas=(False, False, True, True))
    L.texto(x + 8, y + FH - 21, X.vigencia_franja(b["vigencia"]), 11, 800, C["blanco"], ancho=FW - 16, align="center")


def _cierre_c(L: Lienzo, x, y, copy: dict, grupo: list[dict]):
    """Cierre con foto: media pantalla de foto y debajo la invitación, el botón y los legales."""
    b = grupo[0]
    L.rect(x, y, FW, FH, fill=C["oscuro"], line=C["linea"], r=14)
    L.foto(x + 1, y + 1, FW - 2, int(FH * 0.42), "FOTO DE CIERRE", r=14)
    ty = y + int(FH * 0.42) + 22
    h = L.texto(x + 24, ty, copy.get("ci_texto", ""), 19, 700, C["blanco"], ancho=FW - 48, align="center", max_lineas=3)
    if copy.get("ci_url"):
        L.rect(x + 36, ty + h + 12, FW - 72, 40, fill=C["caja"], r=20)
        L.texto(x + 36, ty + h + 24, copy["ci_url"], 14, 800, C["texto"], ancho=FW - 72, align="center")
    ly = y + FH - 112
    L.texto(x + 24, ly - 16, "LEGALES · texto fijo del cliente", 9, 700, C["linea"])
    for i, w in enumerate((1, .96, 1, .9)):
        L.rect(x + 24, ly + i * 13, (FW - 48) * w, 6, fill=C["suave"], r=3)
    L.texto(x + 16, y + FH - 30, X.vigencia_franja(b["vigencia"]), 12, 800, C["blanco"], ancho=FW - 32, align="center")


_PANTALLAS = [
    (_pantalla_apertura, _pantalla_producto, _pantalla_cierre),
    (_apertura_b, _producto_b, _cierre_b),
    (_apertura_c, _producto_c, _cierre_c),
]


def digital_png(copy: dict, grupo: list[dict], titulo: str = "", diag: int = 0) -> bytes:
    """Las 3 pantallas de una dinámica digital, con la nota de armado debajo. diag: cuál de las diagramaciones."""
    gap, mx = 28, 28
    nota = _nota_diseno(grupo)
    w = mx * 2 + FW * 3 + gap * 2
    pie = 70 if nota else 28
    h = 92 + FH + pie
    L = Lienzo(w, h)
    L.texto(mx, 20, "DIGITAL", 11, 800, C["suave"])
    L.texto(mx, 36, titulo or _nombre(grupo), 17, 800, C["texto"], ancho=w - mx * 2, max_lineas=1)
    top = 92
    pantallas = _PANTALLAS[diag % len(_PANTALLAS)]
    nombre_d = nombre_diagramacion("digital", diag)[0]
    L.texto(w - mx - 260, 22, f"Diagramación {chr(65 + diag % len(_PANTALLAS))} · {nombre_d}", 11, 700, C["suave"], ancho=260, align="right")
    for i, (nombre, fn) in enumerate(zip(("APERTURA", "PRODUCTO Y OFERTA", "CIERRE"), pantallas)):
        x = mx + i * (FW + gap)
        _marco(L, x, top - 24, i + 1, nombre)
        fn(L, x, top, copy, grupo)
        if i < 2:
            L.texto(x + FW + 4, top + FH / 2 - 12, "›", 22, 800, C["linea"], ancho=gap - 8, align="center")
    if nota:
        L.rect(mx, top + FH + 14, w - mx * 2, 44, fill=C["blanco"], line=C["trazo"], r=8)
        L.etiqueta(mx + 10, top + FH + 25, "NOTA PARA DISEÑO")
        L.texto(mx + 134, top + FH + 25, nota, 12, 600, C["oscuro"], ancho=w - mx * 2 - 150, max_lineas=2)
    return L.png()


# ---------------------------------------------------------------------------- WHATSAPP
def whatsapp_png(copy: dict, grupo: list[dict], titulo: str = "", diag: int = 0) -> bytes:
    """El arte cuadrado de WhatsApp en grises: titular arriba, la oferta, la foto, el llamado de cierre, la vigencia y los legales.
    El arte lo manda el cliente o lo hace el equipo; aquí solo se ve dónde va cada texto."""
    mx, art, gap, nw = 28, 440, 26, 220
    w = mx * 2 + art + gap + nw
    top, p = 66, 14
    h = top + art + 30
    L = Lienzo(w, h)
    L.texto(mx, 18, "WHATSAPP", 11, 800, C["suave"])
    L.texto(mx, 34, titulo or _nombre(grupo), 17, 800, C["texto"], ancho=w - mx * 2, max_lineas=1)
    L.rect(mx, top, art, art, fill=C["panel"], line=C["linea"], r=4, ancho=1.5)
    x, iw = mx + p, art - 2 * p
    y = top + p
    # titular
    tit = (copy.get("titular") or "").strip()
    medida = Lienzo(10, 10, seco=True)
    alto_t = min(78, max(44, medida.texto(0, 0, tit or " ", 14, 800, ancho=iw - 24, inter=1.22, max_lineas=3) + 22))
    L.rect(x, y, iw, alto_t, fill=C["oscuro"], r=10)
    L.texto(x + 12, y + 10, tit, 14, 800, C["blanco"], ancho=iw - 24, inter=1.22, max_lineas=3, align="center")
    y += alto_t + 10
    # oferta
    oferta = (copy.get("oferta") or "").strip()
    px = 28 if len(oferta) <= 22 else 20 if len(oferta) <= 40 else 15
    alto_o = max(54, medida.texto(0, 0, oferta or " ", px, 800, ancho=iw - 24, inter=1.15, max_lineas=2) + 22)
    L.rect(x, y, iw, alto_o, fill=C["blanco"], line=C["trazo"], r=8)
    L.texto(x + 12, y + (alto_o - medida.texto(0, 0, oferta or " ", px, 800, ancho=iw - 24, inter=1.15, max_lineas=2)) / 2, oferta, px, 800, C["texto"], ancho=iw - 24, inter=1.15, max_lineas=2, align="center")
    y += alto_o + 10
    # foto, cierre, vigencia y legales (alturas fijas al fondo)
    pie = 8 + 36 + 8 + 20 + 6 + 38
    foto_h = max(80, top + art - p - pie - y)
    L.foto(x, y, iw, foto_h, "FOTO DEL PRODUCTO", r=8)
    y += foto_h + 8
    cierre = (copy.get("cierre") or "").strip()
    L.rect(x, y, iw - 58, 36, fill=C["oscuro"], r=8)
    L.texto(x + 8, y + 9, cierre, 15, 800, C["blanco"], ancho=iw - 74, align="center", max_lineas=1)
    L.circulo(x + iw - 24, y + 18, 19, fill=C["caja"], line=C["linea"])
    L.texto(x + iw - 48, y + 13, "LOGO", 8, 800, C["suave"], ancho=48, align="center")
    y += 36 + 8
    vig = X.vigencia_franja(grupo[0].get("vigencia", "")) if grupo else ""
    L.texto(x, y, vig or "VÁLIDO DEL … AL …", 11, 800, C["oscuro"], ancho=iw, align="center", max_lineas=1)
    y += 20 + 6
    for i, ww in enumerate((1, .97, 1, .7)):
        L.rect(x, y + i * 9, iw * ww, 5, fill=C["suave"], r=2)
    # notas de armado
    nx = mx + art + gap
    yy = top + 4
    for etq, txt in (("ARTE", "Imagen cuadrada. La manda el cliente o la hace el equipo."),
                     ("TITULAR", "Franja de arriba: el producto o las categorías."),
                     ("OFERTA", "El precio o el descuento, lo más grande del arte."),
                     ("CIERRE", "El llamado de abajo. Va con el logo de la marca."),
                     ("FIJO", "La vigencia y los legales los pone el cliente.")):
        L.etiqueta(nx, yy, etq)
        yy += 24 + L.texto(nx, yy + 24, txt, 11, 500, C["suave"], ancho=nw, inter=1.35) + 12
    nota = _nota_diseno(grupo)
    if nota:
        alto_n = L.alto_texto(nota, 11, 600, nw - 16, inter=1.3)
        L.rect(nx, yy, nw, alto_n + 28, fill=C["blanco"], line=C["linea"], r=6)
        L.etiqueta(nx + 8, yy + 7, "NOTA PARA DISEÑO", px=8, peso=800)
        L.texto(nx + 8, yy + 25, nota, 11, 600, C["oscuro"], ancho=nw - 16, inter=1.3)
    return L.png()


# ---------------------------------------------------------------------------- MAIL
MW, GUT, MARG = 600, 190, 24


def _franja_vigencia(L: Lienzo, x, y, w, b):
    L.rect(x, y, w, 26, fill=C["oscuro"], r=12, esquinas=(False, False, True, True))
    L.texto(x + 6, y + 7, X.vigencia_franja(b["vigencia"]), 11, 800, C["blanco"], ancho=w - 12, align="center")
    return 26


def _bloque_llamado(L: Lienzo, x, y, grupo: list[dict], copy: dict, n: int) -> int:
    b, w = grupo[0], MW - 32
    x0 = x + 16
    titular, texto = copy.get(f"b{n}_titular", ""), copy.get(f"b{n}_texto", "")
    h_t = L.alto_texto(titular, 24, 800, w - 40, inter=1.12, max_lineas=3)
    h_x = L.alto_texto(texto, 14, 500, w - 60, max_lineas=6)
    alto = 18 + h_t + 10 + h_x + 14 + 32 + 14 + 120 + 14
    L.rect(x0, y, w, alto + 26, fill=C["claro"], line=C["linea"], r=12)
    cy = y + 18
    cy += L.texto(x0 + 20, cy, titular, 24, 800, C["texto"], ancho=w - 40, align="center", inter=1.12, max_lineas=3) + 10
    cy += L.texto(x0 + 30, cy, texto, 14, 500, C["oscuro"], ancho=w - 60, align="center", max_lineas=6) + 14
    for i in range(6):
        L.foto(x0 + 20 + i * ((w - 40 - 5 * 8) / 6 + 8), cy, (w - 40 - 5 * 8) / 6, 28, "logo", r=5)
    cy += 42
    L.foto(x0 + 20, cy, w - 40, 120, "FOTO DE PRODUCTOS · MULTIMARCA", r=8)
    _franja_vigencia(L, x0, y + alto, w, b)
    return alto + 26


def _caja_producto_fondo(L, x0, y, w, grupo, copy, n) -> int:
    """Calcula el alto del bloque de producto sin dibujar (se usa para pintar el fondo antes del contenido)."""
    b = grupo[0]
    izq = 296
    h = 14
    if copy.get(f"b{n}_titular"):
        h += L.alto_texto(copy[f"b{n}_titular"], 13, 700, izq, max_lineas=2) + 4
    ys = h
    if b["pvp_oferta"] or b["pvp_regular"]:
        h += 14 + 30 * 1.1 + 4
        if b["pvp_regular"] and b["pvp_oferta"]:
            h += 24
    h += L.alto_texto(_nombre(grupo), 16, 800, izq, max_lineas=3) + 4
    if copy.get(f"b{n}_texto"):
        h += L.alto_texto(copy[f"b{n}_texto"], 13, 500, izq, max_lineas=3) + 4
    for t in _bullets(grupo) + [t for t in (_unidades(b["unidades"]), _garantia(b["garantia"])) if t]:
        h += L.alto_texto("• " + t, 12, 500, izq, max_lineas=2, inter=1.3)
    if _solo_tiendas(grupo):
        h += 12 + 3
    izquierda = h
    derecha = ys + 142 + (60 if b["pvp_tmc"] else 0)
    if (b["marca"] and "multimarca" not in b["marca"].lower()):
        derecha = max(derecha, 38 + 142 + (60 if b["pvp_tmc"] else 0))
    return int(max(izquierda, derecha) + 12)


def _portada(L: Lienzo, mx, y, copy: dict, hero: int) -> int:
    """La portada del mail en una de sus tres formas. Devuelve su alto."""
    t, a = copy.get("hero_titular", ""), copy.get("hero_apoyo", "")
    if hero == 1:       # dividida: foto a la izquierda, titular a la derecha
        alto, mitad = 270, MW // 2
        L.rect(mx, y, MW, alto, fill=C["blanco"], line=C["linea"])
        L.foto(mx, y, mitad, alto, "FOTO DE PORTADA")
        L.rect(mx + mitad, y, MW - mitad, alto, fill=C["claro"], line=C["linea"])
        h = L.alto_texto(t, 28, 800, MW - mitad - 48, inter=1.1, max_lineas=5)
        ha = L.alto_texto(a, 15, 500, MW - mitad - 48, max_lineas=3)
        yy = y + (alto - h - (ha + 12 if a else 0)) / 2
        yy += L.texto(mx + mitad + 24, yy, t, 28, 800, C["texto"], ancho=MW - mitad - 48, align="left", inter=1.1, max_lineas=5) + 12
        if a:
            L.texto(mx + mitad + 24, yy, a, 15, 500, C["suave"], ancho=MW - mitad - 48, align="left", max_lineas=3)
        L.circulo(mx + 62, y + alto - 56, 40, fill=C["oscuro"])
        L.texto(mx + 28, y + alto - 70, "SELLO DE\nCAMPAÑA", 9, 800, C["blanco"], ancho=68, align="center", inter=1.3)
        return alto
    if hero == 2:       # banda de titular sobre la foto
        ht = L.alto_texto(t, 28, 800, MW - 80, inter=1.1, max_lineas=3)
        ha = L.alto_texto(a, 15, 500, MW - 80, max_lineas=2)
        banda = ht + (ha + 8 if a else 0) + 40
        L.rect(mx, y, MW, banda, fill=C["oscuro"])
        h = L.texto(mx + 40, y + 20, t, 28, 800, C["blanco"], ancho=MW - 80, align="center", inter=1.1, max_lineas=3)
        if a:
            L.texto(mx + 40, y + 20 + h + 8, a, 15, 500, C["caja"], ancho=MW - 80, align="center", max_lineas=2)
        L.foto(mx, y + banda, MW, 230, "FOTO DE PORTADA")
        L.circulo(mx + MW - 62, y + banda + 230 - 56, 40, fill=C["oscuro"])
        L.texto(mx + MW - 96, y + banda + 230 - 70, "SELLO DE\nCAMPAÑA", 9, 800, C["blanco"], ancho=68, align="center", inter=1.3)
        return banda + 230
    L.rect(mx, y, MW, 270, fill=C["blanco"], line=C["linea"])         # clásica
    L.foto(mx, y, MW, 270, "FOTO / FONDO DE PORTADA")
    ht = L.alto_texto(t, 30, 800, MW - 160, inter=1.1, max_lineas=3)
    ha = L.alto_texto(a, 15, 500, MW - 160, max_lineas=2)
    caja = ht + (ha + 8 if ha else 0) + 32
    L.rect(mx + 40, y + 24, MW - 80, caja, fill=C["blanco"], line=C["linea"], r=12)
    h = L.texto(mx + 60, y + 40, t, 30, 800, C["texto"], ancho=MW - 120, align="center", inter=1.1, max_lineas=3)
    if a:
        L.texto(mx + 60, y + 40 + h + 8, a, 15, 500, C["suave"], ancho=MW - 120, align="center", max_lineas=2)
    L.circulo(mx + MW - 62, y + 270 - 56, 40, fill=C["oscuro"])
    L.texto(mx + MW - 96, y + 270 - 70, "SELLO DE\nCAMPAÑA", 9, 800, C["blanco"], ancho=68, align="center", inter=1.3)
    return 270


def _producto_arriba(L: Lienzo, x, y, grupo: list[dict], copy: dict, n: int) -> int:
    """Bloque de producto con la foto arriba y el texto debajo. Devuelve el alto del contenido (sin la franja de vigencia)."""
    b, w = grupo[0], MW - 32
    x0 = x + 16
    ancho = w - 28
    marca = b["marca"] if b["marca"] and "multimarca" not in b["marca"].lower() else ""
    L.foto(x0 + 14, y + 14, ancho, 150, "FOTO DEL PRODUCTO", r=8)
    if marca:
        L.foto(x0 + 24, y + 24, 84, 22, f"LOGO {marca.upper()[:9]}", r=5, fill=C["claro"])
    cy = y + 178
    kicker = copy.get(f"b{n}_titular", "")
    if kicker:
        cy += L.texto(x0 + 14, cy, kicker, 13, 700, C["suave"], ancho=ancho, max_lineas=2) + 4
    if b["pvp_oferta"] or b["pvp_regular"]:
        L.texto(x0 + 14, cy, "Precio ahora", 11, 500, C["suave"])
        h = L.texto(x0 + 14, cy + 14, X.pesos(b["pvp_oferta"] or b["pvp_regular"]), 30, 800, C["texto"], ancho=260, inter=1.1)
        if b["pvp_regular"] and b["pvp_oferta"]:
            L.texto(x0 + 14, cy + 14 + h + 1, "Precio regular", 11, 500, C["suave"])
            L.texto(x0 + 94, cy + 14 + h, X.pesos(b["pvp_regular"]), 14, 600, C["suave"], tachado=True)
            h += 24
        if b["pvp_tmc"]:
            L.rect(x0 + w - 14 - 210, cy + 4, 210, 54, fill=C["oscuro"], r=10)
            L.texto(x0 + w - 14 - 210, cy + 11, X.pesos(b["pvp_tmc"]), 20, 800, C["blanco"], ancho=210, align="center")
            L.texto(x0 + w - 14 - 210, cy + 36, "Pagando con Tarjeta Cencosud", 9, 600, C["caja"], ancho=210, align="center")
            h = max(h, 58)
        cy += 14 + h + 6
    cy += L.texto(x0 + 14, cy, _nombre(grupo), 16, 800, C["texto"], ancho=ancho, max_lineas=3) + 4
    if copy.get(f"b{n}_texto"):
        cy += L.texto(x0 + 14, cy, copy[f"b{n}_texto"], 13, 500, C["oscuro"], ancho=ancho, max_lineas=3) + 4
    for tb in _bullets(grupo) + [u for u in (_unidades(b["unidades"]), _garantia(b["garantia"])) if u]:
        cy += L.texto(x0 + 14, cy, "• " + tb, 12, 500, C["oscuro"], ancho=ancho, max_lineas=2, inter=1.3)
    if _solo_tiendas(grupo):
        cy += L.texto(x0 + 14, cy + 3, "Precio solo válido en tiendas", 10, 600, C["suave"], ancho=ancho) + 3
    return int(cy - y + 12)


def mail_png(copy: dict, dinamicas: list[list[dict]], titulo: str = "", diag: int = 0, mapa: dict | None = None) -> bytes:
    """El mail completo: portada, un bloque por dinámica, botón, beneficios y pie. Notas de armado a la izquierda.
    diag: 0 clásica · 1 portada dividida y foto a la izquierda · 2 banda de titular y foto arriba.
    mapa: si se pasa un dict, se llena con dónde queda cada parte del mail (en unidades del lienzo): sirve para seguir el boceto
    mientras se lee el copy y para recortar un bloque en la PPT."""
    diag = diag % 3
    ancho = MARG + GUT + MW + MARG
    est = 1000 + sum((520 if not g[0]["llamado"] else 420) + (200 if diag == 2 else 0) for g in dinamicas)
    L = Lienzo(ancho, est)
    mx = MARG + GUT
    # encabezado informativo
    L.texto(MARG, 18, "MAIL", 11, 800, C["suave"])
    L.texto(MARG, 34, titulo or "Mail del fin de semana", 17, 800, C["texto"], ancho=ancho - 2 * MARG, max_lineas=1)
    L.rect(MARG, 66, ancho - 2 * MARG, 64, fill=C["blanco"], line=C["trazo"], r=8)
    L.etiqueta(MARG + 10, 76, "ASUNTO")
    L.texto(MARG + 98, 76, copy.get("asunto", ""), 13, 700, C["texto"], ancho=ancho - 2 * MARG - 112, max_lineas=1)
    L.etiqueta(MARG + 10, 102, "PREHEADER")
    L.texto(MARG + 98, 102, copy.get("preheader", ""), 13, 500, C["oscuro"], ancho=ancho - 2 * MARG - 112, max_lineas=1)
    y = 150
    top_mail = y
    # portada
    y += _portada(L, mx, y, copy, diag) + 14
    if mapa is not None:
        mapa.update({"mx": mx, "mw": MW, "marg": MARG, "ancho": ancho, "portada": [top_mail, y - 14], "bloques": []})
    L.texto(MARG, top_mail + 4, "PORTADA", 11, 800, C["oscuro"])
    L.texto(MARG, top_mail + 20, "Foto de fondo + titular.\nEl sello de campaña va\nsobre la foto.", 11, 500, C["suave"], ancho=GUT - 16, inter=1.35)
    # bloques
    for i, g in enumerate(dinamicas, 1):
        b = g[0]
        y0 = y
        if b["llamado"]:
            alto = _bloque_llamado(L, mx, y, g, copy, i)
        else:
            if diag == 2:       # foto arriba: se mide primero para pintar el fondo con su alto
                altura = _producto_arriba(Lienzo(MW, 10, seco=True), mx, 0, g, copy, i)
                L.rect(mx + 16, y, MW - 32, altura + 26, fill=C["claro"], line=C["linea"], r=12)
                _producto_arriba(L, mx, y, g, copy, i)
            else:
                altura = _caja_producto_fondo(L, mx + 16, y, MW - 32, g, copy, i)
                L.rect(mx + 16, y, MW - 32, altura + 26, fill=C["claro"], line=C["linea"], r=12)
                _contenido_producto(L, mx, y, g, copy, i, foto_izq=(diag == 1))
            _franja_vigencia(L, mx + 16, y + altura, MW - 32, b)
            alto = altura + 26
        # nota lateral
        L.etiqueta(MARG, y0 + 2, f"BLOQUE {i}")
        L.texto(MARG, y0 + 24, "Llamado · varias marcas" if b["llamado"] else "Producto", 12, 800, C["oscuro"], ancho=GUT - 16)
        meta = " · ".join(t for t in (f"Sección {b['seccion']}" if b["seccion"] else "", f"Foto: {b['foto']}" if b["foto"] else "") if t)
        yy = y0 + 42
        if meta:
            yy += L.texto(MARG, yy, meta, 11, 500, C["suave"], ancho=GUT - 16, inter=1.35) + 4
        nota = _nota_diseno(g)
        if nota:
            alto_n = L.alto_texto(nota, 11, 600, GUT - 36, inter=1.3)
            L.rect(MARG, yy, GUT - 16, alto_n + 28, fill=C["blanco"], line=C["linea"], r=6)
            L.etiqueta(MARG + 8, yy + 7, "NOTA PARA DISEÑO", px=8, peso=800)
            L.texto(MARG + 8, yy + 25, nota, 11, 600, C["oscuro"], ancho=GUT - 32, inter=1.3)
        if mapa is not None:
            mapa["bloques"].append([y0, y0 + alto + 14])
        y += alto + 16
    # botón
    y += 6
    y_boton = y
    L.rect(mx + 150, y, 300, 46, fill=C["oscuro"], r=23)
    L.texto(mx + 150, y + 14, copy.get("cta", "¡Visítanos!"), 17, 800, C["blanco"], ancho=300, align="center")
    L.texto(MARG, y + 4, "BOTÓN", 11, 800, C["oscuro"])
    L.texto(MARG, y + 20, "Lleva al sitio de la marca.", 11, 500, C["suave"], ancho=GUT - 16)
    y += 46 + 22
    # beneficios
    L.rect(mx, y, MW, 62, fill=C["blanco"], line=C["trazo"])
    for i, t in enumerate(("Calidad", "Fácil y seguro", "Exclusividad", "Entrega en tu ciudad")):
        cx = mx + MW / 8 + i * MW / 4
        L.circulo(cx, y + 20, 11, fill=C["caja"], line=C["linea"])
        L.texto(cx - 60, y + 38, t, 11, 700, C["oscuro"], ancho=120, align="center")
    L.texto(MARG, y + 4, "BENEFICIOS", 11, 800, C["oscuro"])
    L.texto(MARG, y + 20, "Franja fija de la marca.", 11, 500, C["suave"], ancho=GUT - 16)
    y += 62
    # pie
    L.rect(mx, y, MW, 190, fill=C["panel"], line=C["trazo"])
    L.texto(mx, y + 14, "Síguenos en", 12, 700, C["oscuro"], ancho=MW, align="center")
    for i, t in enumerate(("Facebook", "TikTok", "Instagram", "YouTube")):
        cx = mx + MW / 2 - 135 + i * 90
        L.circulo(cx, y + 54, 15, fill=C["caja"], line=C["linea"])
        L.texto(cx - 40, y + 74, t, 9, 600, C["suave"], ancho=80, align="center")
    L.texto(mx + 20, y + 100, "LEGALES Y CONTACTO · texto fijo del cliente", 9, 700, C["linea"])
    for i, w in enumerate((1, .97, 1, .92, 1, .6)):
        L.rect(mx + 20, y + 116 + i * 12, (MW - 40) * w, 6, fill=C["suave"], r=3)
    L.texto(MARG, y + 4, "PIE", 11, 800, C["oscuro"])
    L.texto(MARG, y + 20, "Redes y legales: texto\nfijo del cliente.", 11, 500, C["suave"], ancho=GUT - 16, inter=1.35)
    L.texto(ancho - MARG - 260, 20, f"Diagramación {chr(65 + diag)} · {nombre_diagramacion('mail', diag)[0]}", 11, 700, C["suave"], ancho=260, align="right")
    y += 190 + 28
    if mapa is not None:
        mapa.update({"alto": min(y, L.h), "cierre": [y_boton, min(y, L.h)], "escala": S})
    return L.png(recorte_alto=y)


def _contenido_producto(L: Lienzo, x, y, grupo: list[dict], copy: dict, n: int, foto_izq: bool = False):
    """Dibuja el contenido del bloque de producto sobre su fondo (mismas medidas que _caja_producto_fondo).
    foto_izq: la foto y el precio con tarjeta van a la izquierda y el texto a la derecha."""
    b, w = grupo[0], MW - 32
    x0, izq = x + 16, 296
    rw0 = w - izq - 42
    tx = x0 + 14 + (rw0 + 14 if foto_izq else 0)      # dónde empieza la columna de texto
    cy = y + 14
    kicker = copy.get(f"b{n}_titular", "")
    if kicker:
        cy += L.texto(tx, cy, kicker, 13, 700, C["suave"], ancho=izq, max_lineas=2) + 4
    ys = cy
    if b["pvp_oferta"] or b["pvp_regular"]:
        L.texto(tx, cy, "Precio ahora", 11, 500, C["suave"])
        cy += 14
        cy += L.texto(tx, cy, X.pesos(b["pvp_oferta"] or b["pvp_regular"]), 30, 800, C["texto"], ancho=izq, inter=1.1) + 4
        if b["pvp_regular"] and b["pvp_oferta"]:
            L.texto(tx, cy + 1, "Precio regular", 11, 500, C["suave"])
            L.texto(tx + 80, cy, X.pesos(b["pvp_regular"]), 14, 600, C["suave"], tachado=True)
            cy += 24
    cy += L.texto(tx, cy, _nombre(grupo), 16, 800, C["texto"], ancho=izq, max_lineas=3) + 4
    if copy.get(f"b{n}_texto"):
        cy += L.texto(tx, cy, copy[f"b{n}_texto"], 13, 500, C["oscuro"], ancho=izq, max_lineas=3) + 4
    for t in _bullets(grupo) + [t for t in (_unidades(b["unidades"]), _garantia(b["garantia"])) if t]:
        cy += L.texto(tx, cy, "• " + t, 12, 500, C["oscuro"], ancho=izq, max_lineas=2, inter=1.3)
    if _solo_tiendas(grupo):
        L.texto(tx, cy + 3, "Precio solo válido en tiendas", 10, 600, C["suave"], ancho=izq)
    rx, rw = (x0 + 14 if foto_izq else x0 + izq + 28), rw0
    marca = b["marca"] if b["marca"] and "multimarca" not in b["marca"].lower() else ""
    ry = ys
    if marca:
        L.foto(x0 + w - 14 - 84, y + 10, 84, 22, f"LOGO {marca.upper()[:9]}", r=5)
        ry = max(ry, y + 38)
    L.foto(rx, ry, rw, 132, "FOTO DEL PRODUCTO", r=8)
    ry += 142
    if b["pvp_tmc"]:
        L.rect(rx, ry, rw, 52, fill=C["oscuro"], r=10)
        L.texto(rx, ry + 8, X.pesos(b["pvp_tmc"]), 20, 800, C["blanco"], ancho=rw, align="center")
        L.texto(rx, ry + 33, "Pagando con Tarjeta Cencosud", 9, 600, C["caja"], ancho=rw, align="center")


# ---------------------------------------------------------------------------- REDES SOCIALES (Metro)
# Tres formatos con el mismo ancho: Video post (3 imágenes cuadradas) y Story/Reel e In feed (4 escenas verticales 9:16).
# Cada escena lleva su texto en pantalla y, dentro de la escena, la nota de qué se ve. La locución va debajo (en la PPT va en su tabla).
SOC_W, SOC_MX, SOC_GAP = 1128, 28, 24
SOC_SW, SOC_SH = 250, 444                                   # escena vertical
SOC_QW = (SOC_W - SOC_MX * 2 - SOC_GAP * 2) // 3            # imagen cuadrada del video post
FORMATOS_SOCIAL = {"video": "VIDEO POST", "story": "STORY / REEL", "feed": "IN FEED"}
_SOC_DETALLE = {"video": "3 imágenes cuadradas", "story": "4 escenas verticales", "feed": "4 escenas verticales"}


def _logo(L: Lienzo, cx, cy, d=44):
    """Marcador del logo de la marca: círculo con su rótulo."""
    L.circulo(cx, cy, d / 2, fill=C["claro"], line=C["linea"])
    L.texto(cx - d / 2, cy - 5, "LOGO", 8, 800, C["suave"], ancho=d, align="center")


def _banda(L: Lienzo, x, y, w, texto: str, px=14, max_lineas=4, fill=None, color=None) -> int:
    """Franja con el texto en pantalla (o la de cierre). Devuelve su alto."""
    if not (texto or "").strip():
        return 0
    medida = Lienzo(10, 10, seco=True)
    alto = medida.texto(0, 0, texto, px, 800, ancho=w - 20, inter=1.2, max_lineas=max_lineas) + 18
    L.rect(x, y, w, alto, fill=fill or C["oscuro"], r=9)
    L.texto(x + 10, y + 9, texto, px, 800, color or C["blanco"], ancho=w - 20, align="center", inter=1.2, max_lineas=max_lineas)
    return int(alto)


def _nota_visual(L: Lienzo, x, y, w, h, texto: str, rotulo="VISUAL"):
    """Qué se ve en la escena: tarjeta clara pegada al borde de abajo de la escena."""
    if not (texto or "").strip():
        return
    px = 10
    medida = Lienzo(10, 10, seco=True)
    alto = min(h - 10, medida.texto(0, 0, texto, px, 600, ancho=w - 28, inter=1.3, max_lineas=7) + 26)
    yy = y + h - alto - 8
    L.rect(x + 6, yy, w - 12, alto, fill=C["claro"], line=C["trazo"], r=7)
    L.texto(x + 14, yy + 5, rotulo, 7, 800, C["linea"])
    L.texto(x + 14, yy + 15, texto, px, 600, C["oscuro"], ancho=w - 28, inter=1.3, max_lineas=7)


def _cifras_dinamica(grupo: list[dict]) -> tuple[str, str]:
    """(porcentajes grandes, texto del cliente) para dibujar la dinámica: «45% o 40%» y «45% DTO TMC O 40% DTO EN ÁRBOLES…»."""
    b = grupo[0]
    t = re.sub(r"\s+", " ", str(b["texto_llamado"] if b.get("llamado") else (b.get("desc_folleto") or b.get("desc_sistema") or ""))).strip()
    pct = re.findall(r"\d{1,3}\s*%", t)[:2]
    return "  o  ".join(p.replace(" ", "") for p in pct), t


def _arte_dinamica(L: Lienzo, x, y, w, h, grupo: list[dict], etiqueta="ARTE DE LA DINÁMICA"):
    """El arte con el descuento. Lo arma diseño: aquí solo se ve dónde van las cifras, el producto y los legales."""
    grandes, t = _cifras_dinamica(grupo)
    L.rect(x, y, w, h, fill=C["panel"], line=C["linea"], r=10)
    cw, cx = w - 28, x + 14
    ch = min(h - 28, 190 if h < 400 else 250)
    cy = y + 14
    L.rect(cx, cy, cw, ch, fill=C["blanco"], line=C["linea"], r=12)
    L.etiqueta(cx + 8, cy + 8, etiqueta, px=7, peso=800)
    yy = cy + 28
    if grandes:
        yy += L.texto(cx + 8, yy, grandes, 24 if len(grandes) < 14 else 19, 800, C["texto"], ancho=cw - 16, align="center", inter=1.15, max_lineas=1) + 4
    yy += L.texto(cx + 10, yy, t, 9, 600, C["oscuro"], ancho=cw - 20, align="center", inter=1.25, max_lineas=4) + 6
    resto = cy + ch - yy - 8
    if resto > 28:
        L.foto(cx + 10, yy, cw - 20, resto, "FOTO DEL PRODUCTO", r=6)
    ly = cy + ch + 10
    if ly + 30 < y + h:
        L.texto(cx, ly, "LEGALES · texto fijo del cliente", 7, 700, C["linea"])
        for i, ww in enumerate((1, .94, 1, .8)):
            if ly + 12 + i * 8 < y + h - 6:
                L.rect(cx, ly + 12 + i * 8, cw * ww, 4, fill=C["trazo"], r=2)


def _escena(L: Lienzo, x, y, w, h, tipo: str, texto: str, visual: str, grupo: list[dict], vigencia: str = ""):
    """Una escena: 'foto' (escena de la historia), 'dinamica' (el arte con el descuento) o 'cierre'."""
    if tipo == "dinamica":
        _arte_dinamica(L, x, y, w, h, grupo)
        if texto:
            _banda(L, x + 14, y + h - 62 if visual else y + h - 56, w - 28, texto, 13, 2)
        _nota_visual(L, x, y, w, h - 0, visual)
        return
    L.rect(x, y, w, h, fill=C["panel"], line=C["linea"], r=10)
    L.foto(x + 1, y + 1, w - 2, h - 2, "FOTO / VIDEO", r=10)
    if tipo == "cierre":
        ay = y + 14
        ay += _banda(L, x + 12, ay, w - 24, texto, 12, 6) + 8
        L.rect(x + 28, ay, w - 56, 26, fill=C["caja"], line=C["linea"], r=13)
        L.texto(x + 28, ay + 7, "¡VISÍTANOS!", 11, 800, C["texto"], ancho=w - 56, align="center")
        _logo(L, x + w / 2, ay + 26 + 34, 44)
        if vigencia:
            L.rect(x + 12, y + h - 26, w - 24, 20, fill=C["oscuro"], r=6)
            L.texto(x + 12, y + h - 22, vigencia, 8, 800, C["blanco"], ancho=w - 24, align="center", max_lineas=1)
    else:
        _banda(L, x + 12, y + 14, w - 24, texto, 13, 4)
    _nota_visual(L, x, y, w, h - (30 if tipo == "cierre" and vigencia else 0), visual)


def _fila_video(L: Lienzo, y, copy: dict, grupo: list[dict], vigencia: str) -> int:
    """Las 3 imágenes cuadradas del video post. Devuelve la y donde terminan."""
    q = SOC_QW
    xs = [SOC_MX + i * (q + SOC_GAP) for i in range(3)]
    for x, (n, nombre) in zip(xs, enumerate(("INICIO", "LA DINÁMICA", "CIERRE"), 1)):
        _marco(L, x, y, n, nombre)
    y += 26
    # 1 · inicio
    L.rect(xs[0], y, q, q, fill=C["panel"], line=C["linea"], r=10)
    L.foto(xs[0] + 1, y + 1, q - 2, q - 2, "FOTO / VIDEO DE AMBIENTE", r=10)
    ay = y + 18 + _banda(L, xs[0] + 18, y + 18, q - 36, copy.get("vp_inicio", ""), 18, 3)
    _logo(L, xs[0] + q - 36, y + q - 36, 44)
    # 2 · la dinámica
    _arte_dinamica(L, xs[1], y, q, q, grupo)
    # 3 · cierre
    L.rect(xs[2], y, q, q, fill=C["oscuro"], line=C["linea"], r=10)
    medida = Lienzo(10, 10, seco=True)
    t = copy.get("vp_cierre", "")
    ty = y + 26
    ty += L.texto(xs[2] + 22, ty, t, 17, 800, C["blanco"], ancho=q - 44, align="center", inter=1.2, max_lineas=6) + 14
    L.rect(xs[2] + 50, ty, q - 100, 34, fill=C["caja"], r=17)
    L.texto(xs[2] + 50, ty + 10, "¡VISÍTANOS!", 14, 800, C["texto"], ancho=q - 100, align="center")
    _logo(L, xs[2] + q / 2, y + q - 70, 44)
    if vigencia:
        L.rect(xs[2] + 14, y + q - 26, q - 28, 18, fill=C["claro"], r=6)
        L.texto(xs[2] + 14, y + q - 23, vigencia, 9, 800, C["texto"], ancho=q - 28, align="center", max_lineas=1)
    return y + q


def _fila_escenas(L: Lienzo, y, copy: dict, grupo: list[dict], vigencia: str, p: str) -> int:
    """Las 4 escenas verticales de un Story/Reel (p='sr') o de un In feed (p='if')."""
    w, h = SOC_SW, SOC_SH
    gap = (SOC_W - SOC_MX * 2 - w * 4) // 3
    for i, nombre in enumerate(("ESCENA 1", "ESCENA 2", "LA DINÁMICA", "CIERRE")):
        _marco(L, SOC_MX + i * (w + gap), y, i + 1, nombre)
    y += 26
    esc = [("foto", copy.get(f"{p}_1_pantalla", ""), copy.get(f"{p}_1_visual", "")),
           ("foto", copy.get(f"{p}_2_pantalla", ""), copy.get(f"{p}_2_visual", "")),
           ("dinamica", copy.get(f"{p}_3_pantalla", ""), copy.get(f"{p}_3_visual", "")),
           ("cierre", copy.get(f"{p}_4_pantalla", ""), copy.get(f"{p}_4_visual", ""))]
    for i, (tipo, texto, visual) in enumerate(esc):
        _escena(L, SOC_MX + i * (w + gap), y, w, h, tipo, texto, visual, grupo, vigencia)
    return y + h


def _caja_locucion(L: Lienzo, y, texto: str) -> int:
    if not (texto or "").strip():
        return y
    w = SOC_W - SOC_MX * 2
    alto = L.alto_texto(texto, 12, 500, w - 110, inter=1.35, max_lineas=5) + 22
    L.rect(SOC_MX, y + 14, w, alto, fill=C["blanco"], line=C["trazo"], r=8)
    L.etiqueta(SOC_MX + 10, y + 14 + (alto - 19) / 2, "LOCUCIÓN")
    L.texto(SOC_MX + 100, y + 25, texto, 12, 500, C["oscuro"], ancho=w - 110, inter=1.35, max_lineas=5)
    return int(y + 14 + alto)


def social_png(copy: dict, grupo: list[dict], titulo: str = "", formato: str = "todo", con_locucion: bool = True, con_titulo: bool = True, fondo: str = C["pagina"]) -> bytes:
    """Los bocetos de redes de una dinámica de Metro. formato: 'video', 'story', 'feed' o 'todo' (los tres, uno bajo otro).
    En la PPT se pide cada formato por separado, sin título y sin locución (ya van en la lámina)."""
    formatos = tuple(FORMATOS_SOCIAL) if formato == "todo" else (formato if formato in FORMATOS_SOCIAL else "video",)
    vig = X.vigencia_franja(grupo[0].get("vigencia", "")) if grupo else ""
    nota = _nota_diseno(grupo) if con_titulo else ""

    def pintar(L: Lienzo | None) -> int:
        L = L or Lienzo(SOC_W, 4000, seco=True)
        y = 20
        if con_titulo:
            L.texto(SOC_MX, y, "REDES SOCIALES", 11, 800, C["suave"])
            L.texto(SOC_MX, y + 16, titulo or _nombre(grupo), 17, 800, C["texto"], ancho=SOC_W - SOC_MX * 2, max_lineas=1)
            y += 62
        for k, f in enumerate(formatos):
            if con_titulo:
                L.etiqueta(SOC_MX, y, FORMATOS_SOCIAL[f])
                L.texto(SOC_MX + L.ancho_texto(FORMATOS_SOCIAL[f], 10, 700) + 24, y + 3, _SOC_DETALLE[f], 11, 600, C["suave"])
                y += 26
            y = (_fila_video(L, y, copy, grupo, vig) if f == "video" else _fila_escenas(L, y, copy, grupo, vig, "sr" if f == "story" else "if"))
            if con_locucion:
                y = _caja_locucion(L, y, copy.get({"video": "vp_locucion", "story": "sr_locucion", "feed": "if_locucion"}[f], ""))
            y += 34 if k < len(formatos) - 1 else 0
        if nota:
            alto = L.alto_texto(nota, 12, 600, SOC_W - SOC_MX * 2 - 150, inter=1.3, max_lineas=3)
            L.rect(SOC_MX, y + 18, SOC_W - SOC_MX * 2, alto + 24, fill=C["blanco"], line=C["trazo"], r=8)
            L.etiqueta(SOC_MX + 10, y + 18 + (alto + 24 - 19) / 2, "NOTA PARA DISEÑO")
            L.texto(SOC_MX + 134, y + 30, nota, 12, 600, C["oscuro"], ancho=SOC_W - SOC_MX * 2 - 150, inter=1.3, max_lineas=3)
            y += alto + 42
        return int(y + 24)

    alto = pintar(None)
    L = Lienzo(SOC_W, alto, fondo)
    pintar(L)
    return L.png()
