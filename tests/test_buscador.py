import numpy as np
import pytest

from normativa_financiera_rag.buscador import (
    LARGO_LECTURA,
    LARGO_TROZO,
    Buscador,
    huella,
    palabras,
    raices,
    trocear,
)
from tests.conftest import articulo


def ids(resultados):
    return [r.articulo.id for r in resultados]


def test_singular_plural_y_tildes_son_la_misma_palabra():
    assert raices(palabras("Comisión")) == raices(palabras("comisiones"))


@pytest.mark.parametrize(
    ("consulta", "esperado"),
    [
        ("tarjeta sin membresia", "membresia"),
        ("cuantos dias para responder mi reclamo", "reclamo"),
        ("pagar mas que la cuota baja el interes?", "pago"),
    ],
)
def test_encuentra_el_articulo_aunque_falten_tildes(articulos, consulta, esperado):
    assert ids(Buscador(articulos).buscar(consulta))[0] == esperado


def test_si_nada_coincide_no_devuelve_nada(articulos):
    assert Buscador(articulos).buscar("receta de ceviche") == []


def test_las_preguntas_de_ejemplo_ayudan_a_encontrar_pero_no_se_leen(articulos):
    ejemplos = {huella(articulos[0].texto): "¿Me conviene amortizar?"}
    (encontrado,) = Buscador(articulos, ejemplos=ejemplos).buscar("amortizar")
    assert encontrado.articulo.id == "pago"
    assert "amortizar" not in encontrado.texto


def test_el_significado_encuentra_lo_que_las_palabras_no(articulos):
    vectores = np.eye(3, dtype=np.float32)
    buscador = Buscador(articulos, vectores)
    assert ids(buscador.buscar("xyz", vector=vectores[1]))[0] == "reclamo"


def test_rrf_premia_al_que_sale_bien_en_las_dos_listas(articulos):
    # Por palabras gana "membresia". Por significado, "pago" primero y "membresia" segundo.
    vectores = np.array([[1, 0], [0, 1], [0.9, 0.1]], dtype=np.float32)
    encontrados = Buscador(articulos, vectores).buscar("membresía", vector=np.array([1.0, 0.0]))
    assert ids(encontrados)[0] == "membresia"


def test_un_articulo_largo_se_parte_sin_perder_texto():
    texto = "\n".join(f"{n}. Inciso número {n} " + "palabra " * 30 for n in range(40))
    largo = articulo("largo", "Artículo 1", texto)
    trozos = trocear([largo])
    assert len(trozos) > 1
    assert all(len(t.texto) <= LARGO_TROZO + 300 for t in trozos)
    assert "\n".join(t.texto for t in trozos).split() == texto.split()


def test_de_un_articulo_largo_se_lee_la_parte_que_importa():
    incisos = [f"{n}. Regla general. " + "relleno " * 60 for n in range(40)]
    incisos[30] = "30. El desgravamen es opcional. " + "relleno " * 60
    encontrado = Buscador([articulo("largo", "Artículo 1", "\n".join(incisos))]).buscar(
        "desgravamen"
    )[0]
    assert "El desgravamen es opcional" in encontrado.texto
    assert encontrado.texto.startswith("[...]")
    assert len(encontrado.texto) < LARGO_LECTURA + 100
