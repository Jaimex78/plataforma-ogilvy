"""Configuración editable por el administrador. Se guarda en la base y tiene valores por defecto seguros."""
from __future__ import annotations
import json
import re
import yaml
from . import config
from .db.conexion import db

# Campos que puede mostrar el Excel de salida. El orden de esta lista es el orden de las opciones en pantalla.
COLUMNAS_DISPONIBLES = {
    "captura": "Captura (imagen de la dinámica)",
    "pagina": "Página", "nomenclatura": "Nomenclatura", "sello": "Sello",
    "producto": "Producto", "producto_2": "Producto 2", "producto_3": "Producto 3", "producto_4": "Producto 4",
    "descripcion_folleto": "Descripción del folleto (armada: «40% Tarjeta Cencosud En pollo…»)",
    "gramaje": "Gramaje", "gramaje_2": "Gramaje 2", "gramaje_3": "Gramaje 3",
    "und_prom": "Und. promoción", "und_prom_2": "Und. promoción 2", "und_prom_3": "Und. promoción 3",
    "omp_dto": "OMP dto", "tmc_dto": "TMC dto", "puntos_dto": "Puntos dto",
    "pague_omp": "Pague OMP", "lleve_omp": "Lleve OMP", "pague_tmc": "Pague TMC", "lleve_tmc": "Lleve TMC",
    "pague_puntos": "Pague puntos", "lleve_puntos": "Lleve puntos",
    "legales": "Legales", "observaciones": "Observaciones", "foto": "Foto", "unidades": "Unidades", "vigencia": "Vigencia",
    "pvp_regular": "PVP regular", "pvp_folleto": "PVP folleto", "pvp_folleto_2": "PVP folleto 2", "pvp_folleto_3": "PVP folleto 3",
    "pvp_tmc": "PVP TMC", "pvp_puntos": "PVP puntos", "puntos": "Puntos",
    "pum": "PUM", "pum_2": "PUM 2", "pum_3": "PUM 3",
    "nota_diferencia": "Nota de diferencia",
}

DEFAULTS = {
    "sesion_horas": 8,          # horas de sesión sin volver a iniciar
    "intentos_max": 5,          # intentos fallidos antes de bloquear esa cuenta
    "bloqueo_min": 5,           # minutos de bloqueo de la cuenta
    "clave_min": 10,            # largo mínimo de contraseña
    "ip_intentos_max": 20,      # intentos fallidos de login desde una misma IP (cualquier cuenta) antes de frenarla
    "ip_ventana_min": 10,       # minutos que cuentan para ese límite por IP
    "umbral_seguro": 0.70,      # puntaje mínimo para que la plataforma confíe sin preguntar
    "margen_seguro": 0.12,      # ventaja mínima sobre la segunda candidata
    "retencion_dias": 0,        # 0 = no borrar. Si no, borra archivos de generaciones con más de N días
    "respaldo_auto_horas": 24,  # cada cuántas horas se respalda la base sola. 0 = apagado
    "respaldos_max": 14,        # cuántos respaldos se conservan
    "etiqueta_medio": "Tarjeta Cencosud",  # cómo se nombra el medio de pago en la descripción armada
    "columnas_jumbo": None,     # None = usa config/plantilla_jumbo.yaml
    "columnas_metro": None,
    "openai_modelo": "gpt-4.1",  # modelo con el que se redactan los copys del plan de medios (editable)
    "plan_guia": "",            # guía de voz de Jumbo para la IA. Vacío = la que trae la plataforma
    "plan_guia_metro": "",      # la de Metro, igual
    "plan_guia_easy": "",       # la de Easy, igual
    "plan_backup_dias": 30,     # a los cuántos días los Excel de un plan pasan a la carpeta de backup. 0 = no mover
}
LIMITES = {
    "sesion_horas": (1, 72), "intentos_max": (3, 20), "bloqueo_min": (1, 120), "clave_min": (8, 64),
    "ip_intentos_max": (5, 200), "ip_ventana_min": (1, 120),
    "umbral_seguro": (0.5, 0.95), "margen_seguro": (0.0, 0.5), "retencion_dias": (0, 3650),
    "respaldo_auto_horas": (0, 720), "respaldos_max": (1, 60), "plan_backup_dias": (0, 3650),
}


