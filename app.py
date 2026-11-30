"""Interfaz Streamlit: planificación de rutas de recolección en Chillán.

Ejecutar con:  streamlit run app.py
"""
import altair as alt                 # ya viene instalado con Streamlit
import pandas as pd
import streamlit as st

from rutas import calendario, config, datos, grafo, mapas
from rutas import planificador as pl

# Los métodos se muestran con los nombres de planificador.py: son los mismos del README y de
# los CSV de resultados (antes la interfaz los renombraba, p. ej. "Algoritmo genético").
MAX_PLANES = 21        # tres semanas de siete días: cada plan guarda mapas HTML en memoria
ELEGIR_DIAS = "Balanceado: elegir días"
CALENDARIOS = {
    "Balanceado: lunes a sábado": (calendario.BALANCEADO, config.DIAS_SEMANA[:6]),
    "Balanceado: lunes a viernes": (calendario.BALANCEADO, config.DIAS_SEMANA[:5]),
    "Balanceado: lunes a domingo": (calendario.BALANCEADO, config.DIAS_SEMANA),
    ELEGIR_DIAS: (calendario.BALANCEADO, None),
    "Avance 2 (lunes pico)": (calendario.AVANCE, config.DIAS_LABORALES),
}

st.set_page_config(page_title="Rutas de recolección | Chillán", layout="wide")
st.title("Rutas de recolección en Chillán")
st.caption("Escenario sintético sobre la red vial de OpenStreetMap. Consumo estimado.")


@st.cache_resource
def cargar_datos():
    G = grafo.cargar_grafo()
    sectores, deposito = datos.generar_sectores(G)
    return G, sectores, deposito


