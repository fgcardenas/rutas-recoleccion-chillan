"""Instancias clásicas de CVRP (set A de Augerat) en formato TSPLIB."""
import numpy as np

from . import config
from .problema import Problema


def leer_vrp(texto):
    """Devuelve coordenadas, demandas y capacidad de un archivo .vrp."""
    coords, dems, Q, modo = [], [], None, None
    for linea in texto.splitlines():
        s = linea.strip()
        if s.startswith("CAPACITY"):
            Q = int(s.split(":")[1])
        elif s.startswith("NODE_COORD_SECTION"):
            modo = "c"
        elif s.startswith("DEMAND_SECTION"):
            modo = "d"
        elif s.startswith("DEPOT_SECTION") or s == "EOF":
            modo = None
        elif modo == "c" and s:
            coords.append(tuple(float(v) for v in s.split()[1:3]))
        elif modo == "d" and s:
            dems.append(int(s.split()[1]))
    return np.array(coords), np.array(dems), Q


def cargar_instancia(nombre):
    """Problema de solo distancia. El número de camiones sale del nombre (sufijo -kN)."""
    ruta = config.CARPETA_INSTANCIAS / f"{nombre}.vrp"
    coords, dem, Q = leer_vrp(ruta.read_text())
    # Distancia euclidiana redondeada al entero más cercano (convención de CVRPLIB).
    dif = coords[:, None, :] - coords[None, :, :]
    D = np.floor(np.sqrt((dif ** 2).sum(-1)) + 0.5)
    K = int(nombre.rsplit("-k", 1)[1])
    return Problema(D, np.zeros_like(D), dem, Q, K, pesos=(1, 0, 0), nombre=nombre)
