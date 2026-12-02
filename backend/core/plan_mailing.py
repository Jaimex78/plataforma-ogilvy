"""Mailings de Easy: del Word de la solicitud («Solicitud.docx») al mailing con sus copys, su boceto, la PPT y el Excel.

Easy no pide sus mailings por el cuadro de materiales: manda un Word por mailing con
  Nombre del Mail/WhatsApp · Fecha de entrega · Vigencia de la pieza · Look ·
  Información (la idea del mail y notas como «Hacer una minisección de esferas navideñas») ·
  los productos, cada uno con su enlace a easy.com.co, su foto y un párrafo «Nombre ⏎ SKU ⏎ Precio Antes: $… ⏎ Ahora: $…» ·
  Mandatorios (los textos que tienen que ir tal cual).
Cada Word es un plan con una sola pieza, el mailing (cm_mail del cuadro de materiales): el resto (opciones de copy, ajustes con IA, versiones,
check, bitácora, PPT y Excel) es el mismo motor. Los productos y precios van tal cual en el mail; la IA escribe asunto, preheader, titular,
línea de apoyo, vigencia, el nombre corto de cada producto, cierre y botón. De las fotos del Word (pantallazos de la página del producto)
se guarda solo la foto del producto; el resto de la tarjeta (nombre, SKU, precios) el boceto lo arma con los datos."""
from __future__ import annotations
import io
import re
import zipfile
from pathlib import Path

from PIL import Image, ImageOps

from . import plan_cm as CM

BIBLIA = "mailing"
MODULO = {"easy": "mailing_easy"}       # el módulo que da acceso a los mailings de cada marca (clientes.MODULOS)
MAX_PRODUCTOS = CM.MAX_PRODUCTOS_MAIL
MAX_IMAGEN_PX = 25_000_000
_CAMPOS = {"nombre": r"nombre del (?:mail|correo|whatsapp)[^:]*", "entrega": r"fecha de entrega", "vigencia": r"vigencia(?: de la pieza)?",
           "look": r"look", "informacion": r"informaci[oó]n", "mandatorios": r"mandatorios?"}


def _texto(parrafo: str) -> str:
    """El texto de un párrafo de Word, con sus saltos de línea y tabulaciones."""
    t = re.sub(r"<w:br[^>]*/>|<w:cr/>", "\n", parrafo)
    t = re.sub(r"<w:tab/>", " ", t)
    partes = re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>|(\n)", t)
    s = "".join(a or b for a, b in partes)
    s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
    return "\n".join(re.sub(r"[ \t\xa0]+", " ", x).strip() for x in s.split("\n")).strip()


def _precio(t: str) -> int | None:
    d = re.sub(r"[^\d]", "", t or "")
    return int(d) if d else None


def _producto(t: str) -> dict | None:
    """«Árbol de navidad 230 cm ⏎ 1336734 ⏎ Precio Antes: $919.990 ⏎ Ahora: $299.900» → producto. None si el párrafo no es un producto."""
    n = CM.norm(t)
    antes = re.search(r"antes\s*:?\s*\$?\s*([\d.,]+)", n)
    ahora = re.search(r"ahora\s*:?\s*\$?\s*([\d.,]+)", n)
    if not (antes or ahora):
        return None
    lineas = [x.strip() for x in t.split("\n") if x.strip()]
    sku = next((x for x in lineas if re.fullmatch(r"\d{5,9}", x)), "")
    if not sku:              # todo en una línea: «Árbol de navidad 230 cm 1336734 Precio Antes: …»
        m = re.search(r"\b(\d{6,9})\b", t)
        sku = m.group(1) if m else ""
    nombre = next((x for x in lineas if x != sku and not re.match(r"(?i)\s*(precio|antes|ahora)", x)), "")
    if sku and sku in nombre:
        nombre = nombre.split(sku)[0].strip()
    nombre = re.split(r"(?i)\s*precio\s+antes", nombre)[0].strip()
    return {"sku": sku, "nombre": nombre, "llamado": "", "antes": _precio(antes.group(1)) if antes else None,
            "ahora_omp": _precio(ahora.group(1)) if ahora else None, "dto_omp": None, "ahora_tcm": None, "dto_tcm": None,
            "medio_omp": ""}        # el Word no dice con qué medio de pago: la IA no debe inventarlo


