"""La misma búsqueda, pero hecha por Azure AI Search.

Sirve para comparar. Con 420 trozos alcanza la búsqueda propia, que no cuesta nada y contesta desde
la memoria. Con miles de documentos, o con varios servidores a la vez, convendría esta. `rag
evaluar` mide las dos con las mismas preguntas.
"""

import time
from collections.abc import Callable, Mapping, Sequence

import numpy as np

from normativa_financiera_rag.buscador import CANDIDATOS, PESO_PALABRAS, Buscador, huella
from normativa_financiera_rag.corpus import Articulo

ESPANOL = "es.microsoft"  # reconoce que "cobraron" y "cobro" son la misma palabra
INTENTOS = 30


class BuscadorAzure(Buscador):
    """Cambia solo quién pone los puntajes. Qué se lee de cada artículo se decide igual."""

    def __init__(
        self,
        articulos: Sequence[Articulo],
        vectores: np.ndarray,
        ejemplos: Mapping[str, str],
        conectar: Callable[[str], tuple],
    ):
        super().__init__(articulos, vectores, ejemplos)
        claves = [
            huella(f"{articulos[t.articulo].id} {t.orden} {t.para_buscar}")[:32]
            for t in self.trozos
        ]
        self.posicion = {clave: i for i, clave in enumerate(claves)}
        # El nombre sale del contenido: si cambia una norma, es otro índice.
        self.nombre = f"normas-{huella(''.join(claves))[:12]}-{vectores.shape[1]}"
        self.indices, self.cliente = conectar(self.nombre)

    def puntuar(self, consulta: str, vector: np.ndarray | None) -> dict[int, float]:
        from azure.search.documents.models import VectorizedQuery

        significado = VectorizedQuery(
            vector=vector.tolist(),
            k_nearest_neighbors=CANDIDATOS,
            fields="vector",
            weight=1 / PESO_PALABRAS,
        )
        encontrados = self.cliente.search(
            search_text=consulta, vector_queries=[significado], select=["id"], top=CANDIDATOS
        )
        return {self.posicion[e["id"]]: e["@search.score"] for e in encontrados}

    def subir(self) -> None:
        """Crea el índice de este corpus con todos los trozos y borra los anteriores."""
        nombres = list(self.indices.list_index_names())
        if self.nombre in nombres:
            return
        for viejo in nombres:
            if viejo.startswith("normas-"):
                self.indices.delete_index(viejo)
        self.indices.create_index(_indice(self.nombre, self.vectores.shape[1]))
        documentos = [
            {
                "id": clave,
                "titulo": self.articulos[self.trozos[i].articulo].titulo,
                "texto": self.trozos[i].para_buscar,
                "vector": self.vectores[i].tolist(),
            }
            for clave, i in self.posicion.items()
        ]
        for inicio in range(0, len(documentos), 100):
            self.cliente.upload_documents(documentos[inicio : inicio + 100])
        # Los documentos tardan unos segundos en aparecer en las búsquedas.
        for _ in range(INTENTOS):
            if self.cliente.get_document_count() == len(documentos):
                return
            time.sleep(1)
        raise TimeoutError("Azure AI Search no terminó de guardar los documentos.")


def conexion(direccion: str) -> Callable[[str], tuple]:
    """Entra con la identidad de Azure, sin clave. Devuelve cómo conectarse a un índice."""
    from azure.identity import DefaultAzureCredential
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient

    identidad = DefaultAzureCredential()
    return lambda nombre: (
        SearchIndexClient(direccion, identidad),
        SearchClient(direccion, nombre, identidad),
    )


def _indice(nombre: str, dimensiones: int):
    from azure.search.documents.indexes import models

    return models.SearchIndex(
        name=nombre,
        fields=[
            models.SimpleField(name="id", type="Edm.String", key=True),
            models.SearchableField(name="titulo", analyzer_name=ESPANOL),
            models.SearchableField(name="texto", analyzer_name=ESPANOL),
            models.SearchField(
                name="vector",
                type="Collection(Edm.Single)",
                searchable=True,
                hidden=True,
                vector_search_dimensions=dimensiones,
                vector_search_profile_name="exacto",
            ),
        ],
        # Son pocos trozos: se comparan todos, sin el atajo aproximado que hace falta con millones.
        vector_search=models.VectorSearch(
            algorithms=[models.ExhaustiveKnnAlgorithmConfiguration(name="exacto")],
            profiles=[
                models.VectorSearchProfile(name="exacto", algorithm_configuration_name="exacto")
            ],
        ),
    )
