"""Métodos de referencia: vecino más cercano y OR-Tools."""

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from . import config
from .problema import evaluar_rutas


def vecino_mas_cercano(P):
    """Cada camión va siempre al sector pendiente más cercano que todavía le quepa."""
    pendientes, rutas = set(range(1, P.n + 1)), []

    while pendientes:
        ruta, carga, actual = [], 0.0, 0
        while True:
            caben = [c for c in sorted(pendientes) if carga + P.deml[c] <= P.Q]
            if not caben:
                break
            siguiente = min(caben, key=lambda c: P.Dl[actual][c])
            ruta.append(siguiente)
            pendientes.discard(siguiente)
            carga += P.deml[siguiente]
            actual = siguiente

        if not ruta:
            raise ValueError("La demanda de un sector supera la capacidad del camión.")
        rutas.append(ruta)
    return rutas


def ortools_cvrp(
    P,
    escala=1000,
    limite_s=config.LIMITE_ORTOOLS_S,
    objetivo="distancia",
    soluciones=config.ORTOOLS_SOLUCIONES,
):
    """CVRP con OR-Tools (PATH_CHEAPEST_ARC y Guided Local Search).

    Se detiene a las ``soluciones`` soluciones encontradas, no por tiempo, para dar el mismo
    resultado en cualquier computador; ``limite_s`` es solo un tope de seguridad.

    ``objetivo="distancia"`` minimiza kilómetros. ``"ponderado"`` usa la parte del fitness que no
    depende de la carga y al final elige el mejor sentido de cada ruta.
    ``escala`` pasa los costos a enteros (1000 convierte km a metros).
    """
    costos = _costos_enteros(P, objetivo, escala)
    manager, modelo = _crear_modelo(P, costos)

    solucion = modelo.SolveWithParameters(_parametros_de_busqueda(limite_s, soluciones))
    if solucion is None:
        return None

    rutas = _leer_rutas(P, manager, modelo, solucion)
    if objetivo == "ponderado":
        rutas = [min((r, r[::-1]), key=lambda x: evaluar_rutas([x], P)["fitness"]) for r in rutas]
    return rutas


def _costos_enteros(P, objetivo, escala):
    """Costo de cada arco como entero, que es lo que pide OR-Tools."""
    if objetivo == "distancia":
        costo = P.D
    elif objetivo == "ponderado":
        w_km, w_litros, w_horas = P.pesos
        costo = (w_km + w_litros * P.c0) * P.D + w_horas * P.T
    else:
        raise ValueError(f"Objetivo desconocido: {objetivo}")
    return [[int(round(x * escala)) for x in fila] for fila in costo.tolist()]


def _crear_modelo(P, costos):
    """Modelo con un depósito, K vehículos y la restricción de capacidad."""
    demandas = [int(round(x)) for x in P.dem]
    capacidad = int(round(P.Q))

    manager = pywrapcp.RoutingIndexManager(P.n + 1, P.K, 0)
    modelo = pywrapcp.RoutingModel(manager)

    costo_arco = modelo.RegisterTransitCallback(
        lambda i, j: costos[manager.IndexToNode(i)][manager.IndexToNode(j)]
    )
    modelo.SetArcCostEvaluatorOfAllVehicles(costo_arco)

    carga = modelo.RegisterUnaryTransitCallback(lambda i: demandas[manager.IndexToNode(i)])
    modelo.AddDimensionWithVehicleCapacity(carga, 0, [capacidad] * P.K, True, "Capacidad")
    return manager, modelo


def _parametros_de_busqueda(limite_s, soluciones):
    parametros = pywrapcp.DefaultRoutingSearchParameters()
    parametros.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    parametros.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    parametros.time_limit.FromMilliseconds(int(limite_s * 1000))
    if soluciones:
        parametros.solution_limit = int(soluciones)
    return parametros


def _leer_rutas(P, manager, modelo, solucion):
    """Rutas de los vehículos que salieron del depósito, sin el depósito."""
    rutas = []
    for vehiculo in range(P.K):
        indice, ruta = modelo.Start(vehiculo), []
        while not modelo.IsEnd(indice):
            nodo = manager.IndexToNode(indice)
            if nodo != 0:
                ruta.append(nodo)
            indice = solucion.Value(modelo.NextVar(indice))
        if ruta:
            rutas.append(ruta)
    return rutas
