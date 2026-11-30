"""Mapas Folium de las rutas sobre las calles reales."""
from html import escape

import folium
import networkx as nx

from . import config

# Colores del mapa comparativo (los mismos de la interfaz del Avance 2).
COLORES_METODOS = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628"]
COLORES = ["#d62728", "#1f77b4", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b", "#e377c2", "#17becf"]
# En el mapa comparativo el color es del método; el trazo distingue a los camiones de un método.
TRAZOS = (None, "10 8", "2 8", "10 6 2 6")


def _mapa_base(zoom):
    """Mapa centrado en Chillán con un único fondo de OpenStreetMap.

    El fondo se agrega sin control de capas: con una sola opción, el selector de fondo
    ("openstreetmap") solo ensuciaba la leyenda.
    """
    m = folium.Map(location=config.CENTRO, zoom_start=zoom, tiles=None)
    folium.TileLayer("OpenStreetMap", control=False).add_to(m)
    return m


def _coords_tramo(G, a, b, cache):
    if (a, b) not in cache:
        camino = nx.shortest_path(G, a, b, weight="length")
        puntos = [(G.nodes[camino[0]]["y"], G.nodes[camino[0]]["x"])]
        for u, v in zip(camino[:-1], camino[1:]):
            arista = min(G[u][v].values(), key=lambda e: e["length"])
            if "geometry" in arista:                       # la calle tiene curvas
                puntos += [(y, x) for x, y in arista["geometry"].coords][1:]
            else:
                puntos.append((G.nodes[v]["y"], G.nodes[v]["x"]))
        cache[(a, b)] = puntos
    return cache[(a, b)]


def _puntos_ruta(G, ruta, nodos, cache):
    secuencia = [nodos[0]] + [nodos[c] for c in ruta] + [nodos[0]]
    puntos = []
    for a, b in zip(secuencia[:-1], secuencia[1:]):
        puntos += _coords_tramo(G, a, b, cache)
    return puntos


def mapa_rutas(G, rutas, seleccion, nodos):
    """Un método: un color y una capa por camión; cada sector muestra su orden de visita."""
    m = _mapa_base(13)
    cache, todos = {}, []
    for k, ruta in enumerate(rutas):
        color = COLORES[k % len(COLORES)]
        capa = folium.FeatureGroup(name=f"Camión {k + 1}", show=True)
        puntos = _puntos_ruta(G, ruta, nodos, cache)
        todos += puntos
        folium.PolyLine(puntos, color=color, weight=5, opacity=0.8,
                        tooltip=f"Camión {k + 1}").add_to(capa)
        for orden, c in enumerate(ruta, 1):
            f = seleccion.iloc[c - 1]
            texto = (f"{escape(str(f['sector']))}: camión {k + 1}, parada {orden}, "
                     f"{int(f['demanda_kg'])} kg")
            icono = folium.DivIcon(
                icon_size=(26, 26), icon_anchor=(13, 13),
                html=(f'<div style="background:{color};color:#fff;border:2px solid #fff;'
                      f'border-radius:50%;width:26px;height:26px;line-height:22px;'
                      f'text-align:center;font:bold 13px sans-serif">{orden}</div>'))
            folium.Marker((f["lat"], f["lon"]), tooltip=texto, icon=icono).add_to(capa)
        capa.add_to(m)
    dep = (G.nodes[nodos[0]]["y"], G.nodes[nodos[0]]["x"])
    folium.Marker(dep, tooltip="Depósito", icon=folium.Icon(color="black", icon="home")).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    if todos:
        m.fit_bounds([[min(p[0] for p in todos), min(p[1] for p in todos)],
                      [max(p[0] for p in todos), max(p[1] for p in todos)]])
    return m


def mapa_metodos(G, soluciones, seleccion, nodos):
    """Compara métodos: una capa activable por método ({nombre: rutas}).

    Cada método tiene su color y el nombre de la capa lleva un cuadrito de ese color, que
    sirve de leyenda. Los camiones de un mismo método se distinguen por el tipo de trazo.
    """
    m = _mapa_base(14)
    cache = {}
    for i, (nombre, rutas) in enumerate(soluciones.items()):
        color = COLORES_METODOS[i % len(COLORES_METODOS)]
        etiqueta = f'<span style="color:{color};font-size:16px">&#9632;</span> {escape(nombre)}'
        capa = folium.FeatureGroup(name=etiqueta, show=(i == 0))
        for k, ruta in enumerate(rutas):
            folium.PolyLine(_puntos_ruta(G, ruta, nodos, cache), color=color, weight=4,
                            opacity=0.85, dash_array=TRAZOS[k % len(TRAZOS)],
                            tooltip=f"{nombre} · camión {k + 1}").add_to(capa)
        capa.add_to(m)
    for _, f in seleccion.iterrows():
        folium.CircleMarker((f["lat"], f["lon"]), radius=5, color="#222", fill=True,
                            fill_color="#fff", fill_opacity=1,
                            tooltip=f"{f['sector']} · {f['demanda_kg']} kg · "
                                    f"{f['frecuencia']}x/sem").add_to(m)
    folium.Marker((G.nodes[nodos[0]]["y"], G.nodes[nodos[0]]["x"]), tooltip="Depósito",
                  icon=folium.Icon(color="black", icon="home")).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    return m
