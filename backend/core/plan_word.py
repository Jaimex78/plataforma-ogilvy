"""Word del spot (y de la cuña) en el formato de la referencia del equipo.

Jumbo: CLIENTE, MARCA, MEDIO, REF., DURACIÓN, FECHA, LOCUCIÓN y una tabla con los productos, la vigencia y las unidades.
Metro (`metro_docx`): su plantilla propia, con CLIENTE, MEDIO, DURACIÓN, REFERENCIA, FECHA y LAYOUT arriba, una fila con cuándo sale al aire,
el texto de la promoción, la duración y la vigencia, y la LOCUCIÓN. El spot de TV agrega la biblia (frame, URL y legales) y la cuña, las
dos frases legales.

Se escribe el .docx a mano (es un zip con XML) para no sumar una dependencia al servidor. Las fuentes de la referencia
(«Play» y «WPP») son corporativas: se nombran, no se incrustan. Quien las tenga instaladas las verá igual que la referencia;
en otro equipo Word usa una parecida."""
from __future__ import annotations
import io
import re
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


# ---------------------------------------------------------------------------- Metro
DIAS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
_MES3 = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}
_VIG = re.compile(r"(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]{3,})?\s*(?:al|a|-|–)\s*(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]{3,})", re.I)
_VIG1 = re.compile(r"(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]{3,})", re.I)


def _mes(t: str | None) -> int | None:
    return _MES3.get((t or "").lower()[:3]) if t else None


def fechas_de(vigencia: str, anio: int) -> tuple[date | None, date | None]:
    """«16 AL 18 OCTUBRE», «15 AL 21 DE OCTUBRE», «30 OCT AL 02 NOV» o «24 DE OCT» -> (inicio, fin). Sin lo que se entienda: (None, None)."""
    v = str(vigencia or "").strip()
    try:
        m = _VIG.search(v)
        if m:
            d1, m1, d2, m2 = int(m.group(1)), _mes(m.group(2)), int(m.group(3)), _mes(m.group(4))
            m2 = m2 or m1
            m1 = m1 or m2
            if not (m1 and m2):
                return None, None
            return date(anio, m1, d1), date(anio + (1 if m2 < m1 else 0), m2, d2)
        m = _VIG1.search(v)
        if m and _mes(m.group(2)):
            d = date(anio, _mes(m.group(2)), int(m.group(1)))
            return d, d
    except ValueError:
        pass
    return None, None


def vigencia_larga(ini: date | None, fin: date | None) -> str:
    """«16 AL 18 DE OCTUBRE DE 2026», como la columna de vigencia de la plantilla."""
    if not ini or not fin:
        return ""
    if ini == fin:
        return f"{ini.day:02d} DE {MESES[ini.month - 1]} DE {ini.year}"
    if (ini.year, ini.month) == (fin.year, fin.month):
        return f"{ini.day:02d} AL {fin.day:02d} DE {MESES[fin.month - 1]} DE {fin.year}"
    return f"{ini.day:02d} DE {MESES[ini.month - 1]} AL {fin.day:02d} DE {MESES[fin.month - 1]} DE {fin.year}"


def salida_al_aire(medio: str, ini: date | None, fin: date | None, franja: str = "") -> str:
    """«CUÑA DIGITAL METRO SALE A PARTIR DEL VIERNES HASTA EL DOMINGO». Si el final cae en la semana siguiente: «(HASTA EL PRÓXIMO MIÉRCOLES)»."""
    base = f"{medio} METRO"
    if not ini:
        return base
    f = (" DURANTE EL DÍA" if franja.upper() in ("DIA", "DÍA") else f" EN LA {franja.upper()}") if franja else ""
    if not fin or fin == ini:
        return f"{base} SALE EL {DIAS[ini.weekday()]}{f}"
    sig = (fin - ini).days >= 7 or fin.weekday() < ini.weekday()
    return f"{base} SALE A PARTIR DEL {DIAS[ini.weekday()]}{f} " + (f"(HASTA EL PRÓXIMO {DIAS[fin.weekday()]})" if sig else f"HASTA EL {DIAS[fin.weekday()]}")


