"""Decodificador Split (Prins): corta una permutación de sectores en rutas por camión."""

from itertools import islice

from .problema import evaluar_rutas

INF = float("inf")


def split(perm, P, reconstruir=True):
    """Corta la permutación (valores 0..n-1) en a lo más K rutas, respetando la capacidad.

    Elige los cortes de menor costo con programación dinámica. Devuelve (rutas, costo);
    con ``reconstruir=False`` devuelve (None, costo), que es lo que necesita la evolución.
    Si no cabe en K camiones, corta de forma voraz y el exceso queda penalizado.
    """
    n = len(perm)
    ids = [g + 1 for g in perm]

    costo_tramo = _costo_de_cada_tramo(ids, P)
    mejor, previo = _programacion_dinamica(costo_tramo, n, P.K)

    k = min(range(1, P.K + 1), key=lambda k: mejor[k][n])
    if mejor[k][n] == INF:
        return _corte_voraz(ids, P)
    if not reconstruir:
        return None, mejor[k][n]
    return _reconstruir(ids, previo, k, n), mejor[k][n]


def _costo_de_cada_tramo(ids, P):
    """tramos[i][o] es el costo de una ruta que visita ids[i : i + o + 1] y vuelve al depósito."""
    w_km, w_litros, w_horas = P.pesos
    tramos = []
    for i in range(len(ids)):
        costos = []
        carga = dist = comb = tiempo = 0.0
        anterior = 0
        for c in islice(ids, i, None):
            if carga + P.deml[c] > P.Q:
                break

            # Se avanza hasta el sector c con la carga que ya lleva el camión.
            d = P.Dl[anterior][c]
            dist += d
            comb += d * P.c0 * (1 + P.alpha * carga / P.Q)
            tiempo += P.Tl[anterior][c] + P.t_serv
            carga += P.deml[c]
            anterior = c

            # Costo si la ruta termina aquí: vuelve al depósito con la carga completa.
            vuelta = P.Dl[c][0]
            costos.append(
                w_km * (dist + vuelta)
                + w_litros * (comb + vuelta * P.c0 * (1 + P.alpha * carga / P.Q))
                + w_horas * (tiempo + P.Tl[c][0])
            )
        tramos.append(costos)
    return tramos


def _programacion_dinamica(tramos, n, K):
    """mejor[k][j] es el costo de atender los primeros j sectores con k rutas."""
    mejor = [[INF] * (n + 1) for _ in range(K + 1)]
    previo = [[0] * (n + 1) for _ in range(K + 1)]
    mejor[0][0] = 0.0

    for k in range(1, K + 1):
        anterior, actual, corte = mejor[k - 1], mejor[k], previo[k]
        for i in range(n):
            base = anterior[i]
            if base == INF:
                continue
            for largo, costo in enumerate(tramos[i]):
                if base + costo < actual[i + largo + 1]:
                    actual[i + largo + 1] = base + costo
                    corte[i + largo + 1] = i
    return mejor, previo


def _reconstruir(ids, previo, k, n):
    """Recorre los cortes guardados desde el final para armar las rutas."""
    rutas, j = [], n
    while k > 0:
        i = previo[k][j]
        rutas.append(ids[i:j])
        j, k = i, k - 1
    return rutas[::-1]


def _corte_voraz(ids, P):
    """Cuando no cabe en K camiones: se llena cada camión y el resto va al último."""
    rutas, carga = [[]], 0.0
    for c in ids:
        if carga + P.deml[c] > P.Q and rutas[-1]:
            rutas.append([])
            carga = 0.0
        rutas[-1].append(c)
        carga += P.deml[c]

    if len(rutas) > P.K:
        rutas = rutas[: P.K - 1] + [sum(rutas[P.K - 1 :], [])]
    return rutas, evaluar_rutas(rutas, P)["fitness"]
