import pytest

from normativa_financiera_rag.cifras import datos_supuestos, sin_respaldo, trae_un_prestamo


def test_una_cifra_inventada_no_pasa():
    respuesta = "Te ahorras unos 240 soles con una tasa de 32.5% y terminas antes de 24 meses [1]."
    assert sin_respaldo(respuesta, ["Debo 3,000 en 24 cuotas de 200"]) == ["240", "32.5"]


@pytest.mark.parametrize(
    ("respuesta", "fuente"),
    [
        ("Tienen 15 días hábiles.", "en un plazo no mayor de quince días hábiles"),
        ("Son 45 días.", "no menor a cuarenta y cinco días"),
        ("Te ahorras S/ 1,277.91.", '{"ahorro_intereses": 1277.91}'),
        ("Te ahorras S/ 1,278.", '{"ahorro_intereses": 1277.91}'),
        ("Te ahorras S/ 1.277,91.", '{"ahorro_intereses": 1277.91}'),
        ("Debes S/ 3,000.", "debo 3000 soles"),
        ("Lo dice el numeral 29.3.", "29.3 Los pagos por encima de la cuota"),
    ],
)
def test_la_misma_cifra_escrita_de_otra_forma_si_pasa(respuesta, fuente):
    assert sin_respaldo(respuesta, [fuente]) == []


def test_no_revisa_las_citas_ni_los_numeros_de_una_lista():
    assert sin_respaldo("1. Reclama al banco [12].\n2. Ve a Indecopi [3][14].", [""]) == []


def test_un_monto_con_miles_tambien_se_revisa():
    assert sin_respaldo("Te ahorras S/ 1,500.", ["Debo 3000"]) == ["1,500"]


@pytest.mark.parametrize(
    ("dicho", "supuestos"),
    [
        ("Debo 3,000 en 24 cuotas de 200, TEA 45%", []),
        ("Debo tres mil a dos años, pago 200 y la TEA es 45", []),
        ("Debo 3 mil y pago 200", ["numero_cuotas", "tea"]),
    ],
)
def test_los_datos_del_prestamo_los_pone_la_persona(dicho, supuestos):
    datos = {"monto": 3000, "cuota": 200, "numero_cuotas": 24, "tea": 45, "pago_mensual": 400}
    assert datos_supuestos(datos, [dicho]) == supuestos


@pytest.mark.parametrize(
    ("pregunta", "previas", "es"),
    [
        ("Debo 3000 en 24 cuotas de 200", "", True),
        ("¿Y si pago 600?", "Debo 3000 en 24 cuotas de 200", True),
        ("¿Y me cobran penalidad?", "Debo 3000 en 24 cuotas de 200", False),
        ("¿Me pueden cobrar por pagar mi préstamo antes?", "", False),
        ("¿Por qué me cobraron 50 soles y después 20 soles?", "", False),
    ],
)
def test_reconoce_cuando_hay_una_cuenta_que_hacer(pregunta, previas, es):
    assert trae_un_prestamo(pregunta, previas) is es
