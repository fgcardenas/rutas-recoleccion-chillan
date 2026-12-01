"""La interfaz carga, permite cambiar de día y genera rutas sin errores."""
import json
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


def numero_lateral(at, etiqueta):
    return next(n for n in at.sidebar.number_input if n.label == etiqueta)


def test_app_avanzado_muestra_la_formula_y_avisa_si_se_cambia():
    at = abrir()
    assert any("1 × km + 2 × litros + 5 × horas" in c.value and "0,45 × (1 + 0,3 × carga" in c.value
               for c in at.sidebar.caption)
    assert not any("no son comparables" in w.value for w in at.sidebar.warning)
    numero_lateral(at, "Peso de cada km").set_value(3.0).run()
    assert not at.exception
    assert any("3 × km" in c.value for c in at.sidebar.caption)
    assert any("no son comparables" in w.value for w in at.sidebar.warning)


def test_app_no_muestra_resultados_de_otros_pesos():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not any("Pulsa Generar rutas" in i.value for i in at.info)
    numero_lateral(at, "Peso de cada hora").set_value(1.0).run()
    assert any("Pulsa Generar rutas" in i.value for i in at.info)


def test_app_rechaza_pesos_todos_en_cero():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    for etiqueta in ("Peso de cada km", "Peso de cada litro", "Peso de cada hora"):
        numero_lateral(at, etiqueta).set_value(0.0)
    at.run()
    pulsar(at, "Generar rutas")
    assert not at.exception
    assert any("pesos" in e.value for e in at.error)


def textos_de_graficos(at):
    """Especificaciones de los gráficos como texto. Se decodifica el JSON porque Streamlit
    escapa los acentos (``Generaci\\u00f3n``) y buscar la palabra con tilde no coincidiría."""
    return " ".join(json.dumps(json.loads(g.proto.spec), ensure_ascii=False)
                    for g in at.get("vega_lite_chart"))


def test_app_convergencia_se_compara_en_el_tiempo():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error
    assert "Tiempo (s)" in textos_de_graficos(at)             # eje por defecto
    eje = next(r for r in at.radio if r.label == "Eje horizontal")
    eje.set_value("Generación").run()
    assert not at.exception and "Generación" in textos_de_graficos(at)


def test_app_hoja_de_ruta_resume_cada_camion_y_guarda_el_mapa():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    at.session_state["pestana"] = "Hoja de ruta"              # abre la pestaña (se dibuja al verla)
    at.run()
    assert not at.exception and not at.error
    resumen = next(d.value for d in at.dataframe if "Ocupación (%)" in d.value)
    assert len(resumen) >= 1 and (resumen["Ocupación (%)"] <= 100).all()
    plan = next(p for p in at.session_state["planes"].values() if p.get("mapas_hoja"))
    metodo, html = next(iter(plan["mapas_hoja"].items()))
    at.run()                                                 # otra interacción con la pestaña
    assert plan["mapas_hoja"][metodo] is html                # el mapa no se volvió a dibujar


def test_app_limita_los_planes_guardados():
    at = abrir()
    at.session_state["planes"] = {("falso", i): {} for i in range(25)}
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error
    claves = list(at.session_state["planes"])
    assert len(claves) == 21                                  # MAX_PLANES
    assert claves[-1][0] == "Lunes"                           # el plan nuevo se conserva


def test_app_barras_de_comparacion_van_ordenadas_con_el_mejor_arriba():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error
    barras = [s for s in (json.loads(g.proto.spec) for g in at.get("vega_lite_chart"))
              if "layer" in s]
    assert len(barras) == 3
    tabla = comparacion(at)
    for spec, columna in zip(barras, ("Distancia (km)", "Combustible estimado (L)", "Fitness")):
        orden = spec["layer"][0]["encoding"]["y"]["sort"]
        assert isinstance(orden, list) and len(orden) == len(tabla)   # orden explícito
        mejores = set(tabla.loc[tabla[columna] == tabla[columna].min(), "Método"])
        assert orden[0] in mejores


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
