from pathlib import Path

import pytest

from normativa_financiera_rag.ajustes import Ajustes
from normativa_financiera_rag.corpus import Articulo, guardar


def articulo(id: str, titulo: str, texto: str, **otros) -> Articulo:
    datos = {
        "norma": "Reglamento de prueba",
        "seccion": "",
        "url": "https://ejemplo.pe/norma.pdf",
        "actualizado": "Texto vigente a diciembre de 2026",
    }
    return Articulo(id=id, titulo=titulo, texto=texto, **(datos | otros))


@pytest.fixture
def articulos() -> list[Articulo]:
    return [
        articulo(
            "pago",
            "Artículo 29. Pago anticipado y adelanto de cuotas",
            "Los pagos mayores a dos cuotas son pagos anticipados y reducen los intereses.",
        ),
        articulo(
            "reclamo",
            "Artículo 7. Plazo de atención",
            "La empresa responde el reclamo en quince días hábiles.",
        ),
        articulo(
            "membresia",
            "Disposición Sétima. Tarjetas sin comisión de membresía",
            "Las empresas deben ofrecer al menos una tarjeta de crédito sin membresía.",
        ),
    ]


@pytest.fixture
def ajustes(tmp_path: Path, articulos: list[Articulo]) -> Ajustes:
    """Ajustes que no miran el .env de la máquina ni usan internet."""
    corpus = tmp_path / "articulos.jsonl"
    guardar(articulos, corpus)
    return Ajustes(
        _env_file=None,
        api_key="",
        corpus=corpus,
        ejemplos=tmp_path / "ejemplos.jsonl",
        datos=tmp_path / "data",
    )