def _tramos(perfil: list[float], umbral: float, hueco: int) -> list[tuple[int, int, float]]:
    """Los tramos con tinta de un perfil (columnas o filas), juntando los que separa un hueco corto: [(inicio, fin, tinta)]."""
    out: list[list] = []
    for i, v in enumerate(perfil):
        if v <= umbral:
            continue
        if out and i - out[-1][1] <= hueco:
            out[-1][1] = i + 1
            out[-1][2] += v
        else:
            out.append([i, i + 1, v])
    return [tuple(t) for t in out]


def solo_foto(im: Image.Image) -> Image.Image:
    """Easy pega en el Word pantallazos de la página del producto: la foto a la izquierda y el nombre, el precio y el botón a la derecha.
    Se queda solo la foto: la mancha más grande de la mitad izquierda (sin el sello «1/4», el corazón ni la flecha de la galería).
    Una foto que no es pantallazo (no es mucho más ancha que alta) queda igual."""
    if im.width < im.height * 1.8:
        return im
    izq = im.crop((0, 0, im.width // 2, im.height)).convert("RGB")
    tinta = ImageOps.invert(izq.convert("L")).point(lambda v: 255 if v > 40 else 0)
    cols = list(tinta.resize((tinta.width, 1), Image.BOX).getdata())
    tc = _tramos(cols, 2, max(3, tinta.width // 30))
    if not tc:
        return im
    x0, x1, _ = max(tc, key=lambda t: t[2])
    filas = list(tinta.crop((x0, 0, x1, tinta.height)).resize((1, tinta.height), Image.BOX).getdata())
    tf = _tramos(filas, 2, max(3, tinta.height // 30))
    if not tf:
        return im
    y0, y1, _ = max(tf, key=lambda t: t[2])
    if (x1 - x0) < 20 or (y1 - y0) < 20:
        return im
    m = 6
    return izq.crop((max(0, x0 - m), max(0, y0 - m), min(izq.width, x1 + m), min(izq.height, y1 + m)))


def _guardar_imagen(datos: bytes, destino: Path) -> bool:
    """Revisa que sea una imagen de verdad y no gigante, y la guarda como JPEG reducido (sin nada más del archivo original)."""
    try:
        with Image.open(io.BytesIO(datos)) as im:
            if im.width * im.height > MAX_IMAGEN_PX:
                return False
            im = im.convert("RGBA")
            fondo = Image.new("RGB", im.size, "white")
            fondo.paste(im, mask=im.getchannel("A"))
            fondo = solo_foto(fondo)
            fondo.thumbnail((900, 900))
            destino.parent.mkdir(parents=True, exist_ok=True)
            fondo.save(destino, "JPEG", quality=85)
        return True
    except Exception:
        return False


def leer(ruta: Path, carpeta_img: Path) -> dict:
    """{nombre, entrega, vigencia, look, informacion, mandatorios, notas: [{texto, antes}], productos, avisos}. Las fotos de los productos quedan en
    `carpeta_img` (1.jpg, 2.jpg…) y cada producto dice cuál es la suya (`imagen`, relativa a la carpeta de subidas)."""
    try:
        z = zipfile.ZipFile(ruta)
        xml = z.read("word/document.xml").decode("utf-8", "replace")
        rels = dict(re.findall(r'Id="(rId\d+)"[^>]*?Target="([^"]+)"', z.read("word/_rels/document.xml.rels").decode("utf-8", "replace")))
    except (zipfile.BadZipFile, KeyError) as e:
        raise CM.ErrorCuadro("No pude leer el Word. Revisa que sea la solicitud del mailing en .docx.") from e
    cuerpo = re.search(r"<w:body>(.*)</w:body>", xml, re.S)
    if not cuerpo:
        raise CM.ErrorCuadro("El Word está vacío.")
    datos = {k: "" for k in _CAMPOS}
    informacion, mandatorios, notas, productos, avisos = [], [], [], [], []
    seccion, enlace, imagen = "", "", None
    for m in re.finditer(r"<w:p[ >].*?</w:p>", cuerpo.group(1), re.S):
        p = m.group(0)
        texto = _texto(p)
        fotos = [rels.get(r) for r in re.findall(r'r:embed="(rId\d+)"', p)]
        vinculos = [rels.get(r) for r in re.findall(r'<w:hyperlink [^>]*r:id="(rId\d+)"', p)]
        if fotos and fotos[0] and len(productos) < MAX_PRODUCTOS:
            imagen = fotos[0]
        if re.match(r"https?://", texto) or vinculos:
            enlace = texto if re.match(r"https?://", texto) else (vinculos[0] or "")
            continue
        if not texto:
            continue
        campo = next((k for k, pat in _CAMPOS.items() if re.match(rf"(?i)\s*{pat}\s*:", CM.norm(texto))), None)
        if campo:
            valor = texto.split(":", 1)[1].strip()
            seccion = campo if campo in ("informacion", "mandatorios") else seccion
            if campo in ("informacion", "mandatorios"):
                if valor:
                    (informacion if campo == "informacion" else mandatorios).append(valor)
            else:
                datos[campo] = valor
            continue
        prod = _producto(texto)
        if prod and len(productos) < MAX_PRODUCTOS:
            n = len(productos) + 1
            prod["url"] = enlace if enlace.startswith("https://") else ""
            if imagen and imagen.startswith("media/"):
                destino = carpeta_img / f"{n}.jpg"
                try:
                    if _guardar_imagen(z.read(f"word/{imagen}"), destino):
                        prod["imagen"] = f"{carpeta_img.name}/{n}.jpg"
                except KeyError:
                    pass
            productos.append(prod)
            enlace, imagen = "", None
            continue
        if seccion == "mandatorios":
            mandatorios.append(texto)
        elif productos or re.search(r"(?i)secci[oó]n|bloque|destacar|poner|hacer", texto):
            if not re.fullmatch(r"(?i)gracias\.?", texto):
                notas.append({"texto": texto, "antes": len(productos)})       # una nota del cliente que va antes del producto número `antes`
        else:
            informacion.append(texto)
    if not productos:
        avisos.append("No encontré productos en el Word (nombre, SKU y «Precio Antes / Ahora»). El mailing se arma solo con textos.")
    sin_foto = [p["nombre"] for p in productos if not p.get("imagen")]
    if productos and sin_foto:
        avisos.append(f"{len(sin_foto)} producto{'s' if len(sin_foto) > 1 else ''} sin foto en el Word: el boceto deja su espacio vacío.")
    return {**datos, "informacion": "\n".join(informacion), "mandatorios": "\n".join(mandatorios), "notas": notas,
            "productos": productos, "avisos": avisos}


def pieza(r: dict, nombre_archivo: str) -> dict:
    """La única pieza del plan: el mailing, con los productos del Word y la solicitud del cliente."""
    nombre = r.get("nombre") or Path(nombre_archivo).stem
    fila = CM.fila_mailing(None, nombre.upper())
    fila.pop("manual", None)
    fila["nomenclatura"] = "MAIL-" + re.sub(r"[^A-Z0-9]+", "_", CM.norm(nombre).upper()).strip("_")
    fila["llamados"] = {"general": "", "productos": r["productos"]}
    fila["con_productos"] = bool(r["productos"])
    fila["solicitud"] = {k: r.get(k, "") for k in ("nombre", "entrega", "vigencia", "look", "informacion", "mandatorios")} | {"notas": r["notas"]}
    fila["entrega"] = r.get("entrega", "")
    return {"orden": 0, "hoja": "MAILING", "tipo": "cm_mail", "dinamicas": [[fila]]}


def texto_solicitud(fila: dict) -> str:
    """La solicitud como texto: para la IA y para validar las cifras."""
    s = fila.get("solicitud") or {}
    partes = [f"{et}: {s[k]}" for k, et in (("nombre", "Nombre del mail"), ("vigencia", "Vigencia de la pieza"), ("look", "Look"),
                                            ("informacion", "Información"), ("mandatorios", "Mandatorios (van tal cual)")) if s.get(k)]
    partes += [f"Nota del cliente (antes del producto {n['antes'] + 1}): {n['texto']}" for n in s.get("notas") or []]
    return "\n".join(partes)
