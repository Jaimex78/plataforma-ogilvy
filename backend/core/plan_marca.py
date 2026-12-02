"""Las marcas que tienen plan de medios. El motor (limpiar el Excel, redactar, dibujar, armar la PPT) es uno solo;
aquí está lo que cambia de una marca a otra. El slug es el del cliente en la plataforma y el de la columna «Agrupado»
o «Bandera» del Excel que manda Cencosud (que trae las filas de las dos marcas mezcladas)."""
from __future__ import annotations

MARCAS = {
    "jumbo": {"nombre": "Jumbo", "otra": "metro", "url": "www.jumbocolombia.com", "ajuste_guia": "plan_guia",
              "color": "00A651", "color_osc": "007A3C", "color_suave": "E6F6EC"},
    # Colores de la guía de identidad de Metro (2020, p. 3): rojo EE3124 y amarillo FFF200. El oscuro es el del «SÍ» de la firma.
    "metro": {"nombre": "Metro", "otra": "jumbo", "url": "www.tiendasmetro.co", "ajuste_guia": "plan_guia_metro",
              "color": "EE3124", "color_osc": "CA202B", "color_suave": "FFF200",
              # lo que cambia respecto a Jumbo en las opciones de un plan nuevo: sus cuñas de radio digital son de 10 segundos (plantilla del equipo)
              "opciones": {"duracion_cuna": 10},
              # el personaje de sus redes: protagoniza los storyboards de Story/Reel e In feed
              "mascota": "Metrito"},
    # Easy solo tiene cuadro de materiales (no plan de medios): «otra» no se usa. Rojo E30613 y amarillo FFED00 de su PPT y su logo.
    "easy": {"nombre": "Easy", "otra": "jumbo", "url": "easy.com.co", "ajuste_guia": "plan_guia_easy",
             "color": "E30613", "color_osc": "B1040F", "color_suave": "FFED00", "plan_medios": False},
}
# Las marcas que tienen plan de medios (las demás solo usan el motor para su cuadro de materiales).
CON_PLAN = tuple(k for k, v in MARCAS.items() if v.get("plan_medios", True))
DEFECTO = "jumbo"   # los planes creados antes de que hubiera más de una marca son de Jumbo


def de(slug: str | None) -> dict:
    return {"slug": slug if slug in MARCAS else DEFECTO, **MARCAS.get(slug or DEFECTO, MARCAS[DEFECTO])}
