from normativa_financiera_rag import ejemplos
from normativa_financiera_rag.ajustes import RAIZ
from normativa_financiera_rag.buscador import huella, trocear
from normativa_financiera_rag.corpus import cargar
from tests.test_agente import ModeloDeMentira, dice


def test_pide_solo_las_que_faltan_y_limpia_lo_que_escribe_el_modelo(
    tmp_path, articulos, monkeypatch
):
    monkeypatch.setattr(ejemplos, "A_LA_VEZ", 1)  # el guion del modelo de mentira va en orden
    archivo, trozos = tmp_path / "ejemplos.jsonl", trocear(articulos)
    modelo = ModeloDeMentira(dice("1. ¿Pago antes?\n- ¿Me cobran?\n\n"), dice("NINGUNA"))
    ejemplos.escribir(articulos, trozos, modelo, archivo, lambda _: None)
    assert ejemplos.cargar(archivo)[huella(articulos[0].texto)] == "¿Pago antes?\n¿Me cobran?"
    assert ejemplos.cargar(archivo)[huella(articulos[1].texto)] == ""

    ejemplos.escribir(articulos, trozos, modelo, archivo, lambda _: None)
    assert len(modelo.pedidos) == len(articulos)


def test_ninguna_parte_de_las_normas_se_queda_sin_preguntas():
    """Si falla es porque cambió una norma. Se arregla con rag ejemplos."""
    guardadas = ejemplos.cargar(RAIZ / "corpus" / "ejemplos.jsonl")
    for trozo in trocear(cargar(RAIZ / "corpus" / "articulos.jsonl")):
        assert guardadas.get(huella(trozo.texto)), trozo.texto[:80]
