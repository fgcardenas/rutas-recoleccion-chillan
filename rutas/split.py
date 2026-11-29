"""Decodificador Split de Prins: corta una permutación (tour gigante) en rutas."""
from .problema import evaluar_rutas


def split(perm, P, reconstruir=True):
    """Decodifica una permutación (valores 0..n-1) en a lo más K rutas.

    Usa programación dinámica para cortar el tour gigante respetando la capacidad y
    minimizando el costo ponderado. Devuelve (rutas, costo). Si la secuencia no cabe en K
    camiones, aplica un corte voraz y el exceso de carga queda penalizado.
    """
    n, K, INF = len(perm), P.K, float("inf")
    ids = [g + 1 for g in perm]
    w0, w1, w2 = P.pesos
    seg = []                               # seg[i][o]: costo de la ruta con ids[i : i+o+1]
    for i in range(n):
        lst, carga, prev, dist, comb, tiempo = [], 0.0, 0, 0.0, 0.0, 0.0
        for j in range(i, n):
            c = ids[j]
            if carga + P.deml[c] > P.Q:
                break
            d = P.Dl[prev][c]
            dist += d
            comb += d * P.c0 * (1 + P.alpha * carga / P.Q)
            tiempo += P.Tl[prev][c] + P.t_serv
            carga += P.deml[c]
            prev = c
            dr = P.Dl[c][0]                # regreso al depósito con la carga completa
            lst.append(w0 * (dist + dr)
                       + w1 * (comb + dr * P.c0 * (1 + P.alpha * carga / P.Q))
                       + w2 * (tiempo + P.Tl[c][0]))
        seg.append(lst)

    V = [[INF] * (n + 1) for _ in range(K + 1)]   # V[k][j]: j primeros sectores con k rutas
    V[0][0] = 0.0
    bp = [[0] * (n + 1) for _ in range(K + 1)]
    for k in range(1, K + 1):
        Vp, Vk, bk = V[k - 1], V[k], bp[k]
        for i in range(n):
            base = Vp[i]
            if base == INF:
                continue
            for o, cst in enumerate(seg[i]):
                if base + cst < Vk[i + o + 1]:
                    Vk[i + o + 1] = base + cst
                    bk[i + o + 1] = i
    kbest = min(range(1, K + 1), key=lambda k: V[k][n])
    if V[kbest][n] < INF:
        if not reconstruir:
            return None, V[kbest][n]
        rutas, j, k = [], n, kbest
        while k > 0:
            i = bp[k][j]
            rutas.append(ids[i:j])
            j, k = i, k - 1
        return rutas[::-1], V[kbest][n]

    rutas, carga = [[]], 0.0               # no cabe en K camiones: corte voraz
    for c in ids:
        if carga + P.deml[c] > P.Q and rutas[-1]:
            rutas.append([])
            carga = 0.0
        rutas[-1].append(c)
        carga += P.deml[c]
    if len(rutas) > K:                     # el excedente se funde en el último camión
        rutas = rutas[:K - 1] + [sum(rutas[K - 1:], [])]
    return rutas, evaluar_rutas(rutas, P)["fitness"]
