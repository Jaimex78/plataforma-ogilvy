"""Crea las plantillas limpias de KV de Mi Promo (Puntos Cencosud) a partir de las piezas reales que armó el equipo.

La PPT del equipo («PRUEBA CUADRO DE MATERIALES PUNTOS.pptx») trae piezas terminadas de 1080x565: 10 Linkad con distintas personas y la portada
(dos versiones). Todas comparten el mismo fondo: un degradado suave de crema a verde agua y «nubes» turquesa de borde ondulado. Esto lo reconstruye
con los píxeles reales, sin redibujar nada, para que quede igual:

  1. El degradado se ajusta (un polinomio liso por canal) a los píxeles de fondo de todas las piezas: textos, productos, podio, personas y logos se
     descartan por color. Sale liso y sin restos de lo que había encima.
  2. El color de cada nube se ajusta igual (un polinomio liso) a los píxeles turquesa en los que varias piezas coinciden.
  3. La forma de las nubes se dibuja con los puntos de borde que sí se ven en las piezas (TRAMOS_*, medidos con `--bordes`). Donde una persona, un
     logo o la tarima tapan el borde, la curva lo une con una línea lisa. La nube de arriba se recorta con su transparencia de la portada, donde
     se ve entera, y se pone en el lugar que tiene en las piezas.

Salen del tamaño exacto del lienzo de la pieza (1080x566) en backend/assets/puntos/kv/:
  mi-promo-bodegon.jpg   las piezas de cada dinámica (nube arriba a la izquierda y nube grande a la derecha, detrás de la persona)
  mi-promo-portada.jpg   la portada (nube arriba a la izquierda y nube grande abajo)

Se corre a mano, solo cuando el equipo cambie el fondo de sus piezas:
  .venv/bin/python -m tools.crear_plantilla_kv "ruta/a/PRUEBA CUADRO DE MATERIALES PUNTOS.pptx"
  .venv/bin/python -m tools.crear_plantilla_kv "ruta/a/la.pptx" --bordes     (imprime los puntos de borde medidos, por si hay que actualizar TRAMOS_*)"""
from __future__ import annotations
import io
import sys
import warnings
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

DESTINO = Path(__file__).resolve().parent.parent / "backend" / "assets" / "puntos" / "kv"
W, H = 1080, 565               # las piezas del equipo
TENSION_LINKAD = 1.1           # qué tan abiertas son las curvas que unen los tramos tapados del borde (0 = rectas)
TENSION_PORTADA = 0.3          # arriba de la tarima el borde va casi recto de un lado al otro
SALIDA_ALTO = 566              # el lienzo de la plataforma (puntos_wire: 540 x 283 por 2); se repite la última fila
X_NUBE = 770                   # desde aquí hay nube grande a la derecha en las piezas Linkad

# ---------------------------------------------------------------------------- forma de las nubes (medida en las piezas del equipo)
# Contorno de la nube grande de la derecha de las piezas Linkad: tramos del borde que SÍ se ven en las piezas (x, y), en orden desde el borde
# derecho, hacia la izquierda por arriba y hacia abajo por la izquierda. Entre un tramo y el siguiente el borde lo tapa algo (logos de Metro y
# Jumbo, la cabeza y el celular de la persona, el logo de Puntos) y se une con una curva lisa que sigue la dirección de los dos tramos.
TRAMOS_LINKAD = [
    [(W, 29), (1076, 31), (1072, 32), (1068, 33), (1064, 35), (1060, 38), (1056, 41), (1052, 45)],
    [(1004, 86), (1000, 86), (996, 86), (992, 85), (988, 85)],
    [(940, 72), (936, 72), (932, 73), (928, 77), (924, 78), (920, 84), (916, 95), (915, 100), (914, 105), (913, 110), (912, 115), (911, 120),
     (910, 125), (909, 130), (908, 135), (907, 140), (905, 145), (903, 150), (899, 155), (891, 160), (888, 161)],
    [(826, 186), (825, 200), (826, 212), (827, 225), (829, 230), (830, 235), (832, 240), (834, 245), (836, 250)],
    [(797, 315), (794, 330), (791, 350)],
    [(841, 420), (839, 425), (838, 430), (836, 435), (835, 440), (833, 445), (831, 450), (830, 455), (829, 460), (828, 465), (827, 470), (828, 475),
     (829, 480), (831, 485)],
    [(896, 505), (906, 510), (912, 515), (915, 520), (917, 525), (919, 530), (920, 535), (922, 540), (923, 545), (924, 550), (925, 555), (926, 560),
     (927, H)],
]
CIERRE_LINKAD = [(W, H)]           # de ahí se cierra por el borde de abajo y el de la derecha
# Contorno de la nube grande de abajo de la portada, igual: desde abajo a la izquierda, hacia arriba, por la tarima (tapa el borde de arriba) y hacia
# abajo a la derecha.
TRAMOS_PORTADA = [
    [(355, H), (363, 556), (375, 548), (389, 540), (405, 532), (419, 524), (428, 516), (433, 508), (435, 500), (436, 492), (436, 484), (436, 476),
     (435, 468), (434, 460), (433, 452), (433, 444), (432, 436), (433, 428), (434, 420), (437, 412), (444, 405), (450, 402), (456, 400), (462, 398),
     (468, 398), (474, 398), (480, 398)],
    [(930, 385), (936, 386), (942, 387), (948, 389), (954, 393), (958, 396), (962, 404), (964, 412), (965, 420), (966, 428), (966, 436), (965, 444),
     (965, 452), (964, 460), (964, 468), (965, 476), (966, 484), (969, 492), (974, 500), (984, 508), (999, 516), (1016, 524), (1034, 532), (1045, 540),
     (1052, 548), (1055, 556), (1055, H)],
]
CIERRE_PORTADA = [(1055, H)]


