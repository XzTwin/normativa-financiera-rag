"""Habla con el modelo de IA: redactar respuestas y convertir textos en vectores.

Usa el cliente de OpenAI porque Gemini, Azure OpenAI y los modelos locales aceptan el mismo
formato. Cambiar de servicio es cambiar el .env.
"""

import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from openai import OpenAI, OpenAIError, RateLimitError, omit

from normativa_financiera_rag.ajustes import Ajustes
from normativa_financiera_rag.buscador import Trozo, huella
from normativa_financiera_rag.corpus import Articulo

POR_PEDIDO = 20
ESPERA = 30  # segundos, cuando el servicio pide ir más lento
INTENTOS = 6


class Modelo:
    def __init__(self, ajustes: Ajustes):
        self.ajustes = ajustes
        clave = (
            _pase_de_azure()
            if ajustes.identidad_azure
            else ajustes.api_key.get_secret_value().strip()
        )
        self.cliente = OpenAI(
            api_key=clave,
            base_url=ajustes.base_url,
            timeout=ajustes.segundos_de_espera,
            max_retries=3,
        )
        self.cliente_embeddings = self.cliente.with_options(
            base_url=ajustes.base_url_embeddings or ajustes.base_url
        )

    def conversar(self, mensajes: list[dict], herramientas: list[dict]):
        """Manda la conversación y devuelve la respuesta del modelo."""
        return self.cliente.chat.completions.create(
            model=self.ajustes.modelo_chat,
            messages=mensajes,
            tools=herramientas or omit,  # OpenAI rechaza una lista vacía
        )

    def vector_de_consulta(self, texto: str) -> np.ndarray:
        return self._vectorizar([self.ajustes.plantilla_consulta.format(texto=texto)])[0]

    def _vectorizar(self, textos: list[str]) -> np.ndarray:
        def pedir(entrada: list[str]) -> list[list[float]]:
            respuesta = self.cliente_embeddings.embeddings.create(
                model=self.ajustes.modelo_embeddings, input=entrada, encoding_format="float"
            )
            return [dato.embedding for dato in respuesta.data]

        vectores = pedir(textos)
        if len(vectores) != len(textos):
            # Algunos servicios mezclan todos los textos en un solo vector: van de uno en uno.
            vectores = [pedir([texto])[0] for texto in textos]
        matriz = np.array(vectores, dtype=np.float32)
        return matriz / np.linalg.norm(matriz, axis=1, keepdims=True)

    def _textos_a_vectorizar(self, articulos: list[Articulo], trozos: list[Trozo]) -> list[str]:
        return [
            self.ajustes.plantilla_documento.format(
                titulo=f"{articulos[t.articulo].norma}. {articulos[t.articulo].titulo}",
                texto=t.para_buscar,
            )
            for t in trozos
        ]

    def cargar_vectores(self, articulos: list[Articulo], trozos: list[Trozo]) -> np.ndarray | None:
        """Lee los vectores guardados. Devuelve None si falta alguno."""
        guardados = _leer(self._archivo)
        huellas = [huella(t) for t in self._textos_a_vectorizar(articulos, trozos)]
        if not all(h in guardados for h in huellas):
            return None
        return np.stack([guardados[h] for h in huellas])

    def crear_vectores(
        self, articulos: list[Articulo], trozos: list[Trozo], avisar: Callable[[str], None]
    ) -> np.ndarray:
        """Pide los vectores que faltan y los guarda cada tanto, por si se corta."""
        textos = self._textos_a_vectorizar(articulos, trozos)
        guardados = _leer(self._archivo)
        faltan = [t for t in dict.fromkeys(textos) if huella(t) not in guardados]
        for inicio in range(0, len(faltan), POR_PEDIDO):
            grupo = faltan[inicio : inicio + POR_PEDIDO]
            vectores = self._con_paciencia(grupo, avisar)
            guardados |= {huella(t): v for t, v in zip(grupo, vectores, strict=True)}
            _escribir(self._archivo, guardados)
            avisar(f"  {len(textos) - len(faltan) + inicio + len(grupo)} de {len(textos)}")
        return np.stack([guardados[huella(t)] for t in textos])

    def _con_paciencia(self, textos: list[str], avisar: Callable[[str], None]) -> np.ndarray:
        for intento in range(1, INTENTOS + 1):
            try:
                return self._vectorizar(textos)
            except RateLimitError:
                if intento == INTENTOS:
                    raise
                avisar(f"  El servicio pide ir más lento. Espero {ESPERA} segundos.")
                time.sleep(ESPERA)
        raise AssertionError("no se llega aquí")

    @property
    def _archivo(self) -> Path:
        nombre = self.ajustes.modelo_embeddings.replace("/", "-").replace(":", "-")
        return self.ajustes.datos / f"vectores-{nombre}.npz"


def _pase_de_azure() -> Callable[[], str]:
    """Pide a Azure un pase que dura una hora y lo renueva solo. Así no hay una clave que robar."""
    from azure.core.exceptions import AzureError
    from azure.identity import DefaultAzureCredential, get_bearer_token_provider

    pedir = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")

    def pase() -> str:
        try:
            return pedir()
        except AzureError as error:
            # Como cualquier otra falla del modelo: la página sigue, mostrando solo los artículos.
            raise OpenAIError("Azure no reconoció a la aplicación.") from error

    return pase


def _leer(archivo: Path) -> dict[str, np.ndarray]:
    if not archivo.exists():
        return {}
    with np.load(archivo) as datos:
        return dict(zip(datos["huellas"].tolist(), datos["vectores"], strict=True))


def _escribir(archivo: Path, vectores: dict[str, np.ndarray]) -> None:
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_suffix(".tmp.npz")
    np.savez(temporal, huellas=np.array(list(vectores)), vectores=np.stack(list(vectores.values())))
    temporal.replace(archivo)
