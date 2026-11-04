"""PPT «CM OFERTAS CPI MI PROMO» (cuadro de materiales de Puntos Cencosud), armada sobre la plantilla del equipo.

Parte de la plantilla tal cual (portada, título, láminas por formato, divisores y cierre) y llena lo que el Excel del cliente define:

  · Portada y cierre: el wireframe de la portada con los productos de todos los links y el del cierre.
  · Linkad 1080x565: una pieza por dinámica, de a cuatro por lámina (2 x 2) como en la PPT del equipo. Cada pieza es un wireframe con los
    datos del Excel en su lugar y las imágenes de los links numeradas igual que en el .zip. El texto completo de cada dinámica va en las notas.

Las láminas de formatos que el Excel no define (Linkad 1080x1080, Story, Google, Imagen...) NO se incluyen: lo que no tiene información no se
agrega, para que no queden láminas vacías. Solo se conservan la portada, el título y el cierre de la plantilla. No es el diseño: las piezas
finales las hace el equipo creativo; esto les dice qué va y dónde.

Si hay KV, cada uno va de fondo en la pieza que le toca (la portada, las piezas y, si se le asignó uno, el cierre); sin KV, el fondo genérico."""
from __future__ import annotations
import copy
import io
import uuid
from collections import Counter
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.util import Emu, Pt

from . import puntos_wire as W
from .puntos_excel import MESES

PLANTILLA = Path(__file__).resolve().parent.parent / "assets" / "puntos" / "plantilla.pptx"
MORADO = RGBColor(0x70, 0x30, 0xA0)         # el de los textos de la plantilla del equipo
GRIS = RGBColor(0x59, 0x59, 0x59)
ROJO = RGBColor(0xB0, 0x2A, 0x2A)
FUENTE = "Montserrat"
POR_LAMINA = 4
ANCHO_PIEZA = 4_500_000
ALTO_PIEZA = int(ANCHO_PIEZA * 566 / 1080)
COLS_X = (1_300_000, 6_390_000)
FILAS_Y = (1_500_000, 4_030_000)
PIE = 170_000                                # el renglón de texto bajo cada pieza


# ---------------------------------------------------------------------------- utilidades
def _clonar(prs, origen):
    """Una lámina nueva igual a `origen` (mismos textos de formato). python-pptx no trae clonar."""
    nueva = prs.slides.add_slide(origen.slide_layout)
    for sh in list(nueva.shapes):
        sh._element.getparent().remove(sh._element)
    for sh in origen.shapes:
        nueva.shapes._spTree.append(copy.deepcopy(sh._element))
    return nueva


def _mover(prs, lamina, posicion: int):
    ids = prs.slides._sldIdLst
    el = next(e for e in ids if prs.part.related_part(e.rId) is lamina.part)
    ids.remove(el)
    ids.insert(posicion, el)


def _quitar(prs, lamina):
    """Saca una lámina del archivo (no solo de la lista: su parte tampoco se guarda)."""
    ids = prs.slides._sldIdLst
    el = next(e for e in ids if prs.part.related_part(e.rId) is lamina.part)
    prs.part.drop_rel(el.rId)
    ids.remove(el)


_P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
_URI_SECCIONES = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"


def _secciones(prs, grupos: list[tuple[str, list]]):
    """Reescribe las secciones de PowerPoint (el panel de la izquierda) con las láminas que de verdad quedaron.
    Las que traía la plantilla apuntaban a láminas que ya no existen y las clonadas no estaban en ninguna."""
    ids = {prs.part.related_part(e.rId): e.id for e in prs.slides._sldIdLst}
    xml = f'<p14:sectionLst xmlns:p14="{_P14}">' + "".join(
        f'<p14:section name="{nombre}" id="{{{str(uuid.uuid4()).upper()}}}"><p14:sldIdLst>'
        + "".join(f'<p14:sldId id="{ids[l.part]}"/>' for l in laminas) + "</p14:sldIdLst></p14:section>"
        for nombre, laminas in grupos if laminas) + "</p14:sectionLst>"
    raiz = prs.part._element
    ext_lst = raiz.find("{http://schemas.openxmlformats.org/presentationml/2006/main}extLst")
    if ext_lst is None:
        return
    for ext in ext_lst:
        if ext.get("uri") == _URI_SECCIONES:
            for h in list(ext):
                ext.remove(h)
            ext.append(parse_xml(xml))
            return


