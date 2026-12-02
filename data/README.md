# Datos

| Archivo | Contenido | Fuente y licencia |
| --- | --- | --- |
| `chillan_drive.graphml` | Red vial para vehículos en un radio de 5,5 km del centro de Chillán (7.626 nodos, 19.169 aristas), mayor componente fuertemente conexa, con velocidades y tiempos estimados por arista. | © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), licencia [ODbL 1.0](https://opendatacommons.org/licenses/odbl/). Descargada con OSMnx. |
| `sectores.csv` | Los 120 puntos de recolección del proyecto (sector, nodo de la red, latitud, longitud, demanda por visita y visitas por semana). Son **sintéticos**: se sortearon una sola vez con la semilla 42 (`python -m rutas.datos`) y se guardan para que todos los computadores usen exactamente los mismos. | Generados por el proyecto. |
| `instancias/*.vrp` | Cuatro instancias del set A de Augerat et al. (1995), de prueba (A-n32-k5, A-n45-k6, A-n60-k9 y A-n80-k10), las que usa el experimento de validación. | Distribuidas por [NEO, Universidad de Málaga](https://neo.lcc.uma.es/vrp/vrp-instances/capacitated-vrp-instances/). Algunos encabezados indican un "Best value" antiguo; los óptimos usados en los experimentos están en `scripts/experimentos.py`. |

El depósito es ficticio (coordenadas en `rutas/config.py`).

Si borras `chillan_drive.graphml`, el programa lo descarga de nuevo. Como OpenStreetMap cambia con el tiempo, las métricas podrían variar respecto de las publicadas.
