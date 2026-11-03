"""Las plantillas de Excel que el plan de medios sabe leer.

El cliente manda sus Excel con la estructura que le queda cómoda y a veces quita columnas o cambia sus nombres. La plataforma solo funciona
con la estructura de abajo, así que aquí se arma cada plantilla con los mismos encabezados que lee `plan_excel` (de ahí salen, no se copian):
quien recibe un Excel distinto pasa sus filas a la plantilla y lo sube sin sorpresas.

Cada plantilla trae una hoja «Instrucciones» (que la plataforma no lee) y se puede bajar vacía o con filas de ejemplo."""
from __future__ import annotations
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import plan_excel as X, plan_marca as PM

FILAS_PREPARADAS = 60       # filas en blanco con el formato puesto (el equipo puede seguir escribiendo debajo)
PLANTILLAS = {
    "electro": {"nombre": "Electro", "desc": "Una hoja por canal y una fila por producto, con sus precios.",
                "hojas": ["Comercial", "Cuña", "Digital", "Mail FDS", "SMS", "Whatsapp", "Radio Digital"], "marcas": tuple(PM.MARCAS)},
    "food": {"nombre": "Food", "desc": "La tabla de dinámicas por descuento y los medios donde sale cada una.",
             "hojas": ["Propuesta Dinamica FDS"], "marcas": tuple(PM.MARCAS)},
    "mes": {"nombre": "Calendario del mes", "desc": "Todo lo del mes de Metro: una hoja por mes y una fila por pieza.",
            "hojas": ["Una hoja por mes, por ejemplo «NOVIEMBRE 2026»"], "marcas": ("metro",)},
}
# Cada hoja de Electro: el título de la hoja y la etiqueta que lleva la columna «Agrupado» ({marca} = Metro o Jumbo).
HOJAS_ELECTRO = [("Comercial", "Comercial {marca}", "Spot {marca}"), ("Cuña", "Cuña {marca}", "Cuña {marca}"), ("Digital", "Digital {marca}", "Digital {marca}"),
                 ("Mail FDS", "Mail {marca}", "Mail {marca}"), ("SMS", "SMS {marca}", "SMS {marca}"), ("Whatsapp", "Whatsapp {marca}", "Whatsapp {marca}"),
                 ("Radio Digital", "Radio Digital {marca}", "Radio Digital {marca}")]
ANCHOS_ELECTRO = [2.2, 14, 6, 9, 16, 42, 36, 14, 24, 34, 30, 10, 8, 26, 14, 14, 14, 10]       # A es un espacio; de B a R, las 17 columnas
ENCABEZADOS_FOOD = [("SECTOR", 9), ("SECCION", 12), ("BANDERA", 18), ("TIPO", 14), ("Descripción", 60), ("Fecha vigencia", 18), ("MASIVOS", 32), ("DIGITAL", 24),
                    ("DIRECTOS", 24), ("Propuesta Planificación", 20), ("Legales", 40), ("Ubicación de foto", 26)]
ENCABEZADOS_MES = [("DIA", 12), ("FECHA", 10), ("MEDIO", 58), ("Descripción", 52), ("DURACIÓN", 14), ("Fecha vigencia", 24), ("Precio Regular", 15), ("Directo", 15),
                   ("TMC", 15), ("PRECIO PUNTOS", 15), ("Unidades disponibles / Kgs", 14), ("Legales", 44), ("Ubicación de foto", 28), ("REFERENCIA COMERCIAL", 26)]
LEGAL = "2.000 Unidades nacionales. Aplica en línea de cajas. No acumulable con otros descuentos."


def disponibles(marca: str) -> list[dict]:
    """Las plantillas que existen para una marca, con lo que trae cada una."""
    return [{"clave": k, "nombre": v["nombre"], "desc": v["desc"], "hojas": v["hojas"]} for k, v in PLANTILLAS.items() if marca in v["marcas"]]


def nombre_archivo(clave: str, marca: str, ejemplo: bool = False) -> str:
    return f"Plantilla {PLANTILLAS[clave]['nombre']} - {PM.de(marca)['nombre']}{' (con ejemplo)' if ejemplo else ''}.xlsx"


