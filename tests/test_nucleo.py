"""Evaluación, Split, búsqueda local, algoritmo genético, referencias y método exacto."""

import itertools
import random

import pytest
from conftest import problema_aleatorio

from rutas.algoritmo_genetico import ejecutar_algoritmo_genetico
from rutas.baselines import ortools_cvrp, vecino_mas_cercano
from rutas.busqueda_local import BusquedaLocal
from rutas.exacto import (
    MAX_SECTORES,
    bytes_por_grupo,
    contar_grupos,
    grupos_maximos,
    resolver_exacto,
)
from rutas.instancias import cargar_instancia
from rutas.planificador import resumen_camiones
from rutas.problema import evaluar_rutas
from rutas.split import split


def fuerza_bruta(P, columna="fitness"):
    """Mejor valor factible probando todas las permutaciones y todos los cortes."""
    mejor = float("inf")
    for perm in itertools.permutations(range(1, P.n + 1)):
        for k in range(1, P.K + 1):
            for cortes in itertools.combinations(range(1, P.n), k - 1):
                limites = (0, *cortes, P.n)
                rutas = [list(perm[a:b]) for a, b in zip(limites[:-1], limites[1:])]
                m = evaluar_rutas(rutas, P)
                if m["factible"]:
                    mejor = min(mejor, m[columna])
    return mejor


def visita_todo(rutas, n):
    return sorted(c for r in rutas for c in r) == list(range(1, n + 1))


def test_evaluacion_penaliza_omisiones_y_sobrecarga(pequeno):
    incompleta = evaluar_rutas([[1, 2]], pequeno)
    assert not incompleta["factible"] and incompleta["no_atendidos"] == pequeno.n - 2
    todo_en_uno = evaluar_rutas([list(range(1, pequeno.n + 1))], pequeno)
    assert todo_en_uno["exceso_kg"] > 0 and not todo_en_uno["factible"]
    repetida = evaluar_rutas([[1, 1]], pequeno)
    assert repetida["duplicados"] == 1


def test_split_coincide_con_la_evaluacion(pequeno):
    rng = random.Random(1)
    for _ in range(30):
        perm = rng.sample(range(pequeno.n), pequeno.n)
        rutas, costo = split(perm, pequeno)
        assert visita_todo(rutas, pequeno.n)
        assert costo == pytest.approx(evaluar_rutas(rutas, pequeno)["fitness"])


def test_resumen_camiones_suma_al_total_de_la_solucion(pequeno):
    rutas = vecino_mas_cercano(pequeno)
    resumen = resumen_camiones(pequeno, rutas)
    total = evaluar_rutas(rutas, pequeno)
    assert len(resumen) == len(rutas) and resumen["Sectores"].sum() == pequeno.n
    assert resumen["Distancia (km)"].sum() == pytest.approx(total["distancia"])
    assert resumen["Combustible (L)"].sum() == pytest.approx(total["combustible"])
    assert resumen["Tiempo (h)"].sum() == pytest.approx(total["tiempo_h"])
    assert (resumen["Ocupación (%)"] <= 100).all()  # el vecino más cercano respeta la capacidad


def test_busqueda_local_no_empeora_y_respeta_capacidad(pequeno):
    bl = BusquedaLocal(pequeno)
    rng = random.Random(2)
    for _ in range(20):
        rutas, antes = split(rng.sample(range(pequeno.n), pequeno.n), pequeno)
        nuevas = bl.mejorar(rutas, rng)
        m = evaluar_rutas(nuevas, pequeno)
        assert visita_todo(nuevas, pequeno.n) and m["factible"]
        if evaluar_rutas(rutas, pequeno)["factible"]:
            assert m["fitness"] <= antes + 1e-9
        assert m["fitness"] == pytest.approx(sum(bl.costo_ruta(r) for r in nuevas))


