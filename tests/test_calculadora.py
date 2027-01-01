from datetime import date

import pytest

from normativa_financiera_rag.calculadora import (
    calcular_ahorro,
    cuota_fija,
    simular_pagos,
    simular_prestamo,
    tasa_mensual_desde_cuota,
    tasa_mensual_desde_tea,
    tipo_de_pago,
)


def test_pagando_500_al_mes():
    assert simular_pagos(1000, 0.10, 500) == (3, 176)


def test_pagando_300_al_mes():
    assert simular_pagos(1000, 0.10, 300) == (5, 278.98)


def test_pagando_200_al_mes():
    assert simular_pagos(1000, 0.10, 200) == (8, 456.41)


def test_pagando_256_al_mes():
    assert simular_pagos(1000, 0.10, 256) == (6, 332.36)


def test_un_pago_que_no_cubre_el_interes_avisa():
    with pytest.raises(ValueError, match="no cubre"):
        simular_pagos(1000, 0.10, 100)


def test_ahorro_pagando_500_en_vez_de_300():
    assert calcular_ahorro(1000, 0.10, 300, 500) == (2, 102.98)


def test_interes_del_ejemplo_publicado_por_bbva():
    # 13,000 soles, TEA 15%, 30 días: 152.29 de interés (fórmulas de consumo, set. 2025)
    assert round(13000 * tasa_mensual_desde_tea(0.15), 2) == 152.29


def test_la_tasa_sale_de_la_cuota():
    cuota = cuota_fija(5000, 0.03, 12)
    assert tasa_mensual_desde_cuota(5000, cuota, 12) == pytest.approx(0.03)


def test_un_prestamo_sin_intereses_tiene_tasa_cero():
    assert tasa_mensual_desde_cuota(1200, 100, 12) == 0


def test_cuotas_que_no_alcanzan_para_devolver_el_prestamo():
    with pytest.raises(ValueError, match="suman menos"):
        tasa_mensual_desde_cuota(1200, 50, 12)


@pytest.mark.parametrize(
    ("pago", "nombre"),
    [(100, "pago normal"), (200, "adelanto de cuotas"), (200.01, "pago anticipado")],
)
def test_el_limite_de_dos_cuotas_del_articulo_29(pago, nombre):
    assert tipo_de_pago(pago, cuota=100) == nombre


def test_simular_prestamo_con_cuota_y_numero_de_cuotas():
    r = simular_prestamo(
        3000, cuota=200, numero_cuotas=24, pago_mensual=600, hoy=date(2026, 12, 31)
    )
    assert r["plan_normal"]["meses"] == 24
    assert r["plan_normal"]["intereses"] == pytest.approx(1800, abs=0.02)
    assert r["plan_normal"]["ultimo_pago"] == "diciembre de 2028"
    assert r["plan_pagando_mas"]["meses"] == 6
    assert r["meses_menos"] == 18
    assert r["ahorro_intereses"] == pytest.approx(
        r["plan_normal"]["intereses"] - r["plan_pagando_mas"]["intereses"]
    )
    assert r["tipo_de_pago"] == [{"pago_del_mes": 600, "nombre": "pago anticipado"}]


@pytest.mark.parametrize(("pago", "avisa"), [(400, True), (401, False), (200, False)])
def test_avisa_cuando_pagar_mas_no_baja_los_intereses(pago, avisa):
    r = simular_prestamo(3000, cuota=200, numero_cuotas=24, pago_mensual=pago)
    assert ("aviso" in r) is avisa
    if avisa:
        assert "paga más de S/ 400.00" in r["aviso"]


def test_simular_prestamo_con_tea_calcula_la_cuota():
    r = simular_prestamo(5000, numero_cuotas=12, tea=40)
    assert r["cuota"] == pytest.approx(cuota_fija(5000, tasa_mensual_desde_tea(0.40), 12), abs=0.01)
    assert r["tea_pct"] == 40
    assert r["ahorro_intereses"] == 0


def test_un_pago_grande_ahorra_mas_bajando_el_plazo_que_la_cuota():
    r = simular_prestamo(3000, cuota=200, numero_cuotas=24, pago_unico=1000, mes_pago_unico=3)
    otra = r["si_prefieres_bajar_la_cuota"]
    assert r["meses_menos"] > 0
    assert otra["cuota_nueva"] < 200
    assert 0 < otra["ahorro_intereses"] < r["ahorro_intereses"]


def test_simular_prestamo_pide_los_datos_que_faltan():
    with pytest.raises(ValueError, match="Faltan datos"):
        simular_prestamo(3000, cuota=200)
