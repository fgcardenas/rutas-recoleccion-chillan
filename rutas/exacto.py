"""Óptimo exacto de un día pequeño, para saber cuánto falta para la mejor solución posible.

1. Programación dinámica (Held-Karp) sobre todos los grupos de sectores que caben en un camión:
   da el mejor orden y el costo exacto de cada ruta posible.
2. Se eligen a lo más K rutas que cubran cada sector una vez (relajación lineal con generación
   de columnas y después programación entera).

La memoria depende de cuántos grupos caben en un camión, no de cuántos sectores hay. Por eso
``MAX_SECTORES`` es solo una primera barrera: la protección real cuenta los grupos antes de
reservar memoria y rechaza el problema si la estimación supera ``MEMORIA_MAX_GB``.

Los costos del DP van en ``float32`` para usar la mitad de memoria. La diferencia con
``float64`` es del orden de 1e-5 y ``TOLERANCIA`` la cubre.
"""

import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix, vstack

from .problema import evaluar_rutas

MAX_SECTORES = 60  # una máscara de bits por grupo cabe en un entero de 64 bits
TOLERANCIA = 1e-3  # holgura numérica (el DP usa precisión simple)

# Protección de memoria. Con 25 sectores se midió: 2,4 millones de grupos usan 0,9 GB y
# 11 millones usan 2,1 GB. Cada grupo guarda n costos de 4 bytes más unos 40 bytes fijos.
MEMORIA_MAX_GB = 2.0  # lo que se acepta reservar en un computador común
BYTES_FIJOS_POR_GRUPO = 40
BYTES_POR_SECTOR_Y_GRUPO = 4


def bytes_por_grupo(n):
    """Memoria estimada por grupo factible para un problema de ``n`` sectores."""
    return BYTES_FIJOS_POR_GRUPO + BYTES_POR_SECTOR_Y_GRUPO * n


def grupos_maximos(n, memoria_gb=MEMORIA_MAX_GB):
    """Cantidad de grupos factibles que caben en ``memoria_gb`` para ``n`` sectores."""
    return int(memoria_gb * 1e9 / bytes_por_grupo(n))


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
    sumas = np.zeros(1, dtype=np.float32)  # carga de cada grupo ya formado
    for d in P.dem[1:]:
        if d > P.Q:  # no cabe solo: ningún grupo lo incluye
            continue
        sumas = np.concatenate([sumas, sumas + np.float32(d)])  # grupos sin y con este sector
        sumas = sumas[sumas <= P.Q]  # una carga excedida no vuelve a caber
        if len(sumas) - 1 > tope:
            break
    return len(sumas) - 1


def _todas_las_rutas(P, A, k, servicio, bloque=200_000):
    """Costo mínimo de cada grupo factible de sectores. Devuelve (máscaras, costos)."""
    n = P.n
    dem = P.dem[1:].astype(np.float64)
    interior = A[1:, 1:].astype(np.float32)
    dist = P.D[1:, 1:].astype(np.float32)

    masks = np.array([1 << j for j in range(n) if dem[j] <= P.Q], dtype=np.int64)
    carga = np.array([dem[j] for j in range(n) if dem[j] <= P.Q])
    dp = np.full((len(masks), n), np.inf, dtype=np.float32)  # dp[grupo, último]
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
        crecidos = [
            masks[((masks >> j) & 1 == 0) & (carga + dem[j] <= P.Q)] | (1 << j) for j in range(n)
        ]
        nuevos = np.unique(np.concatenate(crecidos))  # ordenados y sin repetir
        if not len(nuevos):
            break
        dp_n = np.full((len(nuevos), n), np.inf, dtype=np.float32)
        carga_n = np.empty(len(nuevos))
        for j in range(n):
            sel = np.flatnonzero(((masks >> j) & 1 == 0) & (carga + dem[j] <= P.Q))
            for ini in range(0, len(sel), bloque):
                s = sel[ini : ini + bloque]
                paso = (
                    interior[:, j][None, :]
                    + (k * carga[s]).astype(np.float32)[:, None] * dist[:, j]
                )
                destino = np.searchsorted(nuevos, masks[s] | (1 << j))
                dp_n[destino, j] = (dp[s] + paso).min(axis=1)
                carga_n[destino] = carga[s] + dem[j]
        masks, dp, carga = nuevos, dp_n, carga_n
        tam += 1
    return np.concatenate(todas_m), np.concatenate(todas_c).astype(np.float64)


def _filas_de(masks, buscadas):
    """Fila de cada máscara de ``buscadas`` dentro de ``masks`` (sin tabla de tamaño 2^n)."""
    orden = np.argsort(masks)
    posicion = np.searchsorted(masks[orden], buscadas)
    return orden[posicion]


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
    ult = min(
        range(m), key=lambda i: mejor[lleno, i][0] + A[grupo[i], 0] + k * total * P.D[grupo[i], 0]
    )
    orden, mask = [], lleno
    while ult is not None:
        orden.append(grupo[ult])
        ult, mask = mejor[mask, ult][1], mask ^ (1 << ult)
    return orden[::-1]


def _matriz(masks, n):
    """Matriz sector x ruta (1 si la ruta visita el sector)."""
    bits = ((masks[:, None] >> np.arange(n)) & 1).astype(np.float64)
    return csc_matrix(bits.T)