@pytest.mark.parametrize("semilla", range(4))
def test_exacto_coincide_con_fuerza_bruta(semilla):
    P = problema_aleatorio(n=6, semilla=semilla)
    for objetivo, columna in (("ponderado", "fitness"), ("distancia", "distancia")):
        inicial = vecino_mas_cercano(P)
        if len(inicial) > P.K:
            inicial = ejecutar_algoritmo_genetico(P, limite_s=None, gens=20)["rutas"]
        e = resolver_exacto(P, objetivo, inicial=inicial)
        assert e["optimo"]
        assert e["valor"] == pytest.approx(fuerza_bruta(P, columna), abs=1e-4)


@pytest.mark.parametrize("semilla", range(4))
def test_contar_grupos_coincide_con_la_enumeracion(semilla):
    """El conteo con poda debe igualar a enumerar todos los grupos que caben en un camión."""
    P = problema_aleatorio(n=7, semilla=semilla)
    esperado = sum(
        1
        for tam in range(1, P.n + 1)
        for grupo in itertools.combinations(range(1, P.n + 1), tam)
        if sum(P.deml[c] for c in grupo) <= P.Q
    )
    assert esperado < 2**P.n - 1  # la capacidad sí descarta grupos: la prueba no es trivial
    assert contar_grupos(P, tope=10**9) == esperado


def test_contar_grupos_se_detiene_al_superar_el_tope(pequeno):
    assert contar_grupos(pequeno, tope=5) > 5


def test_exacto_rechaza_demasiados_grupos(pequeno):
    with pytest.raises(ValueError, match="grupos de sectores"):
        resolver_exacto(pequeno, inicial=vecino_mas_cercano(pequeno), max_grupos=5)


@pytest.mark.parametrize("semilla", range(4))
def test_algoritmo_genetico_alcanza_el_optimo_en_problemas_pequenos(semilla):
    P = problema_aleatorio(n=7, semilla=semilla)
    r = ejecutar_algoritmo_genetico(P, limite_s=None, gens=20, semilla=semilla)
    assert r["fitness"] == pytest.approx(fuerza_bruta(P))


@pytest.mark.parametrize("cruce", ["OX", "PMX"])
@pytest.mark.parametrize("mutacion", ["swap", "inversion"])
def test_operadores_producen_soluciones_factibles(pequeno, cruce, mutacion):
    r = ejecutar_algoritmo_genetico(
        pequeno, cruce=cruce, mutacion=mutacion, pop=6, gens=3, limite_s=None
    )
    assert visita_todo(r["rutas"], pequeno.n)
    assert evaluar_rutas(r["rutas"], pequeno)["factible"]


def test_misma_semilla_mismo_resultado(pequeno):
    a, b = (
        ejecutar_algoritmo_genetico(pequeno, semilla=3, pop=6, gens=5, limite_s=None)
        for _ in range(2)
    )
    assert a["rutas"] == b["rutas"] and a["logbook"].select("min") == b["logbook"].select("min")


def test_ortools_dos_objetivos(pequeno):
    for objetivo in ("distancia", "ponderado"):
        rutas = ortools_cvrp(pequeno, limite_s=5, objetivo=objetivo, soluciones=50)
        assert evaluar_rutas(rutas, pequeno)["factible"]


def test_instancia_a32_llega_cerca_del_optimo():
    P = cargar_instancia("A-n32-k5")
    r = ejecutar_algoritmo_genetico(
        P, limite_s=None, gens=60
    )  # sin límite de tiempo: solo generaciones
    m = evaluar_rutas(r["rutas"], P)
    assert m["factible"] and m["distancia"] <= 784 * 1.05


def test_ortools_se_detiene_por_soluciones_y_repite_el_resultado(pequeno):
    """Sin depender del tiempo: dos corridas con el mismo límite de soluciones son idénticas."""
    a, b = (ortools_cvrp(pequeno, limite_s=30, soluciones=50) for _ in range(2))
    assert a == b and evaluar_rutas(a, pequeno)["factible"]


