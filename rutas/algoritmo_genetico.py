"""Algoritmo genético con búsqueda local (memético) y control de diversidad.

Cada generación:
1. selecciona padres por torneo y aplica cruce (OX o PMX) y mutación (inversión o swap);
2. decodifica cada hijo con Split y lo "educa" con búsqueda local;
3. reescribe el cromosoma con las rutas mejoradas;
4. junta padres e hijos, elimina clones y conserva los mejores según un puntaje que combina
   calidad (fitness) y diversidad (qué tan distintas son sus rutas de las demás).

La población inicial mezcla soluciones al azar con recorridos de vecino más cercano
aleatorizado, y la peor mitad se renueva cuando la búsqueda se estanca.
"""
import random
import time
from random import Random

import numpy as np
from deap import tools

from .busqueda_local import BusquedaLocal
from .operadores_geneticos import BLOQUEO_AG, azar_propio, crear_toolbox
from .problema import evaluar_rutas
from .split import split


def _aristas(rutas):
    """Conjunto de tramos dirigidos de una solución, para medir diversidad."""
    s = set()
    for r in rutas:
        prev = 0
        for c in r:
            s.add((prev, c))
            prev = c
        s.add((prev, 0))
    return s


def _supervivientes(candidatos, mu, n_elite=4, n_cercanos=5):
    """Selección por fitness sesgado: rango de calidad + rango de aporte a la diversidad."""
    unicos, vistos = [], set()
    for ind in sorted(candidatos, key=lambda i: i.fitness.values[0]):
        clave = frozenset(ind.aristas)
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(ind)
    if len(unicos) <= mu:
        return unicos
    m = len(unicos)
    aporte = []
    for a in unicos:
        d = sorted(1 - len(a.aristas & b.aristas) / len(a.aristas) for b in unicos if b is not a)
        aporte.append(sum(d[:n_cercanos]) / min(n_cercanos, len(d)))
    rango_div = [0] * m
    for rango, k in enumerate(sorted(range(m), key=lambda k: -aporte[k])):
        rango_div[k] = rango
    peso = 1 - min(n_elite, mu) / mu
    # ``unicos`` ya está ordenado por fitness: su índice es el rango de calidad.
    puntaje = [k + peso * rango_div[k] for k in range(m)]
    elegidos = sorted(range(m), key=lambda k: puntaje[k])[:mu]
    if 0 not in elegidos:                  # el mejor siempre sobrevive
        elegidos[-1] = 0
    return [unicos[k] for k in sorted(elegidos)]


def _vecino_aleatorizado(P, rng, candidatos=3):
    """Tour gigante tipo vecino más cercano, eligiendo al azar entre los más próximos."""
    pend, act, tour = list(range(1, P.n + 1)), 0, []
    while pend:
        pend.sort(key=lambda c: P.Dl[act][c])
        act = pend.pop(rng.randrange(min(candidatos, len(pend))))
        tour.append(act - 1)
    return tour


def ejecutar_algoritmo_genetico(P, pop=20, gens=200, cxpb=0.9, mutpb=0.3, cruce="OX",
                     mutacion="inversion", torneo=3, paciencia=40, vecinos=12,
                     limite_s=None, semilla=0, usar_busqueda_local=True):
    """Ejecuta el algoritmo genético con búsqueda local.

    Se detiene al llegar a ``gens`` generaciones o tras ``paciencia`` generaciones sin mejora.
    Con ``limite_s=None`` (lo normal) no hay límite de tiempo y el resultado depende solo de
    la semilla; un ``limite_s`` numérico lo hace depender también de la velocidad del equipo.
    Los números aleatorios salen de un generador propio de la semilla, que ningún otro hilo
    puede alterar.
    """
    with BLOQUEO_AG, azar_propio(semilla, __name__):
        rng = Random(semilla + 1_000_003)
        tb = crear_toolbox(P, cruce, mutacion, torneo)
        bl = BusquedaLocal(P, vecinos)
        t0 = time.perf_counter()
        limite = None if limite_s is None else t0 + limite_s
        agotado = lambda: limite is not None and time.perf_counter() > limite
        mejor = dict(fitness=float("inf"), rutas=None, t=0.0)
        nevals = 0

        def educar(ind):
            nonlocal nevals
            rutas = split(ind, P)[0]
            if usar_busqueda_local:
                rutas = bl.mejorar(rutas, rng, limite, time.perf_counter)
                ind[:] = [c - 1 for r in rutas for c in r]       # nuevo cromosoma
            ind.aristas = _aristas(rutas)
            # Igual al fitness si es factible; si no, queda muy por detrás de cualquier factible.
            fit = sum(bl.costo_ruta(r) for r in rutas)
            ind.fitness.values = (fit,)
            nevals += 1
            if fit < mejor["fitness"] - 1e-9:
                mejor.update(fitness=fit, rutas=[list(r) for r in rutas],
                             t=time.perf_counter() - t0)

        logbook = tools.Logbook()
        logbook.header = ["gen", "nevals", "min", "avg", "t"]

        def registrar(gen, poblacion, previos):
            logbook.record(gen=gen, nevals=nevals - previos, min=mejor["fitness"],
                           avg=float(np.mean([i.fitness.values[0] for i in poblacion])),
                           t=time.perf_counter() - t0)

        # Población inicial: mitad heurística (converge antes) y mitad al azar (diversidad).
        iniciales = tb.poblacion(n=pop)
        for ind in iniciales[::2]:
            ind[:] = _vecino_aleatorizado(P, rng)
        poblacion = []
        for ind in iniciales:
            educar(ind)
            poblacion.append(ind)
            if agotado():
                break
        poblacion = _supervivientes(poblacion, pop)
        registrar(0, poblacion, 0)

        sin_mejora = 0
        for g in range(1, gens + 1):
            if agotado() or sin_mejora >= paciencia:
                break
            antes, previos = mejor["fitness"], nevals
            hijos = []
            while len(hijos) < pop and not agotado():
                k = min(torneo, len(poblacion))
                p1, p2 = (tb.clone(x) for x in tools.selTournament(poblacion, 2, tournsize=k))
                if random.random() < cxpb:
                    tb.mate(p1, p2)
                for h in (p1, p2):
                    if random.random() < mutpb:
                        tb.mutate(h)
                    educar(h)
                    hijos.append(h)
            poblacion = _supervivientes(poblacion + hijos, pop)
            sin_mejora = 0 if mejor["fitness"] < antes - 1e-9 else sin_mejora + 1
            # Estancamiento: se renueva la peor mitad para volver a explorar.
            if sin_mejora and sin_mejora % max(5, paciencia // 3) == 0:
                nuevos = []
                for ind in tb.poblacion(n=pop // 2):
                    if agotado():
                        break
                    educar(ind)
                    nuevos.append(ind)
                poblacion = _supervivientes(poblacion[: pop - len(nuevos)] + nuevos, pop)
            registrar(g, poblacion, previos)

        return dict(rutas=mejor["rutas"], fitness=evaluar_rutas(mejor["rutas"], P)["fitness"],
                    logbook=logbook,
                    cpu_s=time.perf_counter() - t0, t_mejor_s=mejor["t"], semilla=semilla)
