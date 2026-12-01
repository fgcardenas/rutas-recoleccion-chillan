"""Componentes de la interfaz Streamlit: tarjetas, gráficos, tablas y hoja de ruta.

Cada función dibuja una parte de la pantalla a partir de los resultados de un día. app.py las
usa; aquí no hay estado de sesión ni lectura de datos.
"""
import altair as alt  # ya viene instalado con Streamlit
import pandas as pd
import streamlit as st

from . import mapas
from . import planificador as pl


def numero(valor, decimales=0):
    """Formato chileno: punto para los miles y coma para los decimales (9.000 · 44,7)."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def corto(valor):
    """Número con coma decimal y sin ceros sobrantes: 2,0 se muestra 2 y 0,450 se muestra 0,45."""
    return numero(valor, 2).rstrip("0").rstrip(",") if valor % 1 else numero(valor)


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
        # Orden explícito (menor arriba): ``sort="x"`` no se respetaba en el gráfico por capas y
        # las barras salían en orden alfabético. Con ``labelOverlap`` desactivado y barras más
        # altas, se ven los nombres de todos los métodos (antes se ocultaba uno de cada dos).
        orden = tabla.sort_values(clave)["Método"].tolist()
        base = alt.Chart(tabla).encode(
            y=alt.Y("Método:N", sort=orden, title=None,
                    axis=alt.Axis(labelLimit=220, labelOverlap=False)),
            x=alt.X(f"{clave}:Q", title=titulo))
        barras = base.mark_bar().encode(
            color=alt.Color("Método:N", legend=None,
                            scale=alt.Scale(domain=list(colores), range=list(colores.values()))),
            tooltip=["Método:N", alt.Tooltip(f"{clave}:Q", title=titulo, format=".2f")])
        valores = base.mark_text(align="left", dx=3, color="#9a9a9a").encode(
            text=alt.Text(f"{clave}:Q", format=".1f"))
        columna.altair_chart((barras + valores).properties(height=34 * len(tabla) + 40),
                             width="stretch")


def formato_chileno(tabla):
    """Estilo de tabla con coma decimal y punto de miles (44,78 · 1.234), como los textos.

    Un ``Styler`` sin formato muestra seis decimales (44.780000), así que siempre hay que dárselo.
    """
    return tabla.style.format(precision=2, decimal=",", thousands=".", na_rep="")


def tabla_comparacion(resultados):
    """Tabla comparativa con el mejor valor de cada columna resaltado (menos es mejor)."""
    tabla = pl.filas_comparacion(resultados, completo=True).round(2)
    estilo = formato_chileno(tabla)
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
