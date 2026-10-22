"""Ubica una captura dentro de las páginas del PDF (comparación de imagen a varias escalas)."""
from __future__ import annotations
import cv2
import numpy as np

ESCALAS = np.arange(0.55, 1.61, 0.05)


def cargar_captura(ruta) -> np.ndarray:
    img = cv2.imread(str(ruta), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"No pude leer la imagen {ruta}")
    if img.ndim == 3 and img.shape[2] == 4:
        a = img[:, :, 3:4] / 255.0
        img = (img[:, :, :3] * a + 255 * (1 - a)).astype("uint8")
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def ubicar(captura_gris: np.ndarray, paginas: list[dict], top: int = 3) -> list[dict]:
    """Devuelve las mejores ubicaciones: {cadena, pagina, puntaje, bbox_pts}. bbox en puntos del PDF."""
    res = []
    for p in paginas:
        pg = p["gris"]
        mejor = (-1.0, None)
        for s in ESCALAS:
            tt = cv2.resize(captura_gris, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            if tt.shape[0] >= pg.shape[0] or tt.shape[1] >= pg.shape[1]:
                continue
            r = cv2.matchTemplate(pg, tt, cv2.TM_CCOEFF_NORMED)
            _, mv, _, loc = cv2.minMaxLoc(r)
            if mv > mejor[0]:
                mejor = (float(mv), (loc[0], loc[1], loc[0] + tt.shape[1], loc[1] + tt.shape[0], float(s)))
        if mejor[1]:
            x0, y0, x1, y1, s = mejor[1]
            res.append({"cadena": p["cadena"], "pagina": p["pagina"], "archivo": p.get("archivo"), "puntaje": round(mejor[0], 3),
                        "bbox_pts": (x0, y0, x1, y1), "escala": round(s, 2)})
    res.sort(key=lambda r: -r["puntaje"])
    return res[:top]
