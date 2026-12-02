"""Búsqueda local sobre las rutas: mejora cada solución del algoritmo genético.

Movimientos que se prueban entre un sector u y sus vecinos más cercanos v:

* reubicar u (o el par u y el siguiente) antes o después de v;
* intercambiar u (o el par) con v;
* 2-opt dentro de una ruta (invertir un tramo);
* 2-opt* entre dos rutas (intercambiar las colas, con o sin inversión);
* llevar u a un camión desocupado y recorrer una ruta al revés.

Un movimiento se acepta apenas baja el costo, incluido el consumo que depende de la carga.

La capacidad se trata como restricción estricta, con una penalización mucho mayor que la de la
función objetivo (que es suave). Para una solución factible, el costo es el mismo fitness de
``evaluar_rutas``.
"""

EPS = 1e-9
PENA_ESTRICTA = 1e7  # por unidad de sobrecarga relativa


class BusquedaLocal:
    def __init__(self, P, vecinos=12):
        self.P = P
        w_km, w_litros, w_horas = P.pesos
        n = P.n

        # Parte del costo que no depende de la carga, calculada una vez por arco.
        self.A = [
            [(w_km + w_litros * P.c0) * P.Dl[i][j] + w_horas * P.Tl[i][j] for j in range(n + 1)]
            for i in range(n + 1)
        ]
        self.k_carga = w_litros * P.c0 * P.alpha / P.Q  # parte proporcional a distancia por carga
        self.servicio = w_horas * P.t_serv

        # Los ``vecinos`` sectores más cercanos de cada sector.
        D = P.Dl
        self.vecinos = [[]] + [
            sorted((v for v in range(1, n + 1) if v != u), key=lambda v: D[u][v] + D[v][u])[
                :vecinos
            ]
            for u in range(1, n + 1)
        ]

    def costo_ruta(self, r):
        """Costo ponderado de una ruta, más una penalización enorme si excede la capacidad."""
        if not r:
            return 0.0
        P, A, D, dem = self.P, self.A, self.P.Dl, self.P.deml
        k = self.k_carga

        costo, carga, anterior = 0.0, 0.0, 0
        for c in r:
            costo += A[anterior][c] + k * carga * D[anterior][c]
            carga += dem[c]
            anterior = c
        costo += A[anterior][0] + k * carga * D[anterior][0] + self.servicio * len(r)

        if carga > P.Q:
            costo += PENA_ESTRICTA * (carga - P.Q) / P.Q
        return costo

    def _movimientos(self, r1, r2, i, j, misma):
        """Rutas candidatas (nueva_r1, nueva_r2) para u = r1[i] y v = r2[j]."""
        u, v = r1[i], r2[j]

        # Reubicar u, o el par (u, siguiente), junto a v.
        for largo in (1, 2):
            tramo = r1[i : i + largo]
            if len(tramo) < largo or v in tramo:
                continue
            resto = r1[:i] + r1[i + largo :]
            destino = resto if misma else r2
            p = destino.index(v)
            variantes = (tramo,) if largo == 1 else (tramo, tramo[::-1])
            for t in variantes:
                for pos in (p + 1, p):
                    nueva = destino[:pos] + t + destino[pos:]
                    yield (nueva, None) if misma else (resto, nueva)

        if misma:
            # Intercambio dentro de la ruta.
            if u != v:
                nueva = r1[:]
                nueva[i], nueva[j] = v, u
                yield nueva, None
            # 2-opt: invertir el tramo entre u y v.
            a, b = (i, j) if i < j else (j, i)
            yield r1[: a + 1] + r1[a + 1 : b + 1][::-1] + r1[b + 1 :], None
            yield r1[:a] + r1[a : b + 1][::-1] + r1[b + 1 :], None
        else:
            # Intercambio entre rutas: uno por uno y un par por uno.
            yield r1[:i] + [v] + r1[i + 1 :], r2[:j] + [u] + r2[j + 1 :]
            if i + 1 < len(r1):
                yield r1[:i] + [v] + r1[i + 2 :], r2[:j] + r1[i : i + 2] + r2[j + 1 :]
            # 2-opt*: intercambiar las colas de las dos rutas, con o sin inversión.
            yield r1[: i + 1] + r2[j:], r2[:j] + r1[i + 1 :]
            yield r1[: i + 1] + r2[j + 1 :], r2[: j + 1] + r1[i + 1 :]
            yield r1[: i + 1] + r2[: j + 1][::-1], r1[i + 1 :][::-1] + r2[j + 1 :]

    def mejorar(self, rutas, rng, limite=None, reloj=None):
        """Aplica movimientos hasta llegar a un óptimo local y devuelve las rutas no vacías."""
        P = self.P
        coste = self.costo_ruta

        R = [list(r) for r in rutas if r]
        R += [[] for _ in range(max(0, P.K - len(R)))]  # camiones sin ruta
        costo = [coste(r) for r in R]
        donde = {c: k for k, r in enumerate(R) for c in r}  # ruta de cada sector

        # Para no repetir trabajo: cuándo cambió cada ruta y cuándo se revisó cada sector.
        cambios = 0
        modificada = [0] * len(R)
        revisado = [-1] * (P.n + 1)

        def aplicar(k, nueva, c):
            nonlocal cambios
            cambios += 1
            modificada[k] = cambios
            R[k], costo[k] = nueva, c
            for s in nueva:
                donde[s] = k

        def probar_vecinos(u, anterior):
            """Prueba los vecinos de u y aplica el primer movimiento que mejora con cada uno.

            Devuelve True si cambió alguna ruta.
            """
            mejoro = False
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
                            mejoro = True
                            break
                    elif c1 < actual - EPS:  # corte temprano: c2 nunca es negativo
                        c2 = coste(n2)
                        if c1 + c2 < actual - EPS:
                            aplicar(a, n1, c1)
                            aplicar(b, n2, c2)
                            mejoro = True
                            break
            return mejoro

        def llevar_a_camion_vacio(u):
            """Saca u de su ruta y lo pone solo en un camión desocupado, si conviene."""
            vacia = next((k for k, r in enumerate(R) if not r), None)
            a = donde[u]
            if vacia is None or len(R[a]) <= 1:
                return False
            resto = [c for c in R[a] if c != u]
            c1, c2 = coste(resto), coste([u])
            if c1 + c2 < costo[a] - EPS:
                aplicar(a, resto, c1)
                aplicar(vacia, [u], c2)
                return True
            return False

        def recorrer_al_reves():
            """Invierte cada ruta cuyo sentido contrario sale más barato."""
            mejoro = False
            for k, r in enumerate(R):
                if len(r) > 1:
                    invertida = r[::-1]
                    c = coste(invertida)
                    if c < costo[k] - EPS:
                        aplicar(k, invertida, c)
                        mejoro = True
            return mejoro

        orden = list(range(1, P.n + 1))
        mejora = True
        while mejora:
            mejora = False
            rng.shuffle(orden)

            for u in orden:
                if limite is not None and reloj() > limite:
                    return [r for r in R if r]
                anterior, revisado[u] = revisado[u], cambios

                if probar_vecinos(u, anterior):
                    mejora = True
                if llevar_a_camion_vacio(u):
                    mejora = True

            if recorrer_al_reves():
                mejora = True
        return [r for r in R if r]