# ---------------------------------------------------------------------------- leer las piezas
def leer(origen: Path) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """(piezas Linkad, portadas): imágenes RGB float32 de 1080x565 sacadas de la PPT del equipo."""
    from pptx import Presentation
    piezas, portadas = [], []
    for sl in Presentation(str(origen)).slides:
        texto = " ".join(s.text_frame.text for s in sl.shapes if s.has_text_frame)
        imgs = []
        for s in sl.shapes:
            if s.shape_type == 13:
                with Image.open(io.BytesIO(s.image.blob)) as im:
                    if im.size == (W, H):
                        imgs.append(np.asarray(im.convert("RGB")).astype(np.float32))
        if "Portada y cierre" in texto:
            portadas += [a for a in imgs if a[..., 0].mean() > 120]          # el cierre es turquesa lleno: no sirve para el fondo claro
        elif "Linkad" in texto and "1080x565" in texto:
            piezas += imgs
    if len(piezas) < 6 or not portadas:
        raise SystemExit(f"Esperaba piezas Linkad y portadas de 1080x565 en la PPT; encontré {len(piezas)} y {len(portadas)}.")
    return piezas, portadas


# ---------------------------------------------------------------------------- degradado y color de las nubes
_GY, _GX = np.mgrid[0:H, 0:W]


def _terminos(x: np.ndarray, y: np.ndarray, grado: int) -> np.ndarray:
    x, y = x / W, y / H
    cols = [np.ones_like(x)]
    for g in range(1, grado + 1):
        for i in range(g + 1):
            cols.append((x ** (g - i)) * (y ** i))
    return np.stack(cols, axis=-1)


def _campo(coef: np.ndarray, grado: int) -> np.ndarray:
    return (_terminos(_GX.astype(np.float64), _GY.astype(np.float64), grado) @ coef).astype(np.float32)


def _ajustar(xx, yy, color, grado, robusto=False, muestras=300_000, semilla=3) -> np.ndarray:
    pick = np.random.default_rng(semilla).choice(len(xx), size=min(muestras, len(xx)), replace=False)
    A, c = _terminos(xx[pick].astype(np.float64), yy[pick].astype(np.float64), grado), color[pick].astype(np.float64)
    w = np.ones(len(pick))
    for _ in range(6 if robusto else 1):
        coef = np.linalg.lstsq(A * w[:, None], c * w[:, None], rcond=None)[0]
        if robusto:
            w = 1 / np.maximum(1, np.abs(A @ coef - c).max(-1) / 6)
    return _campo(coef, grado)


def degradado(imgs: list[np.ndarray]) -> np.ndarray:
    """El campo de color del fondo, liso: un polinomio de tercer grado por canal ajustado a los píxeles de fondo de todas las piezas."""
    def inicial(a):
        mx, mn = a.max(-1), a.min(-1)
        m = ((mx - mn) < 40) & (mn > 200) & (a[..., 2] >= 215) & (a[..., 1] >= 225)
        return cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)

    def tomar(masks):
        ys, xs, cs = [], [], []
        for a, m in zip(imgs, masks):
            yy, xx = np.nonzero(m)
            ys.append(yy); xs.append(xx); cs.append(a[yy, xx])
        return np.concatenate(xs), np.concatenate(ys), np.concatenate(cs)

    G = _ajustar(*tomar([inicial(a) for a in imgs]), 3)
    for tol in (14, 9, 7, 6):                          # se afina: solo los píxeles que el degradado ya explica
        ms = [cv2.erode((np.abs(a - G).max(-1) < tol).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) for a in imgs]
        G = _ajustar(*tomar(ms), 3)
    return G


def _turquesa(a: np.ndarray) -> np.ndarray:
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r < g - 40) & (r < b - 40) & (np.abs(g - b) < 40) & (b > 140)


