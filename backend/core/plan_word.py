"""Word del spot (y de la cuña) en el formato de la referencia del equipo: CLIENTE, MARCA, MEDIO, REF., DURACIÓN, FECHA,
LOCUCIÓN y una tabla con los productos, la vigencia y las unidades.

Se escribe el .docx a mano (es un zip con XML) para no sumar una dependencia al servidor. Las fuentes de la referencia
(«Play» y «WPP») son corporativas: se nombran, no se incrustan. Quien las tenga instaladas las verá igual que la referencia;
en otro equipo Word usa una parecida."""
from __future__ import annotations
import io
import zipfile
from datetime import date
from xml.sax.saxutils import escape

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]

_TIPOS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '</Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
         '</Relationships>')
_DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '</Relationships>')
_ESTILOS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/>'
            '<w:lang w:val="es-CO"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
            '</w:styles>')
_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _run(texto: str, fuente="Play", negrita=False, tam=22, color=None) -> str:
    """Un fragmento de texto. Los saltos de línea del texto pasan a saltos de Word."""
    props = f'<w:rFonts w:ascii="{fuente}" w:hAnsi="{fuente}" w:cs="{fuente}"/>' + ("<w:b/><w:bCs/>" if negrita else "") \
        + (f'<w:color w:val="{color}"/>' if color else "") + f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>'
    partes = str(texto).replace("\r", "").split("\n")
    cuerpo = '<w:br/>'.join(f'<w:t xml:space="preserve">{escape(p)}</w:t>' for p in partes)
    return f"<w:r><w:rPr>{props}</w:rPr>{cuerpo}</w:r>"


def _p(*runs: str, despues=0) -> str:
    sp = f'<w:pPr><w:spacing w:after="{despues}"/></w:pPr>' if despues else ""
    return f"<w:p>{sp}{''.join(runs)}</w:p>"


def _campo(etiqueta: str, valor: str) -> str:
    return _p(_run(etiqueta + " ", negrita=True), _run(valor))


def _celda(ancho: int, *parrafos: str) -> str:
    borde = "".join(f'<w:{l} w:val="single" w:sz="6" w:space="0" w:color="000000"/>' for l in ("top", "left", "bottom", "right"))
    return (f'<w:tc><w:tcPr><w:tcW w:w="{ancho}" w:type="dxa"/><w:tcBorders>{borde}</w:tcBorders>'
            '<w:tcMar><w:top w:w="100" w:type="dxa"/><w:left w:w="100" w:type="dxa"/><w:bottom w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tcMar></w:tcPr>'
            + "".join(parrafos) + "</w:tc>")


def fecha_texto(hoy: date | None = None) -> str:
    h = hoy or date.today()
    return f"{h.day:02d} DE {MESES[h.month - 1]}"


def spot_docx(*, medio: str, ref: str, segundos: int, locucion: str, productos: list[str], vigencia: str,
              unidades: str, hoy: date | None = None) -> bytes:
    """medio: «SPOT TV» o «CUÑA RADIO». productos: nombres de sistema, uno por línea en la tabla."""
    ancho = (5200, 1800, 1838)    # suma el ancho útil de la página
    celdas_prod = [_p(_run(n, "Aptos Narrow", color="242424")) for n in productos] or [_p(_run("", "Aptos Narrow"))]
    # un espacio entre productos, como en la referencia
    prod_xml = ""
    for i, par in enumerate(celdas_prod):
        prod_xml += par + (_p(_run("", "Aptos Narrow")) if i < len(celdas_prod) - 1 else "")
    tabla = ('<w:tbl><w:tblPr><w:tblW w:w="8838" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
             '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="0"/></w:tblPr>'
             f'<w:tblGrid><w:gridCol w:w="{ancho[0]}"/><w:gridCol w:w="{ancho[1]}"/><w:gridCol w:w="{ancho[2]}"/></w:tblGrid>'
             '<w:tr><w:trPr><w:trHeight w:val="1019"/></w:trPr>'
             + _celda(ancho[0], prod_xml)
             + _celda(ancho[1], _p(_run(vigencia, "Aptos Narrow", color="242424")))
             + _celda(ancho[2], _p(_run(unidades, "Aptos Narrow", color="242424")))
             + '</w:tr></w:tbl>')
    cuerpo = (_p() + _p()
              + _campo("CLIENTE:", "CENCOSUD") + _campo("MARCA:", "JUMBO") + _campo("MEDIO:", medio) + _campo("REF.:", ref) + _p()
              + _campo("DURACIÓN:", f"{segundos} SEG") + _campo("FECHA:", fecha_texto(hoy))
              + _p(_run("", negrita=True)) + _p(_run("LOCUCIÓN", negrita=True))
              + "".join(_p(_run(linea, "WPP", tam=21), despues=120) for linea in (locucion or "").split("\n") if linea.strip())
              + _p() + tabla + _p())
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_NS}><w:body>{cuerpo}'
           '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1417" w:right="1701" w:bottom="1417" w:left="1701" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
           '</w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _TIPOS)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/styles.xml", _ESTILOS)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()
