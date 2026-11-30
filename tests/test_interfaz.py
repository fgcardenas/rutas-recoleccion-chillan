"""Formato de números de la interfaz (funciones puras de rutas/interfaz.py)."""
import pytest

from rutas.interfaz import corto, numero


@pytest.mark.parametrize("valor, decimales, esperado", [
    (9000, 0, "9.000"),                 # punto para los miles
    (44.78, 1, "44,8"),                 # coma para los decimales
    (1234567.891, 2, "1.234.567,89"),
    (0, 0, "0"),
    (-27.83, 1, "-27,8"),
])
def test_numero_usa_formato_chileno(valor, decimales, esperado):
    assert numero(valor, decimales) == esperado


@pytest.mark.parametrize("valor, esperado", [
    (2.0, "2"),                         # sin ceros ni coma sobrantes
    (0.45, "0,45"),
    (0.5, "0,5"),
    (0.3, "0,3"),
    (1500.0, "1.500"),
    (100.0, "100"),
])
def test_corto_quita_los_ceros_sobrantes(valor, esperado):
    assert corto(valor) == esperado
