"""La interfaz carga, permite cambiar de día y genera rutas sin errores."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PESTANAS = ["Mapa", "Comparación", "Convergencia", "Hoja de ruta", "Semana", "Sectores",
            "Experimentos"]


def abrir():
    at = AppTest.from_file(APP, default_timeout=240).run()
    deslizador(at, "Población").set_value(30)
    deslizador(at, "Generaciones").set_value(20)
    deslizador(at, "Tiempo máximo por método (s)").set_value(1)
    return at.run()


def deslizador(at, etiqueta):
    return next(s for s in at.sidebar.slider if s.label == etiqueta)


def selector(at, etiqueta):
    return next(s for s in at.sidebar.selectbox if s.label == etiqueta)


def pulsar(at, etiqueta):
    return next(b for b in at.button if b.label == etiqueta).click().run()


def comparacion(at):
    return next(d.value for d in at.dataframe if "Método" in d.value and "Omitidos" in d.value)


def test_app_inicia_con_todas_las_pestanas():
    at = AppTest.from_file(APP, default_timeout=240).run()
    assert not at.exception
    assert [t.label for t in at.tabs] == PESTANAS
    assert any("Pulsa Generar rutas" in i.value for i in at.info)


def test_app_cambia_de_dia():
    at = abrir()
    for dia in ("Lunes", "Martes", "Sábado"):
        selector(at, "Día").set_value(dia).run()
        assert at.subheader[0].value.startswith(f"{dia} ·")
        pulsar(at, "Generar rutas")
        assert not at.exception and not at.error
        assert len(comparacion(at)) == 6
    # Un día ya generado vuelve a mostrarse sin calcular de nuevo.
    selector(at, "Día").set_value("Lunes").run()
    assert len(comparacion(at)) == 6


def test_app_dia_sin_recoleccion():
    at = abrir()
    selector(at, "Calendario").set_value("Avance 2 (lunes pico)")
    selector(at, "Día").set_value("Martes").run()
    assert not at.exception
    assert any("no tiene recolección" in i.value for i in at.info)


def test_app_muestra_tarjetas_frente_a_la_ruta_base():
    at = abrir()
    assert any("9.000 kg por camión" in c.value for c in at.caption)   # formato chileno
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error
    assert [m.label for m in at.metric] == ["Distancia (km)", "Combustible (L)", "Camiones",
                                            "Fitness"]
    assert any("frente a la ruta base" in m.value for m in at.markdown)
    assert "%" in at.metric[3].delta                  # el fitness se compara en porcentaje


def test_app_comparacion_incluye_graficos_por_metodo():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error
    especificaciones = " ".join(g.proto.spec for g in at.get("vega_lite_chart"))
    for titulo in ("Distancia (km)", "Combustible (L)"):     # solo los usan los gráficos de barras
        assert titulo in especificaciones
    assert len(comparacion(at)) == 6                        # la tabla sigue mostrando los 6 métodos


def test_app_semana_explica_el_calendario_de_los_avances():
    at = abrir()
    assert not any("se concentra" in i.value for i in at.info)      # calendario balanceado
    selector(at, "Calendario").set_value("Avance 2 (lunes pico)").run()
    assert any("se concentra" in i.value for i in at.info)


def test_app_semana_deja_disponibles_los_dias():
    at = abrir()
    pulsar(at, "Generar semana")
    assert not at.exception and not at.error
    for dia in ("Jueves", "Viernes"):
        selector(at, "Día").set_value(dia).run()
        assert not at.exception and len(comparacion(at)) == 6