def color_nube_derecha(piezas: list[np.ndarray]) -> np.ndarray:
    """El color de la nube de la derecha. Una persona con camiseta turquesa se confunde con la nube: se deja fuera a quien la lleva."""
    sin_camiseta = [a for a in piezas if _turquesa(a[250:450, 900:1060]).mean() < 0.5]
    cand = np.stack([_turquesa(a) for a in sin_camiseta]); cand[:, :, :X_NUBE] = False
    col = np.where(cand[..., None], np.stack(sin_camiseta), np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)             # donde ninguna pieza ve nube no hay mediana: no se usa
        med = np.nanmedian(col, axis=0)
    yy, xx = np.nonzero(cand.sum(0) >= 2)
    return _ajustar(xx, yy, med[yy, xx], 4, robusto=True, semilla=5)


def color_nube_portada(portadas: list[np.ndarray]) -> np.ndarray:
    """El color de la nube de abajo de la portada: los píxeles turquesa en que coinciden las dos portadas, de la tarima para abajo."""
    cand = np.stack([_turquesa(a) for a in portadas]); cand[:, :380] = False; cand &= (_GX > 330)[None]
    yy, xx = np.nonzero(cand.all(0))
    return _ajustar(xx, yy, np.mean([a[yy, xx] for a in portadas], axis=0), 3, robusto=True, semilla=5)


# ---------------------------------------------------------------------------- formas
def _hermite(p0, t0, p1, t1, n=24):
    u = np.linspace(0, 1, n + 2)[1:-1, None]
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return [tuple(q) for q in h00 * np.array(p0) + h10 * np.array(t0) + h01 * np.array(p1) + h11 * np.array(t1)]


def contorno(tramos: list[list[tuple[float, float]]], tension: float) -> list[tuple[float, float]]:
    """Un solo contorno: los tramos que se ven, unidos por curvas lisas que siguen la dirección con que un tramo termina y el otro empieza."""
    def dir_(pts, fin):
        k = min(3, len(pts) - 1)
        a, b = (np.array(pts[-1 - k]), np.array(pts[-1])) if fin else (np.array(pts[0]), np.array(pts[k]))
        v = b - a
        return v / max(np.linalg.norm(v), 1e-6)

    out = list(tramos[0])
    for t0, t1 in zip(tramos, tramos[1:]):
        largo = float(np.hypot(t1[0][0] - t0[-1][0], t1[0][1] - t0[-1][1]))
        out += _hermite(t0[-1], dir_(t0, True) * largo * tension, t1[0], dir_(t1, False) * largo * tension)
        out += list(t1)
    return out


def forma(tramos, cierre, tension: float, sobre: int = 4) -> np.ndarray:
    """La transparencia (0 a 1) de la nube que encierra el contorno, con bordes suaves (se dibuja al cuádruple y se reduce)."""
    big = Image.new("L", (W * sobre, H * sobre), 0)
    ImageDraw.Draw(big).polygon([(x * sobre, y * sobre) for x, y in contorno(tramos, tension) + cierre], fill=255)
    return np.asarray(big.resize((W, H), Image.BOX)).astype(np.float32) / 255