def resolver_exacto(P, objetivo="ponderado", inicial=None, limite_s=600, max_grupos=None):
    """Óptimo de ``objetivo`` ("ponderado" o "distancia").

    ``inicial`` es una solución factible (listas de sectores) que sirve de cota superior y
    acelera la demostración. ``max_grupos`` limita los grupos de sectores que caben en un camión
    (de ellos depende la memoria); por defecto es lo que cabe en ``MEMORIA_MAX_GB``.
    Devuelve rutas, valor, cota inferior y ``optimo``.
    """
    n = P.n
    _comprobar_memoria(P, max_grupos)

    inicio = time.perf_counter()
    A, k, servicio = _costos(P, objetivo)
    masks, costos = _todas_las_rutas(P, A, k, servicio)

    activas, superior = _columnas_iniciales(masks, costos, n, inicial)
    cota_lp, reducido = _generacion_de_columnas(P, masks, costos, activas, inicial)
    res, idx = _programacion_entera(P, masks, costos, reducido, cota_lp, superior, limite_s)
    if res.x is None:
        return None

    # Se arma la solución: el mejor orden de cada grupo elegido.
    elegidas = idx[res.x > 0.5]
    rutas = [
        _mejor_orden(P, A, k, [j + 1 for j in range(n) if masks[f] >> j & 1]) for f in elegidas
    ]
    m = evaluar_rutas(rutas, P)
    valor = m["fitness"] if objetivo == "ponderado" else m["distancia"]
    optimo = res.status == 0
    return dict(
        rutas=rutas,
        valor=valor,
        cota=valor if optimo else float(getattr(res, "mip_dual_bound", cota_lp)),
        cota_lineal=cota_lp,
        optimo=optimo,
        rutas_evaluadas=int(len(masks)),
        cpu_s=time.perf_counter() - inicio,
    )


def _comprobar_memoria(P, max_grupos):
    n = P.n
    if n > MAX_SECTORES:
        raise ValueError(f"El método exacto admite hasta {MAX_SECTORES} sectores.")
    if max_grupos is None:
        max_grupos = grupos_maximos(n)
    if contar_grupos(P, max_grupos) > max_grupos:
        raise ValueError(
            f"Hay más de {max_grupos:,} grupos de sectores que caben en un camión; se "
            f"necesitarían unos {max_grupos * bytes_por_grupo(n) / 1e9:.1f} GB de RAM o más. "
            "Reduce la capacidad o la cantidad de sectores, o sube max_grupos."
        )


def _columnas_iniciales(masks, costos, n, inicial):
    """Rutas con las que parte la generación de columnas y la mejor cota superior conocida."""
    activas = {int(f) for f in _filas_de(masks, np.array([1 << j for j in range(n)]))}
    superior = np.inf
    if inicial:
        buscadas = np.array([sum(1 << (c - 1) for c in r) for r in inicial if r])
        filas = [int(f) for f in _filas_de(masks, buscadas)]
        activas.update(filas)
        superior = float(costos[filas].sum())
    return activas, superior


def _generacion_de_columnas(P, masks, costos, activas, inicial):
    """Resuelve la relajación lineal agregando rutas con costo reducido negativo.

    Devuelve la cota inferior lineal y el costo reducido de todas las rutas.
    """
    n, K = P.n, P.K
    while True:
        idx = np.fromiter(activas, dtype=np.int64)
        lp = linprog(
            costos[idx],
            A_eq=_matriz(masks[idx], n),
            b_eq=np.ones(n),
            A_ub=np.ones((1, len(idx))),
            b_ub=[K],
            bounds=(0, 1),
            method="highs",
        )
        if lp.status != 0:
            if inicial:
                raise RuntimeError(f"La relajación lineal falló: {lp.message}")
            raise RuntimeError("Entrega una solución inicial factible para arrancar.")

        pi, sigma = lp.eqlin.marginals, lp.ineqlin.marginals[0]
        reducido = costos - sigma
        for j in np.arange(n):
            reducido -= pi[j] * ((masks >> j) & 1)

        candidatas = np.flatnonzero(reducido < -1e-7)
        if len(candidatas):
            candidatas = candidatas[np.argsort(reducido[candidatas])][:1000]
            nuevas = set(map(int, candidatas)) - activas
            if nuevas:
                activas |= nuevas
                continue
        return float(lp.fun), reducido


def _programacion_entera(P, masks, costos, reducido, cota_lp, superior, limite_s):
    """Elige las rutas con programación entera, usando solo las que podrían mejorar la solución.

    Devuelve el resultado del solver y las filas de las rutas consideradas.
    """
    n, K = P.n, P.K
    margen = (superior - cota_lp) if np.isfinite(superior) else 0.02 * abs(cota_lp)
    while True:
        idx = np.flatnonzero(reducido <= margen + TOLERANCIA)
        M = _matriz(masks[idx], n)
        restricciones = LinearConstraint(
            vstack([M, csc_matrix(np.ones((1, len(idx))))]),
            np.r_[np.ones(n), 0],
            np.r_[np.ones(n), K],
        )
        res = milp(
            costos[idx],
            integrality=np.ones(len(idx)),
            bounds=Bounds(0, 1),
            constraints=restricciones,
            options={"time_limit": limite_s, "mip_rel_gap": 0},
        )

        # La demostración vale si ninguna ruta descartada podía bajar este valor.
        if res.x is not None and res.fun - cota_lp <= margen + TOLERANCIA:
            return res, idx
        if len(idx) == len(masks) or res.status == 1:
            return res, idx
        margen = max(margen * 2, 1.0)
