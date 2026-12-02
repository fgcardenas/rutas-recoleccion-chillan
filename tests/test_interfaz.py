"""Formato de números y tablas de la interfaz (funciones de rutas/interfaz.py sin Streamlit)."""

import pandas as pd
import pytest

from rutas.baselines import vecino_mas_cercano
from rutas.interfaz import corto, formato_chileno, numero, tabla_combustible, tabla_comparacion
from rutas.problema import evaluar_rutas


def test_formato_chileno_usa_coma_decimal_y_dos_decimales():
    tabla = pd.DataFrame({"Método": ["A"], "Distancia (km)": [44.78], "Grande": [1234.5]})
    html = formato_chileno(tabla).to_html()
    assert "44,78" in html and "1.234,50" in html
    assert "44.78" not in html


def test_tabla_comparacion_no_muestra_decimales_de_mas(pequeno):
    rutas = vecino_mas_cercano(pequeno)
    resultados = {
        "Vecino más cercano": {
            "rutas": rutas,
            "cpu_s": 0.5,
            "metricas": evaluar_rutas(rutas, pequeno),
        }
    }
    html = tabla_comparacion(resultados).to_html()
    assert "000000" not in html  # sin formato, un Styler muestra 44.780000 (seis decimales)
    assert "Factible" in html


@pytest.mark.parametrize(
    "valor, decimales, esperado",
    [
        (9000, 0, "9.000"),  # punto para los miles
        (44.78, 1, "44,8"),  # coma para los decimales
        (1234567.891, 2, "1.234.567,89"),
        (0, 0, "0"),
        (-27.83, 1, "-27,8"),
    ],
)
def test_numero_usa_formato_chileno(valor, decimales, esperado):
    assert numero(valor, decimales) == esperado


@pytest.mark.parametrize(
    "valor, esperado",
    [
        (2.0, "2"),  # sin ceros ni coma sobrantes
        (0.45, "0,45"),
        (0.5, "0,5"),
        (0.3, "0,3"),
        (1500.0, "1.500"),
        (100.0, "100"),
    ],
)
def test_corto_quita_los_ceros_sobrantes(valor, esperado):
    assert corto(valor) == esperado


def test_tabla_combustible_calcula_el_gasto_y_el_ahorro_frente_a_la_base(pequeno):
    base = vecino_mas_cercano(pequeno)
    otra = [list(reversed(r)) for r in base]
    resultados = {
        nombre: {"rutas": rutas, "cpu_s": 0.1, "metricas": evaluar_rutas(rutas, pequeno)}
        for nombre, rutas in (("Vecino más cercano", base), ("Otro", otra))
    }
    tabla = tabla_combustible(resultados, 1500).set_index("Método")
    litros = resultados["Otro"]["metricas"]["combustible"]
    assert tabla.at["Otro", "Gasto ($)"] == pytest.approx(litros * 1500)
    assert tabla.at["Vecino más cercano", "Ahorro frente a la base ($)"] == 0
    ahorro = (resultados["Vecino más cercano"]["metricas"]["combustible"] - litros) * 1500
    assert tabla.at["Otro", "Ahorro frente a la base ($)"] == pytest.approx(ahorro)


def test_tabla_combustible_omite_los_metodos_sin_solucion(pequeno):
    rutas = vecino_mas_cercano(pequeno)
    resultados = {
        "Vecino más cercano": {
            "rutas": rutas,
            "cpu_s": 0.1,
            "metricas": evaluar_rutas(rutas, pequeno),
        },
        "OR-Tools": None,
    }
    assert list(tabla_combustible(resultados, 1000)["Método"]) == ["Vecino más cercano"]