# ---------------------------------------------------------------------------- estilos
def _estilos(marca: str) -> dict:
    color = PM.de(marca)["color"]
    fino = Side(style="thin", color="D0D0D0")
    return {"enc_fill": PatternFill("solid", fgColor=color), "enc_font": Font(name="Arial", bold=True, color="FFFFFF", size=10),
            "enc_alin": Alignment(wrap_text=True, vertical="center", horizontal="center"), "borde": Border(left=fino, right=fino, top=fino, bottom=fino),
            "titulo": Font(name="Arial", bold=True, size=14, color=color), "nota": Font(name="Arial", italic=True, size=9, color="555555"),
            "cuerpo": Font(name="Arial", size=10), "aviso_fill": PatternFill("solid", fgColor="FFF4CE"), "ejemplo_font": Font(name="Arial", size=10, color="1F4E79")}


def _poner(ws, ref: str, valor, fuente):
    ws[ref] = valor
    ws[ref].font = fuente


def _encabezado(ws, fila: int, columnas: list[tuple[str, float]], e: dict, desde_col: int = 1, notas: dict | None = None):
    for i, (texto, ancho) in enumerate(columnas):
        col = desde_col + i
        c = ws.cell(row=fila, column=col, value=texto)
        c.fill, c.font, c.alignment, c.border = e["enc_fill"], e["enc_font"], e["enc_alin"], e["borde"]
        ws.column_dimensions[get_column_letter(col)].width = ancho
        if notas and texto in notas:
            nota = Comment(notas[texto], "Plataforma Ogilvy")
            nota.width, nota.height = 320, 130
            c.comment = nota
    ws.row_dimensions[fila].height = 34


def _formato(ws, primera: int, columnas: dict[int, str], e: dict, hasta: int | None = None, ancho_total: int = 0):
    """Deja el formato de las filas de datos: texto para los códigos (un EAN de 13 cifras no puede salir como 8,8E+12) y pesos para los precios."""
    for r in range(primera, (hasta or primera + FILAS_PREPARADAS) + 1):
        for col in range(1, ancho_total + 1):
            c = ws.cell(row=r, column=col)
            c.font, c.border = e["cuerpo"], e["borde"]
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if col in columnas:
                c.number_format = columnas[col]


def _lista(ws, rango: str, opciones: list[str], aviso: str):
    """Un desplegable de ayuda: escribir otra cosa se permite (el cliente puede usar otras palabras), el desplegable solo evita errores de tecla."""
    dv = DataValidation(type="list", formula1='"' + ",".join(opciones) + '"', allow_blank=True, showErrorMessage=False)
    dv.promptTitle, dv.prompt, dv.showInputMessage = "Ayuda", aviso, True
    ws.add_data_validation(dv)
    dv.add(rango)


