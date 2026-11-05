"""Crea las plantillas limpias de KV de Mi Promo (Puntos Cencosud) a partir de los KV terminados que pasó el cliente.

Los KV de muestra (1080x1080: uno por dinámica, más Portada y Cierre) son piezas terminadas, no fondos. El fondo es el mismo en todos: un
degradado muy suave de crema a verde agua y «nubes» turquesa de borde ondulado. Esto lo reconstruye con los píxeles reales, sin redibujar
nada, para que quede idéntico:

  1. El degradado se ajusta (un polinomio liso por canal) a los píxeles de fondo de todos los KV; textos, productos, podio y logos se descartan
     por color. Sale liso, sin restos de lo que había encima.
  2. Cada nube se recorta con su transparencia: se separa el turquesa del fondo en los bordes (así no arrastra el tono del fondo viejo) y se
     pone sobre el degradado nuevo. Donde varios KV comparten la misma nube, se toma la mediana entre ellos para quitar el ruido del JPEG.

Salen del tamaño exacto del lienzo de la pieza (1080x566), listas para usarse de fondo, en backend/assets/puntos/kv/:
  mi-promo-bodegon.jpg   las piezas de cada dinámica (nube arriba a la izquierda y abajo a la derecha, como en los KV)
  mi-promo-portada.jpg   la portada (nube abajo, como en la portada del cliente)

Se corre a mano, solo cuando el cliente cambie el fondo de sus KV:
  .venv/bin/python -m tools.crear_plantilla_kv "ruta/a/1080x1080px.zip"      (o la carpeta con los .jpg)"""
from __future__ import annotations
import io
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

DESTINO = Path(__file__).resolve().parent.parent / "backend" / "assets" / "puntos" / "kv"
LADO = 1080                    # los KV del cliente son cuadrados de 1080
ANCHO, ALTO = 1080, 566        # el lienzo de la pieza (como puntos_wire: 540 x 283 por 2)
Y0 = (LADO - ALTO) // 2        # la franja central del cuadrado que cae en el lienzo
BODEGONES = ("Aceite", "Detergentes", "Disfraces mascota", "Disfraces", "Levi´s", "Suavizantes")
PORTADA = "Portada"


def _leer(origen: Path) -> dict[str, np.ndarray]:
    """{nombre sin extensión: imagen RGB float32 de 1080x1080}, de un .zip o de una carpeta."""
    crudos: dict[str, bytes] = {}
    if origen.is_dir():
        for f in origen.glob("*.jp*g"):
            crudos[f.stem] = f.read_bytes()
    else:
        with zipfile.ZipFile(origen) as z:
            for i in z.infolist():
                if i.filename.lower().endswith((".jpg", ".jpeg")) and not Path(i.filename).name.startswith("."):
                    crudos[Path(i.filename).stem] = z.read(i)
    out = {}
    for nombre, datos in crudos.items():
        with Image.open(io.BytesIO(datos)) as im:
            im = im.convert("RGB")
            if im.size != (LADO, LADO):
                continue                     # el Cierre trae 1084 de ancho y es turquesa: no sirve para sacar el fondo claro
            out[nombre] = np.asarray(im).astype(np.float32)
    faltan = [n for n in (*BODEGONES, PORTADA) if n not in out]
    if faltan:
        raise SystemExit(f"Faltan estos KV de 1080x1080 en lo que me diste: {', '.join(faltan)}")
    return out


