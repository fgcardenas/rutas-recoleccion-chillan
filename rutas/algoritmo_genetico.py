"""Algoritmo genético con búsqueda local (memético) y control de diversidad.

Cada generación:
1. Se eligen padres por torneo y se aplican cruce (OX o PMX) y mutación (inversión o intercambio).
2. Cada hijo se decodifica con Split y se mejora con búsqueda local.
3. Se juntan padres e hijos, se eliminan los clones y quedan los mejores, según calidad y
   diversidad (qué tan distintas son sus rutas de las demás).

La población inicial mezcla recorridos al azar con recorridos tipo vecino más cercano, y la
peor mitad se renueva cuando la búsqueda se estanca.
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


def ejecutar_algoritmo_genetico(
    P,
    pop=20,
    gens=200,
    cxpb=0.9,
    mutpb=0.3,
    cruce="OX",
    mutacion="inversion",
    torneo=3,
    paciencia=40,
    vecinos=12,
    limite_s=None,
    semilla=0,
    usar_busqueda_local=True,
):
    """Ejecuta el algoritmo y devuelve las rutas, el fitness, el registro y los tiempos.

    Se detiene al llegar a ``gens`` generaciones o tras ``paciencia`` generaciones sin mejora.
    Con ``limite_s=None`` (lo normal) no hay límite de tiempo y el resultado depende solo de la
    semilla; un límite numérico lo hace depender también de la velocidad del computador.
    """
    with BLOQUEO_AG, azar_propio(semilla, __name__):
        corrida = _Corrida(
            P, cruce, mutacion, torneo, vecinos, limite_s, semilla, usar_busqueda_local
        )

        poblacion = corrida.poblacion_inicial(pop)
        corrida.registrar(0, poblacion, 0)

        sin_mejora = 0
        for generacion in range(1, gens + 1):
            if corrida.agotado() or sin_mejora >= paciencia:
                break
            mejor_antes, evaluadas_antes = corrida.mejor["fitness"], corrida.evaluaciones

            hijos = corrida.generar_hijos(poblacion, pop, cxpb, mutpb)
            poblacion = _supervivientes(poblacion + hijos, pop)

            mejoro = corrida.mejor["fitness"] < mejor_antes - 1e-9
            sin_mejora = 0 if mejoro else sin_mejora + 1

            # Si se estanca, se renueva la peor mitad para volver a explorar.
            if sin_mejora and sin_mejora % max(5, paciencia // 3) == 0:
                poblacion = corrida.renovar_peor_mitad(poblacion, pop)

            corrida.registrar(generacion, poblacion, evaluadas_antes)

        return corrida.resultado()


class _Corrida:
    """Estado de una ejecución: la mejor solución, el registro y las herramientas de DEAP."""

    def __init__(self, P, cruce, mutacion, torneo, vecinos, limite_s, semilla, usar_busqueda_local):
        self.P = P
        self.torneo = torneo
        self.semilla = semilla
        self.usar_busqueda_local = usar_busqueda_local

        self.rng = Random(semilla + 1_000_003)
        self.tb = crear_toolbox(P, cruce, mutacion, torneo)
        self.busqueda_local = BusquedaLocal(P, vecinos)

        self.inicio = time.perf_counter()
        self.limite = None if limite_s is None else self.inicio + limite_s

        self.mejor = dict(fitness=float("inf"), rutas=None, t=0.0)
        self.evaluaciones = 0
        self.logbook = tools.Logbook()
        self.logbook.header = ["gen", "nevals", "min", "avg", "t"]

    def agotado(self):
        return self.limite is not None and time.perf_counter() > self.limite

    # --- Población ---
    def poblacion_inicial(self, pop):
        """Mitad recorridos tipo vecino más cercano y mitad al azar, ya mejorados."""
        iniciales = self.tb.poblacion(n=pop)
        for individuo in iniciales[::2]:
            individuo[:] = _vecino_aleatorizado(self.P, self.rng)

        poblacion = []
        for individuo in iniciales:
            self.educar(individuo)
            poblacion.append(individuo)
            if self.agotado():
                break
        return _supervivientes(poblacion, pop)

    def generar_hijos(self, poblacion, pop, cxpb, mutpb):
        hijos = []
        while len(hijos) < pop and not self.agotado():
            tamano_torneo = min(self.torneo, len(poblacion))
            elegidos = tools.selTournament(poblacion, 2, tournsize=tamano_torneo)
            padre1, padre2 = (self.tb.clone(x) for x in elegidos)

            if random.random() < cxpb:
                self.tb.mate(padre1, padre2)

            for hijo in (padre1, padre2):
                if random.random() < mutpb:
                    self.tb.mutate(hijo)
                self.educar(hijo)
                hijos.append(hijo)
        return hijos

    def renovar_peor_mitad(self, poblacion, pop):
        nuevos = []
        for individuo in self.tb.poblacion(n=pop // 2):
            if self.agotado():
                break
            self.educar(individuo)
            nuevos.append(individuo)
        return _supervivientes(poblacion[: pop - len(nuevos)] + nuevos, pop)

    # --- Evaluación ---
    def educar(self, individuo):
        """Decodifica el individuo, lo mejora con búsqueda local y calcula su fitness."""
        rutas = split(individuo, self.P)[0]
        if self.usar_busqueda_local:
            rutas = self.busqueda_local.mejorar(rutas, self.rng, self.limite, time.perf_counter)
            individuo[:] = [c - 1 for r in rutas for c in r]  # el cromosoma hereda lo mejorado

        individuo.aristas = _aristas(rutas)

        # Igual al fitness oficial si la solución es factible.
        fitness = sum(self.busqueda_local.costo_ruta(r) for r in rutas)
        individuo.fitness.values = (fitness,)
        self.evaluaciones += 1

        if fitness < self.mejor["fitness"] - 1e-9:
            self.mejor.update(
                fitness=fitness,
                rutas=[list(r) for r in rutas],
                t=time.perf_counter() - self.inicio,
            )

    # --- Registro y resultado ---
    def registrar(self, generacion, poblacion, evaluadas_antes):
        self.logbook.record(
            gen=generacion,
            nevals=self.evaluaciones - evaluadas_antes,
            min=self.mejor["fitness"],
            avg=float(np.mean([i.fitness.values[0] for i in poblacion])),
            t=time.perf_counter() - self.inicio,
        )

    def resultado(self):
        return dict(
            rutas=self.mejor["rutas"],
            fitness=evaluar_rutas(self.mejor["rutas"], self.P)["fitness"],
            logbook=self.logbook,
            cpu_s=time.perf_counter() - self.inicio,
            t_mejor_s=self.mejor["t"],
            semilla=self.semilla,
        )


# ----------------------------------------------------------------------------------------
# Funciones de apoyo
# ----------------------------------------------------------------------------------------
def _vecino_aleatorizado(P, rng, candidatos=3):
    """Recorrido gigante tipo vecino más cercano, eligiendo al azar entre los más próximos."""
    pendientes, actual, recorrido = list(range(1, P.n + 1)), 0, []
    while pendientes:
        pendientes.sort(key=lambda c: P.Dl[actual][c])
        actual = pendientes.pop(rng.randrange(min(candidatos, len(pendientes))))
        recorrido.append(actual - 1)
    return recorrido


def _aristas(rutas):
    """Tramos dirigidos de una solución; sirven para medir qué tan distintas son dos soluciones."""
    tramos = set()
    for ruta in rutas:
        anterior = 0
        for c in ruta:
            tramos.add((anterior, c))
            anterior = c
        tramos.add((anterior, 0))
    return tramos


def _sin_clones(candidatos):
    """Candidatos ordenados por fitness, sin soluciones repetidas."""
    unicos, vistos = [], set()
    for individuo in sorted(candidatos, key=lambda i: i.fitness.values[0]):
        clave = frozenset(individuo.aristas)
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(individuo)
    return unicos


def _supervivientes(candidatos, mu, n_elite=4, n_cercanos=5):
    """Elige ``mu`` sobrevivientes combinando el orden por calidad y el aporte a la diversidad."""
    unicos = _sin_clones(candidatos)
    if len(unicos) <= mu:
        return unicos
    m = len(unicos)

    # Aporte a la diversidad: distancia media a las soluciones más parecidas.
    aporte = []
    for a in unicos:
        distancias = sorted(
            1 - len(a.aristas & b.aristas) / len(a.aristas) for b in unicos if b is not a
        )
        aporte.append(sum(distancias[:n_cercanos]) / min(n_cercanos, len(distancias)))

    rango_diversidad = [0] * m
    for rango, k in enumerate(sorted(range(m), key=lambda k: -aporte[k])):
        rango_diversidad[k] = rango

    # ``unicos`` ya está ordenado por fitness: su posición es el rango de calidad.
    peso = 1 - min(n_elite, mu) / mu
    puntaje = [k + peso * rango_diversidad[k] for k in range(m)]
    elegidos = sorted(range(m), key=lambda k: puntaje[k])[:mu]

    if 0 not in elegidos:  # el mejor siempre sobrevive
        elegidos[-1] = 0
    return [unicos[k] for k in sorted(elegidos)]
