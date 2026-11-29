# Datos

| Archivo | Contenido | Fuente y licencia |
| --- | --- | --- |
| `chillan_drive.graphml` | Red vial para vehículos en un radio de 5,5 km del centro de Chillán (7.626 nodos, 19.169 aristas), mayor componente fuertemente conexa, con velocidades y tiempos estimados por arista. | © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), licencia [ODbL 1.0](https://opendatacommons.org/licenses/odbl/). Descargada con OSMnx. |
| `instancias/*.vrp` | Set A de Augerat et al. (1995), instancias CVRP de prueba. | Distribuidas por [NEO, Universidad de Málaga](https://neo.lcc.uma.es/vrp/vrp-instances/capacitated-vrp-instances/). Algunos encabezados indican un "Best value" antiguo; los óptimos usados en los experimentos están en `scripts/experimentos.py`. |

Los **sectores no son un archivo**: se generan con semilla 42 en `rutas/datos.py`, por lo que son idénticos en cualquier computador.

Si borras `chillan_drive.graphml`, el programa lo descarga de nuevo. Como OpenStreetMap cambia con el tiempo, las métricas podrían variar respecto de las publicadas.