def numero(valor, decimales=0):
    """Formato chileno: punto para los miles y coma para los decimales (9.000 · 44,7)."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def corto(valor):
    """Número con coma decimal y sin ceros sobrantes: 2,0 se muestra 2 y 0,450 se muestra 0,45."""
    return numero(valor, 2).rstrip("0").rstrip(",") if valor % 1 else numero(valor)


def armar_plan(G, P, seleccion, nodos, resueltos):
    """Guarda lo necesario para mostrar un día ya resuelto."""
    factibles = {n: r["rutas"] for n, r in resueltos.items()
                 if r is not None and r["metricas"]["factible"]}
    seleccion = seleccion.assign(frecuencia=seleccion["frecuencia"].astype(int))
    mapa = mapas.mapa_metodos(G, factibles, seleccion, nodos).get_root().render()
    return dict(P=P, seleccion=seleccion, nodos=nodos, resultados=resueltos, mapa=mapa)


def guardar_plan(clave, plan):
    """Guarda un plan y descarta los más antiguos si ya hay demasiados (cada uno pesa en memoria)."""
    planes = st.session_state.planes
    planes[clave] = plan
    while len(planes) > MAX_PLANES:
        planes.pop(next(iter(planes)))               # los diccionarios conservan el orden de entrada


def tarjetas_resumen(resultados):
    """Cifras del método propuesto y su diferencia con la ruta base (vecino más cercano).

    El método propuesto es el AG híbrido; si no se calculó o no es factible, se usa el
    primer método factible. Un delta negativo (verde) es una reducción: menos es mejor.
    """
    factibles = {n: r["metricas"] for n, r in resultados.items()
                 if r is not None and r["metricas"]["factible"]}
    if not factibles:
        return
    nombre = pl.HIBRIDO if pl.HIBRIDO in factibles else next(iter(factibles))
    propio = factibles[nombre]
    base = factibles.get(pl.VECINO) if nombre != pl.VECINO else None
    st.markdown(f"**{nombre}**" + (f" frente a la ruta base ({pl.VECINO})" if base else ""))
    columnas = st.columns(4)
    cifras = (("Distancia (km)", "distancia", 1), ("Combustible (L)", "combustible", 1),
              ("Camiones", "camiones", 0), ("Fitness", "fitness", 1))
    for columna, (etiqueta, clave, decimales) in zip(columnas, cifras):
        delta, color = None, "inverse"             # "inverse": bajar es bueno (verde)
        if base and base[clave]:
            if clave == "camiones":                # cantidad entera: diferencia absoluta
                diferencia = propio[clave] - base[clave]
                delta = f"{diferencia:+d} camiones" if diferencia else "igual que la base"
            else:
                diferencia = (propio[clave] - base[clave]) / base[clave] * 100
                delta = ("+" if diferencia > 0 else "") + f"{numero(diferencia, 1)} %"
            if not diferencia:
                color = "off"                      # sin cambio: sin flecha ni color
        columna.metric(etiqueta, numero(propio[clave], decimales), delta, delta_color=color)


def graficos_comparacion(resultados):
    """Barras por método de distancia, combustible y fitness, con los colores del mapa.

    Solo entran los métodos factibles (los que dibuja el mapa) y en el mismo orden, así cada
    método conserva su color. Arriba queda el mejor valor: menos es mejor.
    """
    factibles = {n: r["metricas"] for n, r in resultados.items()
                 if r is not None and r["metricas"]["factible"]}
    if not factibles:
        return
    colores = mapas.colores_por_metodo(factibles)
    tabla = pd.DataFrame([{"Método": n, **m} for n, m in factibles.items()])
    cifras = (("distancia", "Distancia (km)"), ("combustible", "Combustible (L)"),
              ("fitness", "Fitness"))
    for columna, (clave, titulo) in zip(st.columns(3), cifras):
        base = alt.Chart(tabla).encode(
            y=alt.Y("Método:N", sort="x", title=None, axis=alt.Axis(labelLimit=220)),
            x=alt.X(f"{clave}:Q", title=titulo))
        barras = base.mark_bar().encode(
            color=alt.Color("Método:N", legend=None,
                            scale=alt.Scale(domain=list(colores), range=list(colores.values()))),
            tooltip=["Método:N", alt.Tooltip(f"{clave}:Q", title=titulo, format=".2f")])
        valores = base.mark_text(align="left", dx=3, color="#9a9a9a").encode(
            text=alt.Text(f"{clave}:Q", format=".1f"))
        columna.altair_chart((barras + valores).properties(height=26 * len(tabla) + 30),
                             width="stretch")


def tabla_comparacion(resultados):
    """Tabla comparativa con el mejor valor de cada columna resaltado (menos es mejor)."""
    tabla = pl.filas_comparacion(resultados, completo=True).round(2)
    estilo = tabla.style
    factibles = tabla.index[tabla["Estado"] == "Factible"]
    columnas = [c for c in ("Distancia (km)", "Combustible estimado (L)",
                            "Tiempo acumulado (h)", "Fitness") if c in tabla]
    if len(factibles) and columnas:
        estilo = estilo.highlight_min(
            subset=pd.IndexSlice[factibles, columnas],
            props="background-color: rgba(46, 160, 67, 0.45); font-weight: 600")
    return estilo


def curvas_convergencia(resultados):
    """Convergencia de los algoritmos genéticos: mejor fitness encontrado en el tiempo.

    El AG base y el híbrido minimizan el mismo fitness y comparten gráfico. La variante de solo
    distancia optimiza kilómetros, así que va en otro gráfico para no mezclar unidades. El eje
    horizontal puede ser el tiempo o la generación; el tiempo es el comparable, porque una
    generación del híbrido incluye búsqueda local y cuesta mucho más que una del AG base.
    """
    eje = st.radio("Eje horizontal", ["Tiempo (s)", "Generación"], horizontal=True)
    con_media = st.checkbox("Mostrar también el fitness medio de la población")
    campo_x = "t" if eje == "Tiempo (s)" else "gen"
    factibles = {n: r for n, r in resultados.items() if r is not None and r["metricas"]["factible"]}
    colores = mapas.colores_por_metodo(factibles)           # los mismos colores que el mapa
    grupos = (("Fitness", (pl.HIBRIDO, pl.AG_BASE)),
              ("Kilómetros (variante de solo distancia)", (pl.HIBRIDO_D,)))
    se_dibujo = False
    for titulo_y, nombres in grupos:
        filas = []
        for nombre in nombres:
            log = (resultados.get(nombre) or {}).get("logbook")
            if log is None:                                # método no elegido o un solo sector
                continue
            series = (("Mejor", "min"), ("Medio", "avg")) if con_media else (("Mejor", "min"),)
            for serie, campo in series:
                filas += [{"Método": nombre, "Serie": serie, "X": x, "Valor": y}
                          for x, y in zip(log.select(campo_x), log.select(campo))]
        if not filas:
            continue
        se_dibujo = True
        tabla = pd.DataFrame(filas)
        usados = [n for n in colores if n in set(tabla["Método"])]
        # Una curva casi plana sin el cero en el eje queda con una sola marca ilegible.
        casi_plana = tabla["Valor"].max() - tabla["Valor"].min() < 0.01 * abs(tabla["Valor"].max())
        grafico = alt.Chart(tabla).mark_line().encode(
            x=alt.X("X:Q", title=eje),
            y=alt.Y("Valor:Q", title=titulo_y, scale=alt.Scale(zero=bool(casi_plana))),
            color=alt.Color("Método:N", legend=alt.Legend(orient="top", title=None),
                            scale=alt.Scale(domain=usados, range=[colores[n] for n in usados])),
            strokeDash=alt.StrokeDash(           # la leyenda de trazos solo si hay dos series
                "Serie:N", legend=alt.Legend(orient="top", title=None) if con_media else None,
                scale=alt.Scale(domain=["Mejor", "Medio"], range=[[1, 0], [4, 3]])),
            tooltip=["Método:N", "Serie:N", alt.Tooltip("X:Q", title=eje, format=".2f"),
                     alt.Tooltip("Valor:Q", title=titulo_y, format=".2f")])
        st.altair_chart(grafico.properties(height=320), width="stretch")
    if not se_dibujo:
        st.info("Elige el AG base o el AG híbrido para ver su convergencia.")
    st.caption("Mejor fitness encontrado hasta cada instante: cuanto antes baja, más rápido "
               "converge. Con la generación en el eje, el AG base y el híbrido no son "
               "comparables: una generación del híbrido incluye búsqueda local.")


def mapa_y_hoja(G, plan, clave):
    """Mapa por camión y hoja de ruta del método que se elija."""
    factibles = {n: r for n, r in plan["resultados"].items()
                 if r is not None and r["metricas"]["factible"]}
    if not factibles:
        st.warning("Ningún método encontró una solución factible para este día.")
        return
    metodo = st.selectbox("Método", list(factibles), key=f"metodo_{clave}")
    rutas = factibles[metodo]["rutas"]
    st.caption("Cada color es un camión y el número indica el orden de visita.")
    # El mapa se guarda en el plan: dibujarlo recalcula los caminos por las calles, y no hay
    # por qué repetirlo en cada interacción con la pestaña.
    guardados = plan.setdefault("mapas_hoja", {})
    if metodo not in guardados:
        guardados[metodo] = mapas.mapa_rutas(
            G, rutas, plan["seleccion"], plan["nodos"]).get_root().render()
    mapa = guardados[metodo]
    st.iframe(mapa, height=560)
    st.markdown("**Resumen por camión**")
    st.dataframe(pl.resumen_camiones(plan["P"], rutas).round(2), hide_index=True,
                 column_config={"Ocupación (%)": st.column_config.ProgressColumn(
                     "Ocupación", format="%.0f %%", min_value=0, max_value=100)})
    hoja = pl.detalle_rutas(plan["P"], plan["seleccion"], rutas)
    for camion, grupo in hoja.groupby("Camión"):
        st.markdown(f"**Camión {camion}**")
        st.dataframe(grupo.drop(columns="Camión"), hide_index=True)
    st.download_button("Descargar hoja de ruta (CSV)", hoja.to_csv(index=False),
                       "hoja_de_ruta.csv", "text/csv", key=f"csv_{clave}")
    st.download_button("Descargar mapa (HTML)", mapa, "mapa.html", "text/html",
                       key=f"html_{clave}")


try:
    G, sectores_base, deposito = cargar_datos()
except (RuntimeError, OSError) as error:
    st.error(f"No se pudo cargar la red vial. {error}")
    st.stop()

estado = st.session_state
estado.setdefault("sectores", sectores_base.copy())
estado.setdefault("version_sectores", 0)
estado.setdefault("planes", {})
estado.setdefault("semanas", {})

# ---------------------------------------------------------------- Panel lateral
with st.sidebar.container(border=True):
    st.header("Planificación")
    dia = st.selectbox("Día", config.DIAS_SEMANA)
    nombre_calendario = st.selectbox("Calendario", list(CALENDARIOS))
    tipo, dias_laborales = CALENDARIOS[nombre_calendario]
    if nombre_calendario == ELEGIR_DIAS:
        dias_laborales = st.multiselect("Días laborales", config.DIAS_SEMANA,
                                        default=list(config.DIAS_LABORALES))
    flota = st.number_input("Camiones disponibles", 3, 10, config.N_CAMIONES)
    capacidad = st.number_input("Capacidad por camión (kg)", 500, 30000, config.CAPACIDAD_KG,
                                step=500)
    poblacion = st.slider("Población", 30, 300, config.HP_BASE["pop"], step=10,
                          help="Se aplica al algoritmo genético, no al híbrido.")
    generaciones = st.slider("Generaciones", 20, 400, config.HP_BASE["gens"], step=20,
                             help="Se aplica al algoritmo genético, no al híbrido.")
    cruce = st.selectbox("Cruce", ["OX", "PMX"])
    mutacion = st.selectbox("Mutación", ["Intercambio", "Inversión"])
    semilla = st.number_input("Semilla del AG", 0, 99999, 0)
    metodos = st.multiselect("Métodos a comparar", pl.METODOS, default=list(pl.METODOS))
    limite = st.slider("Tiempo máximo por método (s)", 1, 60, config.LIMITE_ORTOOLS_S,
                       help="Se aplica al AG híbrido y a OR-Tools.")
    with st.expander("Parámetros del AG híbrido"):
        poblacion_h = st.slider("Población del híbrido", 10, 80, config.HP_HIBRIDO["pop"], step=5)
        mutacion_h = st.slider("Probabilidad de mutación del híbrido", 0.0, 1.0,
                               config.HP_HIBRIDO["mutpb"], step=0.05)
    with st.expander("Avanzado: fitness y consumo"):
        peso_km = st.number_input("Peso de cada km", 0.0, 100.0, float(config.PESOS[0]), step=0.5)
        peso_litros = st.number_input("Peso de cada litro", 0.0, 100.0, float(config.PESOS[1]),
                                      step=0.5)
        peso_horas = st.number_input("Peso de cada hora", 0.0, 100.0, float(config.PESOS[2]),
                                     step=0.5)
        consumo_vacio = st.number_input("Consumo con el camión vacío (L/km)", 0.0, 5.0,
                                        config.C0, step=0.05)
        aumento_carga = st.number_input("Aumento de consumo a plena carga", 0.0, 2.0,
                                        config.ALPHA, step=0.05, help="0,30 equivale a +30 %.")
        pesos = (peso_km, peso_litros, peso_horas)
        st.caption(f"fitness = {corto(peso_km)} × km + {corto(peso_litros)} × litros + "
                   f"{corto(peso_horas)} × horas + penalizaciones. "
                   f"litros = km × {corto(consumo_vacio)} × "
                   f"(1 + {corto(aumento_carga)} × carga / capacidad).")
        if (pesos, consumo_vacio, aumento_carga) != (tuple(map(float, config.PESOS)),
                                                      config.C0, config.ALPHA):
            st.warning("Con valores distintos de los del proyecto (1, 2 y 5; 0,45 y 0,30) los "
                       "resultados no son comparables con los publicados en el README.")
    ejecutar = st.button("Generar rutas", type="primary")

try:
    tabla_sectores = calendario.asignar_dias(estado.sectores, tipo, dias_laborales)
except ValueError as error:
    st.error(str(error))
    st.stop()

operadores = {"cruce": cruce, "mutacion": "swap" if mutacion == "Intercambio" else "inversion"}
config_ag = {
    pl.AG_BASE: {**operadores, "pop": poblacion, "gens": generaciones},
    **{m: {**operadores, "pop": poblacion_h, "mutpb": mutacion_h, "limite_s": float(limite)}
       for m in (pl.HIBRIDO, pl.HIBRIDO_D)},
}
# Identifica una combinación de parámetros: así nunca se muestran resultados de otra.
parametros = (nombre_calendario, tuple(dias_laborales), flota, capacidad, poblacion, generaciones,
              cruce, mutacion, semilla, tuple(metodos), limite, poblacion_h, mutacion_h,
              pesos, consumo_vacio, aumento_carga, estado.version_sectores)
clave_dia = (dia, *parametros)
seleccion = calendario.sectores_del_dia(tabla_sectores, dia)

if ejecutar:
    if not metodos:
        st.error("Elige al menos un método.")
    elif not seleccion.empty:
        with st.status("Preparando el problema…", expanded=True) as avance:
            try:
                P, nodos = pl.crear_problema(G, seleccion, deposito, flota, capacidad, pesos,
                                             consumo_vacio, aumento_carga)
                resueltos = {}
                for i, m in enumerate(metodos, 1):
                    avance.update(label=f"Calculando {i} de {len(metodos)}: {m}")
                    resueltos[m] = pl.resolver(P, m, semilla, config_ag.get(m), limite)
                    segundos = resueltos[m]["cpu_s"] if resueltos[m] else 0.0
                    st.write(f"{m}: listo en {numero(segundos, 1)} s")
                avance.update(label="Dibujando los mapas…")
                guardar_plan(clave_dia, armar_plan(G, P, seleccion, nodos, resueltos))
                avance.update(label="Rutas generadas", state="complete", expanded=False)
            except ValueError as error:
                avance.update(label="No se pudieron generar las rutas", state="error")
                st.error(str(error))

# ---------------------------------------------------------------- Contenido
st.subheader(f"{dia} · {len(seleccion)} sectores")
st.caption(f"{flota} camiones disponibles · {numero(capacidad)} kg por camión · "
           f"Semilla {semilla}")
plan = estado.planes.get(clave_dia)


def sin_resultados():
    if seleccion.empty:
        st.info("Este día no tiene recolección en el calendario elegido. "
                "Elige otro día o cambia el calendario.")
    else:
        st.info(f"Pulsa Generar rutas para planificar el {dia.lower()}.")


(tab_mapa, tab_resultados, tab_curva, tab_hoja, tab_semana, tab_sectores,
 tab_experimentos) = st.tabs(
    ["Mapa", "Comparación", "Convergencia", "Hoja de ruta", "Semana", "Sectores",
     "Experimentos"], key="pestana", on_change="rerun")

with tab_mapa:
    if plan:
        tarjetas_resumen(plan["resultados"])
        st.caption("Activa las capas por método: cada color es un método y el trazo (continuo, "
                   "segmentado…) distingue a sus camiones, según el cuadro «Trazo por camión» "
                   "del mapa. Solo se dibujan las rutas factibles.")
        st.iframe(plan["mapa"], height=560)
    else:
        sin_resultados()

with tab_resultados:
    if plan:
        resultados = plan["resultados"]
        graficos_comparacion(resultados)
        st.dataframe(tabla_comparacion(resultados), hide_index=True)
        st.caption("En verde, el mejor valor de cada columna entre los métodos factibles "
                   "(menos es mejor).")
        for nombre, r in resultados.items():
            if r is None:
                st.warning(f"{nombre} no devolvió una solución.")
            elif not r["metricas"]["factible"]:
                st.warning(f"{nombre} no encontró una ruta factible con estos parámetros.")
        referencia = st.selectbox("Calcular la mejora de", list(resultados))
        mejoras = pl.mejoras(resultados, referencia)
        if not mejoras.empty:
            st.caption(f"Mejora de {referencia} frente a cada método factible. "
                       "Un porcentaje positivo indica una reducción.")
            st.dataframe(mejoras.rename(columns={"Frente a": "Referencia"}).round(2),
                         hide_index=True)
        st.caption("OR-Tools minimiza distancia. Los algoritmos genéticos minimizan un fitness "
                   "ponderado, salvo la variante de solo distancia.")
    else:
        sin_resultados()

with tab_curva:
    if plan:
        curvas_convergencia(plan["resultados"])
    else:
        sin_resultados()

with tab_hoja:
    if not plan:
        sin_resultados()
    elif tab_hoja.open:        # el mapa se dibuja solo con la pestaña visible
        mapa_y_hoja(G, plan, "dia")

with tab_semana:
    resumen = pd.DataFrame(calendario.resumen_semanal(tabla_sectores))
    st.caption("Carga programada por día")
    if tipo == calendario.AVANCE:
        st.info("Con el calendario «Avance 2 (lunes pico)» todos los sectores se visitan el "
                "lunes, por eso la carga se concentra ahí. Elige un calendario balanceado en el "
                "panel lateral para repartirla durante la semana.")
    st.bar_chart(resumen, x="Día", y="Demanda (kg)", sort=False)
    st.dataframe(resumen, hide_index=True)
    st.caption("Planifica los siete días con los mismos parámetros. Puede tardar varios minutos.")
    if st.button("Generar semana", disabled=not metodos):
        barra = st.progress(0.0, "Calculando…")
        try:
            tabla, detalle = pl.planificar_semana(
                G, estado.sectores, deposito, tipo, dias_laborales, tuple(metodos), semilla,
                flota, capacidad, config_ag, limite,
                progreso=lambda avance, d: barra.progress(avance, f"Calculando: {d}"),
                pesos=pesos, c0=consumo_vacio, alpha=aumento_carga)
            estado.semanas[parametros] = tabla
            # Cada día queda disponible al cambiarlo en el panel, sin volver a calcular.
            for d, info in detalle.items():
                guardar_plan((d, *parametros), armar_plan(
                    G, info["problema"], info["seleccion"], info["nodos"], info["resultados"]))
            st.rerun()
        except ValueError as error:
            st.error(str(error))
        barra.empty()

    tabla = estado.semanas.get(parametros)
    if tabla is not None:
        st.caption("Totales de la semana por método")
        st.dataframe(pl.totales_semana(tabla).round(2), hide_index=True)
        st.caption("Distancia por día")
        st.bar_chart(tabla[tabla["Sectores"] > 0], x="Día", y="Distancia (km)", color="Método",
                     stack=False, sort=False)
        st.caption("Detalle por día y método")
        st.dataframe(tabla.round(2), hide_index=True)
        st.download_button("Descargar semana (CSV)", tabla.to_csv(index=False), "semana.csv",
                           "text/csv")
        disponibles = [d for d in config.DIAS_SEMANA if (d, *parametros) in estado.planes]
        if disponibles:
            st.subheader("Mapa y hoja de ruta por día")
            elegido = st.selectbox("Día de la semana", disponibles)
            if tab_semana.open:
                mapa_y_hoja(G, estado.planes[(elegido, *parametros)], "semana")

with tab_sectores:
    st.caption("Cambia la demanda por visita o la frecuencia semanal y pulsa Aplicar cambios.")
    editada = st.data_editor(
        estado.sectores.drop(columns="nodo"), hide_index=True,
        disabled=["sector", "lat", "lon"], key=f"editor_{estado.version_sectores}",
        column_config={
            "sector": "Sector",
            "lat": st.column_config.NumberColumn("Latitud", format="%.5f"),
            "lon": st.column_config.NumberColumn("Longitud", format="%.5f"),
            "demanda_kg": st.column_config.NumberColumn(
                "Demanda por visita (kg)", min_value=10, max_value=30000, step=10, required=True),
            "frecuencia": st.column_config.NumberColumn(
                "Visitas por semana", min_value=1, max_value=3, step=1, required=True),
        })
    nuevos = None
    if st.button("Aplicar cambios"):
        nuevos = estado.sectores.copy()
        nuevos[["demanda_kg", "frecuencia"]] = editada[["demanda_kg", "frecuencia"]].astype(
            int).values
    if st.button("Restaurar datos originales"):
        nuevos = sectores_base.copy()
    if nuevos is not None:
        estado.sectores = nuevos
        estado.version_sectores += 1
        estado.planes.clear()
        estado.semanas.clear()
        st.rerun()
    with st.expander("Cargar sectores desde un CSV"):
        st.caption("Columnas: sector (opcional), lat, lon, demanda_kg y frecuencia (1 a 3). "
                   "Sirve coma o punto y coma como separador, y coma decimal. Cada punto se "
                   f"ubica en el nodo más cercano de la red vial de Chillán. Máximo "
                   f"{datos.MAX_SECTORES_CSV} sectores.")
        st.download_button("Descargar plantilla (con los sectores actuales)",
                           estado.sectores.drop(columns="nodo").to_csv(index=False),
                           "sectores.csv", "text/csv")
        archivo = st.file_uploader("Archivo CSV", type="csv",
                                   key=f"csv_sectores_{estado.version_sectores}")
        if archivo is not None:
            try:
                del_csv, avisos = datos.leer_sectores_csv(archivo.getvalue(), G)
            except ValueError as error:
                st.error(str(error))
            else:
                for aviso in avisos:
                    st.warning(aviso)
                st.caption(f"{len(del_csv)} sectores leídos.")
                st.dataframe(del_csv.drop(columns="nodo"), hide_index=True)
                if st.button("Usar estos sectores"):
                    estado.sectores = del_csv
                    estado.version_sectores += 1
                    estado.planes.clear()
                    estado.semanas.clear()
                    st.rerun()
    st.caption("Calendario resultante")
    vista = pd.DataFrame({"Sector": tabla_sectores["sector"]})
    for d in config.DIAS_SEMANA:
        vista[d] = ["Visita" if d in dias else "" for dias in tabla_sectores["dias"]]
    st.dataframe(vista, hide_index=True)

with tab_experimentos:
    st.caption("Resultados guardados en la carpeta resultados/. Se regeneran con "
               "python scripts/experimentos.py.")
    secciones = [
        ("Escenario del lunes", "lunes_resumen.csv", "lunes_convergencia.png"),
        ("Semana completa", "semana_totales.csv", "semana.png"),
        ("Cruce y mutación", "operadores_resumen.csv", "operadores.png"),
        ("Población y mutación", "parametros_resumen.csv", "parametros.png"),
        ("Aporte de cada componente", "componentes_resumen.csv", None),
        ("Escalado con más sectores", "escalado_resumen.csv", "escalado.png"),
        ("Instancias con óptimo conocido", "cvrplib_resumen.csv", "cvrplib.png"),
        ("Óptimo exacto por día", "optimos.csv", None),
    ]
    for titulo, csv, figura in secciones:
        ruta = config.RESULTADOS / csv
        if ruta.is_file():
            st.subheader(titulo)
            st.dataframe(pd.read_csv(ruta).round(2), hide_index=True)
            if figura and (config.RESULTADOS / figura).is_file():
                st.image(str(config.RESULTADOS / figura))