def titular_frame(texto: str) -> str:
    """El titular del frame de la biblia: «Hasta 40% TMC» (de «...hasta el 40% de descuento con TMC en neveras...») o «25% TMC 15% OMP»."""
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    patron = re.compile(r"(hasta\s+(?:el\s+)?)?(\d{1,2})\s*%\s*(?:de\s+)?(?:descuento|dto\.?)?\s*(?:con\s+|pagando con\s+)?(TMC|OMP|Tarjeta Cencosud)\b", re.I)
    primero = patron.search(t)
    if not primero:
        return ""
    corte = re.search(r"\s(?:en|EN)\s", t[primero.end():])
    cabeza = t[:primero.end() + (corte.start() if corte else 0)]            # solo lo que viene antes de «en <productos>»
    partes = []
    for m in patron.finditer(cabeza):
        medio = "TMC" if m.group(3).lower().startswith("tarjeta") else m.group(3).upper()
        partes.append(f"{'Hasta ' if (m.group(1) and not partes) else ''}{m.group(2)}% {medio}")
    return " ".join(partes)


def detalle_frame(texto: str) -> str:
    """Lo que sigue al descuento: «En neveras, lavadoras y estufas de las marcas Mabe...» (si no se reconoce, el texto entero)."""
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    m = re.search(r"\b(?:TMC|OMP|Tarjeta Cencosud)\s+(en\s+.+)$", t, re.I) or re.search(r"\s(EN\s+.+)$", t)
    d = (m.group(1) if m else t).rstrip(". ")
    return d[:1].upper() + d[1:].lower() if d.isupper() else d[:1].upper() + d[1:]


# El texto legal estándar de los spots de Metro (el de su Word de referencia y el de la columna «Legales» de la biblia de Food); solo cambian las unidades.
LEGAL_ESTANDAR = ("{u} unidades nacionales. Aplica en línea de cajas. No acumulable con otros descuentos ni aplican productos de folletos vigentes. "
                  "Estos productos están disponibles hasta agotar existencias. No aplican Precios Fantásticos o Imbatibles. Máximo 2 transacciones de 4 unidades "
                  "por referencia. No aplican Ofertas armadas ni packs. ★El descuento rige sobre el precio regular. Solo aplica en los productos señalados en este folleto.")


def referencia_corta(texto: str, largo: int = 40) -> str:
    """Una referencia corta para el encabezado: lo que viene después de «en» («NEVERAS, LAVADORAS Y ESTUFAS»), cortado en una palabra entera."""
    d = re.sub(r"^\s*en\s+", "", detalle_frame(texto), flags=re.I)
    d = d.upper()
    if len(d) > largo:
        d = d[:largo] if d[largo] == " " else d[:largo].rsplit(" ", 1)[0]          # el corte cae en una palabra entera
    sueltas = {"DE", "DEL", "LA", "LAS", "LOS", "EL", "Y", "O", "CON", "PARA", "EN", "A", "POR"}
    palabras = d.strip(" ,.;:").split(" ")
    while len(palabras) > 1 and palabras[-1].strip(",") in sueltas:        # un corte no puede terminar en «DE LAS»
        palabras.pop()
    return " ".join(palabras).strip(" ,.;:") or "SIN REFERENCIA"


def _celda_m(ancho: int, texto: str, relleno="FBDAD7", rojo=False) -> str:
    borde = "".join(f'<w:{l} w:val="single" w:sz="4" w:space="0" w:color="auto"/>' for l in ("top", "left", "bottom", "right"))
    run = _run(texto, "Calibri Light", negrita=rojo, tam=22, color="FF0000" if rojo else None)
    return (f'<w:tc><w:tcPr><w:tcW w:w="{ancho}" w:type="dxa"/><w:tcBorders>{borde}</w:tcBorders><w:shd w:val="clear" w:color="auto" w:fill="{relleno}"/>'
            '<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr><w:jc w:val="center"/></w:pPr>' + run + "</w:p></w:tc>")


def _pc(*runs: str, centro=False, antes=0, despues=0) -> str:
    pr = ("<w:jc w:val=\"center\"/>" if centro else "") + (f'<w:spacing w:before="{antes}" w:after="{despues}"/>' if (antes or despues) else "")
    return f"<w:p>{'<w:pPr>' + pr + '</w:pPr>' if pr else ''}{''.join(runs)}</w:p>"


