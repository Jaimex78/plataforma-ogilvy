"""OCR local. En macOS usa Apple Vision (nada sale del equipo). Si no está disponible,
devuelve lista vacía y el cruce se apoya en el PDF y en la matriz."""
from pathlib import Path

try:
    import Quartz
    import Vision
    from Foundation import NSURL
    DISPONIBLE = True
except Exception:  # pragma: no cover
    DISPONIBLE = False


def leer(ruta: str | Path, ampliar: float = 3.0) -> list[str]:
    """Devuelve las líneas de texto de la imagen, de arriba a abajo."""
    if not DISPONIBLE:
        return []
    ruta = Path(ruta)
    # Las capturas son pequeñas: se amplían antes de leerlas.
    import cv2
    img = cv2.imread(str(ruta), cv2.IMREAD_UNCHANGED)
    if img is None:
        return []
    if img.ndim == 3 and img.shape[2] == 4:
        a = img[:, :, 3:4] / 255.0
        img = (img[:, :, :3] * a + 255 * (1 - a)).astype("uint8")
    img = cv2.resize(img, None, fx=ampliar, fy=ampliar, interpolation=cv2.INTER_CUBIC)
    tmp = ruta.with_suffix(".ocr.png")
    cv2.imwrite(str(tmp), img)
    try:
        url = NSURL.fileURLWithPath_(str(tmp))
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        req.setRecognitionLanguages_(["es-ES", "en-US"])
        req.setUsesLanguageCorrection_(True)
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
        ok, _ = handler.performRequests_error_([req], None)
        res = []
        for obs in (req.results() or []):
            cand = obs.topCandidates_(1)
            if cand:
                bb = obs.boundingBox()
                res.append((1 - bb.origin.y - bb.size.height, cand[0].string()))
        res.sort()
        return [t for _, t in res]
    finally:
        tmp.unlink(missing_ok=True)
