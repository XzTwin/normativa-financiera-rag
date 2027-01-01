import json

import pytest

from normativa_financiera_rag.agente import REGLA_DE_LAS_CUOTAS
from normativa_financiera_rag.ajustes import RAIZ
from normativa_financiera_rag.buscador import Buscador
from normativa_financiera_rag.corpus import Linea, aplicar, cargar, separar, unir_parrafos
from tests.conftest import articulo

FUENTE = {"id": "ley", "norma": "Ley de prueba", "url": "https://ejemplo.pe", "actualizado": ""}


def titulo(texto: str) -> Linea:
    return Linea(texto, "")


def cuerpo(texto: str) -> Linea:
    return Linea("", texto)


LEY = [
    titulo("CAPÍTULO I"),
    titulo("DERECHOS"),
    titulo("Artículo 1°.- Pagos por encima de la"),
    titulo("cuota"),
    cuerpo("El cliente puede pagar más, según el"),
    cuerpo("Artículo 5 de la Ley General."),
    titulo("“Artículo 1-A. Reclamos"),
    cuerpo("La empresa responde.”"),
    titulo("Artículo 2.- (Derogado)"),
    titulo("DISPOSICIONES COMPLEMENTARIAS FINALES"),
    Linea("Primera.-", "La ley rige desde mañana."),
    titulo("ANEXO N° 1–A"),
    titulo("EJEMPLOS DE CARGOS"),
    cuerpo("1. Cargos por evaluación."),
]


def test_separa_por_articulos_con_su_titulo_y_su_seccion():
    articulos = separar(LEY, FUENTE)
    assert [a.id for a in articulos] == [
        "ley-1",
        "ley-1-a",
        "ley-disposicion-final-primera",
        "ley-anexo-1-a",
    ]
    primero, segundo, disposicion, anexo = articulos
    assert primero.titulo == "Artículo 1. Pagos por encima de la cuota"
    assert primero.seccion == "Derechos"
    assert primero.texto == "El cliente puede pagar más, según el Artículo 5 de la Ley General."
    assert segundo.texto == "La empresa responde."
    assert disposicion.titulo == "Primera Disposición Final"
    assert anexo.titulo == "Anexo 1-A. Ejemplos de cargos"


def test_se_puede_elegir_que_articulos_entran():
    assert [a.id for a in separar(LEY, FUENTE | {"solo": "1-3"})] == ["ley-1", "ley-1-a"]
    assert "ley-1-a" not in [a.id for a in separar(LEY, FUENTE | {"omitir": "1-a"})]


def test_junta_las_lineas_cortadas_y_respeta_los_incisos():
    lineas = ["Debe responder según el párrafo", "4.5 y avisar:", "a) Por carta.", "b) Por correo."]
    assert unir_parrafos(lineas) == (
        "Debe responder según el párrafo 4.5 y avisar:\na) Por carta.\nb) Por correo."
    )


def test_un_cambio_reemplaza_agrega_o_crea_un_articulo():
    articulos = {"a": articulo("a", "Artículo 1", "El plazo es de 30 días.")}
    aplicar({"articulo": "a", "antes": "30 días", "despues": "15 días"}, articulos)
    aplicar({"articulo": "a", "agregar": "Son días hábiles.", "nota": "Cambió en 2025."}, articulos)
    aplicar({"articulo": "b", "como": "a", "texto": "Nuevo."}, articulos)
    assert articulos["a"].texto == "El plazo es de 15 días.\nSon días hábiles."
    assert articulos["a"].nota == "Cambió en 2025."
    assert (articulos["b"].texto, articulos["b"].nota) == ("Nuevo.", "")


def test_un_cambio_que_ya_no_calza_no_pasa_en_silencio():
    articulos = {"a": articulo("a", "Artículo 1", "El plazo es de 15 días.")}
    with pytest.raises(ValueError, match="aparece 0 veces"):
        aplicar({"articulo": "a", "antes": "30 días", "despues": "15 días"}, articulos)


# De aquí para abajo se revisa el corpus de verdad.


@pytest.fixture(scope="module")
def corpus():
    return {a.id: a for a in cargar(RAIZ / "corpus" / "articulos.jsonl")}


def test_ningun_articulo_se_repite(corpus):
    lineas = (RAIZ / "corpus" / "articulos.jsonl").read_text(encoding="utf-8").splitlines()
    assert len({json.loads(linea)["id"] for linea in lineas}) == len(lineas) == len(corpus)


@pytest.mark.parametrize(
    ("id", "dice"),
    [
        ("conducta-29", "Los pagos mayores a dos (2) cuotas"),
        ("conducta-29", "sin que se produzca una reducción de los intereses"),
        ("conducta-disposicion-final-septima", "membresía"),
        ("conducta-anexo-3", "Cargos por evaluación crediticia"),
        ("consumidor-88", "quince días hábiles"),
        ("consumidor-62", "entre las 20.00 horas y las 07.00 horas"),
        ("reclamos-7", "quince (15) días hábiles"),
        ("tarjetas-23", "hayan sido objeto de clonación"),
        # Lo que cambió después de los textos de la SBS:
        ("conducta-22", "dentro de los siete (7) días hábiles"),
        ("conducta-41-b", "constancia que acredite el pago y regularización"),
        ("conducta-17", "ofrecer a los usuarios una opción libre de costo"),
        ("tarjetas-17", "El monitoreo no forma parte del proceso de autenticación"),
        ("tarjetas-23", "sin el empleo de un segundo factor de autenticación"),
        ("reclamos-8", "enlaces en aplicaciones de dispositivos móviles"),
        ("comisiones-anexo-1-e", "Cobro por la gestión de un plan"),
        ("servicios-13", "constancia de la regularización de la deuda"),
        ("servicios-14", "consumos no reconocidos"),
    ],
)
def test_el_corpus_tiene_el_texto_vigente(corpus, id, dice):
    assert dice in corpus[id].texto


def test_la_regla_de_las_dos_cuotas_se_encuentra_siempre(corpus):
    primero = Buscador(list(corpus.values())).buscar(REGLA_DE_LAS_CUOTAS)[0]
    assert primero.articulo.id == "conducta-29"


def test_lo_que_todavia_no_rige_solo_va_como_aviso(corpus):
    futuro = corpus["conducta-29"]
    assert "los mismos canales propios" not in futuro.texto
    assert futuro.nota.startswith("Desde fines de junio de 2027")