def _cg(texto="", negrita=False, cursiva=False, tam=22) -> str:
    props = ('<w:rFonts w:ascii="Century Gothic" w:hAnsi="Century Gothic" w:cs="Century Gothic"/>' + ("<w:b/><w:bCs/>" if negrita else "")
             + ("<w:i/><w:iCs/>" if cursiva else "") + f'<w:color w:val="000000"/><w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>')
    partes = str(texto).replace("\r", "").split("\n")
    return f"<w:r><w:rPr>{props}</w:rPr>" + "<w:br/>".join(f'<w:t xml:space="preserve">{escape(p)}</w:t>' for p in partes) + "</w:r>"


def metro_docx(*, spot: bool, ref: str, segundos: int, locucion: str, promo: str, vigencia: str, anio: int, url: str = "", legales: str = "",
               hoy: date | None = None, franja: str = "", layout: str = "GENÉRICO", sale: date | None = None, salida: str = "") -> bytes:
    """El Word de un spot de TV nacional (spot=True) o de una cuña de radio digital de Metro, con la plantilla del equipo."""
    ini, fin = fechas_de(vigencia, anio)
    medio = "TV NACIONAL" if spot else "CUÑA DIGITAL"
    dia = sale or ini       # el calendario del mes dice el día que sale (puede ser el anterior al que empieza la vigencia)
    fecha = f"{dia.day:02d} DE {MESES[dia.month - 1]}" if dia else fecha_texto(hoy)
    tam = 22 if spot else 24
    cab = [("CLIENTE: ", "METRO"), ("MEDIO: ", "TV NACIONAL" if spot else "RADIO DIGITAL"), ("DURACIÓN: ", f"{segundos} SEGUNDOS"),
           ("REFERENCIA: ", ref), ("FECHA: ", fecha), ("LAYOUT: ", layout)]
    ancho = (629, 2742, 3604, 1296, 1089)
    tabla = ('<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/><w:jc w:val="center"/><w:tblLayout w:type="fixed"/>'
             '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="0"/></w:tblPr>'
             "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in ancho) + "</w:tblGrid><w:tr><w:trPr><w:trHeight w:val=\"1019\"/></w:trPr>"
             + _celda_m(ancho[0], str(dia.day) if dia else "")
             + _celda_m(ancho[1], salida or salida_al_aire(medio, ini, fin, franja), "FFFF00", rojo=True)
             + _celda_m(ancho[2], re.sub(r"\s+", " ", promo or "").upper())
             + _celda_m(ancho[3], f"{segundos} segundos")
             + _celda_m(ancho[4], vigencia_larga(ini, fin) or (vigencia or "").upper())
             + "</w:tr></w:tbl>")
    cuerpo = "".join(_pc(_cg(e, negrita=True, tam=tam), _cg(v, tam=tam), centro=True) for e, v in cab) + _pc(centro=True) + tabla + _pc()
    cuerpo += _pc(_cg("LOCUCIÓN", negrita=True, tam=tam)) + _pc(_cg((locucion or "").strip(), tam=24), despues=120)
    if spot:
        titular, detalle = titular_frame(promo), detalle_frame(promo)
        vig = f"Válido del {ini.day} al {fin.day} de {MESES[fin.month - 1].lower()}" if (ini and fin and ini != fin and ini.month == fin.month) else \
            (f"Válido el {ini.day} de {MESES[ini.month - 1].lower()}" if ini else (vigencia or "").capitalize())
        cuerpo += _pc(_cg("BIBLIA:", negrita=True), despues=60) + _pc(_cg(vig), despues=120) + _pc(_cg("Frame 1:", negrita=True))
        if titular:
            cuerpo += _pc(_cg(titular, negrita=True))
        cuerpo += _pc(_cg(detalle), despues=120)
        cuerpo += (_pc(_cg(f"Conoce más en {url}", cursiva=True)) if url else "") + _pc(_cg("Aplican condiciones y restricciones", cursiva=True)) \
            + _pc(_cg("Vigilado por la Superintendencia Financiera de Colombia", cursiva=True), despues=120)
        if (legales or "").strip():
            cuerpo += _pc(_cg("Legales:", negrita=True)) + _pc(_cg(re.sub(r"\s+", " ", legales).strip()))
    else:
        cuerpo += _pc() + _pc(_cg("Aplican condiciones y restricciones.", tam=24)) + _pc(_cg("Vigilado por la Superintendencia Financiera de Colombia.", tam=24))
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_NS}><w:body>{cuerpo}'
           '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1417" w:right="1440" w:bottom="1417" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
           '</w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _TIPOS)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/styles.xml", _ESTILOS)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()
