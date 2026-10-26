"""Descarga de las imágenes de los links del Excel de Puntos y armado del .zip.

El servidor abre direcciones que vienen escritas en un archivo que sube una persona: eso es lo que se llama SSRF (hacer que el servidor
pida una dirección interna, por ejemplo la del propio servidor o la de la nube). Por eso cada link pasa por estas reglas antes de pedirse:

  · solo http o https, sin usuario ni clave, y solo los puertos 80 y 443;
  · el nombre se resuelve y TODAS las direcciones tienen que ser públicas (nada de localhost, redes privadas, link-local ni la de metadatos);
  · la conexión se hace a la dirección ya validada (no se vuelve a resolver el nombre), con el nombre original solo para el certificado
    (todo con la biblioteca estándar: sin librerías de más en el servidor);
  · las redirecciones se siguen a mano, máximo 3, y cada una pasa otra vez por las reglas;
  · tiempo y tamaño limitados, y lo que llega tiene que ser de verdad una imagen (se abre con Pillow), no solo decirlo en el tipo de contenido."""
from __future__ import annotations
import csv
import http.client
import io
import ipaddress
import re
import socket
import ssl
import time
import unicodedata
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlsplit

import certifi
from PIL import Image

MAX_BYTES = 15 * 1024 * 1024            # por imagen
MAX_TOTAL = 150 * 1024 * 1024           # por Excel
MAX_LINKS_UNICOS = 300
MAX_PIXELES = 40_000_000
MAX_REDIRECCIONES = 3
T_CONEXION, T_LECTURA, T_TOTAL = 8.0, 15.0, 40.0      # segundos: para conectar, por lectura y por imagen entera (un servidor que gotea no nos retiene)
PUERTOS = {None, 80, 443}
FORMATOS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}
HILOS = 4


class ErrorLink(Exception):
    """Un link que no se descarga; el mensaje se muestra tal cual a quien sube el Excel."""


@dataclass
class Resultado:
    url: str
    ok: bool
    nombre: str = ""
    datos: bytes = b""
    ancho: int = 0
    alto: int = 0
    error: str = ""


# ---------------------------------------------------------------------------- reglas del link
def validar_url(url: str):
    """(esquema, nombre, puerto, ruta) o ErrorLink. No resuelve nada todavía."""
    if not isinstance(url, str) or len(url) > 2000:
        raise ErrorLink("El link no es válido.")
    p = urlsplit(url.strip())
    if p.scheme not in ("http", "https"):
        raise ErrorLink("Solo se aceptan links http o https.")
    if not p.hostname:
        raise ErrorLink("El link no tiene dirección.")
    if p.username or p.password:
        raise ErrorLink("El link trae usuario o clave: no se descarga.")
    try:
        puerto = p.port
    except ValueError:
        raise ErrorLink("El link tiene un puerto no válido.")
    if puerto not in PUERTOS:
        raise ErrorLink("El link usa un puerto que no se permite.")
    ruta = (p.path or "/") + (("?" + p.query) if p.query else "")
    return p.scheme, p.hostname, puerto, ruta


