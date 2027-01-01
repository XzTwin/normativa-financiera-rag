from types import SimpleNamespace

import numpy as np
import pytest

from normativa_financiera_rag.buscador import huella

pytest.importorskip("azure.search.documents", reason="solo hace falta para publicar en Azure")
from normativa_financiera_rag.buscador_azure import BuscadorAzure  # noqa: E402


class ServicioDeMentira:
    """Guarda lo que se sube y contesta las búsquedas con el orden que se le diga."""

    def __init__(self, *indices: str):
        self.nombres = list(indices)
        self.documentos = []
        self.pedidos = []
        self.orden = []

    def conectar(self, nombre):
        return SimpleNamespace(
            list_index_names=lambda: list(self.nombres),
            delete_index=self.nombres.remove,
            create_index=lambda indice: self.nombres.append(indice.name),
        ), SimpleNamespace(
            upload_documents=self.documentos.extend,
            get_document_count=lambda: len(self.documentos),
            search=self._buscar,
        )

    def _buscar(self, **pedido):
        self.pedidos.append(pedido)
        return [
            {"id": self.documentos[i]["id"], "@search.score": 1 / puesto}
            for puesto, i in enumerate(self.orden, start=1)
        ]


def crear(articulos, servicio, ejemplos=None):
    return BuscadorAzure(articulos, np.eye(3, dtype=np.float32), ejemplos or {}, servicio.conectar)


def test_busca_en_azure_y_arma_los_articulos_igual(articulos):
    servicio = ServicioDeMentira()
    buscador = crear(articulos, servicio)
    buscador.subir()
    servicio.orden = [2, 0]
    encontrados = buscador.buscar("¿me cobran?", vector=np.array([0, 0, 1], dtype=np.float32))
    assert [e.articulo for e in encontrados] == [articulos[2], articulos[0]]
    (pedido,) = servicio.pedidos
    assert pedido["search_text"] == "¿me cobran?"
    assert pedido["vector_queries"][0].vector == [0.0, 0.0, 1.0]


def test_sube_los_trozos_una_sola_vez_y_borra_el_indice_anterior(articulos):
    servicio = ServicioDeMentira("normas-viejo", "de-otro-proyecto")
    ejemplos = {huella(articulos[0].texto): "¿Me conviene amortizar?"}
    buscador = crear(articulos, servicio, ejemplos)
    buscador.subir()
    buscador.subir()
    assert servicio.nombres == ["de-otro-proyecto", buscador.nombre]
    assert len(servicio.documentos) == 3
    assert "¿Me conviene amortizar?" in servicio.documentos[0]["texto"]
    assert crear(articulos, servicio).nombre != buscador.nombre
