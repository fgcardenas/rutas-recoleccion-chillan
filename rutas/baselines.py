"""Métodos de referencia: vecino más cercano y OR-Tools."""
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from . import config
from .problema import evaluar_rutas


def vecino_mas_cercano(P):
    """Cada camión va siempre al sector pendiente más cercano que todavía le quepa."""
    pend, rutas = set(range(1, P.n + 1)), []
    while pend:
        ruta, carga, act = [], 0.0, 0
        while True:
            cabe = [c for c in sorted(pend) if carga + P.deml[c] <= P.Q]
            if not cabe:
                break
            sig = min(cabe, key=lambda c: P.Dl[act][c])
            ruta.append(sig)
            pend.discard(sig)
            carga += P.deml[sig]
            act = sig
        if not ruta:
            raise ValueError("La demanda de un sector supera la capacidad del camión.")
        rutas.append(ruta)
    return rutas


def ortools_cvrp(P, escala=1000, limite_s=config.LIMITE_ORTOOLS_S, objetivo="distancia",
                 soluciones=config.ORTOOLS_SOLUCIONES):
    """CVRP con OR-Tools (PATH_CHEAPEST_ARC + Guided Local Search).

    La búsqueda se detiene a las ``soluciones`` soluciones encontradas, no por tiempo: así el
    resultado es el mismo en cualquier computador. ``limite_s`` es solo un tope de seguridad.

    ``objetivo="distancia"`` es el baseline de referencia. ``objetivo="ponderado"`` usa como
    costo de arco la parte de la función objetivo que no depende de la carga y al final elige
    el sentido de recorrido de cada ruta: es una referencia más exigente para el fitness.
    ``escala`` convierte los costos a enteros (1000: km a metros; 1 si ya son enteros).
    """
    if objetivo == "distancia":
        costo = P.D
    elif objetivo == "ponderado":
        w0, w1, w2 = P.pesos
        costo = (w0 + w1 * P.c0) * P.D + w2 * P.T
    else:
        raise ValueError(f"Objetivo desconocido: {objetivo}")
    C = [[int(round(x * escala)) for x in fila] for fila in costo.tolist()]
    dem, Q = [int(round(x)) for x in P.dem], int(round(P.Q))
    mgr = pywrapcp.RoutingIndexManager(P.n + 1, P.K, 0)
    modelo = pywrapcp.RoutingModel(mgr)
    cb = modelo.RegisterTransitCallback(lambda i, j: C[mgr.IndexToNode(i)][mgr.IndexToNode(j)])
    modelo.SetArcCostEvaluatorOfAllVehicles(cb)
    cd = modelo.RegisterUnaryTransitCallback(lambda i: dem[mgr.IndexToNode(i)])
    modelo.AddDimensionWithVehicleCapacity(cd, 0, [Q] * P.K, True, "Capacidad")
    prm = pywrapcp.DefaultRoutingSearchParameters()
    prm.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    prm.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    prm.time_limit.FromMilliseconds(int(limite_s * 1000))
    if soluciones:
        prm.solution_limit = int(soluciones)
    sol = modelo.SolveWithParameters(prm)
    if sol is None:
        return None
    rutas = []
    for v in range(P.K):
        i, r = modelo.Start(v), []
        while not modelo.IsEnd(i):
            nodo = mgr.IndexToNode(i)
            if nodo != 0:
                r.append(nodo)
            i = sol.Value(modelo.NextVar(i))
        if r:
            rutas.append(r)
    if objetivo == "ponderado":
        rutas = [min((r, r[::-1]), key=lambda x: evaluar_rutas([x], P)["fitness"]) for r in rutas]
    return rutas
