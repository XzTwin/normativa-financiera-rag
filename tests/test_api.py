import json
import logging

import pytest
from fastapi.testclient import TestClient

from normativa_financiera_rag.agente import Agente
from normativa_financiera_rag.api import crear_app, uso
from tests.test_agente import ModeloDeMentira, dice


@pytest.fixture
def cliente(ajustes):
    return TestClient(crear_app(Agente(ajustes)))


def preguntar(cliente, pregunta="plazo del reclamo", **cabeceras):
    return cliente.post("/api/preguntar", json={"pregunta": pregunta}, headers=cabeceras)


def test_la_pagina_abre(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "¿Qué duda tienes con tu banco?" in respuesta.text
    assert "script-src 'sha256-" in respuesta.headers["content-security-policy"]


def test_estado(cliente):
    assert cliente.get("/api/estado").json() == {
        "modelo": None,
        "busca_por_significado": False,
        "articulos": 3,
        "normas": ["Reglamento de prueba"],
    }


def test_preguntar(cliente):
    datos = preguntar(cliente).json()
    assert datos["modo"] == "busqueda"
    assert datos["fuentes"][0]["titulo"] == "Artículo 7. Plazo de atención"
    assert datos["fuentes"][0]["url"].startswith("https://")


@pytest.mark.parametrize("pregunta", ["", "   ", "a" * 1001])
def test_rechaza_preguntas_vacias_o_enormes(cliente, pregunta):
    assert preguntar(cliente, pregunta).status_code == 422


def test_rechaza_una_conversacion_enorme(cliente):
    turno = {"pregunta": "hola", "respuesta": "hola"}
    datos = {"pregunta": "hola", "historial": [turno] * 11}
    assert cliente.post("/api/preguntar", json=datos).status_code == 422


def test_frena_a_quien_pregunta_muy_rapido(ajustes):
    ajustes.preguntas_por_minuto = 2
    cliente = TestClient(crear_app(Agente(ajustes)))
    assert [preguntar(cliente).status_code for _ in range(3)] == [200, 200, 429]
    assert "Espera un minuto" in preguntar(cliente).json()["detail"]


def test_detras_de_un_proxy_cuenta_por_la_direccion_que_puso_el_proxy(ajustes):
    ajustes.preguntas_por_minuto, ajustes.proxies = 1, 1
    cliente = TestClient(crear_app(Agente(ajustes)))
    # Lo primero lo escribió la persona para hacerse pasar por otra. Lo último, el proxy.
    assert preguntar(cliente, **{"X-Forwarded-For": "1.1.1.1, 9.9.9.9"}).status_code == 200
    assert preguntar(cliente, **{"X-Forwarded-For": "2.2.2.2, 9.9.9.9"}).status_code == 429
    assert preguntar(cliente, **{"X-Forwarded-For": "9.9.9.9, 3.3.3.3"}).status_code == 200


def test_cuando_se_acaba_el_cupo_del_dia_sigue_como_buscador(ajustes):
    ajustes.preguntas_por_dia = 1
    modelo = ModeloDeMentira(dice("Quince días hábiles [1]."))
    cliente = TestClient(crear_app(Agente(ajustes, modelo)))
    assert preguntar(cliente).json()["modo"] == "respuesta"
    datos = preguntar(cliente).json()
    assert datos["modo"] == "busqueda"
    assert datos["fuentes"]
    assert "Hoy ya se usaron" in datos["aviso"]
    assert len(modelo.pedidos) == 1


def test_el_registro_mide_el_uso_sin_guardar_la_pregunta(cliente, caplog):
    caplog.set_level(logging.INFO, logger=uso.name)
    preguntar(cliente, "plazo del reclamo, mi DNI es 12345678")
    linea = json.loads(next(r.message for r in caplog.records if r.name == uso.name))
    assert (linea["tipo"], linea["modo"]) == ("pregunta", "busqueda")
    assert linea["citas"] == ["reclamo"]
    assert linea["datos_ocultos"] == 1
    assert "plazo" not in caplog.text and "12345678" not in caplog.text


def test_anota_si_la_respuesta_sirvio(ajustes, caplog):
    ajustes.preguntas_por_minuto = 1
    caplog.set_level(logging.INFO, logger=uso.name)
    cliente = TestClient(crear_app(Agente(ajustes)))
    opinion = {"sirvio": False, "citas": ["reclamo", "algo que no existe"]}
    assert [cliente.post("/api/opinion", json=opinion).status_code for _ in range(2)] == [204] * 2
    # La segunda llegó demasiado rápido, así que no cuenta.
    (linea,) = [json.loads(r.message) for r in caplog.records if r.name == uso.name]
    assert linea == {"tipo": "opinion", "sirvio": False, "citas": ["reclamo"]}