# ---------------------------------------------------------------------------- el degradado
def _mascara_fondo(a: np.ndarray) -> np.ndarray:
    """Los píxeles que son fondo claro (crema a verde agua): el azul casi no cambia (228 a 230) y el resto es muy alto. Se erosiona para no
    tomar los bordes suavizados de los textos."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (b >= 224) & (b <= 234) & (g >= 238) & (g <= 250) & (r >= 228) & (r <= 248)
    return cv2.erode(m.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)


def _terminos(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    x, y = x / LADO, y / LADO
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=-1)


def degradado(imgs: list[np.ndarray], muestras: int = 400_000) -> np.ndarray:
    """El campo de color del fondo, liso, de 1080x1080: un polinomio de segundo grado por canal ajustado a los píxeles de fondo de todos los KV."""
    ys, xs, cols = [], [], []
    for a in imgs:
        yy, xx = np.nonzero(_mascara_fondo(a))
        ys.append(yy); xs.append(xx); cols.append(a[yy, xx])
    y, x, c = np.concatenate(ys).astype(np.float64), np.concatenate(xs).astype(np.float64), np.concatenate(cols).astype(np.float64)
    pick = np.random.default_rng(7).choice(len(x), size=min(muestras, len(x)), replace=False)
    A = _terminos(x[pick], y[pick])
    coef = np.linalg.lstsq(A, c[pick], rcond=None)[0]                     # 6 x 3
    gy, gx = np.mgrid[0:LADO, 0:LADO]
    return (_terminos(gx.astype(np.float64), gy.astype(np.float64)) @ coef).astype(np.float32)


# ---------------------------------------------------------------------------- las nubes
def _suavizar_con_mascara(img: np.ndarray, mascara: np.ndarray, sigma: float) -> np.ndarray:
    """Convolución normalizada: promedia solo lo que cae dentro de la máscara, con ventanas más anchas donde no hay nada cerca."""
    m = mascara.astype(np.float32)
    out, listo = None, None
    for s in (sigma, sigma * 3, sigma * 10):
        est = cv2.GaussianBlur(img * m[..., None], (0, 0), s) / np.maximum(cv2.GaussianBlur(m, (0, 0), s)[..., None], 1e-4)
        ok = cv2.GaussianBlur(m, (0, 0), s) > 0.02
        out, listo = (est, ok) if out is None else (np.where(listo[..., None], out, est), listo | ok)
    return out


def separar_nube(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """De un parche con una nube turquesa sobre fondo claro saca (color de la nube sin fondo mezclado, transparencia). Solo se toma lo que
    está pegado a lo turquesa: otros elementos del parche (un texto, una píldora morada) quedan fuera."""
    r, g, b = p[..., 0], p[..., 1], p[..., 2]
    sat = (p.max(-1) - p.min(-1)) / np.maximum(p.max(-1), 1)
    turquesa = ((r < g - 25) & (r < b - 25) & (sat > 0.45)).astype(np.uint8)
    nucleo = cv2.erode(turquesa, np.ones((5, 5), np.uint8)).astype(bool)
    cerca = cv2.dilate(turquesa, np.ones((9, 9), np.uint8)).astype(bool)
    lejos = ~cv2.dilate(turquesa, np.ones((13, 13), np.uint8)).astype(bool) & (sat < 0.12)
    fondo = _suavizar_con_mascara(p, lejos, 8)               # cómo era el fondo viejo alrededor de la nube
    nube = _suavizar_con_mascara(p, nucleo, 6)               # el color de la nube dentro (sigue su degradado)
    d = fondo - nube
    alfa = np.clip(((fondo - p) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-3), 0, 1)
    alfa = np.where(cerca, alfa, 0)
    alfa = np.where(nucleo, 1.0, alfa).astype(np.float32)
    puro = np.where(alfa[..., None] > 0.04, (p - (1 - alfa[..., None]) * fondo) / np.maximum(alfa[..., None], 0.04), nube)
    return np.clip(np.where(alfa[..., None] > 0.98, p, puro), 0, 255).astype(np.float32), alfa


def _poner(lienzo: np.ndarray, nube: tuple[np.ndarray, np.ndarray], x: int, y: int):
    color, alfa = nube
    h, w = alfa.shape
    y0, x0 = max(y, 0), max(x, 0)
    y1, x1 = min(y + h, lienzo.shape[0]), min(x + w, lienzo.shape[1])
    if y1 <= y0 or x1 <= x0:
        return
    c, a = color[y0 - y:y1 - y, x0 - x:x1 - x], alfa[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    lienzo[y0:y1, x0:x1] = c * a + lienzo[y0:y1, x0:x1] * (1 - a)


def _mediana(imgs: list[np.ndarray], x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
    return np.median(np.stack([a[y0:y1, x0:x1] for a in imgs]), axis=0)


def crear(origen: Path, destino: Path = DESTINO) -> dict[str, Path]:
    kv = _leer(origen)
    bodegones = [kv[n] for n in BODEGONES]
    campo = degradado(bodegones + [kv[PORTADA]])
    franja = campo[Y0:Y0 + ALTO]                              # 566 x 1080: el degradado a lo ancho de la pieza

    # --- bodegón: la nube de abajo a la derecha tal cual cae en la franja del KV, y la de arriba a la izquierda traída a la altura de la pieza
    b = franja.copy()
    _poner(b, separar_nube(_mediana(bodegones, 850, Y0, LADO, Y0 + ALTO)), 850, 0)
    _poner(b, separar_nube(_mediana(bodegones, 0, 40, 108, 312)), 0, 60)

    # --- portada: la nube de abajo, pegada al borde de abajo como en la portada del cliente
    p = franja.copy()
    nube = separar_nube(kv[PORTADA][860:LADO, 340:925])
    _poner(p, nube, 340, ALTO - nube[1].shape[0])

    destino.mkdir(parents=True, exist_ok=True)
    salida = {}
    for nombre, arr in (("mi-promo-bodegon", b), ("mi-promo-portada", p)):
        f = destino / f"{nombre}.jpg"
        ruido = np.random.default_rng(11).uniform(-0.5, 0.5, arr.shape).astype(np.float32)        # un degradado tan suave en 8 bits se ve a franjas
        Image.fromarray(np.clip(arr + 0.5 + ruido, 0, 255).astype(np.uint8)).save(f, "JPEG", quality=96, subsampling=0, optimize=True)
        salida[nombre] = f
    return salida


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    for n, f in crear(Path(sys.argv[1]).expanduser()).items():
        print(f"{n}: {f} ({f.stat().st_size // 1024} KB)")
