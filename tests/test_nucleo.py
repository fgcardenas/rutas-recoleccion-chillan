"""Evaluación, Split, búsqueda local, algoritmos y método exacto."""
import itertools
import random

import pytest
from conftest import problema_aleatorio

from rutas.ag import ejecutar_ag
from rutas.baselines import ortools_cvrp, vecino_mas_cercano
from rutas.busqueda_local import BusquedaLocal
from rutas.exacto import contar_grupos, resolver_exacto
from rutas.hibrido import ejecutar_hibrido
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
    assert (resumen["Ocupación (%)"] <= 100).all()        # el vecino más cercano respeta la capacidad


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
            inicial = ejecutar_hibrido(P, limite_s=1)["rutas"]
        e = resolver_exacto(P, objetivo, inicial=inicial)
        assert e["optimo"]
        assert e["valor"] == pytest.approx(fuerza_bruta(P, columna), abs=1e-4)


@pytest.mark.parametrize("semilla", range(4))
def test_contar_grupos_coincide_con_la_enumeracion(semilla):
    """El conteo con poda debe igualar a enumerar todos los grupos que caben en un camión."""
    P = problema_aleatorio(n=7, semilla=semilla)
    esperado = sum(1 for tam in range(1, P.n + 1)
                   for grupo in itertools.combinations(range(1, P.n + 1), tam)
                   if sum(P.deml[c] for c in grupo) <= P.Q)
    assert esperado < 2 ** P.n - 1             # la capacidad sí descarta grupos: la prueba no es trivial
    assert contar_grupos(P, tope=10 ** 9) == esperado


def test_contar_grupos_se_detiene_al_superar_el_tope(pequeno):
    assert contar_grupos(pequeno, tope=5) > 5


def test_exacto_rechaza_demasiados_grupos(pequeno):
    with pytest.raises(ValueError, match="grupos de sectores"):
        resolver_exacto(pequeno, inicial=vecino_mas_cercano(pequeno), max_grupos=5)


@pytest.mark.parametrize("semilla", range(4))
def test_hibrido_alcanza_el_optimo_en_problemas_pequenos(semilla):
    P = problema_aleatorio(n=7, semilla=semilla)
    r = ejecutar_hibrido(P, limite_s=None, gens=20, semilla=semilla)
    assert r["fitness"] == pytest.approx(fuerza_bruta(P))


@pytest.mark.parametrize("cruce", ["OX", "PMX"])
@pytest.mark.parametrize("mutacion", ["swap", "inversion"])
def test_operadores_producen_soluciones_factibles(pequeno, cruce, mutacion):
    for funcion, extra in ((ejecutar_ag, dict(pop=20, gens=10)),
                           (ejecutar_hibrido, dict(pop=6, gens=3, limite_s=None))):
        r = funcion(pequeno, cruce=cruce, mutacion=mutacion, **extra)
        assert visita_todo(r["rutas"], pequeno.n)
        assert evaluar_rutas(r["rutas"], pequeno)["factible"]


def test_misma_semilla_mismo_resultado(pequeno):
    for funcion, extra in ((ejecutar_ag, dict(pop=20, gens=15)),
                           (ejecutar_hibrido, dict(pop=6, gens=5, limite_s=None))):
        a, b = (funcion(pequeno, semilla=3, **extra) for _ in range(2))
        assert a["rutas"] == b["rutas"] and a["logbook"].select("min") == b["logbook"].select("min")


def test_ortools_dos_objetivos(pequeno):
    for objetivo in ("distancia", "ponderado"):
        rutas = ortools_cvrp(pequeno, limite_s=1, objetivo=objetivo)
        assert evaluar_rutas(rutas, pequeno)["factible"]


def test_instancia_a32_llega_cerca_del_optimo():
    P = cargar_instancia("A-n32-k5")
    r = ejecutar_hibrido(P, limite_s=5)
    m = evaluar_rutas(r["rutas"], P)
    assert m["factible"] and m["distancia"] <= 784 * 1.05
