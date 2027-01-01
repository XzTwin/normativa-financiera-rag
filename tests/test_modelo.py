from types import SimpleNamespace

import numpy as np
import pytest

from normativa_financiera_rag.ajustes import Ajustes
from normativa_financiera_rag.buscador import trocear
from normativa_financiera_rag.modelo import Modelo


@pytest.fixture
def modelo(tmp_path):
    return Modelo(Ajustes(_env_file=None, api_key="x", datos=tmp_path))


def servicio(modelo, pedidos, mezcla=False):
    """Reemplaza el servicio de embeddings. Con mezcla=True devuelve un vector para todos."""

    def create(model, input, encoding_format):
        pedidos.append(list(input))
        textos = input[:1] if mezcla else input
        datos = [SimpleNamespace(embedding=[float(len(t)), 1.0]) for t in textos]
        return SimpleNamespace(data=datos)

    modelo.cliente_embeddings = SimpleNamespace(embeddings=SimpleNamespace(create=create))


def test_guarda_los_vectores_y_no_los_vuelve_a_pedir(modelo, articulos):
    pedidos = []
    servicio(modelo, pedidos)
    trozos = trocear(articulos)
    assert modelo.cargar_vectores(articulos, trozos) is None

    creados = modelo.crear_vectores(articulos, trozos, lambda _: None)
    assert len(pedidos) == 1
    np.testing.assert_allclose(np.linalg.norm(creados, axis=1), 1, rtol=1e-6)

    modelo.crear_vectores(articulos, trozos, lambda _: None)
    assert len(pedidos) == 1
    np.testing.assert_array_equal(modelo.cargar_vectores(articulos, trozos), creados)


def test_si_el_servicio_mezcla_los_textos_va_de_uno_en_uno(modelo, articulos):
    pedidos = []
    servicio(modelo, pedidos, mezcla=True)
    creados = modelo.crear_vectores(articulos, trocear(articulos), lambda _: None)
    assert len(creados) == 3
    assert [len(p) for p in pedidos] == [3, 1, 1, 1]


def test_la_consulta_va_con_el_formato_del_modelo(modelo):
    pedidos = []
    servicio(modelo, pedidos)
    modelo.vector_de_consulta("¿Puedo pagar antes?")
    assert pedidos == [["task: question answering | query: ¿Puedo pagar antes?"]]
