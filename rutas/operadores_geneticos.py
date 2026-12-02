"""Operadores del algoritmo genético (DEAP) y generador aleatorio propio de cada corrida."""

import random
from contextlib import contextmanager
from importlib import import_module
from threading import RLock

from deap import base, creator, tools

from .split import split

# DEAP usa el generador global de ``random``. En cada corrida se lo reemplaza por uno propio de
# la semilla, para que ningún otro hilo (como los del servidor de la interfaz) altere el
# resultado. El candado evita que dos corridas simultáneas se pisen.
BLOQUEO_AG = RLock()
MODULOS_CON_AZAR = (
    "deap.algorithms",
    "deap.tools.crossover",
    "deap.tools.mutation",
    "deap.tools.selection",
    __name__,
)


@contextmanager
def azar_propio(semilla, *modulos_extra):
    """Mientras dure el bloque, DEAP y los módulos indicados usan un generador propio."""
    generador = random.Random(semilla)
    modulos = [import_module(nombre) for nombre in (*MODULOS_CON_AZAR, *modulos_extra)]
    originales = [m.random for m in modulos]
    try:
        for m in modulos:
            m.random = generador
        yield generador
    finally:
        for m, original in zip(modulos, originales):
            m.random = original


if not hasattr(creator, "FitnessMin"):
    creator.create("FitnessMin", base.Fitness, weights=(-1.0,))  # se minimiza
if not hasattr(creator, "Individuo"):
    creator.create("Individuo", list, fitness=creator.FitnessMin)


def mut_inversion(ind):
    """Mutación por inversión: invierte un tramo aleatorio de la permutación."""
    if len(ind) < 2:
        return (ind,)
    i, j = sorted(random.sample(range(len(ind)), 2))
    ind[i : j + 1] = ind[i : j + 1][::-1]
    return (ind,)


def mut_intercambio(ind):
    """Mutación por intercambio (swap): intercambia dos posiciones distintas al azar."""
    if len(ind) < 2:
        return (ind,)
    i, j = random.sample(range(len(ind)), 2)
    ind[i], ind[j] = ind[j], ind[i]
    return (ind,)


def crear_toolbox(P, cruce="OX", mutacion="swap", torneo=3, indpb=0.05):
    """Herramientas de DEAP: población, evaluación, cruce, mutación y selección."""
    del indpb  # conservado por compatibilidad de firma
    if cruce not in ("OX", "PMX"):
        raise ValueError(f"Cruce desconocido: {cruce}")
    if mutacion not in ("swap", "inversion"):
        raise ValueError(f"Mutación desconocida: {mutacion}")

    tb = base.Toolbox()

    # Cada individuo es una permutación de los sectores, evaluada con Split.
    tb.register("perm", random.sample, range(P.n), P.n)
    tb.register("individuo", tools.initIterate, creator.Individuo, tb.perm)
    tb.register("poblacion", tools.initRepeat, list, tb.individuo)
    tb.register("evaluate", lambda ind: (split(ind, P, reconstruir=False)[1],))

    # Operadores genéticos.
    tb.register("mate", tools.cxOrdered if cruce == "OX" else tools.cxPartialyMatched)
    tb.register("mutate", mut_intercambio if mutacion == "swap" else mut_inversion)
    tb.register("select", tools.selTournament, tournsize=torneo)
    return tb