def nube_arriba(portada: np.ndarray, G: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(color, transparencia) de la nube de arriba, tal como se ve entera en la portada: la recorta de su fondo."""
    caja = (slice(0, 75), slice(60, 300))
    a = portada[caja]; g = G[caja]
    sat = (a.max(-1) - a.min(-1)) / np.maximum(a.max(-1), 1)
    nucleo = cv2.erode(((a[..., 0] < a[..., 1] - 25) & (sat > 0.45)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    filas = np.zeros((a.shape[0], 3), np.float32)                                    # el color cambia de claro arriba a más hondo abajo
    for y in range(a.shape[0]):
        if nucleo[y].any():
            filas[y] = np.median(a[y][nucleo[y]], axis=0)
        else:
            filas[y] = filas[y - 1] if y else a[0, 0]
    yy = np.arange(a.shape[0], dtype=np.float64)
    coef = np.linalg.lstsq(np.stack([yy ** k for k in range(4)], axis=-1), filas.astype(np.float64), rcond=None)[0]
    col = (np.stack([yy ** k for k in range(4)], axis=-1) @ coef).astype(np.float32)[:, None, :] * np.ones((1, a.shape[1], 1), np.float32)
    d = col - g
    alfa = np.clip(((a - g) * d).sum(-1) / np.maximum((d * d).sum(-1), 1), 0, 1)
    alfa = np.where(cv2.dilate((alfa > 0.04).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool), alfa, 0).astype(np.float32)
    ca = np.zeros((H, W, 3), np.float32); al = np.zeros((H, W), np.float32)
    ca[caja] = col; al[caja] = alfa
    return ca, al


def _mover(img: np.ndarray, dx: int, dy: int) -> np.ndarray:
    return np.roll(np.roll(img, dy, axis=0), dx, axis=1)


def desfase_arriba(alfa_portada: np.ndarray, piezas: list[np.ndarray], G: np.ndarray) -> int:
    """Cuánto está corrida a la derecha la nube de arriba en las piezas Linkad respecto de la portada: lo que mejor calza con la parte que se ve
    (la punta de abajo la tapa la caja «CUPONES»)."""
    visto = np.median(np.stack([np.clip((G[:52] - a[:52]).max(-1) / 40, 0, 1) for a in piezas]), axis=0)
    mejor = min(range(0, 45), key=lambda dx: float(np.abs(visto[:, 60:340] - _mover(np.clip(alfa_portada[:52] * 1.0, 0, 1), dx, 0)[:, 60:340]).mean()))
    return mejor


# ---------------------------------------------------------------------------- armar
def _componer(base: np.ndarray, color, alfa) -> np.ndarray:
    a = alfa[..., None]
    return color * a + base * (1 - a)


def _guardar(arr: np.ndarray, f: Path):
    arr = np.concatenate([arr, arr[-1:]], axis=0)                                    # 565 -> 566: se repite la última fila
    ruido = np.random.default_rng(11).uniform(-0.5, 0.5, arr.shape).astype(np.float32)   # un degradado tan suave en 8 bits se ve a franjas
    Image.fromarray(np.clip(arr + 0.5 + ruido, 0, 255).astype(np.uint8)).save(f, "JPEG", quality=96, subsampling=0, optimize=True)


def crear(origen: Path, destino: Path = DESTINO) -> dict[str, Path]:
    piezas, portadas = leer(origen)
    G_lk, G_po = degradado(piezas), degradado(portadas)
    C_lk, C_po = color_nube_derecha(piezas), color_nube_portada(portadas)
    ca_po, al_po = nube_arriba(np.median(np.stack(portadas), axis=0), G_po)
    dx = desfase_arriba(al_po, piezas, G_lk)

    b = _componer(G_lk, *(_mover(ca_po, dx, 0), _mover(al_po, dx, 0)))
    b = _componer(b, C_lk, forma(TRAMOS_LINKAD, CIERRE_LINKAD, TENSION_LINKAD))
    p = _componer(G_po, ca_po, al_po)
    p = _componer(p, C_po, forma(TRAMOS_PORTADA, CIERRE_PORTADA, TENSION_PORTADA))

    destino.mkdir(parents=True, exist_ok=True)
    salida = {}
    for nombre, arr in (("mi-promo-bodegon", b), ("mi-promo-portada", p)):
        f = destino / f"{nombre}.jpg"
        _guardar(arr, f)
        salida[nombre] = f
    print(f"nube de arriba de las piezas: {dx} px a la derecha de la de la portada")
    return salida


def bordes(origen: Path):
    """Imprime puntos de borde medidos (fondo seguro a un lado y nube segura al otro) para revisar o actualizar TRAMOS_*."""
    piezas, portadas = leer(origen)
    for nombre, imgs, G, C, caja in (("Linkad", piezas, degradado(piezas), color_nube_derecha(piezas), (X_NUBE, 0)),
                                     ("Portada", portadas, degradado(portadas), color_nube_portada(portadas), (330, 380))):
        vf = np.zeros((H, W), np.int16); vn = np.zeros((H, W), np.int16)
        for a in imgs:
            vf += np.abs(a - G).max(-1) < 6
            vn += np.abs(a - C).max(-1) < 26
        fondo, nube = (vf > 0) & (vf >= vn), (vn > 0) & (vn > vf)
        fondo[:, :caja[0]] = nube[:, :caja[0]] = False; fondo[:caja[1]] = nube[:caja[1]] = False
        izq = [(x, y) for y in range(caja[1], H, 5) for x in [next((x for x in range(caja[0], W - 12) if fondo[y, x - 6:x - 1].all() and nube[y, x + 1:x + 6].all()), None)] if x]
        arr = [(x, y) for x in range(caja[0], W - 4, 4) for y in [next((y for y in range(max(caja[1], 8), H - 12) if fondo[y - 6:y - 1, x].all() and nube[y + 1:y + 6, x].all()), None)] if y]
        print(f"{nombre}: borde izquierdo (x, y) = {izq}\n{nombre}: borde de arriba (x, y) = {arr}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        raise SystemExit(__doc__)
    if "--bordes" in sys.argv:
        bordes(Path(args[0]).expanduser())
    else:
        for n, f in crear(Path(args[0]).expanduser()).items():
            print(f"{n}: {f} ({f.stat().st_size // 1024} KB)")
