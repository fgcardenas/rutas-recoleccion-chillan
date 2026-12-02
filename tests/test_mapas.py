"""Mapas Folium: color por camión, trazo solo si faltan colores y un solo fondo sin selector."""
import re

from rutas import config, mapas
from rutas import planificador as pl


def _lunes(chillan):
    """Lunes de 60 sectores con la solución del vecino más cercano (varios camiones)."""
    P, seleccion, nodos = pl.escenario(*chillan, "Lunes", flota=5)
    rutas = pl.resolver(P, pl.VECINO)["rutas"]
    assert len(rutas) > 1          # sin varios camiones no se pueden comparar colores
    return seleccion, nodos, rutas


def test_estilo_camion_agota_los_colores_antes_de_cambiar_el_trazo():
    n = len(mapas.COLORES)
    primeros = [mapas.estilo_camion(k) for k in range(n)]
    assert len({color for color, _ in primeros}) == n          # todos distintos
    assert {trazo for _, trazo in primeros} == {None}          # y con línea continua
    assert mapas.estilo_camion(n) == (mapas.COLORES[0], mapas.TRAZOS[1])
    todos = [mapas.estilo_camion(k) for k in range(n * len(mapas.TRAZOS))]
    assert len(set(todos)) == len(todos)


def test_mapa_comparativo_colorea_por_camion(chillan_pequeno):
    G = chillan_pequeno[0]
    seleccion, nodos, rutas = _lunes(chillan_pequeno)
    html = mapas.mapa_metodos(G, {"Uno": rutas, "Dos": rutas}, seleccion, nodos).get_root().render()
    for k in range(len(rutas)):
        assert f'"color": "{mapas.COLORES[k]}"' in html
        assert f"Camión {k + 1}</div>" in html
    assert f"Camión {len(rutas) + 1}</div>" not in html          # no inventa camiones
    assert not re.search(r'"dashArray":\s*"', html)             # sobran colores: sin segmentos
    # Los métodos son capas excluyentes: comparten colores y no deben superponerse.
    capas = re.search(r"base_layers\s*:\s*\{(.*?)\}", html, re.S).group(1)
    assert "Uno" in capas and "Dos" in capas


def test_con_mas_camiones_que_colores_cambia_el_trazo(chillan_pequeno):
    G = chillan_pequeno[0]
    seleccion, nodos, _ = _lunes(chillan_pequeno)
    n = len(mapas.COLORES)
    rutas = [[c] for c in range(1, n + 2)]                      # un camión más que colores
    for mapa in (mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos),
                 mapas.mapa_rutas(G, rutas, seleccion, nodos)):
        html = mapa.get_root().render()
        assert len(re.findall(r'"dashArray":\s*"12 12"', html)) == 1    # solo el camión extra
    assert "se repiten" in mapas.mapa_metodos(G, {"Uno": rutas}, seleccion,
                                              nodos).get_root().render()


def test_leyenda_de_camiones_lleva_el_color_de_su_ruta(chillan_pequeno):
    G = chillan_pequeno[0]
    seleccion, nodos, rutas = _lunes(chillan_pequeno)
    html = mapas.mapa_rutas(G, rutas, seleccion, nodos).get_root().render()
    capas = re.search(r"overlays\s*:\s*\{(.*?)\}\s*\n", html, re.S).group(1)
    for k in range(len(rutas)):
        trozo = capas.split(mapas.COLORES[k])[1]
        assert f"Cami\\u00f3n {k + 1}" in trozo[:200]


def test_mapas_sin_selector_de_fondo(chillan_pequeno):
    G = chillan_pequeno[0]
    seleccion, nodos, rutas = _lunes(chillan_pequeno)
    metodos = mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos).get_root().render()
    camiones = mapas.mapa_rutas(G, rutas, seleccion, nodos).get_root().render()
    assert re.search(r"base_layers\s*:\s*\{\s*\}", camiones)      # no hay fondos seleccionables
    for html in (metodos, camiones):
        assert "L.control.layers" in html and "openstreetmap\":" not in html.lower()
        assert "OpenStreetMap" in html                             # la atribución se mantiene


def test_con_la_flota_maxima_cada_camion_tiene_un_estilo_distinto():
    estilos = [mapas.estilo_camion(k) for k in range(config.MAX_CAMIONES)]
    assert len(set(estilos)) == config.MAX_CAMIONES          # 40 camiones, 40 estilos distintos
    assert len(mapas.COLORES) * len(mapas.TRAZOS) >= config.MAX_CAMIONES


def test_los_sectores_que_no_se_visitan_van_en_gris(chillan_pequeno):
    G, sectores, _ = chillan_pequeno
    seleccion, nodos, rutas = _lunes(chillan_pequeno)
    otros = sectores[~sectores["sector"].isin(seleccion["sector"])]
    html = mapas.mapa_metodos(G, {"Uno": rutas}, seleccion, nodos, otros).get_root().render()
    assert html.count('"fillColor": "#9aa0a6"') == len(otros) > 0
    assert html.count("no se visita este d") == len(otros)


def test_vista_previa_muestra_los_sectores_del_dia_y_los_otros(chillan_pequeno):
    G, sectores, deposito = chillan_pequeno
    seleccion, _, _ = _lunes(chillan_pequeno)
    otros = sectores[~sectores["sector"].isin(seleccion["sector"])]
    html = mapas.mapa_sectores(G, seleccion, deposito, otros).get_root().render()
    assert html.count("no se visita este d") == len(otros) and "Dep" in html