def _texto(s, x, y, w, h, texto, pt=9, color=GRIS, negrita=False, alinea=PP_ALIGN.LEFT, ancla=MSO_ANCHOR.TOP):
    caja = s.shapes.add_textbox(Emu(x), Emu(y), Emu(w), Emu(h))
    tf = caja.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ancla
    p = tf.paragraphs[0]
    p.alignment = alinea
    r = p.add_run()
    r.text = texto
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = FUENTE, Pt(pt), negrita, color
    return caja


def _imagen(s, im, x, y, w, h):
    b = io.BytesIO(W.a_jpeg(im))
    return s.shapes.add_picture(b, Emu(x), Emu(y), Emu(w), Emu(h))


def _nota(s, texto: str):
    s.notes_slide.notes_text_frame.text = texto


def _datos_de(d, resultados) -> list[bytes | None]:
    return [resultados[l.strip()].datos if (resultados.get(l.strip()) and resultados[l.strip()].ok) else None for l in d.links]


def _nota_de(d, resultados, indice_nombres: dict, kv_nombre: str = "") -> str:
    cuerpo = [f"{d.n:02d} · {d.sector}" + (f" · {d.seccion}" if d.seccion and d.seccion != d.sector else ""),
              f"Descuento: {'Hasta ' if d.hasta else ''}{d.porcentaje + '%' if d.porcentaje else '(sin porcentaje en la descripción)'}",
              f"Productos: {'En ' + d.productos if d.productos else d.descripcion}",
              f"Vigencia: {d.vigencia}",
              f"Legales: {d.legales or '(vacío en el Excel)'}"]
    imgs = [f"{i} {indice_nombres.get((d.n, i), '(no se pudo descargar)')}" for i in range(1, len(d.links) + 1)]
    cuerpo.append("Imágenes (como en la carpeta del .zip): " + (" · ".join(imgs) if imgs else "ninguna"))
    if kv_nombre:
        cuerpo.append(f"KV de fondo: {kv_nombre}")
    if d.observaciones:
        cuerpo.append(f"Observaciones: {d.observaciones}")
    if d.avisos:
        cuerpo.append("Revisar: " + " ".join(d.avisos))
    return "\n".join(cuerpo)


def mes_principal(dinamicas) -> str:
    """«Octubre 2026»: el mes en que empiezan más dinámicas."""
    c = Counter((d.inicio.year, d.inicio.month) for d in dinamicas if d.inicio)
    if not c:
        return ""
    (y, m), _ = c.most_common(1)[0]
    return f"{MESES[m - 1].capitalize()} {y}"


