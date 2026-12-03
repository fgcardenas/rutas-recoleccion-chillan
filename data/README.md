# Datos

| Archivo | Contenido | Fuente y licencia |
| --- | --- | --- |
| `chillan_drive.graphml` | Red vial para vehículos en un radio de 5,5 km del centro de Chillán (7.626 nodos, 19.169 aristas), mayor componente fuertemente conexa, con velocidades y tiempos estimados por arista. | © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), licencia [ODbL 1.0](https://opendatacommons.org/licenses/odbl/). Descargada con OSMnx. |
| `sectores.csv` | Los 120 puntos de recolección del proyecto (sector, nodo de la red, latitud, longitud, demanda por visita y visitas por semana). Son **sintéticos**: se sortearon una sola vez con la semilla 42 (`python -m rutas.datos`) y se guardan para que todos los computadores usen exactamente los mismos. | Generados por el proyecto. |
| `instancias/*.vrp` | Cuatro instancias del set A de Augerat et al. (1995), de prueba (A-n32-k5, A-n45-k6, A-n60-k9 y A-n80-k10), las que usa el experimento de validación. | Distribuidas por [NEO, Universidad de Málaga](https://neo.lcc.uma.es/vrp/vrp-instances/capacitated-vrp-instances/). Algunos encabezados indican un "Best value" antiguo; los óptimos usados en los experimentos están en `scripts/experimentos.py`. |

## Cómo se generaron los sectores sintéticos

El código está en `rutas/datos.py` y los parámetros en `rutas/config.py`.

1. **Ubicación.** Se sortean puntos al azar, repartidos de forma uniforme en un círculo de 3,5 km de radio alrededor del centro de Chillán. Cada punto se lleva al nodo más cercano de la red vial; se descartan los nodos repetidos y el del depósito.
2. **Demanda por visita.** Distribución lognormal con mediana de 900 kg (sigma 0,45), redondeada a la decena y acotada entre 300 y 2.500 kg.
3. **Visitas por semana.** 1, 2 o 3, con probabilidades 0,3, 0,4 y 0,3.
4. **Semilla.** 42. Los sectores 1 a 25 salen de un primer sorteo y los sectores 26 a 120 de un segundo sorteo con un generador propio (semillas 42 y 1), de modo que ampliar la cantidad no cambia los anteriores.

Son supuestos del proyecto: no se calibraron con datos municipales reales.

El depósito es ficticio (coordenadas en `rutas/config.py`).

Si borras `chillan_drive.graphml`, el programa lo descarga de nuevo. Como OpenStreetMap cambia con el tiempo, las métricas podrían variar respecto de las publicadas.
