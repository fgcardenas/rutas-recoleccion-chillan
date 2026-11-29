"""Sectores sintéticos de recolección (reproducibles con semilla fija)."""
import numpy as np
import osmnx as ox
import pandas as pd

from . import config

COLUMNAS = ["sector", "nodo", "lat", "lon", "demanda_kg", "frecuencia"]


def generar_sectores(G, n_sectores=config.N_SECTORES, semilla=config.SEMILLA_DATOS):
    """Devuelve (tabla de sectores, nodo del depósito).

    Con los valores por defecto genera exactamente los 25 sectores de los avances 1 y 2.
    Demanda por visita: lognormal de mediana 900 kg acotada a [300, 2500].
    Frecuencia semanal: 1, 2 o 3 visitas con probabilidades 0,3 / 0,4 / 0,3.
    """
    rng = np.random.default_rng(semilla)

    # Se sortean más candidatos que sectores para poder descartar nodos repetidos.
    m = n_sectores * 3
    ang = rng.uniform(0, 2 * np.pi, m)
    rad = config.RADIO_M * np.sqrt(rng.uniform(0, 1, m))
    lat_c = config.CENTRO[0] + rad * np.sin(ang) / 111320
    lon_c = config.CENTRO[1] + rad * np.cos(ang) / (111320 * np.cos(np.radians(config.CENTRO[0])))
    cand = ox.distance.nearest_nodes(G, X=lon_c, Y=lat_c)

    nodo_dep = ox.distance.nearest_nodes(G, X=config.DEPOSITO[1], Y=config.DEPOSITO[0])
    nodos = [n for n in pd.unique(cand) if n != nodo_dep][:n_sectores]

    frec = rng.choice([1, 2, 3], size=n_sectores, p=[0.3, 0.4, 0.3])
    dem = np.clip(np.round(rng.lognormal(np.log(900), 0.45, n_sectores), -1), 300, 2500)

    if len(nodos) != n_sectores:
        raise ValueError("La red no contiene suficientes nodos distintos para generar los sectores.")

    tabla = pd.DataFrame({
        "sector": [f"Sector {i + 1:02d}" for i in range(n_sectores)],
        "nodo": nodos,
        "lat": [G.nodes[n]["y"] for n in nodos],
        "lon": [G.nodes[n]["x"] for n in nodos],
        "demanda_kg": dem.astype(int),
        "frecuencia": frec,
    })
    return tabla[COLUMNAS], nodo_dep