# ---------------------------------------------------------------------------- hoja de instrucciones
def _instrucciones(wb, titulo: str, intro: list[str], columnas: list[tuple[str, str, str]], reglas: list[str], marca: str, ejemplo: bool):
    ws = wb.create_sheet("Instrucciones", 0)
    e = _estilos(marca)
    ws.sheet_view.showGridLines = False
    for col, ancho in zip("ABCD", (30, 78, 14, 2)):
        ws.column_dimensions[col].width = ancho
    _poner(ws, "A1", titulo, e["titulo"])
    fila = 3
    for t in intro:
        ws.cell(row=fila, column=1, value=t).font = e["cuerpo"]
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        ws.cell(row=fila, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[fila].height = 32 if len(t) > 100 else 18
        fila += 1
    if ejemplo:
        c = ws.cell(row=fila, column=1, value="Esta versión trae filas de EJEMPLO para que veas cómo se llena. Bórralas antes de subir el archivo.")
        c.font, c.fill = Font(name="Arial", bold=True, size=10, color="7A4B00"), e["aviso_fill"]
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        fila += 1
    fila += 1
    for j, t in enumerate(("Columna", "Qué lleva", "¿Obligatoria?")):
        c = ws.cell(row=fila, column=1 + j, value=t)
        c.fill, c.font, c.alignment, c.border = e["enc_fill"], e["enc_font"], e["enc_alin"], e["borde"]
    fila += 1
    for nombre, que, obligatoria in columnas:
        for j, t in enumerate((nombre, que, obligatoria)):
            c = ws.cell(row=fila, column=1 + j, value=t)
            c.font, c.border = Font(name="Arial", size=10, bold=(j == 0)), e["borde"]
            c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="center" if j == 2 else "left")
        ws.row_dimensions[fila].height = max(18, 15 * (1 + len(que) // 84))
        fila += 1
    fila += 1
    ws.cell(row=fila, column=1, value="Reglas para que la plataforma lo lea bien").font = Font(name="Arial", bold=True, size=11)
    fila += 1
    for r in reglas:
        c = ws.cell(row=fila, column=1, value="• " + r)
        c.font, c.alignment = e["cuerpo"], Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        ws.row_dimensions[fila].height = max(18, 15 * (1 + len(r) // 118))
        fila += 1


REGLAS_COMUNES = [
    "No cambies el nombre de las columnas ni de las hojas que ya están: la plataforma las reconoce por su nombre.",
    "Puedes agregar columnas propias a la derecha; la plataforma las conserva como datos extra.",
    "Lo que está oculto en el Excel NO se toma: filas ocultas, filtradas o en hojas ocultas se dejan fuera a propósito.",
    "Los precios van solo con números (2099900), sin signos ni puntos. Los códigos EAN van como texto: la plantilla ya los deja así.",
]


# ---------------------------------------------------------------------------- Electro
def _electro(marca: str, ejemplo: bool) -> Workbook:
    nom = PM.de(marca)["nombre"]
    e = _estilos(marca)
    wb = Workbook()
    wb.remove(wb.active)
    textos = [t for _, t in X.CAMPOS]
    textos[0], textos[1] = textos[1], textos[0]                         # «Agrupado» (la etiqueta) antes que «No.» (el número), como se escribe
    cabeza = [(t, ANCHOS_ELECTRO[i + 1]) for i, t in enumerate(textos)]
    notas = {
        "Agrupado": f"El canal y la marca, por ejemplo «Spot {nom}». La plataforma solo toma las filas que dicen {nom}.",
        "No.": "El número de la dinámica (1, 2, 3…). Las filas de apoyo que siguen (por ejemplo la barra de sonido de un TV) van SIN número.",
        "Código EAN/SAP": "El código del producto, como texto. Para un llamado (texto con descuentos de varias marcas) escribe LLAMADO.",
        "Descripción EAN/SAP Sistema": "El nombre del producto. En un llamado va aquí el texto de la dinámica.",
        "Descripción Folleto": "Cómo se lee el producto en la pieza. En un llamado, los EAN de los productos separados por /.",
        "Vigencia": "Hasta cuándo vale, como va en la pieza: «29 DE OCTUBRE AL 04 DE NOVIEMBRE».",
        "PVP Regular": "Solo números. PVP TMC es el precio con la Tarjeta Cencosud.",
    }
    for hoja, titulo, etiqueta in HOJAS_ELECTRO:
        ws = wb.create_sheet(hoja)
        ws.sheet_view.showGridLines = False
        _poner(ws, "F2", titulo.format(marca=nom), e["titulo"])
        _poner(ws, "B4", f"Escribe una fila por producto desde la fila 8. «Agrupado» debe decir {nom} (por ejemplo «{etiqueta.format(marca=nom)}»). "
                         "Una fila con número abre una dinámica; las que le siguen sin número son su apoyo.", e["nota"])
        _encabezado(ws, 7, cabeza, e, desde_col=2, notas=notas)
        ws.column_dimensions["A"].width = ANCHOS_ELECTRO[0]
        ws.freeze_panes = "A8"
        formatos = {5: "@", 15: '"$" #,##0', 16: '"$" #,##0', 17: '"$" #,##0', 13: "0"}
        _formato(ws, 8, formatos, e, ancho_total=18)
        _lista(ws, f"B8:B{8 + FILAS_PREPARADAS}", [etiqueta.format(marca=nom)], f"Debe decir {nom}.")
        ws.auto_filter.ref = f"B7:R{8 + FILAS_PREPARADAS}"
    if ejemplo:
        _ejemplos_electro(wb, nom, e)
    _instrucciones(wb, f"Plantilla de Electro · {nom}", [
        f"Esta es la estructura que la plataforma lee para el Excel de Electro de {nom}: una hoja por canal y una fila por producto.",
        "Si el cliente te manda el Excel con otra estructura, copia sus filas a esta plantilla (columna por columna) y sube la plantilla.",
    ], [
        ("Agrupado", f"El canal y la marca: «Spot {nom}», «Cuña {nom}»… Solo se toman las filas que dicen {nom}.", "Sí"),
        ("No.", "El número de la dinámica. Una fila con número abre una dinámica; las filas siguientes sin número son su apoyo.", "Sí"),
        ("Sección", "El número o nombre de la sección del producto.", "No"),
        ("Código EAN/SAP", "El código del producto, como texto. Para un llamado (un descuento general o varias marcas) escribe LLAMADO.", "Sí"),
        ("Descripción EAN/SAP Sistema", "El nombre del producto como está en el sistema. En un llamado va aquí el texto de la dinámica.", "Sí"),
        ("Descripción Folleto", "Cómo se lee el producto en la pieza. En un llamado, los EAN de los productos separados por /.", "No"),
        ("Logo Marca", "La marca del producto (LG, HACEB…).", "No"),
        ("Dimensiones del producto / Bullets", "Medidas y puntos clave del producto.", "No"),
        ("Observaciones / Características", "Referencia, capacidad y logos que acompañan al producto.", "No"),
        ("Observaciones para agencia", "Instrucciones internas de diseño. No salen en el texto del copy.", "No"),
        ("Foto", "ADJUNTA cuando la foto va adjunta.", "No"),
        ("Unid. Disp.", "Unidades disponibles, solo el número.", "No"),
        ("Vigencia", "Hasta cuándo vale, como va en la pieza: «29 DE OCTUBRE AL 04 DE NOVIEMBRE».", "Sí"),
        ("PVP Regular / PVP OFERTA / PVP TMC", "Los tres precios, solo números. TMC es el de la Tarjeta Cencosud.", "Sí (al menos uno)"),
        ("Garantía", "«1 AÑO», «2 AÑOS»…", "No"),
    ], [
        "Las hojas se llaman por su canal: Comercial (TV), Cuña, Digital, Mail FDS, SMS, Whatsapp y Radio Digital. SMS y Radio Digital solo se limpian: no llevan copy.",
        "El encabezado va en la fila 7. Las filas de datos empiezan en la 8.",
    ] + REGLAS_COMUNES, marca, ejemplo)
    wb.active = 0
    return wb


def _ejemplos_electro(wb, nom: str, e: dict):
    comunes = {"vig": "29 DE OCTUBRE AL 04 DE NOVIEMBRE", "foto": "ADJUNTA"}
    filas = {
        "Comercial": [
            ["Spot {m}", 1, 42, "7709000000011", "EJEMPLO · Smart TV Led FHD 43 pulgadas", "Smart TV Led FHD 43\"", "MARCA X", "43\" 108 CM", "Ref: 43XX90", None, comunes["foto"], 300, comunes["vig"], 899900, 849900, 799900, "1 AÑO"],
            [None, None, None, "7709000000028", "EJEMPLO · Barra de sonido (apoyo del TV: sin número)", None, "MARCA X", None, None, None, None, None, None, None, None, None, None],
            ["Spot {m}", 2, 40, "LLAMADO", "EJEMPLO · ¡Renueva tu hogar en {m}! Hasta 40% de descuento con Tarjeta Cencosud.", "7709000000035/7709000000042", "MULTIMARCA", None, None, None, comunes["foto"], 200, comunes["vig"], None, None, None, "1 AÑO"],
        ],
        "Cuña": [["Cuña {m}", 1, 41, "7709000000059", "EJEMPLO · Cafetera 12 tazas", "Cafetera 12 tazas", "MARCA Y", None, None, None, comunes["foto"], 250, comunes["vig"], 119900, 95900, 89900, "1 AÑO"]],
        "Digital": [["Digital {m}", 1, 40, "7709000000066", "EJEMPLO · Lavadora carga superior 19 kg", "Lavadora carga superior", "MARCA Z", "62 x 111 x 67 cm", "Capacidad: 19 kg", None, comunes["foto"], 100, comunes["vig"], 2732900, 1659900, 1539900, "2 AÑOS"]],
        "Mail FDS": [["Mail {m}", 1, 40, "7709000000073", "EJEMPLO · Nevera no frost 313 litros", "Nevera no frost", "MARCA W", None, None, None, comunes["foto"], 200, comunes["vig"], 2621900, 1669900, 1479900, "1 AÑO"]],
    }
    for hoja, lista in filas.items():
        ws = wb[hoja]
        for i, f in enumerate(lista, 8):
            for j, v in enumerate(f, 2):
                if isinstance(v, str):
                    v = v.replace("{m}", nom)
                ws.cell(row=i, column=j, value=v).font = e["ejemplo_font"]


# ---------------------------------------------------------------------------- Food
def _food(marca: str, ejemplo: bool) -> Workbook:
    nom = PM.de(marca)["nombre"].upper()
    e = _estilos(marca)
    wb = Workbook()
    ws = wb.active
    ws.title = "Propuesta Dinamica FDS"
    ws.sheet_view.showGridLines = False
    _poner(ws, "A1", f"Biblia de Food · {PM.de(marca)['nombre']}", e["titulo"])
    _poner(ws, "A2", f"Una fila por dinámica, desde la fila 4. BANDERA debe decir {nom} y alguna columna de medios (MASIVOS, DIGITAL o DIRECTOS) debe decir en qué medio de {nom} sale.", e["nota"])
    notas = {
        "BANDERA": f"La marca de la dinámica. Debe decir {nom} («{nom}», «JUMBO // {nom}»). Si no la nombra, la fila no se toma.",
        "Descripción": "La dinámica como la dice el cliente: «25% TMC o 20% OMP en cerdo fresco».",
        "Fecha vigencia": "«30 DE OCT AL 02 DE NOV».",
        "MASIVOS": f"Medios masivos de {nom}: «TV SOLO {nom}», «CUÑA {nom}». Una dinámica sin medio en ninguna de las tres columnas no genera piezas.",
        "DIGITAL": f"«DIGITAL {nom}», «WHATSAPP {nom}».",
        "DIRECTOS": f"Medios dirigidos de {nom}: «MAIL {nom}», «SMS {nom}».",
        "Propuesta Planificación": "La columna debe existir. Para Metro no decide los medios (mandan MASIVOS, DIGITAL y DIRECTOS).",
    }
    _encabezado(ws, 3, ENCABEZADOS_FOOD, e, notas=notas)
    ws.freeze_panes = "A4"
    _formato(ws, 4, {}, e, ancho_total=len(ENCABEZADOS_FOOD))
    ws.auto_filter.ref = f"A3:{get_column_letter(len(ENCABEZADOS_FOOD))}{4 + FILAS_PREPARADAS}"
    _lista(ws, f"C4:C{4 + FILAS_PREPARADAS}", [nom, f"JUMBO // {nom}" if nom != "JUMBO" else "JUMBO // METRO"], f"Debe nombrar a {nom}.")
    _lista(ws, f"D4:D{4 + FILAS_PREPARADAS}", ["CUARTILLA", "OCTAVILLA"], "El formato de la pieza del cliente.")
    if ejemplo:
        otra = "JUMBO"
        filas = [
            ["PFT", "PLS", nom, "CUARTILLA", "EJEMPLO · 25% TMC o 20% OMP en cerdo fresco", "07 DE NOV", f"TV SOLO {nom}", f"DIGITAL {nom}", None, "TV", LEGAL, "Cuartilla del 06 al 08 de noviembre"],
            ["PGC", "RANCHO", f"{otra} // {nom}", "CUARTILLA", "EJEMPLO · 40% TMC o 30% OMP en aceites", "06 AL 08 DE NOV", f"CUÑA {nom}", None, f"WHATSAPP {nom}", "CUÑA", LEGAL, "Cuartilla del 06 al 08 de noviembre"],
        ]
        for i, f in enumerate(filas, 4):
            for j, v in enumerate(f, 1):
                ws.cell(row=i, column=j, value=v).font = e["ejemplo_font"]
    columnas = [
        ("SECTOR · SECCION", "Sector y sección del producto (PFT, PGC…). Solo orientan: no cambian el texto.", "No"),
        ("BANDERA", f"La marca de la dinámica. Debe nombrar a {nom}: «{nom}» o «JUMBO // {nom}». Una fila que no la nombre no se toma.", "Sí"),
        ("TIPO", "El formato de la pieza del cliente: CUARTILLA u OCTAVILLA.", "No"),
        ("Descripción", "La dinámica como la dice el cliente: «25% TMC o 20% OMP en cerdo fresco». De aquí sale el texto.", "Sí"),
        ("Fecha vigencia", "«30 DE OCT AL 02 DE NOV». La locución dice el mes completo.", "Sí"),
        ("MASIVOS · DIGITAL · DIRECTOS", f"En qué medios sale y de qué marca: «TV SOLO {nom}», «CUÑA {nom}», «DIGITAL {nom}», «WHATSAPP {nom}», «MAIL {nom}», «SMS {nom}». "
                                         "Con varios medios en una celda sepáralos con // . La plataforma arma una pieza por cada medio de la marca.", "Sí (al menos una)"),
        ("Propuesta Planificación", "La columna debe existir (la plataforma la usa para reconocer el archivo). Para Metro no decide los medios.", "Sí (la columna)"),
        ("Legales", "El texto legal de la pieza. Va en los legales de la PPT.", "No"),
        ("Ubicación de foto", "Dónde está la foto o la cuartilla del cliente.", "No"),
    ]
    _instrucciones(wb, f"Plantilla de Food · {PM.de(marca)['nombre']}", [
        f"Esta es la estructura que la plataforma lee para la biblia de Food de {PM.de(marca)['nombre']}: una fila por dinámica de descuento.",
        "Si el cliente te manda el Excel con columnas distintas o faltantes, copia sus filas a esta plantilla y sube la plantilla.",
    ], columnas, ["El encabezado va en la fila 3. Las dinámicas empiezan en la fila 4.",
                  "Las ventas estimadas y las demás columnas comerciales del cliente no hacen falta: la plataforma no las lee."] + REGLAS_COMUNES, marca, ejemplo)
    wb.active = 0
    return wb


# ---------------------------------------------------------------------------- calendario del mes
def _mes(marca: str, ejemplo: bool) -> Workbook:
    nom = PM.de(marca)["nombre"].upper()
    e = _estilos(marca)
    hoy = X.hoy_bogota()
    wb = Workbook()
    wb.remove(wb.active)
    notas = {
        "FECHA": "El día del mes en que sale la pieza, solo el número (7). También sirve una fecha completa.",
        "MEDIO": f"Qué pieza es y de qué marca: «TV NACIONAL {nom} SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PRÓXIMO MIÉRCOLES EN {nom}) PAGA POR {nom}». "
                 "Las palabras TV NACIONAL, TV DIGITAL, CUÑA DIGITAL, WHATSAPP, MAIL o SMS dicen qué es.",
        "Descripción": "La dinámica o el producto, como lo escribe el cliente.",
        "DURACIÓN": "«10 segundos» o «20 segundos».",
        "Fecha vigencia": "Hasta cuándo vale la oferta: «6 al 12 de agosto de 2026».",
        "Precio Regular": "Solo números. Para una dinámica de descuento (sin precios), déjalo vacío.",
    }
    meses = [(hoy.year, hoy.month), (hoy.year + (hoy.month == 12), hoy.month % 12 + 1)]
    for anio, mes in meses:
        ws = wb.create_sheet(f"{X._NOMBRE_MES[mes].upper()} {anio}")
        ws.sheet_view.showGridLines = False
        _encabezado(ws, 1, ENCABEZADOS_MES, e, notas=notas)
        ws.freeze_panes = "A2"
        _formato(ws, 2, {2: "0", 7: "#,##0", 8: "#,##0", 9: "#,##0", 10: "#,##0", 11: "0"}, e, ancho_total=len(ENCABEZADOS_MES))
        _lista(ws, f"A2:A{2 + FILAS_PREPARADAS}", ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"], "El día de la semana.")
        _lista(ws, f"E2:E{2 + FILAS_PREPARADAS}", ["10 segundos", "20 segundos"], "La duración de la pieza.")
        ws.auto_filter.ref = f"A1:{get_column_letter(len(ENCABEZADOS_MES))}{2 + FILAS_PREPARADAS}"
    if ejemplo:
        ws = wb[wb.sheetnames[0]]
        d1 = min(hoy.day, 20)
        vig = f"{d1} al {d1 + 6} de {X._NOMBRE_MES[hoy.month]} de {hoy.year}"
        filas = [
            ["JUEVES", d1 + 1, f"TV NACIONAL {nom} SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PRÓXIMO MIÉRCOLES EN {nom}) PAGA POR {nom}", "EJEMPLO · Nevera no frost 404 litros",
             "10 segundos", vig, 2878900, 1789900, 1609900, None, 90, "90 Unidades nacionales. Aplica en línea de cajas.", "ADJUNTA", "LOOK GENERICO"],
            ["VIERNES", d1 + 2, f"CUÑA DIGITAL {nom} SALE A PARTIR DEL VIERNES (HASTA EL DOMINGO EN {nom}) PAGA POR {nom}", "EJEMPLO · 25% TMC o 20% OMP en cerdo fresco",
             "10 segundos", vig, None, None, None, None, 2000, LEGAL, "Cuartilla del 07 al 09", "LOOK GENERICO"],
        ]
        for i, f in enumerate(filas, 2):
            for j, v in enumerate(f, 1):
                ws.cell(row=i, column=j, value=v).font = e["ejemplo_font"]
    _instrucciones(wb, f"Plantilla del calendario del mes · {PM.de(marca)['nombre']}", [
        f"Esta es la estructura que la plataforma lee para el calendario de {PM.de(marca)['nombre']}: una hoja por mes y una fila por pieza.",
        "Al subirlo eliges de qué día a qué día armar. Si el cliente cambia columnas, copia sus filas a esta plantilla y sube la plantilla.",
    ], [
        ("DIA · FECHA", "El día de la semana y el número del día del mes en que sale la pieza (7). Con la FECHA la plataforma elige qué entra en las fechas que pidas.", "FECHA sí"),
        ("MEDIO", f"Qué pieza es y de qué marca, en una sola frase: «TV NACIONAL {nom} SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PRÓXIMO MIÉRCOLES EN {nom}) PAGA POR {nom}». "
                  f"Debe nombrar a {nom}. Reconoce: TV NACIONAL, TV DIGITAL, CUÑA DIGITAL (o radio), WHATSAPP, MAIL y SMS.", "Sí"),
        ("Descripción", "El producto o la dinámica, como lo escribe el cliente.", "Sí"),
        ("DURACIÓN", "«10 segundos» o «20 segundos». Si todas las piezas de un medio dicen lo mismo, ese es el largo del plan.", "No"),
        ("Fecha vigencia", "Hasta cuándo vale: «6 al 12 de agosto de 2026».", "Sí"),
        ("Precio Regular · Directo · TMC · PRECIO PUNTOS", "Los precios, solo números. En una dinámica de descuento se dejan vacíos.", "No"),
        ("Unidades disponibles / Kgs", "Solo el número.", "No"),
        ("Legales", "El texto legal de la pieza.", "No"),
        ("Ubicación de foto · REFERENCIA COMERCIAL", "Dónde está la foto o cuartilla y el look de la pieza.", "No"),
    ], ["Una hoja por mes y con el mes y el año en el nombre («NOVIEMBRE 2026»): así la plataforma sabe de qué mes es cada fila.",
        "El encabezado va en la fila 1. Las piezas empiezan en la fila 2.",
        "Esta plantilla trae este mes y el siguiente. Para otro mes, copia una hoja y cámbiale el nombre."] + REGLAS_COMUNES, marca, ejemplo)
    wb.active = 0
    return wb


# ---------------------------------------------------------------------------- salida
def construir(clave: str, marca: str, ejemplo: bool = False) -> bytes:
    """El .xlsx de una plantilla. `ValueError` si esa plantilla no existe para esa marca."""
    if clave not in PLANTILLAS or marca not in PLANTILLAS[clave]["marcas"]:
        raise ValueError("Esa plantilla no existe.")
    wb = {"electro": _electro, "food": _food, "mes": _mes}[clave](marca, ejemplo)
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()
