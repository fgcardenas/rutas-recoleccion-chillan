"""Datos de Chillán, calendarios y cifras que deben mantenerse respecto de los avances."""
import pytest

from rutas import calendario, config
from rutas import planificador as pl


def test_datos_identicos_a_los_avances(chillan):
    G, sectores, deposito = chillan
    assert (G.number_of_nodes(), G.number_of_edges()) == (7626, 19169)
    assert len(sectores) == 25 and sectores.demanda_kg.sum() == 26640
    assert sectores.nodo.nunique() == 25 and deposito not in set(sectores.nodo)


def test_cifras_publicadas_en_el_avance_2(chillan):
    P = pl.escenario(*chillan, "Lunes", calendario.AVANCE)[0]
    vecino = pl.resolver(P, pl.VECINO)["metricas"]
    assert vecino["distancia"] == pytest.approx(62.03, abs=0.01)
    assert vecino["fitness"] == pytest.approx(149.73, abs=0.01)
    ag = pl.resolver(P, pl.AG_BASE, semilla=1)["metricas"]
    assert ag["distancia"] == pytest.approx(47.10, abs=0.01)
    assert ag["fitness"] == pytest.approx(115.84, abs=0.01)


def test_hibrido_alcanza_el_optimo_del_lunes(chillan):
    P = pl.escenario(*chillan, "Lunes", calendario.AVANCE)[0]
    # Sin límite de tiempo el resultado depende solo de la semilla, no de la velocidad del
    # equipo. La búsqueda termina sola por paciencia (40 generaciones sin mejora, unos 6 s).
    m = pl.resolver(P, pl.HIBRIDO, config_ag={"limite_s": None})["metricas"]
    assert m["factible"] and m["fitness"] == pytest.approx(111.898, abs=0.01)


def test_pesos_y_consumo_llegan_al_problema(chillan):
    P = pl.escenario(*chillan, "Lunes", calendario.AVANCE, pesos=(1, 0, 0), c0=0.6, alpha=0.0)[0]
    assert P.pesos == (1, 0, 0) and P.c0 == 0.6 and P.alpha == 0.0
    m = pl.resolver(P, pl.VECINO)["metricas"]
    assert m["combustible"] == pytest.approx(m["distancia"] * 0.6)   # sin aumento por la carga
    assert m["fitness"] == pytest.approx(m["distancia"])             # solo cuentan los km


@pytest.mark.parametrize("cambio", [dict(pesos=(-1, 2, 5)), dict(pesos=(0, 0, 0)),
                                    dict(c0=-0.1), dict(alpha=-0.5)])
def test_rechaza_pesos_y_consumo_invalidos(chillan, cambio):
    with pytest.raises(ValueError):
        pl.escenario(*chillan, "Lunes", calendario.AVANCE, **cambio)


def test_la_semana_usa_los_pesos_elegidos(chillan):
    _, detalle = pl.planificar_semana(*chillan, tipo=calendario.AVANCE, metodos=(pl.VECINO,),
                                      pesos=(1, 0, 0), c0=0.5, alpha=0.1)
    assert detalle and all(d["problema"].pesos == (1, 0, 0) and d["problema"].c0 == 0.5
                           and d["problema"].alpha == 0.1 for d in detalle.values())


@pytest.mark.parametrize("dias", [5, 6, 7])
def test_calendario_balanceado(chillan, dias):
    sectores = chillan[1]
    laborales = config.DIAS_SEMANA[:dias]
    tabla = calendario.asignar_dias(sectores, calendario.BALANCEADO, laborales)
    for _, f in tabla.iterrows():
        assert len(set(f.dias)) == f.frecuencia and set(f.dias) <= set(laborales)
    cargas = [calendario.sectores_del_dia(tabla, d).demanda_kg.sum() for d in laborales]
    assert sum(cargas) == (sectores.demanda_kg * sectores.frecuencia).sum()
    assert min(cargas) > 0 and max(cargas) - min(cargas) <= 0.25 * max(cargas)


def test_calendario_con_pocos_dias(chillan):
    with pytest.raises(ValueError):
        calendario.asignar_dias(chillan[1], calendario.BALANCEADO, ["Lunes", "Martes"])


def test_semana_completa(chillan):
    tabla, detalle = pl.planificar_semana(*chillan, tipo=calendario.AVANCE,
                                          metodos=(pl.VECINO,))
    assert list(tabla["Día"]) == list(config.DIAS_SEMANA)
    assert set(detalle) == {"Lunes", "Miércoles", "Jueves", "Viernes"}
    sin = tabla[tabla["Estado"] == "Sin recolección"]
    assert set(sin["Día"]) == {"Martes", "Sábado", "Domingo"}
    assert pl.totales_semana(tabla)["Semana factible"].all()


def test_flota_insuficiente(chillan):
    with pytest.raises(ValueError, match="supera la capacidad"):
        pl.escenario(*chillan, "Lunes", calendario.AVANCE, flota=2)


def test_hoja_de_ruta(chillan):
    P, seleccion, _ = pl.escenario(*chillan, "Martes")
    rutas = pl.resolver(P, pl.VECINO)["rutas"]
    hoja = pl.detalle_rutas(P, seleccion, rutas)
    visitas = hoja[hoja["Sector"] != "Regreso al depósito"]
    assert sorted(visitas["Sector"]) == sorted(seleccion["sector"])
