# -*- coding: utf-8 -*-
"""Video de Firefly sobre verde plano -> animación WebP con transparencia, liviana (como un GIF, pero con bordes suaves).
Uso: python3 animar2.py <carpeta_cuadros> <salida.webp> [ancho=480] [fps=24] [cierre=10] [umbral=10] [maxcuadros=0]
1. Quita el verde de cada cuadro con el verde de ESE cuadro. Los bordes se resuelven con el color plano del trazo vecino (no con la mezcla),
   así una línea fina de color no se pone amarilla.
2. Los trazos oscuros pasan a negro de marca.
3. Histéresis en el tiempo: un píxel solo cambia cuando se movió de verdad (se va el ruido del video y lo quieto queda quieto): pesa mucho menos.
4. El bucle se cierra mezclando los últimos cuadros hacia el primero."""
import sys, glob, os, json, time
import numpy as np
from PIL import Image

carpeta, salida = sys.argv[1], sys.argv[2]
ancho = int(sys.argv[3]) if len(sys.argv) > 3 else 480
fps = int(sys.argv[4]) if len(sys.argv) > 4 else 24
cierre = int(sys.argv[5]) if len(sys.argv) > 5 else 10
umbral = int(sys.argv[6]) if len(sys.argv) > 6 else 10
maxc = int(sys.argv[7]) if len(sys.argv) > 7 else 0
ROI = (30, 200, 700, 1110)       # x0, y0, x1, y1 sobre el cuadro de 720 x 1280 (la figura y su garabato, con margen)

fs = sorted(glob.glob(carpeta + '/*.png'))[::max(1, round(24 / fps))]
if maxc: fs = fs[:maxc]


