"""La interfaz carga, permite cambiar de día y genera rutas sin errores."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PESTANAS = ["Mapa", "Hoja de ruta", "Semana", "Sectores", "Estadísticas"]
SUBPESTANAS = ["Combustible y gasto", "Comparación de métodos", "Convergencia", "Experimentos"]


def abrir(sectores=40):
    """Abre la app con pocos sectores y un AG corto, para que las pruebas sean rápidas."""
    at = AppTest.from_file(APP, default_timeout=240).run()
    deslizador(at, "Población").set_value(10)
    deslizador(at, "Generaciones").set_value(20)
    numero_lateral(at, "Cantidad de sectores").set_value(sectores)
    return at.run()


def deslizador(at, etiqueta):
    return next(s for s in at.sidebar.slider if s.label == etiqueta)


def selector(at, etiqueta):
    return next(s for s in at.sidebar.selectbox if s.label == etiqueta)


def numero_lateral(at, etiqueta):
    return next(n for n in at.sidebar.number_input if n.label == etiqueta)


def pulsar(at, etiqueta):
    return next(b for b in at.button if b.label == etiqueta).click().run()


def generar(at, dia="Lunes"):
    selector(at, "Día").set_value(dia).run()
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error


def comparacion(at):
    return next(d.value for d in at.dataframe if "Método" in d.value and "Omitidos" in d.value)


def test_app_inicia_con_los_120_sectores_y_las_pestanas():
    at = AppTest.from_file(APP, default_timeout=240).run()
    assert not at.exception
    assert [t.label for t in at.tabs[:5]] == PESTANAS
    assert [t.label for t in at.tabs[5:]] == SUBPESTANAS
    assert any("Pulsa Generar rutas" in i.value for i in at.info)
    assert len(at.session_state["sectores"]) == 120
    assert any("120 sectores en total" in c.value for c in at.caption)


def test_app_solo_ofrece_los_tres_metodos():
    at = AppTest.from_file(APP, default_timeout=240).run()
    metodos = next(m for m in at.sidebar.multiselect if m.label == "Métodos a comparar")
    assert metodos.options == ["Algoritmo genético", "Vecino más cercano", "OR-Tools"]
    assert metodos.value == metodos.options


def test_app_cambia_de_dia():
    at = abrir()
    for dia in ("Lunes", "Martes", "Sábado"):
        generar(at, dia)
        assert at.subheader[0].value.startswith(f"{dia} ·")
        assert len(comparacion(at)) == 3
    # Un día ya generado vuelve a mostrarse sin calcular de nuevo.
    selector(at, "Día").set_value("Lunes").run()
    assert len(comparacion(at)) == 3


def test_app_dia_sin_recoleccion():
    at = abrir()
    selector(at, "Día").set_value("Domingo").run()                # lunes a sábado por defecto
    assert not at.exception
    assert any("no tiene recolección" in i.value for i in at.info)


def test_app_muestra_el_gasto_en_combustible_frente_a_la_ruta_base():
    at = abrir()
    assert any("9.000 kg por camión" in c.value for c in at.caption)   # formato chileno
    generar(at)
    assert [m.label for m in at.metric] == ["Distancia (km)", "Combustible (L)",
                                            "Gasto en combustible ($)", "Camiones"]
    assert any("frente a la ruta base" in m.value for m in at.markdown)
    assert "%" in at.metric[2].delta
    assert any("$1.000 por litro" in c.value for c in at.caption)


def test_app_el_precio_cambia_el_gasto_pero_no_invalida_las_rutas():
    at = abrir()
    generar(at)
    gasto = at.metric[2].value
    numero_lateral(at, "Precio del combustible ($ por litro)").set_value(2000).run()
    assert not any("Pulsa Generar rutas" in i.value for i in at.info)   # el plan sigue ahí
    assert at.metric[2].value != gasto
    tabla = next(d.value for d in at.dataframe if "Gasto ($)" in d.value)
    assert len(tabla) == 3 and (tabla["Gasto ($)"] > 0).all()


def test_app_comparacion_incluye_graficos_por_metodo():
    at = abrir()
    generar(at)
    especificaciones = " ".join(g.proto.spec for g in at.get("vega_lite_chart"))
    for titulo in ("Distancia (km)", "Combustible (L)", "Gasto en combustible del d"):
        assert titulo in especificaciones
    assert len(comparacion(at)) == 3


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
    generar(at)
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


def test_app_convergencia_del_algoritmo_genetico():
    at = abrir()
    generar(at)
    assert "Generación" in textos_de_graficos(at)             # eje por defecto
    eje = next(r for r in at.radio if r.label == "Eje horizontal")
    eje.set_value("Tiempo (s)").run()
    assert not at.exception and "Tiempo (s)" in textos_de_graficos(at)


def test_app_hoja_de_ruta_resume_cada_camion_y_guarda_el_mapa():
    at = abrir()
    selector(at, "Día").set_value("Lunes").run()
    pulsar(at, "Generar rutas")
    at.session_state["pestana"] = "Hoja de ruta"              # abre la pestaña (se dibuja al verla)
    at.run()
    assert not at.exception and not at.error
    resumen = next(d.value for d in at.dataframe if "Ocupación (%)" in d.value)
    assert len(resumen) >= 1 and (resumen["Ocupación (%)"] <= 100).all()
    assert (resumen["Gasto ($)"] > 0).all()
    plan = next(p for p in at.session_state["planes"].values() if p.get("mapas_hoja"))
    metodo, html = next(iter(plan["mapas_hoja"].items()))
    at.run()                                                 # otra interacción con la pestaña
    assert plan["mapas_hoja"][metodo] is html                # el mapa no se volvió a dibujar


def test_app_limita_los_planes_guardados():
    at = abrir()
    at.session_state["planes"] = {("falso", i): {} for i in range(25)}
    generar(at)
    claves = list(at.session_state["planes"])
    assert len(claves) == 21                                  # MAX_PLANES
    assert claves[-1][0] == "Lunes"                           # el plan nuevo se conserva


def test_app_barras_de_comparacion_van_ordenadas_con_el_mejor_arriba():
    at = abrir()
    generar(at)
    barras = [s for s in (json.loads(g.proto.spec) for g in at.get("vega_lite_chart"))
              if "layer" in s]
    assert len(barras) == 4                                   # distancia, combustible, fitness y gasto
    tabla = comparacion(at)
    for spec, columna in zip(barras[1:], ("Distancia (km)", "Combustible estimado (L)",
                                          "Fitness")):
        orden = spec["layer"][0]["encoding"]["y"]["sort"]
        assert isinstance(orden, list) and len(orden) == len(tabla)   # orden explícito
        mejores = set(tabla.loc[tabla[columna] == tabla[columna].min(), "Método"])
        assert orden[0] in mejores


def test_app_semana_genera_los_dias_y_el_gasto_semanal():
    at = abrir()
    assert any("Gasto semanal" in s.value for s in at.subheader)
    assert any("Pulsa Generar semana" in i.value for i in at.info)
    pulsar(at, "Generar semana")
    assert not at.exception and not at.error
    assert not any("Pulsa Generar semana" in i.value for i in at.info)
    semanal = next(d.value for d in at.dataframe if "Gasto semanal ($)" in d.value)
    assert len(semanal) == 3 and "Gasto anual estimado ($)" in semanal
    for dia in ("Jueves", "Viernes"):
        selector(at, "Día").set_value(dia).run()
        assert not at.exception and len(comparacion(at)) == 3


def test_app_cambia_la_cantidad_de_sectores_y_planifica(chillan):
    at = abrir(sectores=120)
    selector(at, "Día").set_value("Lunes").run()
    assert at.subheader[0].value == "Lunes · 39 sectores"
    numero_lateral(at, "Camiones disponibles").set_value(4).run()
    assert any("La flota no alcanza" in w.value for w in at.warning)   # 4 camiones no bastan
    numero_lateral(at, "Camiones disponibles").set_value(10).run()
    assert not any("La flota no alcanza" in w.value for w in at.warning)
    numero_lateral(at, "Cantidad de sectores").set_value(40).run()
    assert not at.exception and len(at.session_state["sectores"]) == 40
    pulsar(at, "Generar rutas")
    assert not at.exception and not at.error and len(comparacion(at)) == 3
    # Otra cantidad descarta los planes; con 120 se recuperan los sectores del proyecto.
    numero_lateral(at, "Cantidad de sectores").set_value(120).run()
    assert any("Pulsa Generar rutas" in i.value for i in at.info)
    assert list(at.session_state["sectores"]["nodo"]) == list(chillan[1]["nodo"])


def test_app_restaurar_respeta_la_cantidad_elegida():
    at = abrir()
    numero_lateral(at, "Cantidad de sectores").set_value(60).run()
    pulsar(at, "Restaurar datos originales")
    assert not at.exception and len(at.session_state["sectores"]) == 60
