"""Óptimo exacto por partición de conjuntos, para saber cuánto margen de mejora queda.

1. Programación dinámica (Held-Karp) sobre todos los grupos de sectores que caben en un
   camión: entrega el mejor orden, y su costo exacto, de cada ruta posible. La carga
   acumulada solo depende del grupo ya visitado, así que el consumo variable es exacto.
2. Se eligen a lo más K rutas que cubran cada sector una vez: relajación lineal con
   generación de columnas y luego programación entera sobre las rutas que, por su costo
   reducido, todavía podrían mejorar la solución conocida.

El resultado es el óptimo demostrado. La memoria crece con la cantidad de grupos de sectores
que caben en un camión (hasta 2^n si la capacidad es muy grande): es práctico hasta unos
26 sectores, suficiente para cualquier día de Chillán. ``max_grupos`` corta antes de
reservar memoria si esa cantidad es excesiva.
"""
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix, vstack

from .problema import evaluar_rutas

MAX_SECTORES = 26
TOLERANCIA = 1e-3          # holgura numérica (el DP usa precisión simple)

# Tope de grupos factibles. Medido en el lunes (25 sectores): 2,4 M grupos usan ~0,9 GB y
# 11 M usan ~2,1 GB de RAM pico en ``_todas_las_rutas``; el crecimiento es lineal.
MAX_GRUPOS = 12_000_000
BYTES_POR_GRUPO = 140      # pendiente medida entre 2,4 M y 11 M de grupos (más ~170 MB fijos)


def _costos(P, objetivo):
    """Costo fijo por arco, coeficiente por carga*km y costo fijo por sector."""
    if objetivo == "distancia":
        return P.D.copy(), 0.0, 0.0
    if objetivo != "ponderado":
        raise ValueError(f"Objetivo desconocido: {objetivo}")
    w0, w1, w2 = P.pesos
    A = (w0 + w1 * P.c0) * P.D + w2 * P.T
    return A, w1 * P.c0 * P.alpha / P.Q, w2 * P.t_serv


def contar_grupos(P, tope):
    """Cantidad de grupos de sectores que caben en un camión (sin contar el grupo vacío).

    Se detiene en cuanto supera ``tope`` y entonces devuelve una cantidad mayor que ``tope``
    (no el total exacto). Así la comprobación casi no usa memoria. Es una estimación para
    decidir si conviene seguir: usa precisión simple y no reemplaza al DP.
    """
    sumas = np.zeros(1, dtype=np.float32)              # carga de cada grupo ya formado
    for d in P.dem[1:]:
        if d > P.Q:                                    # no cabe solo: ningún grupo lo incluye
            continue
        sumas = np.concatenate([sumas, sumas + np.float32(d)])   # grupos sin y con este sector
        sumas = sumas[sumas <= P.Q]                    # una carga excedida no vuelve a caber
        if len(sumas) - 1 > tope:
            break
    return len(sumas) - 1


def _todas_las_rutas(P, A, k, servicio, bloque=200_000):
    """Costo mínimo de cada grupo factible de sectores. Devuelve (máscaras, costos)."""
    n = P.n
    dem = P.dem[1:].astype(np.float64)
    interior = A[1:, 1:].astype(np.float32)
    dist = P.D[1:, 1:].astype(np.float32)
    posicion = np.empty(1 << n, dtype=np.int32)

    masks = np.array([1 << j for j in range(n) if dem[j] <= P.Q], dtype=np.int64)
    carga = np.array([dem[j] for j in range(n) if dem[j] <= P.Q])
    dp = np.full((len(masks), n), np.inf, dtype=np.float32)     # dp[grupo, último]
    for fila, m in enumerate(masks):
        j = int(m).bit_length() - 1
        dp[fila, j] = A[0, j + 1]

    todas_m, todas_c, tam = [], [], 1
    while len(masks):
        cierre = (A[1:, 0][None, :] + k * carga[:, None] * P.D[1:, 0][None, :]).astype(np.float32)
        todas_m.append(masks)
        todas_c.append((dp + cierre).min(axis=1) + np.float32(servicio * tam))
        del cierre
        # Grupos del tamaño siguiente.
        marca = np.zeros(1 << n, dtype=bool)
        for j in range(n):
            sel = ((masks >> j) & 1 == 0) & (carga + dem[j] <= P.Q)
            marca[masks[sel] | (1 << j)] = True
        nuevos = np.flatnonzero(marca)
        if not len(nuevos):
            break
        posicion[nuevos] = np.arange(len(nuevos), dtype=np.int32)
        dp_n = np.full((len(nuevos), n), np.inf, dtype=np.float32)
        carga_n = np.empty(len(nuevos))
        for j in range(n):
            sel = np.flatnonzero(((masks >> j) & 1 == 0) & (carga + dem[j] <= P.Q))
            for ini in range(0, len(sel), bloque):
                s = sel[ini:ini + bloque]
                paso = interior[:, j][None, :] + (k * carga[s]).astype(np.float32)[:, None] * dist[:, j]
                destino = posicion[masks[s] | (1 << j)]
                dp_n[destino, j] = (dp[s] + paso).min(axis=1)
                carga_n[destino] = carga[s] + dem[j]
        masks, dp, carga = nuevos, dp_n, carga_n
        tam += 1
    return np.concatenate(todas_m), np.concatenate(todas_c).astype(np.float64)


