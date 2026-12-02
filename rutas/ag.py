"""Operadores del algoritmo genético con DEAP: permutación + Split, cruce OX/PMX, mutación por
intercambio o inversión, y generador aleatorio propio de cada corrida."""
import random
from contextlib import contextmanager
from importlib import import_module
from threading import RLock

from deap import base, creator, tools

from .split import split

# DEAP usa el generador global de ``random``. Durante una corrida se reemplaza, solo en los
# módulos de DEAP y en los que se indiquen, por un generador propio de la semilla: así ningún
# otro hilo (por ejemplo, los del servidor de la interfaz) puede consumir sus números y alterar
# el resultado. El candado evita que dos corridas simultáneas se pisen entre sí.
BLOQUEO_AG = RLock()
MODULOS_CON_AZAR = ("deap.algorithms", "deap.tools.crossover", "deap.tools.mutation",
                    "deap.tools.selection", __name__)


@contextmanager
def azar_propio(semilla, *modulos_extra):
    """Generador aleatorio exclusivo para DEAP y para los módulos indicados mientras dure el bloque."""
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
    creator.create("FitnessMin", base.Fitness, weights=(-1.0,))   # se minimiza el fitness
if not hasattr(creator, "Individuo"):
    creator.create("Individuo", list, fitness=creator.FitnessMin)


def mut_inversion(ind):
    """Mutación por inversión: invierte un tramo aleatorio de la permutación."""
    i, j = sorted(random.sample(range(len(ind)), 2))
    ind[i:j + 1] = ind[i:j + 1][::-1]
    return (ind,)


def crear_toolbox(P, cruce="OX", mutacion="swap", torneo=3, indpb=0.05):
    if cruce not in ("OX", "PMX"):
        raise ValueError(f"Cruce desconocido: {cruce}")
    if mutacion not in ("swap", "inversion"):
        raise ValueError(f"Mutación desconocida: {mutacion}")
    tb = base.Toolbox()
    tb.register("perm", random.sample, range(P.n), P.n)
    tb.register("individuo", tools.initIterate, creator.Individuo, tb.perm)
    tb.register("poblacion", tools.initRepeat, list, tb.individuo)
    tb.register("evaluate", lambda ind: (split(ind, P, reconstruir=False)[1],))
    tb.register("mate", tools.cxOrdered if cruce == "OX" else tools.cxPartialyMatched)
    if mutacion == "swap":
        tb.register("mutate", tools.mutShuffleIndexes, indpb=indpb)
    else:
        tb.register("mutate", mut_inversion)
    tb.register("select", tools.selTournament, tournsize=torneo)
    return tb