def _leer_todo() -> dict:
    with db() as c:
        return {r["clave"]: json.loads(r["valor"]) for r in c.execute("SELECT clave,valor FROM ajuste")}


def todo() -> dict:
    g = _leer_todo()
    return {k: g.get(k, v) for k, v in DEFAULTS.items()}


def obtener(clave: str):
    return todo()[clave]


def guardar(cambios: dict) -> dict:
    """Valida y guarda. Devuelve los ajustes resultantes. Lanza ValueError con un mensaje legible."""
    with db() as c:
        for k, v in cambios.items():
            if k not in DEFAULTS:
                raise ValueError(f"Ajuste desconocido: {k}")
            if k in LIMITES:
                lo, hi = LIMITES[k]
                try:
                    v = float(v) if isinstance(DEFAULTS[k], float) else int(v)
                except (TypeError, ValueError):
                    raise ValueError(f"'{k}' debe ser un número.")
                if not lo <= v <= hi:
                    raise ValueError(f"'{k}' debe estar entre {lo} y {hi}.")
            elif k == "etiqueta_medio":
                if not isinstance(v, str) or not v.strip() or len(v.strip()) > 40:
                    raise ValueError("El nombre del medio de pago debe tener entre 1 y 40 caracteres.")
                v = v.strip()
            elif k == "openai_modelo":
                if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{2,60}", v.strip()):
                    raise ValueError("El nombre del modelo no es válido (letras, números, punto, guion o dos puntos).")
                v = v.strip()
            elif k in ("plan_guia", "plan_guia_metro", "plan_guia_easy"):
                if not isinstance(v, str) or len(v) > 4000:
                    raise ValueError("La guía de voz puede tener hasta 4000 caracteres.")
                v = v.strip()
            elif k.startswith("columnas_"):
                if v is not None:
                    if not isinstance(v, list) or not v or any(x not in COLUMNAS_DISPONIBLES for x in v):
                        raise ValueError("Columnas no válidas.")
                    if len(set(v)) != len(v):
                        raise ValueError("Hay columnas repetidas.")
            c.execute("INSERT INTO ajuste(clave,valor) VALUES(?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                      (k, json.dumps(v)))
    return todo()


def columnas(cadena: str) -> list[str]:
    elegidas = todo().get(f"columnas_{cadena}")
    if elegidas:
        return elegidas
    return yaml.safe_load((config.CONFIG / f"plantilla_{cadena}.yaml").read_text())["columnas"]


# La llave de OpenAI no es un ajuste más: nunca se devuelve a la pantalla, solo si existe y cómo termina.
def clave_openai() -> str:
    with db() as c:
        r = c.execute("SELECT valor FROM ajuste WHERE clave='openai_clave'").fetchone()
    return json.loads(r["valor"]) if r else ""


def guardar_clave_openai(valor: str | None):
    valor = (valor or "").strip()
    with db() as c:
        if not valor:
            c.execute("DELETE FROM ajuste WHERE clave='openai_clave'")
            return
        if not re.fullmatch(r"[A-Za-z0-9_\-]{20,300}", valor):
            raise ValueError("La llave de OpenAI no tiene el formato esperado. Cópiala completa, sin espacios.")
        c.execute("INSERT INTO ajuste(clave,valor) VALUES('openai_clave',?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                  (json.dumps(valor),))


def estado_clave_openai() -> dict:
    import os
    k = os.environ.get("OPENAI_API_KEY", "").strip() or clave_openai()
    return {"configurada": bool(k), "final": ("…" + k[-4:]) if k else "", "desde_entorno": bool(os.environ.get("OPENAI_API_KEY", "").strip())}