def _mejor_orden(P, A, k, grupo):
    """Orden óptimo de un grupo concreto de sectores (Held-Karp con reconstrucción)."""
    m = len(grupo)
    mejor = {(1 << i, i): (A[0, c], None) for i, c in enumerate(grupo)}
    for mask in range(1, 1 << m):
        carga = sum(P.dem[grupo[i]] for i in range(m) if mask >> i & 1)
        for i in range(m):
            if (mask, i) not in mejor:
                continue
            base = mejor[mask, i][0]
            for j in range(m):
                if mask >> j & 1:
                    continue
                c = base + A[grupo[i], grupo[j]] + k * carga * P.D[grupo[i], grupo[j]]
                clave = (mask | 1 << j, j)
                if clave not in mejor or c < mejor[clave][0]:
                    mejor[clave] = (c, i)
    lleno = (1 << m) - 1
    total = sum(P.dem[c] for c in grupo)
    ult = min(range(m), key=lambda i: mejor[lleno, i][0] + A[grupo[i], 0]
              + k * total * P.D[grupo[i], 0])
    orden, mask = [], lleno
    while ult is not None:
        orden.append(grupo[ult])
        ult, mask = mejor[mask, ult][1], mask ^ (1 << ult)
    return orden[::-1]


def _matriz(masks, n):
    """Matriz sector x ruta (1 si la ruta visita el sector)."""
    bits = ((masks[:, None] >> np.arange(n)) & 1).astype(np.float64)
    return csc_matrix(bits.T)


def resolver_exacto(P, objetivo="ponderado", inicial=None, limite_s=600, max_grupos=MAX_GRUPOS):
    """Óptimo de ``objetivo`` ("ponderado" o "distancia").

    ``inicial`` es una solución factible (listas de sectores) que sirve de cota superior y
    acelera mucho la demostración. ``max_grupos`` limita la cantidad de grupos de sectores
    que caben en un camión (de ella depende la memoria); si se supera, lanza ValueError
    antes de reservar memoria. Devuelve rutas, valor, cota inferior y ``optimo``.
    """
    n, K = P.n, P.K
    if n > MAX_SECTORES:
        raise ValueError(f"El método exacto admite hasta {MAX_SECTORES} sectores.")
    if contar_grupos(P, max_grupos) > max_grupos:
        raise ValueError(
            f"Hay más de {max_grupos:,} grupos de sectores que caben en un camión; se "
            f"necesitarían unos {max_grupos * BYTES_POR_GRUPO / 1e9:.1f} GB de RAM o más. "
            "Reduce la capacidad o la cantidad de sectores, o sube max_grupos.")
    t0 = time.perf_counter()
    A, k, servicio = _costos(P, objetivo)
    masks, costos = _todas_las_rutas(P, A, k, servicio)
    fila_de = np.full(1 << n, -1, dtype=np.int64)
    fila_de[masks] = np.arange(len(masks))

    activas = {int(fila_de[1 << j]) for j in range(n)}
    superior = np.inf
    if inicial:
        filas = [int(fila_de[sum(1 << (c - 1) for c in r)]) for r in inicial if r]
        activas.update(filas)
        superior = float(costos[filas].sum())

    sectores = np.arange(n)
    while True:                                        # generación de columnas
        idx = np.fromiter(activas, dtype=np.int64)
        lp = linprog(costos[idx], A_eq=_matriz(masks[idx], n), b_eq=np.ones(n),
                     A_ub=np.ones((1, len(idx))), b_ub=[K], bounds=(0, 1), method="highs")
        if lp.status != 0:
            if inicial:
                raise RuntimeError(f"La relajación lineal falló: {lp.message}")
            raise RuntimeError("Entrega una solución inicial factible para arrancar.")
        pi, sigma = lp.eqlin.marginals, lp.ineqlin.marginals[0]
        reducido = costos - sigma
        for j in sectores:
            reducido -= pi[j] * ((masks >> j) & 1)
        candidatas = np.flatnonzero(reducido < -1e-7)
        if len(candidatas):
            candidatas = candidatas[np.argsort(reducido[candidatas])][:1000]
            nuevas = set(map(int, candidatas)) - activas
            if nuevas:
                activas |= nuevas
                continue
        break
    cota_lp = float(lp.fun)

    margen = (superior - cota_lp) if np.isfinite(superior) else 0.02 * abs(cota_lp)
    while True:
        idx = np.flatnonzero(reducido <= margen + TOLERANCIA)
        M = _matriz(masks[idx], n)
        restr = LinearConstraint(vstack([M, csc_matrix(np.ones((1, len(idx))))]),
                                 np.r_[np.ones(n), 0], np.r_[np.ones(n), K])
        res = milp(costos[idx], integrality=np.ones(len(idx)), bounds=Bounds(0, 1),
                   constraints=restr, options={"time_limit": limite_s, "mip_rel_gap": 0})
        # La demostración es válida si ninguna ruta descartada podía bajar este valor.
        if res.x is not None and res.fun - cota_lp <= margen + TOLERANCIA:
            break
        if len(idx) == len(masks) or res.status == 1:
            break
        margen = max(margen * 2, 1.0)
    if res.x is None:
        return None
    elegidas = idx[res.x > 0.5]
    rutas = [_mejor_orden(P, A, k, [j + 1 for j in range(n) if masks[f] >> j & 1])
             for f in elegidas]
    m = evaluar_rutas(rutas, P)
    valor = m["fitness"] if objetivo == "ponderado" else m["distancia"]
    optimo = res.status == 0
    return dict(rutas=rutas, valor=valor,
                cota=valor if optimo else float(getattr(res, "mip_dual_bound", cota_lp)),
                cota_lineal=cota_lp, optimo=optimo, rutas_evaluadas=int(len(masks)),
                cpu_s=time.perf_counter() - t0)