def vecinos(m, f):
    """Promedio de los 8 vecinos conocidos (m = conocidos, f = valores)."""
    acc = np.zeros_like(f); cnt = np.zeros(m.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                k = np.roll(m, (dy, dx), (0, 1)); acc += np.roll(f, (dy, dx), (0, 1)) * k[..., None]; cnt += k
    return acc, cnt


def quitar(img):
    full = np.asarray(img.convert('RGB')).astype(np.float32)
    esq = np.concatenate([full[:16, :16].reshape(-1, 3), full[:16, -16:].reshape(-1, 3), full[-16:, :16].reshape(-1, 3), full[-16:, -16:].reshape(-1, 3)])
    V = np.median(esq, axis=0)
    x0, y0, x1, y1 = ROI
    a = full[y0:y1, x0:x1]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    escala = max(V[1] - max(V[0], V[2]), 1.0)
    a0 = np.clip(1.0 - np.clip(g - np.maximum(r, b), 0, None) / escala, 0, 1)
    fondo = a0 < 0.5
    cerca = np.zeros_like(fondo)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cerca |= np.roll(fondo, (dy, dx), (0, 1))
    core = (a0 >= 0.985) & ~cerca
    # color plano de lo cercano: se propaga desde el interior hacia el borde, unos pocos píxeles
    conocido = core.astype(np.float32); col = a * conocido[..., None]
    for _ in range(5):
        acc, cnt = vecinos(conocido, col)
        nuevo = (conocido == 0) & (cnt > 0)
        col[nuevo] = acc[nuevo] / cnt[nuevo][:, None]; conocido = np.where(nuevo, 1.0, conocido)
    d = col - V[None, None, :]
    num = ((a - V[None, None, :]) * d).sum(-1); den = (d * d).sum(-1) + 1e-6
    al = np.clip(num / den, 0, 1)
    banda = (~core) & (conocido > 0)
    alfa = np.where(core, 1.0, np.where(banda, al, a0))
    alfa = np.where(alfa < 0.05, 0.0, np.where(alfa > 0.96, 1.0, alfa))
    F = np.where(core[..., None], a, np.where(banda[..., None], col, a))
    # trazos oscuros a negro de marca (suave según la luminancia)
    lum = F.mean(axis=2); t = np.clip((lum - 60) / 90, 0, 1); t = t * t * (3 - 2 * t)
    F = F * (0.22 + 0.78 * t)[..., None]
    out = np.dstack([np.clip(F, 0, 255), alfa * 255]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out


t0 = time.time()
cua = []
for k, f in enumerate(fs):
    cua.append(quitar(Image.open(f)))
    if k % 24 == 0: print('quitado', k, '/', len(fs), '%.0fs' % (time.time() - t0), flush=True)
n = len(cua)

# cierre del bucle (premultiplicado): los últimos cuadros se mezclan hacia el primero
def premul(c): c = c.astype(np.float32); return np.dstack([c[..., :3] * c[..., 3:] / 255, c[..., 3:]])
if cierre:
    P0 = premul(cua[0])
    for i in range(n - 1 - cierre, n):
        w = (i - (n - 1 - cierre)) / cierre; w = w * w * (3 - 2 * w)
        P = (1 - w) * premul(cua[i]) + w * P0; A = P[..., 3:]
        rgb = np.where(A > 1, P[..., :3] * 255 / np.maximum(A, 1), 0)
        cua[i] = np.dstack([rgb, A]).clip(0, 255).round().astype(np.uint8)
    cua = cua[:-1]; n -= 1

# histéresis en el tiempo: se compara con lo último que se mostró, no con el cuadro crudo
emit = [cua[0].copy()]
for i in range(1, n):
    prev = emit[-1]; cur = cua[i]
    dif = np.maximum(np.abs(cur[..., :3].astype(np.int16) - prev[..., :3].astype(np.int16)).max(-1), np.abs(cur[..., 3].astype(np.int16) - prev[..., 3].astype(np.int16)))
    ambos_vacios = (cur[..., 3] == 0) & (prev[..., 3] == 0)
    cambia = (dif > umbral) & ~ambos_vacios
    nuevo = np.where(cambia[..., None], cur, prev); emit.append(nuevo)
cambios = np.mean([ (emit[i] != emit[i - 1]).any(-1).mean() for i in range(1, n)])
print('píxeles que cambian por cuadro: %.1f%%' % (cambios * 100))

W0 = ROI[2] - ROI[0]; H0 = ROI[3] - ROI[1]
alto = round(H0 * ancho / W0); alto += alto % 2; ancho += ancho % 2
FFMPEG = '/Users/jaime.orozco/.venv-video/lib/python3.14/site-packages/imageio_ffmpeg/binaries/ffmpeg-macos-aarch64-v7.1'
import subprocess, shutil


def sangrar(rgb, alfa, vueltas=10):
    """Rellena el color de lo transparente con el del borde opaco más cercano: sin halos oscuros al comprimir ni al muestrear en WebGL."""
    conocido = (alfa > 0.02).astype(np.float32); rgb = rgb * conocido[..., None]
    for _ in range(vueltas):
        acc, cnt = vecinos(conocido, rgb)
        nuevo = (conocido == 0) & (cnt > 0)
        rgb[nuevo] = acc[nuevo] / cnt[nuevo][:, None]; conocido = np.where(nuevo, 1.0, conocido)
    return rgb


apil = os.path.join(os.path.dirname(os.path.abspath(salida)), 'apilado'); shutil.rmtree(apil, ignore_errors=True); os.makedirs(apil)
for k, e in enumerate(emit):
    im = Image.fromarray(e, 'RGBA').convert('RGBa').resize((ancho, alto), Image.LANCZOS).convert('RGBA')
    arr = np.asarray(im).astype(np.float32); al = arr[..., 3] / 255
    col = sangrar(arr[..., :3], al)
    hoja = Image.new('RGB', (ancho, alto * 2))
    hoja.paste(Image.fromarray(col.clip(0, 255).astype(np.uint8), 'RGB'), (0, 0)); hoja.paste(Image.fromarray(arr[..., 3].astype(np.uint8), 'L').convert('RGB'), (0, alto))
    hoja.save(os.path.join(apil, 'a%04d.png' % (k + 1)))
    if k == 0: im.save(salida.replace('.mp4', '-poster.webp'), 'WEBP', quality=90, method=6, alpha_quality=100)
crf = os.environ.get('CRF', '21')
subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', os.path.join(apil, 'a%04d.png'), '-c:v', 'libx264', '-crf', crf, '-preset', 'slow',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', salida], check=True)
info = dict(ancho=ancho, alto=alto, fps=fps, cuadros=len(emit), segundos=round(len(emit) / fps, 2), kb=os.path.getsize(salida) // 1024)
json.dump(info, open(salida.replace('.mp4', '.json'), 'w')); print(info)