# ---------------------------------------------------------------------------- armado
def construir(dinamicas, resultados: dict, indice: list[dict], titulo: str = "", kvs: dict | None = None) -> bytes:
    """`kvs`: el KV de cada destino, {"portada": (bytes, nombre), "cierre": (bytes, nombre), n de la dinámica: (bytes, nombre)}. Lo que no tenga
    queda con el fondo genérico. None o vacío = sin KV."""
    kvs = kvs or {}
    preparados: dict[int, object] = {}

    def fondo(destino):
        """El KV de ese destino, ya recortado al lienzo; el mismo KV usado en varias piezas se prepara una sola vez."""
        if destino not in kvs:
            return None
        datos = kvs[destino][0]
        if hash(datos) not in preparados:
            preparados[hash(datos)] = W.fondo_kv(datos)
        return preparados[hash(datos)]

    def nombre(destino):
        return kvs[destino][1] if destino in kvs else ""
    prs = Presentation(str(PLANTILLA))
    laminas = list(prs.slides)
    portada_marco, linkad_marco = laminas[2], laminas[3]
    nombres = {(f["n"], f["orden"]): f["archivo"] for f in indice if f["archivo"]}

    # título: el texto del equipo y, debajo, el mes de la pauta
    mes = mes_principal(dinamicas)
    if mes or titulo:
        _texto(laminas[1], 2_291_046, 3_700_000, 7_609_906, 400_000, titulo or mes.upper(), pt=20, color=MORADO, alinea=PP_ALIGN.CENTER)

    # portada y cierre
    todas = [b for d in dinamicas for b in _datos_de(d, resultados)]
    ok = [b for b in todas if b]
    s = portada_marco
    _imagen(s, W.portada(ok, len(ok), fondo("portada")), 600_000, 1_850_000, 5_400_000, int(5_400_000 * 566 / 1080))
    _imagen(s, W.cierre(fondo("cierre")), 6_250_000, 1_850_000, 5_400_000, int(5_400_000 * 566 / 1080))
    _texto(s, 600_000, 1_850_000 + int(5_400_000 * 566 / 1080) + 60_000, 5_400_000, 300_000,
           f"Portada: poner los productos de todos los links ({len(ok)} imágenes; todas están en el .zip).", pt=9)
    _texto(s, 6_250_000, 1_850_000 + int(5_400_000 * 566 / 1080) + 60_000, 5_400_000, 300_000, "Cierre: texto y tiendas fijos.", pt=9)
    nota_kv = "".join(f"KV de {que} de fondo: {nombre(d)}\n" for d, que in (("portada", "la portada"), ("cierre", "el cierre")) if d in kvs)
    _nota(s, nota_kv + "Portada: la persona con el celular y el podio con los productos de TODOS los links del Excel (están en el .zip, carpeta por dinámica).\n"
             "Cierre: «Encuentra estos y más cupones en la app», con las tiendas.")

    # Linkad 1080x565, de a cuatro
    grupos = [dinamicas[i:i + POR_LAMINA] for i in range(0, len(dinamicas), POR_LAMINA)]
    # los marcos se clonan ANTES de llenar el primero: así los clones salen vacíos
    marcos = [linkad_marco] + [_clonar(prs, linkad_marco) for _ in grupos[1:]]
    for k, m in enumerate(marcos[1:], 1):
        _mover(prs, m, 3 + k)                      # justo después del marco de Linkad (posición 3)
    for s, grupo in zip(marcos, grupos):
        notas = []
        for j, d in enumerate(grupo):
            x, y = COLS_X[j % 2], FILAS_Y[j // 2]
            _imagen(s, W.pieza(d, _datos_de(d, resultados), fondo(d.n)), x, y, ANCHO_PIEZA, ALTO_PIEZA)
            fallan = sum(1 for l in d.links if not (resultados.get(l.strip()) and resultados[l.strip()].ok))
            pie = f"{d.n:02d} · {d.sector}" + (f" · {d.seccion}" if d.seccion and d.seccion != d.sector else "") + f" · {len(d.links)} imagen{'es' if len(d.links) != 1 else ''}"
            _texto(s, x, y + ALTO_PIEZA + 25_000, ANCHO_PIEZA, PIE, pie, pt=8.5)
            if fallan or d.avisos:
                _texto(s, x, y + ALTO_PIEZA + 25_000, ANCHO_PIEZA, PIE,
                       (f"{fallan} sin descargar" if fallan else "revisar la nota"), pt=8.5, color=ROJO, negrita=True, alinea=PP_ALIGN.RIGHT)
            notas.append(_nota_de(d, resultados, nombres, nombre(d.n)))
        _nota(s, "\n\n".join(notas))

    # lo que no tiene información no va: se quitan las láminas vacías de los otros formatos y se deja el cierre de la plantilla
    for l in laminas[4:-1]:
        _quitar(prs, l)
    _secciones(prs, [("Portada", [laminas[0], laminas[1]]), ("Portada y cierre", [portada_marco]), ("Linkad 1080x565", marcos), ("Ofertas adicionales", [laminas[-1]])])
    b = io.BytesIO()
    prs.save(b)
    return b.getvalue()
