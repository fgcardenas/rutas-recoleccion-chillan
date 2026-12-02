"""Red vial de Chillán (OpenStreetMap) y matrices de distancia y tiempo."""

from pathlib import Path
from uuid import uuid4

import networkx as nx
import numpy as np
import osmnx as ox

from . import config

SERVIDORES = ("https://overpass-api.de/api", "https://overpass.private.coffee/api")


def cargar_grafo(ruta=config.RUTA_GRAFO):
    """Carga la copia local de la red vial; si no existe, la descarga y la guarda."""
    ruta = Path(ruta)
    if ruta.is_file():
        return ox.load_graphml(ruta)

    ox.settings.http_user_agent = "rutas-recoleccion-chillan/1.0 (proyecto académico de ruteo)"
    ox.settings.use_cache = True
    ox.settings.overpass_rate_limit = True
    ox.settings.requests_timeout = 180
    url_original = ox.settings.overpass_url
    errores = []
    try:
        for servidor in SERVIDORES:
            ox.settings.overpass_url = servidor
            try:
                grafo = ox.graph_from_point(
                    config.CENTRO, dist=config.RADIO_RED_M, network_type="drive"
                )
                break
            except Exception as error:  # si un servidor falla, se prueba el siguiente
                errores.append(f"{servidor}: {type(error).__name__}: {error}")
        else:
            raise RuntimeError(
                "No se pudo descargar la red de Chillán. Verifica la conexión y vuelve a "
                "intentarlo cuando Overpass esté disponible.\n" + "\n".join(errores)
            )
    finally:
        ox.settings.overpass_url = url_original

    grafo = ox.truncate.largest_component(grafo, strongly=True)
    grafo = ox.routing.add_edge_speeds(grafo)
    grafo = ox.routing.add_edge_travel_times(grafo)

    # La copia definitiva aparece solo después de escribir el archivo completo.
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f".grafo-{uuid4().hex}.graphml")
    try:
        ox.save_graphml(grafo, temporal)
        temporal.replace(ruta)
    finally:
        temporal.unlink(missing_ok=True)
    return grafo


def matrices(G, nodos):
    """Distancias (km) y tiempos (h) por el camino más corto en metros entre cada par de nodos."""
    n = len(nodos)
    D, T = np.zeros((n, n)), np.zeros((n, n))
    for i, u in enumerate(nodos):
        dist, caminos = nx.single_source_dijkstra(G, u, weight="length")
        for j, v in enumerate(nodos):
            if i == j:
                continue
            D[i, j] = dist[v] / 1000
            p = caminos[v]
            T[i, j] = (
                sum(
                    min(G[a][b].values(), key=lambda e: e["length"])["travel_time"]
                    for a, b in zip(p[:-1], p[1:])
                )
                / 3600
            )
    return D, T
