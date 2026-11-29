"""La interfaz carga y genera rutas sin errores."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_genera_rutas():
    at = AppTest.from_file(APP, default_timeout=180).run()
    assert not at.exception
    at.sidebar.slider[0].set_value(2).run()
    next(b for b in at.button if b.label == "Generar rutas del día").click().run()
    assert not at.exception and not at.error
    assert any("Comparación entre métodos" in s.value for s in at.subheader)


def test_app_dia_sin_recoleccion():
    at = AppTest.from_file(APP, default_timeout=180).run()
    at.sidebar.selectbox[0].set_value("Domingo").run()
    assert not at.exception
    assert any("no tiene recolección" in i.value for i in at.info)
