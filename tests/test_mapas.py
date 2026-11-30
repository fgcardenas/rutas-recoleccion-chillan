"""Mapas Folium: color por método, trazo por camión y un solo fondo sin selector."""
import re

from rutas import calendario, mapas
from rutas import planificador as pl


def _lunes(chillan):
    """Escenario del lunes de los avances con la solución del vecino más cercano (4 camiones)."""
    P, seleccion, nodos = pl.escenario(*chillan, "Lunes", calendario.AVANCE)
    rutas = pl.resolver(P, pl.VECINO)["rutas"]
    assert len(rutas) > 1          # sin varios camiones no se puede comprobar el trazo
    return seleccion, nodos, rutas


def test_mapa_comparativo_colorea_por_metodo(chillan):
    G = chillan[0]
    seleccion, nodos, rutas = _lunes(chillan)
    html = mapas.mapa_metodos(G, {"Uno": rutas, "Dos": rutas}, seleccion, nodos).get_root().render()
    for nombre, color in zip(("Uno", "Dos"), mapas.COLORES_METODOS):
        assert nombre in html and color in html
    # Los camiones de un mismo método se distinguen por el trazo.
    assert re.search(r'"dashArray":\s*"10 8"', html)


def test_mapas_sin_selector_de_fondo(chillan):
    G = chillan[0]
    seleccion, nodos, rutas = _lunes(chillan)
    for mapa in (mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos),
                 mapas.mapa_rutas(G, rutas, seleccion, nodos)):
        html = mapa.get_root().render()
        assert re.search(r"base_layers\s*:\s*\{\s*\}", html)      # no hay fondos seleccionables
        assert "OpenStreetMap" in html                             # la atribución se mantiene
