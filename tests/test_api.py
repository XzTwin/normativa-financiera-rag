import pytest
from fastapi.testclient import TestClient

from normativa_financiera_rag.agente import Agente
from normativa_financiera_rag.api import crear_app


@pytest.fixture
def cliente(ajustes):
    with TestClient(crear_app(Agente(ajustes))) as cliente:
        yield cliente


def test_la_pagina_abre(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "¿Qué duda tienes con tu banco?" in respuesta.text


def test_estado(cliente):
    assert cliente.get("/api/estado").json() == {
        "modelo": None,
        "busca_por_significado": False,
        "articulos": 3,
        "normas": ["Reglamento de prueba"],
    }


def test_preguntar(cliente):
    datos = cliente.post("/api/preguntar", json={"pregunta": "plazo del reclamo"}).json()
    assert datos["modo"] == "busqueda"
    assert datos["fuentes"][0]["titulo"] == "Artículo 7. Plazo de atención"
    assert datos["fuentes"][0]["url"].startswith("https://")


@pytest.mark.parametrize("pregunta", ["", "   ", "a" * 1001])
def test_rechaza_preguntas_vacias_o_enormes(cliente, pregunta):
    assert cliente.post("/api/preguntar", json={"pregunta": pregunta}).status_code == 422
