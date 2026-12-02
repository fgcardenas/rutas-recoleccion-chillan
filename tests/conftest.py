import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rutas import config  # noqa: E402
from rutas.problema import Problema  # noqa: E402


def problema_aleatorio(n=7, K=3, Q=100, semilla=0):
    """CVRP pequeño y asimétrico, con consumo dependiente de la carga."""
    rng = np.random.default_rng(semilla)
    xy = rng.uniform(0, 10, (n + 1, 2))
    D = np.sqrt(((xy[:, None] - xy[None]) ** 2).sum(-1)) * rng.uniform(1.0, 1.3, (n + 1, n + 1))
    np.fill_diagonal(D, 0)
    dem = np.r_[0, rng.integers(10, 40, n)]
    return Problema(
        D,
        D / 30,
        dem,
        Q,
        K,
        pesos=config.PESOS,
        c0=config.C0,
        alpha=config.ALPHA,
        t_serv=config.T_SERVICIO_H,
    )


@pytest.fixture
def pequeno():
    return problema_aleatorio()


@pytest.fixture(scope="session")
def chillan():
    from rutas import datos, grafo

    G = grafo.cargar_grafo()
    sectores, deposito = datos.cargar_sectores(G)
    return G, sectores, deposito


@pytest.fixture(scope="session")
def chillan_pequeno(chillan):
    """Los primeros 60 sectores: unos 20 por día, para pruebas que no necesitan los 120."""
    G, sectores, deposito = chillan
    return G, sectores.head(60), deposito
