"""Definición del CVRP y evaluación común a todos los métodos."""

from collections import Counter

import numpy as np

from . import config


class Problema:
    """Datos de un CVRP.

    El índice 0 de las matrices y de ``dem`` es el depósito; los sectores van de 1 a n.
    D está en km y T en horas. Las matrices pueden ser asimétricas (calles de un sentido).
    """

    def __init__(
        self,
        D,
        T,
        dem,
        Q,
        K,
        pesos=(1, 0, 0),
        c0=0.0,
        alpha=0.0,
        t_serv=0.0,
        p_cap=config.P_CAP,
        p_noat=config.P_NOAT,
        p_flota=config.P_FLOTA,
        nombre="",
    ):
        self.D = np.asarray(D, float)
        self.T = np.asarray(T, float)
        self.dem = np.asarray(dem, float)
        # Las listas son más rápidas que NumPy dentro de los bucles del algoritmo.
        self.Dl, self.Tl, self.deml = self.D.tolist(), self.T.tolist(), self.dem.tolist()

        self.Q, self.K, self.n = Q, K, len(dem) - 1
        self.pesos, self.c0, self.alpha, self.t_serv = pesos, c0, alpha, t_serv
        self.p_cap, self.p_noat, self.p_flota, self.nombre = p_cap, p_noat, p_flota, nombre


def evaluar_rutas(rutas, P):
    """Métricas y fitness de un conjunto de rutas (listas de sectores, sin el depósito)."""
    dist = comb = tiempo = exceso = 0.0
    usadas = [r for r in rutas if r]
    visitados = Counter()
    invalidos = 0

    # Se recorre cada ruta: kilómetros, litros (según la carga) y horas.
    for r in usadas:
        validos = [c for c in r if 1 <= c <= P.n]
        invalidos += len(r) - len(validos)
        carga, prev = 0.0, 0

        for c in validos:
            d = P.Dl[prev][c]
            dist += d
            comb += d * P.c0 * (1 + P.alpha * carga / P.Q)
            tiempo += P.Tl[prev][c] + P.t_serv
            carga += P.deml[c]
            prev = c

        # Regreso al depósito con la carga completa.
        d = P.Dl[prev][0]
        dist += d
        comb += d * P.c0 * (1 + P.alpha * carga / P.Q)
        tiempo += P.Tl[prev][0]
        exceso += max(0.0, carga - P.Q)
        visitados.update(validos)

    # Restricciones: sectores omitidos, repetidos o camiones de más.
    no_atendidos = P.n - len(visitados)
    duplicados = sum(v - 1 for v in visitados.values())
    extra = max(0, len(usadas) - P.K)

    # Fitness: suma ponderada más penalizaciones.
    penal = (
        P.p_cap * exceso / P.Q
        + P.p_noat * (no_atendidos + duplicados + invalidos)
        + P.p_flota * extra
    )
    fitness = P.pesos[0] * dist + P.pesos[1] * comb + P.pesos[2] * tiempo + penal
    return dict(
        distancia=dist,
        combustible=comb,
        tiempo_h=tiempo,
        camiones=len(usadas),
        exceso_kg=exceso,
        no_atendidos=no_atendidos,
        duplicados=duplicados,
        invalidos=invalidos,
        extra_camiones=extra,
        factible=(exceso < 1e-9 and no_atendidos == duplicados == invalidos == extra == 0),
        fitness=fitness,
    )
