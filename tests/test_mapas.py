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


def test_leyenda_de_camiones_lleva_el_color_de_su_ruta(chillan):
    G = chillan[0]
    seleccion, nodos, rutas = _lunes(chillan)
    html = mapas.mapa_rutas(G, rutas, seleccion, nodos).get_root().render()
    capas = re.search(r"overlays\s*:\s*\{(.*?)\}\s*\n", html, re.S).group(1)
    for k in range(len(rutas)):
        color = mapas.COLORES[k % len(mapas.COLORES)]
        assert f"color:{color}" in capas and f"{k + 1}" in capas.split(f"color:{color}")[1][:80]


def test_mapa_comparativo_explica_el_trazo_de_cada_camion(chillan):
    G = chillan[0]
    seleccion, nodos, rutas = _lunes(chillan)
    html = mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos).get_root().render()
    assert "Trazo por camión" in html
    assert 'stroke-dasharray="10 8"' in html            # el trazo del camión 2 figura en el cuadro
    for k in range(len(rutas)):
        assert f"Camión {k + 1}</div>" in html
    # Con un solo camión el cuadro no inventa filas de camiones que no existen.
    solo_uno = mapas.mapa_metodos(G, {"Uno": rutas[:1]}, seleccion, nodos).get_root().render()
    assert "Camión 1</div>" in solo_uno and "Camión 2</div>" not in solo_uno


def test_mapas_sin_selector_de_fondo(chillan):
    G = chillan[0]
    seleccion, nodos, rutas = _lunes(chillan)
    for mapa in (mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos),
                 mapas.mapa_rutas(G, rutas, seleccion, nodos)):
        html = mapa.get_root().render()
        assert re.search(r"base_layers\s*:\s*\{\s*\}", html)      # no hay fondos seleccionables
        assert "OpenStreetMap" in html                             # la atribución se mantiene
