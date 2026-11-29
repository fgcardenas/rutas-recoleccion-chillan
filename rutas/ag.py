"""AG base con DEAP: permutación + Split, cruce OX/PMX, mutación por intercambio o inversión."""
import random
import time
from threading import RLock

import numpy as np
from deap import algorithms, base, creator, tools

from .split import split

# DEAP usa el generador global de ``random``: el candado evita mezclar semillas entre hilos.
BLOQUEO_AG = RLock()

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


def ejecutar_ag(P, pop=150, gens=200, cxpb=0.85, mutpb=0.2, cruce="OX", mutacion="swap",
                torneo=3, semilla=0):
    """Ejecuta el AG base y devuelve rutas, fitness, registro por generación y tiempo."""
    with BLOQUEO_AG:
        random.seed(semilla)
        tb = crear_toolbox(P, cruce, mutacion, torneo)
        t0 = time.perf_counter()
        poblacion = tb.poblacion(n=pop)
        hof = tools.HallOfFame(1)
        stats = tools.Statistics(lambda ind: ind.fitness.values[0])
        stats.register("min", np.min)
        stats.register("avg", np.mean)
        logbook = tools.Logbook()
        logbook.header = ["gen", "nevals", "min", "avg", "t"]
        for ind in poblacion:
            ind.fitness.values = tb.evaluate(ind)
        hof.update(poblacion)
        logbook.record(gen=0, nevals=pop, t=time.perf_counter() - t0, **stats.compile(poblacion))
        for g in range(1, gens + 1):
            elite = tb.clone(hof[0])
            hijos = list(map(tb.clone, tb.select(poblacion, len(poblacion))))
            hijos = algorithms.varAnd(hijos, tb, cxpb, mutpb)          # cruce + mutación
            nuevos = [i for i in hijos if not i.fitness.valid]
            for i in nuevos:
                i.fitness.values = tb.evaluate(i)
            hijos[int(np.argmax([i.fitness.values[0] for i in hijos]))] = elite   # elitismo
            poblacion = hijos
            hof.update(poblacion)
            logbook.record(gen=g, nevals=len(nuevos), t=time.perf_counter() - t0,
                           **stats.compile(poblacion))
        return dict(rutas=split(hof[0], P)[0], fitness=hof[0].fitness.values[0],
                    logbook=logbook, cpu_s=time.perf_counter() - t0, semilla=semilla)