def resolver_publica(nombre: str) -> str:
    """La dirección pública a la que se conectará el servidor. Si cualquiera de las direcciones del nombre no es pública, se rechaza todo."""
    try:
        info = socket.getaddrinfo(nombre, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ErrorLink("La dirección del link no existe.")
    ips = []
    for _, _, _, _, sa in info:
        ip = ipaddress.ip_address(sa[0].split("%")[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise ErrorLink("El link apunta a una dirección que no es pública: no se descarga.")
        ips.append(str(ip))
    if not ips:
        raise ErrorLink("La dirección del link no existe.")
    return ips[0]


# ---------------------------------------------------------------------------- red
def _pedir(esquema: str, nombre: str, puerto, ruta: str, ip: str):
    """Un GET a la dirección ya validada. Devuelve (estado, encabezados en minúscula, bytes, ubicación). Se puede reemplazar en las pruebas."""
    port = puerto or (443 if esquema == "https" else 80)
    sock = socket.create_connection((ip, port), timeout=T_CONEXION)
    try:
        sock.settimeout(T_LECTURA)
        if esquema == "https":
            # el certificado se verifica contra el NOMBRE del link, aunque la conexión vaya a la dirección ya validada
            sock = ssl.create_default_context(cafile=certifi.where()).wrap_socket(sock, server_hostname=nombre)
        conn = http.client.HTTPConnection(nombre, port)
        conn.sock = sock
        cab = {"Host": nombre + (f":{puerto}" if puerto else ""), "User-Agent": "PlataformaOgilvy/1.0 (cuadro de materiales)", "Accept": "image/*,*/*;q=0.5",
               "Accept-Encoding": "identity", "Connection": "close"}
        conn.request("GET", ruta, headers=cab)
        r = conn.getresponse()
        encabezados = {k.lower(): v for k, v in r.getheaders()}
        if r.status in (301, 302, 303, 307, 308):
            return r.status, encabezados, b"", encabezados.get("location")
        if r.status != 200:
            return r.status, encabezados, b"", None
        largo = encabezados.get("content-length")
        if largo and largo.isdigit() and int(largo) > MAX_BYTES:
            raise ErrorLink("La imagen es demasiado grande.")
        buf, limite = bytearray(), time.monotonic() + T_TOTAL
        while True:
            trozo = r.read(65536)
            if not trozo:
                break
            buf += trozo
            if len(buf) > MAX_BYTES:
                raise ErrorLink("La imagen es demasiado grande.")
            if time.monotonic() > limite:
                raise TimeoutError
        return 200, encabezados, bytes(buf), None
    finally:
        sock.close()


def _nombre_de(url: str, formato: str) -> str:
    base = unquote(urlsplit(url).path.rsplit("/", 1)[-1]) or "imagen"
    base = limpiar_nombre(base)
    ext = FORMATOS.get(formato, ".jpg")
    return base if base.lower().endswith(ext) or (ext == ".jpg" and base.lower().endswith(".jpeg")) else re.sub(r"\.[A-Za-z0-9]{2,5}$", "", base) + ext


def descargar(url: str) -> Resultado:
    """Baja una imagen cumpliendo las reglas de arriba. Nunca lanza: el motivo queda en `error`."""
    try:
        actual = url.strip()
        for _ in range(MAX_REDIRECCIONES + 1):
            esquema, nombre, puerto, ruta = validar_url(actual)
            ip = resolver_publica(nombre)
            estado, cab, datos, destino = _pedir(esquema, nombre, puerto, ruta, ip)
            if destino:
                actual = urljoin(actual, destino)
                continue
            if estado in (403, 404, 410):
                raise ErrorLink(f"El link no abre ({estado}): ya no existe o no es público.")
            if estado != 200:
                raise ErrorLink(f"El link respondió {estado}.")
            tipo = (cab.get("content-type") or "").split(";")[0].strip().lower()
            if tipo and not (tipo.startswith("image/") or tipo in ("application/octet-stream", "binary/octet-stream")):
                raise ErrorLink("El link no es una imagen.")
            if not datos:
                raise ErrorLink("El link llegó vacío.")
            try:
                with Image.open(io.BytesIO(datos)) as im:
                    im.verify()
                with Image.open(io.BytesIO(datos)) as im:
                    ancho, alto, formato = im.width, im.height, im.format
            except Exception:
                raise ErrorLink("El archivo no es una imagen válida.")
            if formato not in FORMATOS:
                raise ErrorLink("El formato de la imagen no se acepta.")
            if ancho * alto > MAX_PIXELES:
                raise ErrorLink("La imagen es demasiado grande.")
            return Resultado(url, True, _nombre_de(url, formato), datos, ancho, alto)
        raise ErrorLink("El link redirige demasiadas veces.")
    except ErrorLink as e:
        return Resultado(url, False, error=str(e))
    except (TimeoutError, socket.timeout):
        return Resultado(url, False, error="El link tardó demasiado en responder.")
    except ssl.SSLError:
        return Resultado(url, False, error="El certificado del sitio no es válido.")
    except (OSError, http.client.HTTPException):
        return Resultado(url, False, error="No se pudo conectar con el link.")
    except Exception:
        return Resultado(url, False, error="No se pudo descargar la imagen.")


def descargar_todas(urls: list[str], avance=None) -> dict[str, Resultado]:
    """Baja cada link una sola vez (varias dinámicas pueden repetir el mismo). `avance(hechas, total)` se llama a medida que termina cada una."""
    unicos = list(dict.fromkeys(u.strip() for u in urls))
    if len(unicos) > MAX_LINKS_UNICOS:
        raise ErrorLink(f"El Excel trae {len(unicos)} links distintos; el máximo es {MAX_LINKS_UNICOS}.")
    out: dict[str, Resultado] = {}
    total = 0
    with ThreadPoolExecutor(HILOS) as ex:
        for i, r in enumerate(ex.map(descargar, unicos), 1):
            total += len(r.datos)
            if total > MAX_TOTAL:
                r = Resultado(r.url, False, error="Se superó el tamaño máximo de imágenes por Excel.")
            out[r.url] = r
            if avance:
                avance(i, len(unicos))
    return out


# ---------------------------------------------------------------------------- nombres y .zip
def limpiar_nombre(s: str, largo: int = 80) -> str:
    """Un nombre seguro para archivo o carpeta: sin barras, sin caracteres prohibidos en Windows, sin puntos al final."""
    s = unicodedata.normalize("NFC", str(s or "")).replace("\n", " ")
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s[:largo].strip(" .") or "sin nombre")


def carpeta_de(d, largo: int = 90) -> str:
    """«01 Abarrotes - Droguería - Suavizante Downy, Top Terra...»."""
    partes = [p for p in (d.sector, d.seccion if d.seccion != d.sector else "", d.titulo_corto) if p]
    return limpiar_nombre(f"{d.n:02d} " + " - ".join(partes), largo)


def armar_zip(dinamicas, resultados: dict[str, Resultado], titulo: str = "Imágenes de Mi Promo") -> tuple[bytes, list[dict]]:
    """(bytes del zip, filas del índice). Una carpeta por dinámica con sus imágenes numeradas en el orden del Excel, más INDICE.csv."""
    indice, carpetas = [], set()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in dinamicas:
            carpeta = carpeta_de(d)
            while carpeta in carpetas:
                carpeta += " bis"
            carpetas.add(carpeta)
            usados = set()
            for i, link in enumerate(d.links, 1):
                r = resultados.get(link.strip())
                fila = {"n": d.n, "carpeta": carpeta, "sector": d.sector, "seccion": d.seccion, "vigencia": d.vigencia, "orden": i,
                        "archivo": "", "link": link, "estado": "", "ancho": 0, "alto": 0}
                if r and r.ok:
                    nombre = f"{i} {r.nombre}"
                    while nombre.lower() in usados:
                        nombre = "_" + nombre
                    usados.add(nombre.lower())
                    z.writestr(f"{carpeta}/{nombre}", r.datos)
                    fila.update(archivo=nombre, estado="Descargada", ancho=r.ancho, alto=r.alto)
                else:
                    fila["estado"] = "No se pudo descargar: " + (r.error if r else "sin respuesta")
                indice.append(fila)
        z.writestr("INDICE.csv", _csv(indice))
        z.writestr("LEEME.txt", _leeme(titulo, dinamicas, indice))
    return buf.getvalue(), indice


def _csv(indice: list[dict]) -> bytes:
    s = io.StringIO()
    w = csv.writer(s, delimiter=";")
    w.writerow(["Dinámica", "Carpeta", "Sector", "Sección", "Vigencia", "Imagen", "Archivo", "Ancho", "Alto", "Estado", "Link"])
    for f in indice:
        w.writerow([f["n"], f["carpeta"], f["sector"], f["seccion"], f["vigencia"], f["orden"], f["archivo"], f["ancho"] or "", f["alto"] or "", f["estado"], f["link"]])
    return ("﻿" + s.getvalue()).encode("utf-8")


def _leeme(titulo: str, dinamicas, indice: list[dict]) -> bytes:
    ok = sum(1 for f in indice if f["archivo"])
    mal = len(indice) - ok
    t = [titulo, "=" * len(titulo), "",
         f"{len(dinamicas)} dinámicas · {ok} imágenes descargadas" + (f" · {mal} que no se pudieron descargar" if mal else ""), "",
         "Cada carpeta es una dinámica del Excel, con el mismo número que lleva en la PPT. Las imágenes van numeradas en el orden",
         "en que aparecen en el Excel (la 1 es la de la columna «Imagen»). INDICE.csv lista todo, con el link de cada una.", ""]
    if mal:
        t += ["No se pudieron descargar:"] + [f"  · Dinámica {f['n']}, imagen {f['orden']}: {f['estado'].replace('No se pudo descargar: ', '')} ({f['link']})" for f in indice if not f["archivo"]]
    return "\n".join(t).encode("utf-8")
