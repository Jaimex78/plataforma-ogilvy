"""Prepara la plantilla de Puntos que lleva la plataforma (backend/assets/puntos/plantilla.pptx) a partir de la PPT del equipo.

Se corre una sola vez, a mano, cuando el equipo cambie su plantilla:
  .venv/bin/python -m tools.preparar_plantilla_puntos "ruta/a/PRUEBA CUADRO DE MATERIALES PUNTOS.pptx"

Qué hace: quita las tres láminas de ejemplo ya armadas (portada y cierre, y los dos Linkad con piezas) y aligera la imagen de fondo de la
portada y el cierre (de 17 MB a ~1 MB). Todo lo demás (maestro, tipografías, láminas por formato, divisores) queda como está."""
from __future__ import annotations
import io
import sys
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn

DESTINO = Path(__file__).resolve().parent.parent / "backend" / "assets" / "puntos" / "plantilla.pptx"
EJEMPLOS = (2, 3, 4)            # láminas 3, 4 y 5 de la PPT del equipo


def preparar(origen: Path, destino: Path = DESTINO):
    prs = Presentation(str(origen))
    # 1) fondos de portada y cierre más livianos
    for s in (prs.slides[0], prs.slides[len(prs.slides) - 1]):
        blip = s._element.find(".//" + qn("p:bg")).find(".//" + qn("a:blip"))
        viejo = blip.get(qn("r:embed"))
        with Image.open(io.BytesIO(s.part.related_part(viejo).blob)) as im:
            im = im.convert("RGB").resize((2880, 1620), Image.LANCZOS)
            b = io.BytesIO()
            im.save(b, "JPEG", quality=90, optimize=True)
        _, nuevo = s.part.get_or_add_image_part(io.BytesIO(b.getvalue()))
        blip.set(qn("r:embed"), nuevo)
        s.part.drop_rel(viejo)
    # 2) fuera las láminas de ejemplo
    ids = prs.slides._sldIdLst
    for i in sorted(EJEMPLOS, reverse=True):
        prs.part.drop_rel(ids[i].rId)
        del ids[i]
    destino.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(destino))
    return destino.stat().st_size


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(preparar(Path(sys.argv[1]).expanduser()) // 1024, "KB ->", DESTINO)