def test_otro_hilo_que_usa_random_no_altera_el_resultado(pequeno):
    """El servidor de la interfaz usa hilos que consumen ``random``: el AG no debe notarlo."""
    import threading

    sin_ruido = ejecutar_algoritmo_genetico(pequeno, semilla=5, pop=8, gens=8, limite_s=None)
    parar = threading.Event()

    def ruido():
        while not parar.is_set():
            random.random()

    hilo = threading.Thread(target=ruido)
    hilo.start()
    try:
        con_ruido = ejecutar_algoritmo_genetico(pequeno, semilla=5, pop=8, gens=8, limite_s=None)
    finally:
        parar.set()
        hilo.join()
    assert con_ruido["rutas"] == sin_ruido["rutas"]
    assert con_ruido["logbook"].select("min") == sin_ruido["logbook"].select("min")
    # El generador global queda como estaba: el AG no le fija ninguna semilla.
    assert random.getstate() != random.Random(5).getstate()


def test_el_ag_sin_limite_de_tiempo_depende_solo_de_la_semilla(pequeno):
    r = [
        ejecutar_algoritmo_genetico(pequeno, semilla=s, pop=8, gens=10, limite_s=None)
        for s in (1, 1, 2)
    ]
    assert r[0]["rutas"] == r[1]["rutas"] and r[0]["fitness"] == r[1]["fitness"]


def test_exacto_admite_mas_de_26_sectores_si_los_grupos_son_pocos():
    """El tope de memoria depende de los grupos factibles, no de la cantidad de sectores."""
    from rutas.problema import Problema

    n = 40
    D = problema_aleatorio(n=n, K=40, semilla=3).D
    # Cada sector pesa 60 y el camión carga 100: dos no caben juntos, solo hay grupos de uno.
    P = Problema(D, D / 30, [0] + [60] * n, 100, n, pesos=(1, 0, 0))
    assert n > 26 and contar_grupos(P, 10**6) == n  # solo grupos de un sector
    e = resolver_exacto(P, "distancia", inicial=vecino_mas_cercano(P))
    assert e["optimo"] and e["rutas_evaluadas"] == n
    assert sorted(c for r in e["rutas"] for c in r) == list(range(1, n + 1))


def test_exacto_rechaza_mas_sectores_que_el_tope(pequeno):
    from rutas.problema import Problema

    n = MAX_SECTORES + 1
    D = problema_aleatorio(n=n, K=n, semilla=1).D
    P = Problema(D, D, [0] + [10] * n, 100, n)
    with pytest.raises(ValueError, match=f"hasta {MAX_SECTORES} sectores"):
        resolver_exacto(P, "distancia", inicial=[[c] for c in range(1, n + 1)])


def test_la_memoria_del_exacto_se_estima_por_grupos_y_sectores():
    assert MAX_SECTORES == 60
    assert bytes_por_grupo(25) == 140 and bytes_por_grupo(60) == 280  # lo medido con 25
    assert grupos_maximos(60) < grupos_maximos(25)  # más sectores, menos grupos
    assert grupos_maximos(25) * bytes_por_grupo(25) <= 2.0e9 + bytes_por_grupo(25)


def test_mut_intercambio_y_inversion_preservan_permutacion():
    from rutas.operadores_geneticos import azar_propio, mut_intercambio, mut_inversion

    with azar_propio(7):
        base = list(range(12))
        inter = base[:]
        mut_intercambio(inter)
        assert sorted(inter) == base
        assert sum(a != b for a, b in zip(base, inter)) == 2

        inv = base[:]
        mut_inversion(inv)
        assert sorted(inv) == base

    # Casos borde de 0 o 1 elemento no deben fallar.
    assert mut_intercambio([0]) == ([0],)
    assert mut_inversion([0]) == ([0],)


def test_resolver_acepta_objetivo_ortools_ponderado(pequeno):
    from rutas import planificador as pl

    r = pl.resolver(
        pequeno, pl.ORTOOLS, limite_ortools=5, soluciones_ortools=50, objetivo_ortools="ponderado"
    )
    assert r is not None and r["metricas"]["factible"]


def test_promediar_curvas_extiende_corridas_cortas():
    from scripts.experimentos import _promediar_curvas

    media, desv = _promediar_curvas([[10.0, 8.0], [12.0, 9.0, 7.0, 6.0]])
    assert media.tolist() == pytest.approx([11.0, 8.5, 7.5, 7.0])
    assert desv[0] == pytest.approx(1.0)
    assert desv[-1] == pytest.approx(1.0)
