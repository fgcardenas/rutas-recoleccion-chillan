"""Datos de Chillán, calendario semanal y planificación diaria y semanal."""
import pytest

from rutas import calendario, config
from rutas import planificador as pl


def test_red_y_sectores_del_proyecto(chillan):
    G, sectores, deposito = chillan
    assert (G.number_of_nodes(), G.number_of_edges()) == (7626, 19169)
    assert len(sectores) == 120 and sectores.demanda_kg.sum() == 123800
    assert sectores.nodo.nunique() == 120 and deposito not in set(sectores.nodo)
    assert sectores.frecuencia.value_counts().to_dict() == {2: 55, 1: 38, 3: 27}


def test_cifras_del_vecino_mas_cercano_son_las_mismas_en_cualquier_computador(chillan):
    """El vecino más cercano no depende del azar ni del tiempo: sus cifras sirven de huella."""
    P = pl.escenario(*chillan, "Lunes")[0]
    assert P.n == 39 and P.dem.sum() == 38280
    m = pl.resolver(P, pl.VECINO)["metricas"]
    assert m["factible"] and m["camiones"] == 5
    assert m["distancia"] == pytest.approx(97.31, abs=0.01)
    assert m["fitness"] == pytest.approx(236.63, abs=0.01)


def test_pesos_y_consumo_llegan_al_problema(chillan_pequeno):
    P = pl.escenario(*chillan_pequeno, "Lunes", pesos=(1, 0, 0), c0=0.6, alpha=0.0)[0]
    assert P.pesos == (1, 0, 0) and P.c0 == 0.6 and P.alpha == 0.0
    m = pl.resolver(P, pl.VECINO)["metricas"]
    assert m["combustible"] == pytest.approx(m["distancia"] * 0.6)   # sin aumento por la carga
    assert m["fitness"] == pytest.approx(m["distancia"])             # solo cuentan los km


@pytest.mark.parametrize("cambio", [dict(pesos=(-1, 2, 5)), dict(pesos=(0, 0, 0)),
                                    dict(c0=-0.1), dict(alpha=-0.5)])
def test_rechaza_pesos_y_consumo_invalidos(chillan_pequeno, cambio):
    with pytest.raises(ValueError):
        pl.escenario(*chillan_pequeno, "Lunes", **cambio)


def test_la_semana_usa_los_pesos_elegidos(chillan_pequeno):
    _, detalle = pl.planificar_semana(*chillan_pequeno, metodos=(pl.VECINO,),
                                      pesos=(1, 0, 0), c0=0.5, alpha=0.1)
    assert detalle and all(d["problema"].pesos == (1, 0, 0) and d["problema"].c0 == 0.5
                           and d["problema"].alpha == 0.1 for d in detalle.values())


@pytest.mark.parametrize("dias", [5, 6, 7])
def test_calendario_balanceado(chillan, dias):
    sectores = chillan[1]
    laborales = config.DIAS_SEMANA[:dias]
    tabla = calendario.asignar_dias(sectores, laborales)
    for _, f in tabla.iterrows():
        assert len(set(f.dias)) == f.frecuencia and set(f.dias) <= set(laborales)
    cargas = [calendario.sectores_del_dia(tabla, d).demanda_kg.sum() for d in laborales]
    assert sum(cargas) == (sectores.demanda_kg * sectores.frecuencia).sum()
    assert min(cargas) > 0 and max(cargas) - min(cargas) <= 0.05 * max(cargas)


def test_calendario_con_pocos_dias(chillan):
    with pytest.raises(ValueError):
        calendario.asignar_dias(chillan[1], ["Lunes", "Martes"])


def test_semana_completa(chillan_pequeno):
    tabla, detalle = pl.planificar_semana(*chillan_pequeno, metodos=(pl.VECINO,))
    assert list(tabla["Día"]) == list(config.DIAS_SEMANA)
    assert set(detalle) == set(config.DIAS_LABORALES)
    sin = tabla[tabla["Estado"] == "Sin recolección"]
    assert set(sin["Día"]) == {"Domingo"}
    assert pl.totales_semana(tabla)["Semana factible"].all()


def test_flota_insuficiente(chillan):
    with pytest.raises(ValueError, match="supera la capacidad"):
        pl.escenario(*chillan, "Lunes", flota=4)


def test_hoja_de_ruta(chillan_pequeno):
    P, seleccion, _ = pl.escenario(*chillan_pequeno, "Martes")
    rutas = pl.resolver(P, pl.VECINO)["rutas"]
    hoja = pl.detalle_rutas(P, seleccion, rutas)
    visitas = hoja[hoja["Sector"] != "Regreso al depósito"]
    assert sorted(visitas["Sector"]) == sorted(seleccion["sector"])


def test_gasto_de_combustible():
    assert pl.gasto_combustible(50, 1000) == 50_000
    assert pl.gasto_combustible(0, 1000) == 0
    assert pl.gasto_combustible(10.5) == pytest.approx(10.5 * config.PRECIO_LITRO_CLP)


def test_los_tres_metodos_resuelven_un_dia(chillan_pequeno):
    P = pl.escenario(*chillan_pequeno, "Lunes")[0]
    for metodo in pl.METODOS:
        r = pl.resolver(P, metodo, config_ag=dict(pop=10, gens=10), limite_ortools=30)
        assert r["metricas"]["factible"], metodo
    with pytest.raises(ValueError, match="Método desconocido"):
        pl.resolver(P, "AG base")


def test_el_algoritmo_genetico_repite_su_resultado_con_la_misma_semilla(chillan_pequeno):
    P = pl.escenario(*chillan_pequeno, "Lunes")[0]
    a, b = (pl.resolver(P, pl.AG, semilla=3, config_ag=dict(pop=10, gens=15)) for _ in range(2))
    assert a["rutas"] == b["rutas"] and a["metricas"]["factible"]
    assert pl.resolver(P, pl.AG, semilla=4, config_ag=dict(pop=10, gens=15))["rutas"] != a["rutas"]
