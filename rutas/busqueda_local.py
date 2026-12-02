"""Búsqueda local sobre las rutas: la fase de "educación" del algoritmo genético.

Movimientos evaluados entre un sector u y sus vecinos más cercanos v:

* reubicar u (o el par u, siguiente) antes o después de v;
* intercambiar u (o el par) con v;
* 2-opt dentro de una ruta (invertir un tramo);
* 2-opt* entre dos rutas (intercambiar las colas, con o sin inversión);
* abrir una ruta nueva con u y recorrer una ruta completa en sentido contrario.

Cada movimiento se acepta apenas mejora el costo exacto (el mismo de ``evaluar_rutas``),
incluido el consumo que depende de la carga.

La capacidad se trata como restricción estricta: la penalización por sobrecarga de la
función objetivo es suave (en algunos casos "conviene" pasarse unos kilos para ahorrar
distancia), así que aquí se usa una mucho mayor. Para una solución factible, el costo
coincide exactamente con el fitness de ``evaluar_rutas``.
"""
EPS = 1e-9
PENA_ESTRICTA = 1e7       # por unidad de sobrecarga relativa


class BusquedaLocal:
    def __init__(self, P, vecinos=12):
        self.P = P
        w0, w1, w2 = P.pesos
        n = P.n
        # Parte del costo que no depende de la carga, precalculada por arco.
        self.A = [[(w0 + w1 * P.c0) * P.Dl[i][j] + w2 * P.Tl[i][j] for j in range(n + 1)]
                  for i in range(n + 1)]
        self.k_carga = w1 * P.c0 * P.alpha / P.Q       # parte proporcional a distancia * carga
        self.servicio = w2 * P.t_serv
        D = P.Dl
        self.vecinos = [[]] + [
            sorted((v for v in range(1, n + 1) if v != u), key=lambda v: D[u][v] + D[v][u])[:vecinos]
            for u in range(1, n + 1)]

    def costo_ruta(self, r):
        """Costo ponderado de una ruta, más una penalización enorme si excede la capacidad."""
        if not r:
            return 0.0
        P, A, D, dem = self.P, self.A, self.P.Dl, self.P.deml
        k = self.k_carga
        costo, carga, prev = 0.0, 0.0, 0
        for c in r:
            costo += A[prev][c] + k * carga * D[prev][c]
            carga += dem[c]
            prev = c
        costo += A[prev][0] + k * carga * D[prev][0] + self.servicio * len(r)
        if carga > P.Q:
            costo += PENA_ESTRICTA * (carga - P.Q) / P.Q
        return costo

    def _movimientos(self, r1, r2, i, j, misma):
        """Genera las rutas candidatas (nueva_r1, nueva_r2) para u=r1[i] y v=r2[j]."""
        u, v = r1[i], r2[j]
        for largo in (1, 2):                                   # reubicar u o el par (u, x)
            tramo = r1[i:i + largo]
            if len(tramo) < largo or v in tramo:
                continue
            resto = r1[:i] + r1[i + largo:]
            destino = resto if misma else r2
            p = destino.index(v)
            variantes = (tramo,) if largo == 1 else (tramo, tramo[::-1])
            for t in variantes:
                for pos in (p + 1, p):
                    nueva = destino[:pos] + t + destino[pos:]
                    yield (nueva, None) if misma else (resto, nueva)
        if misma:
            if u != v:                                         # intercambio dentro de la ruta
                nueva = r1[:]
                nueva[i], nueva[j] = v, u
                yield nueva, None
            a, b = (i, j) if i < j else (j, i)                 # 2-opt
            yield r1[:a + 1] + r1[a + 1:b + 1][::-1] + r1[b + 1:], None
            yield r1[:a] + r1[a:b + 1][::-1] + r1[b + 1:], None
        else:
            yield r1[:i] + [v] + r1[i + 1:], r2[:j] + [u] + r2[j + 1:]            # intercambio
            if i + 1 < len(r1):                                                   # par por uno
                yield r1[:i] + [v] + r1[i + 2:], r2[:j] + r1[i:i + 2] + r2[j + 1:]
            yield r1[:i + 1] + r2[j:], r2[:j] + r1[i + 1:]                        # 2-opt*
            yield r1[:i + 1] + r2[j + 1:], r2[:j + 1] + r1[i + 1:]
            yield r1[:i + 1] + r2[:j + 1][::-1], r1[i + 1:][::-1] + r2[j + 1:]    # invertido

    def mejorar(self, rutas, rng, limite=None, reloj=None):
        """Aplica movimientos hasta llegar a un óptimo local. Devuelve las rutas no vacías."""
        P = self.P
        R = [list(r) for r in rutas if r]
        R += [[] for _ in range(max(0, P.K - len(R)))]
        costo = [self.costo_ruta(r) for r in R]
        donde = {c: k for k, r in enumerate(R) for c in r}
        coste = self.costo_ruta

        cambios = 0                        # contador de movimientos aplicados
        modificada = [0] * len(R)          # cuándo cambió cada ruta
        revisado = [-1] * (P.n + 1)        # cuándo se revisó cada sector

        def aplicar(k, nueva, c):
            nonlocal cambios
            cambios += 1
            modificada[k] = cambios
            R[k], costo[k] = nueva, c
            for s in nueva:
                donde[s] = k

        orden = list(range(1, P.n + 1))
        mejora = True
        while mejora:
            mejora = False
            rng.shuffle(orden)
            for u in orden:
                if limite is not None and reloj() > limite:
                    return [r for r in R if r]
                anterior, revisado[u] = revisado[u], cambios
                for v in self.vecinos[u]:
                    a, b = donde[u], donde[v]
                    # Si ninguna de las dos rutas cambió desde la última revisión, se omite.
                    if modificada[a] <= anterior and modificada[b] <= anterior:
                        continue
                    r1, r2, misma = R[a], R[b], a == b
                    actual = costo[a] if misma else costo[a] + costo[b]
                    for n1, n2 in self._movimientos(r1, r2, r1.index(u), r2.index(v), misma):
                        c1 = coste(n1)
                        if misma:
                            if c1 < actual - EPS:
                                aplicar(a, n1, c1)
                                mejora = True
                                break
                        elif c1 < actual - EPS:          # corte temprano: c2 nunca es negativo
                            c2 = coste(n2)
                            if c1 + c2 < actual - EPS:
                                aplicar(a, n1, c1)
                                aplicar(b, n2, c2)
                                mejora = True
                                break
                # Llevar u a un camión desocupado.
                vacia = next((k for k, r in enumerate(R) if not r), None)
                a = donde[u]
                if vacia is not None and len(R[a]) > 1:
                    resto = [c for c in R[a] if c != u]
                    c1, c2 = coste(resto), coste([u])
                    if c1 + c2 < costo[a] - EPS:
                        aplicar(a, resto, c1)
                        aplicar(vacia, [u], c2)
                        mejora = True
            for k, r in enumerate(R):                    # recorrer la ruta al revés
                if len(r) > 1:
                    inv = r[::-1]
                    c = coste(inv)
                    if c < costo[k] - EPS:
                        aplicar(k, inv, c)
                        mejora = True
        return [r for r in R if r]
