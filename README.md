# Optimización de rutas de recolección de residuos en Chillán

[![Pruebas](https://github.com/fgcardenas/rutas-recoleccion-chillan/actions/workflows/pruebas.yml/badge.svg)](https://github.com/fgcardenas/rutas-recoleccion-chillan/actions/workflows/pruebas.yml)

Proyecto semestral de Inteligencia Artificial 2026-2, Ingeniería Civil en Informática, Universidad del Bío-Bío.

**Integrantes:** Fares Cárdenas Acuña, Felipe Fuentes Cáceres, Alejandro Jara Contreras y Fabián Sepúlveda De La Fuente.
**Docente:** Danelys Brito González.

El programa decide qué camión visita cada uno de los **120 puntos de recolección** de Chillán y en qué orden, para recorrer menos y gastar menos combustible sin exceder la capacidad de los camiones. Es un problema de ruteo de vehículos con capacidad (CVRP) resuelto con un **algoritmo genético** sobre la **red vial real** de Chillán, y se compara con dos métodos de referencia: vecino más cercano y OR-Tools.

Todo el código está en Python. La interfaz es una aplicación web local (Streamlit) y también hay una línea de comandos.

![Mapa de rutas en la interfaz](docs/img/interfaz_mapa.png)

## Contenido

1. [Instalación](#instalación)
2. [Uso](#uso)
3. [Reproducibilidad](#reproducibilidad-qué-verán-la-profesora-y-los-ayudantes)
4. [Qué incluye](#qué-incluye)
5. [Resultados](#resultados)
6. [Limitaciones](#limitaciones)
7. [Estructura del proyecto](#estructura-del-proyecto)
8. [Datos, licencias y referencias](#datos-licencias-y-referencias)

## Instalación

Necesitas **Python 3.11 o superior** (probado con 3.11, 3.12, 3.13 y 3.14) y Git. La red vial y los 120 sectores ya vienen incluidos en el repositorio: para calcular rutas no hay que descargar nada ni tener internet (solo el mapa de fondo de OpenStreetMap la necesita para dibujarse).

### Linux y macOS

```bash
git clone https://github.com/fgcardenas/rutas-recoleccion-chillan.git
cd rutas-recoleccion-chillan
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone https://github.com/fgcardenas/rutas-recoleccion-chillan.git
cd rutas-recoleccion-chillan
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Google Colab, sin instalar nada

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/fgcardenas/rutas-recoleccion-chillan/blob/main/notebooks/colab.ipynb)

Para obtener exactamente las mismas versiones de las librerías usadas en los resultados (Python 3.13), instala `requirements-lock.txt` en lugar de `requirements.txt`.

## Uso

### Interfaz gráfica

```bash
streamlit run app.py
```

Se abre en `http://localhost:8501`. En el panel **Planificación** se eligen la cantidad de sectores, el día, los días de recolección, la cantidad de camiones, la capacidad, el precio del combustible, los métodos y los parámetros del algoritmo genético, y se pulsa **Generar rutas**. Mientras calcula, un indicador muestra qué método va y cuánto tardó cada uno. Un día con los tres métodos toma alrededor de **1 minuto** (el algoritmo genético, unos 45 s; OR-Tools, 3 s; el vecino más cercano es instantáneo) y la semana completa unos 5 a 6 minutos. Cada día generado queda guardado (hasta 21 planes): al cambiar de día se vuelve a mostrar sin calcular otra vez.

| Pestaña | Qué permite |
| --- | --- |
| Mapa | Ver las rutas sobre las calles, un método a la vez (cuadro superior derecho). Cada camión tiene su color; con más de 10 camiones los colores se repiten con otro tipo de línea. Los sectores que ese día no se visitan quedan en gris, así se ven los 120 puntos |
| Hoja de ruta | Ver el mapa con cada camión del color de su ruta, el resumen por camión (sectores, carga, ocupación, distancia, combustible, gasto y tiempo), el orden de visita con los kilómetros acumulados, y descargar CSV y mapa |
| Semana | Ver la carga por día, planificar los siete días, ver totales y revisar el mapa de cada día |
| Sectores | Cambiar demanda y frecuencia, ver el calendario resultante y cargar sectores propios desde un CSV |
| Estadísticas | **Combustible y gasto** (distancia, litros, gasto en pesos y ahorro frente a la ruta base, y gasto semanal y anual), **Comparación de métodos**, **Convergencia** del algoritmo genético y **Experimentos** (tablas y gráficos guardados) |

![Gasto en combustible en la pestaña Estadísticas](docs/img/interfaz_estadisticas.png)

![Comparación de métodos en la interfaz](docs/img/interfaz_comparacion.png)

![Hoja de ruta por camión en la interfaz](docs/img/interfaz_hoja.png)

#### Cantidad de sectores y de camiones

El proyecto trabaja con 120 sectores, que es también el máximo. En el panel se puede bajar la cantidad (mínimo 20): se usan los primeros del archivo `data/sectores.csv`, así la misma cantidad da siempre los mismos sectores. Con los 120 y el calendario de lunes a sábado, cada día tiene entre 37 y 39 sectores y unas 38 toneladas, que necesitan **al menos 5 camiones** de 9.000 kg; por defecto hay 10 disponibles. Se pueden usar de 3 a 40 camiones, y la interfaz avisa cuántos hacen falta como mínimo cuando la flota no alcanza. Si cambias la cantidad de sectores, de camiones o la capacidad, el mapa, las tablas y el resumen por camión se recalculan con los nuevos valores.

#### Días de recolección

La carga de la semana es fija (230,38 toneladas), así que **cuántos días se trabaja cambia la carga de cada día**; entre los días de una misma jornada casi no hay diferencia, porque el calendario los equilibra:

| Jornada | Sectores por día | Toneladas por día |
| --- | ---: | ---: |
| Lunes a viernes | 44 a 48 | unas 46 |
| Lunes a sábado (por defecto) | 37 a 39 | 38,3 a 38,6 |
| Lunes a domingo | 31 a 34 | unas 33 |

#### Algoritmo genético: cruce y mutación

Solo se puede elegir **cruce OX o PMX** y **mutación por intercambio o por inversión**. Por defecto: OX e inversión, población 20, hasta 200 generaciones y probabilidad de mutación 0,30. No hay límite de tiempo: el resultado solo depende de la semilla.

#### Pesos y consumo

El panel **Avanzado: fitness y consumo** permite cambiar los pesos del fitness (por km, por litro y por hora), el consumo con el camión vacío y el aumento de consumo a plena carga. Muestra la fórmula resultante y avisa que, con valores distintos de los del proyecto (1, 2 y 5; 0,45 y 0,30), los resultados no son comparables con los de este README.

#### Sectores propios desde un CSV

En la pestaña **Sectores**, la sección *Cargar sectores desde un CSV* reemplaza los sectores del proyecto por los de un archivo:

* Columnas: `sector` (opcional), `lat`, `lon`, `demanda_kg` y `frecuencia` (1 a 3). Sirve la coma o el punto y coma como separador, y la coma decimal.
* Máximo 120 sectores y 1 MB. Cada punto se ubica en el nodo más cercano de la red vial y debe quedar a menos de 1.500 m de ella.
* Los datos inválidos se rechazan indicando la fila y el motivo (por ejemplo, *«frecuencia» vale 4 y debe estar entre 1 y 3*). Los nombres solo admiten letras, números y puntuación simple, y no pueden empezar por `=`, `+`, `-` ni `@`.
* La plantilla descargable contiene los sectores actuales.

### Línea de comandos

```bash
python -m rutas dia Martes                      # un día, con los tres métodos
python -m rutas dia Lunes --camiones 12 --metodos ag ortools
python -m rutas semana                          # la semana completa
python -m rutas semana --dias-laborales Lunes Martes Miércoles Jueves Viernes
python -m rutas dia --help
```

Las tablas, hojas de ruta y mapas quedan en la carpeta `salidas/`.

### Experimentos y pruebas

```bash
python scripts/experimentos.py --rapido    # comprueba que todo funcione (no pisa resultados/)
python scripts/experimentos.py             # regenera resultados/ (unos 35 minutos en 4 núcleos)
python scripts/experimentos.py lunes semana

python -m pip install -r requirements-dev.txt
python -m ruff check .    # estilo y errores lógicos; la CI también lo ejecuta
python -m pytest
```

## Reproducibilidad: qué verán la profesora y los ayudantes

Para que lo que aparece en este computador sea lo mismo que ven ellos:

* **Los datos son un archivo, no un sorteo.** Los 120 sectores (ubicación, demanda y visitas por semana) están en `data/sectores.csv` y la red vial de OpenStreetMap en `data/chillan_drive.graphml`, ambos dentro del repositorio. El depósito está en `rutas/config.py`. Pruebas automáticas verifican estas cifras (120 sectores, 123.800 kg por visita, 7.626 nodos).
* **El algoritmo genético depende solo de la semilla, no del tiempo.** Se detiene por generaciones. Con la misma semilla (0 por defecto) da la misma solución en cualquier computador, también dentro de la interfaz: usa su propio generador aleatorio, que ningún otro hilo puede alterar, y una prueba lo comprueba.
* **OR-Tools se detiene por cantidad de soluciones (300), no por segundos**, así no depende de la velocidad del computador. El tope de tiempo es solo de seguridad.
* **El vecino más cercano no tiene azar.**
* Lo único que cambia de un computador a otro son los **segundos de ejecución**.
* `requirements-lock.txt` fija las versiones exactas de las librerías usadas para los resultados.

Una comprobación rápida: con los valores por defecto, el **lunes tiene 39 sectores y 38.280 kg**. El vecino más cercano recorre **97,31 km** con 5 camiones y fitness 236,63, y el algoritmo genético con semilla 0 llega a fitness **193,91** y 79,52 km.

## Qué incluye

### Métodos

| Método | Descripción |
| --- | --- |
| **Algoritmo genético** | Nuestro algoritmo: permutación de sectores decodificada con Split, cruce OX o PMX, mutación por intercambio o inversión, selección por torneo, **búsqueda local** sobre cada hijo y control de diversidad (DEAP). Minimiza el fitness ponderado |
| Vecino más cercano | Referencia simple: cada camión va al sector pendiente más próximo que le cabe |
| OR-Tools | Referencia de un solver profesional: Guided Local Search minimizando la distancia |

Los tres usan las mismas matrices de distancia y tiempo y se evalúan con la misma función:

```
fitness = 1 × km + 2 × litros + 5 × horas + penalizaciones
litros  = km × 0,45 × (1 + 0,30 × carga / capacidad)
```

La explicación completa del algoritmo está en [docs/como_funciona.md](docs/como_funciona.md).

### Gasto en combustible

El gasto es litros × precio por litro. El precio por defecto (1.000 pesos por litro) es un **supuesto** que se cambia en el panel lateral; no modifica las rutas, solo el gasto en pesos que se muestra en *Estadísticas*.

### Calendario semanal

Cada sector se visita 1, 2 o 3 veces por semana. El calendario reparte las visitas entre los días de recolección que se elijan (lunes a sábado por defecto; de 3 a 7 días), con visitas espaciadas y carga diaria pareja.

## Resultados

Medidos el 1 de diciembre de 2026 en un Intel Core i3-1125G4 (4 núcleos), Python 3.13. En las tablas, **menor es mejor**. Las versiones y condiciones están en [resultados/entorno.json](resultados/entorno.json). Como ningún método se detiene por tiempo, estas cifras no dependen del computador (solo cambian los segundos).

### Lunes: 39 sectores y 10 camiones disponibles (5 semillas)

| Método | Fitness | Distancia (km) | Combustible (L) | Gasto ($) | Camiones |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Algoritmo genético** | **193,91 ± 0,00** | **79,52** | **40,12** | **40.123** | 5 |
| OR-Tools | 199,19 | 82,09 | 41,33 | 41.332 | 5 |
| Vecino más cercano | 236,63 | 97,31 | 51,70 | 51.703 | 5 |

* El algoritmo genético llegó al **mismo valor en las 5 semillas** y fue mejor que OR-Tools en las 5 (Wilcoxon, p = 0,031, el mínimo posible con 5 semillas).
* Frente a OR-Tools reduce **2,7 % el fitness**, 3,1 % la distancia y 2,9 % el combustible. Frente al vecino más cercano, **18,1 % el fitness**, 18,3 % la distancia y **22,4 % el combustible**.
* Tarda 45 s de media; OR-Tools, 3 s.

![Lunes: convergencia y gasto](resultados/lunes_convergencia.png)

### Semana completa (lunes a sábado, 3 semillas)

| Método | Fitness semanal | Distancia (km) | Combustible (L) | Gasto semanal ($) | Gasto anual estimado ($) |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Algoritmo genético** | **1.129,7** | **461,3** | **234,1** | **234.053** | **12.170.764** |
| OR-Tools | 1.151,1 | 469,6 | 240,3 | 240.260 | 12.493.538 |
| Vecino más cercano | 1.414,9 | 589,5 | 306,2 | 306.185 | 15.921.607 |

El gasto anual supone 52 semanas iguales a esta y el litro a 1.000 pesos. El algoritmo genético obtiene mejor fitness que OR-Tools en los 6 días (el martes prácticamente empata: 180,77 frente a 180,82, con 0,06 km menos para OR-Tools). Detalle por día en [resultados/semana_por_dia.csv](resultados/semana_por_dia.csv).

![Semana](resultados/semana.png)

### Jornadas de 5, 6 y 7 días (calendario balanceado, algoritmo genético)

| Jornada | Distancia semanal (km) | Combustible (L) | Gasto semanal ($) | Fitness | Máximo de camiones en un día | Día más cargado (kg) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lunes a viernes | 432,2 | 219,6 | 219.603 | 1.068,6 | 6 | 46.140 |
| Lunes a sábado | 461,3 | 234,1 | 234.053 | 1.129,7 | 5 | 38.580 |
| Lunes a domingo | 472,5 | 240,8 | 240.848 | 1.155,5 | 4 | 33.110 |

Concentrar la semana en menos días ahorra kilómetros y combustible, pero exige más camiones cada día (6 contra 4). Repartirla en más días baja la carga diaria. En las tres jornadas el algoritmo genético gasta menos que OR-Tools y el vecino más cercano ([resultados/variantes_resumen.csv](resultados/variantes_resumen.csv)).

### Escalado: más sectores en Chillán (3 semillas, fitness del lunes)

| Sectores | Sectores ese lunes | **Algoritmo genético** | OR-Tools | OR-Tools con 6 veces más búsqueda | Vecino más cercano |
| --- | ---: | ---: | ---: | ---: | ---: |
| 25 | 9 | **48,19** | **48,19** | **48,19** | 66,18 |
| 50 | 15 | **95,77** | 96,18 | 96,18 | 106,54 |
| 100 | 33 | **160,64** | 164,07 | 164,07 | 200,13 |
| 120 | 39 | **193,91** | 199,19 | 194,90 | 236,63 |

La ventaja del algoritmo genético crece con el tamaño: 0 % con 25 sectores, 0,4 % con 50, 2,1 % con 100 y 2,7 % con 120. Cuando OR-Tools dispone de seis veces más búsqueda (1.800 soluciones), la diferencia con 120 sectores baja a **0,5 %**: la ventaja es real pero pequeña. A cambio, el algoritmo genético tarda más (43 s contra 3 s con 120 sectores).

![Escalado](resultados/escalado.png)

### Validación con el óptimo demostrado (25 sectores, un día a la vez)

El método exacto calcula el óptimo demostrado de un día pequeño (8 o 9 sectores). Con los 25 primeros sectores repartidos de lunes a sábado:

* El **algoritmo genético alcanzó el óptimo demostrado en los 6 días y en las 3 semillas de cada uno**.
* OR-Tools queda en el óptimo en 3 días y a menos de 0,3 % en el resto; el vecino más cercano queda entre 3 % y 37 % por encima.

Un día completo de 39 sectores no cabe en el método exacto (ver [docs/como_funciona.md](docs/como_funciona.md)); detalle en [resultados/optimos.csv](resultados/optimos.csv).

### Instancias clásicas con óptimo conocido (solo distancia, brecha media)

| Instancia | Óptimo | **Algoritmo genético** | OR-Tools | OR-Tools con 6 veces más búsqueda |
| --- | ---: | ---: | ---: | ---: |
| A-n32-k5 | 784 | **0,00 %** | 1,53 % | **0,00 %** |
| A-n45-k6 | 944 | **0,18 %** (mejor 0,00 %) | 10,70 % | 4,87 % |
| A-n60-k9 | 1354 | **0,00 %** | 4,06 % | 1,33 % |
| A-n80-k10 | 1763 | **0,47 %** (mejor 0,00 %) | 3,91 % | 1,93 % |

El algoritmo genético queda a menos de 0,5 % del óptimo conocido y alcanza el óptimo en al menos una semilla de cada instancia. El vecino más cercano queda 33 % a 46 % por encima (y en A-n45-k6 no encuentra una solución factible). Los tiempos del algoritmo genético van de 16 s a 138 s.

![Instancias clásicas](resultados/cvrplib.png)

### Efecto de los operadores (lunes de 100 sectores, 5 semillas)

| Configuración | Fitness |
| --- | ---: |
| OX + inversión | **160,64 ± 0,00** |
| PMX + intercambio | 160,73 ± 0,22 |
| PMX + inversión | 160,99 ± 0,49 |
| OX + intercambio | 161,17 ± 0,49 |

Las cuatro combinaciones de cruce y mutación quedan a menos de 0,4 % entre sí, y todas encuentran el mejor valor (160,64) en al menos una semilla. Con la búsqueda local, el operador casi no cambia la calidad del resultado. OX + inversión es la única que llegó al mismo valor en las 5 semillas, y por eso es el valor por defecto.

### Efecto de la población y la mutación (lunes, 5 semillas)

| Escenario | Parámetro | Valor | Fitness | Tiempo (s) |
| --- | --- | ---: | ---: | ---: |
| 50 sectores (15 el lunes) | Población | 5, 10, 20 y 40 | 95,77 ± 0,00 en los cuatro | 2,1 · 3,9 · 8,7 · 17,7 |
| 50 sectores (15 el lunes) | Mutación | 0,0 a 1,0 (cinco valores) | 95,77 ± 0,00 en los cinco | 7,8 a 9,9 |
| 120 sectores (39 el lunes) | Población | 5 | 194,65 ± 0,42 | 8,7 |
| 120 sectores (39 el lunes) | Población | 10 | 194,50 ± 0,53 | 18,5 |
| 120 sectores (39 el lunes) | Población | **20 (por defecto)** | **193,91 ± 0,00** | 54,0 |
| 120 sectores (39 el lunes) | Población | 40 | 193,91 ± 0,00 | 81,8 |
| 120 sectores (39 el lunes) | Mutación | 0,0 | 194,11 ± 0,44 | 31,4 |
| 120 sectores (39 el lunes) | Mutación | 0,1 / 0,3 (por defecto) / 0,6 / 1,0 | **193,91 ± 0,00** en los cuatro | 41 a 48 |

* **Con 50 sectores ningún valor cambia el resultado.** El problema es lo bastante chico para que todos lleguen a la misma solución.
* **Con 120 sectores sí aparece un efecto, pero pequeño:** una población de 5 o 10, o ninguna mutación, empeora el fitness medio entre 0,1 % y 0,4 % y hace que el resultado varíe entre semillas. Con población de 20 o más y mutación desde 0,1 todas las semillas llegan a 193,91.
* **El mejor valor encontrado (193,91) es el mismo en todas las configuraciones:** lo que cambia es cuántas semillas lo alcanzan, no el mejor resultado posible.
* **El efecto grande es sobre el tiempo:** crece con la población (de 8,7 s con 5 individuos a 81,8 s con 40). La probabilidad de mutación casi no cambia el tiempo.
* **Todas las configuraciones con 120 sectores siguen siendo mejores que OR-Tools** (fitness 199,19), incluso con población 5.

![Efecto de la población y la mutación](resultados/parametros.png)

### ¿De dónde viene la mejora? (3 semillas, fitness del lunes)

| Variante | 50 sectores | 100 sectores |
| --- | ---: | ---: |
| Sin búsqueda local | 97,33 ± 1,96 | 178,49 ± 8,87 |
| **Algoritmo genético completo** | **95,77 ± 0,00** | **160,64 ± 0,00** |

La búsqueda local aporta la mejora: sin ella el resultado es peor (11 % con 100 sectores) y varía entre semillas, pero también es unas 12 veces más rápido (3 s contra 34 s con 100 sectores).

## Limitaciones

* **Datos simulados.** Sectores, demandas, frecuencias y depósito son sintéticos. Los resultados no son un plan operativo municipal.
* **Supuestos sin calibrar.** El modelo de combustible (0,45 L/km), el precio del litro y los pesos 1, 2 y 5 no están justificados con mediciones. Como el combustible depende de la distancia, esta pesa más de una vez. En la interfaz se pueden cambiar.
* **La ventaja sobre OR-Tools es pequeña.** Es de 2,7 % con 120 sectores y baja a 0,5 % si OR-Tools busca seis veces más. Con 25 o 50 sectores empatan. El algoritmo genético tarda unas 15 veces más.
* **OR-Tools con una sola configuración** (`PATH_CHEAPEST_ARC` y `GUIDED_LOCAL_SEARCH`). Otras estrategias podrían rendir mejor. Tampoco modela el consumo que depende de la carga.
* **Pocas semillas** en los barridos (5 en la comparación del lunes, en cruce y mutación y en población y mutación; 3 en los demás) y un solo conjunto de sectores sintéticos. En varias pruebas las semillas llegaron al mismo valor, lo que indica que el algoritmo converge, pero no que sea el óptimo.
* **El método exacto** solo sirve para días pequeños: depende de cuántos grupos de sectores caben en un camión (ver [docs/como_funciona.md](docs/como_funciona.md)).
* El modelo no controla la duración de la jornada ni equilibra la carga entre cuadrillas.

## Estructura del proyecto

```
app.py                    Interfaz Streamlit: panel lateral, pestañas y flujo de la planificación
pyproject.toml            Configuración del linter (ruff)
rutas/
  config.py               Parámetros y supuestos
  grafo.py                Red vial y matrices de distancia y tiempo
  datos.py                Lectura de los 120 sectores, sorteo con semilla y carga desde CSV
  calendario.py           Calendario semanal
  problema.py             Problema y función de evaluación común
  split.py                Decodificador Split
  operadores_geneticos.py Operadores genéticos (DEAP) y generador aleatorio propio
  algoritmo_genetico.py   Algoritmo genético con búsqueda local
  busqueda_local.py       Movimientos de mejora
  baselines.py            Vecino más cercano y OR-Tools
  exacto.py               Óptimo exacto de días pequeños
  instancias.py           Instancias clásicas CVRPLIB
  planificador.py         Planificación diaria y semanal
  mapas.py                Mapas Folium (un color por camión)
  interfaz.py             Componentes de la interfaz: tarjetas, gráficos, tablas y hoja de ruta
  __main__.py             Línea de comandos
scripts/experimentos.py   Batería de experimentos
resultados/               Tablas, gráficos y detalle de cada corrida
tests/                    Pruebas automáticas
data/                     Red vial, los 120 sectores e instancias clásicas
notebooks/colab.ipynb     Cuaderno para ejecutar el proyecto en Google Colab
docs/                     Explicación del funcionamiento e imágenes
```

## Datos, licencias y referencias

La red vial proviene de [OpenStreetMap](https://www.openstreetmap.org/copyright), © colaboradores de OpenStreetMap, licencia ODbL. Más detalle en [data/README.md](data/README.md).

* Augerat, P. et al. (1995). *Computational results with a branch and cut code for the capacitated vehicle routing problem*. Research Report 949-M, Université Joseph Fourier.
* Boeing, G. (2017). OSMnx: New methods for acquiring, constructing, analyzing, and visualizing complex street networks. *Computers, Environment and Urban Systems*, 65, 126-139.
* Dantzig, G. B. y Ramser, J. H. (1959). The truck dispatching problem. *Management Science*, 6(1), 80-91.
* Fortin, F.-A. et al. (2012). DEAP: Evolutionary algorithms made easy. *Journal of Machine Learning Research*, 13, 2171-2175.
* Google. [OR-Tools: Vehicle Routing](https://developers.google.com/optimization/routing).
* Held, M. y Karp, R. M. (1962). A dynamic programming approach to sequencing problems. *Journal of SIAM*, 10(1), 196-210.
* Prins, C. (2004). A simple and effective evolutionary algorithm for the vehicle routing problem. *Computers & Operations Research*, 31(12), 1985-2002.
* Vidal, T. et al. (2012). A hybrid genetic algorithm for multidepot and periodic vehicle routing problems. *Operations Research*, 60(3), 611-624.
