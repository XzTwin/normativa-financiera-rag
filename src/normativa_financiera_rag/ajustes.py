"""Configuración. Se lee del archivo .env o de variables de entorno que empiezan con RAG_."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[2]


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=RAIZ / ".env", env_file_encoding="utf-8", env_prefix="RAG_", extra="ignore"
    )

    # Cualquier servicio compatible con la API de OpenAI: Gemini, Azure OpenAI o un modelo local.
    api_key: SecretStr = SecretStr("")
    identidad_azure: bool = False  # en Azure la aplicación entra con su identidad, sin clave
    base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    modelo_chat: str = "gemini-3.5-flash-lite"
    modelo_embeddings: str = "gemini-embedding-2"
    base_url_embeddings: str = ""  # vacío: el mismo servicio que el chat

    # Cada modelo de embeddings espera los textos con un formato propio.
    plantilla_consulta: str = "task: question answering | query: {texto}"
    plantilla_documento: str = "title: {titulo} | text: {texto}"

    articulos_por_busqueda: int = 6
    ai_search: str = ""  # dirección de Azure AI Search, para compararla en rag evaluar
    segundos_de_espera: float = 120

    # Límites de la página. Pasado el límite del día, sigue como buscador de artículos.
    preguntas_por_minuto: int = 10  # por persona
    preguntas_por_dia: int = 300  # entre todos
    proxies: int = 0  # cuántos servidores propios hay entre internet y la aplicación

    corpus: Path = RAIZ / "corpus" / "articulos.jsonl"
    ejemplos: Path = RAIZ / "corpus" / "ejemplos.jsonl"
    datos: Path = RAIZ / "data"

    @property
    def tiene_modelo(self) -> bool:
        return self.identidad_azure or bool(self.api_key.get_secret_value().strip())
