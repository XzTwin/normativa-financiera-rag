from normativa_financiera_rag.calculadora import simular_pagos


def test_pagando_500_al_mes():
    assert simular_pagos(1000, 0.10, 500) == (3, 176)


def test_pagando_300_al_mes():
    assert simular_pagos(1000, 0.10, 300) == (5, 278.98)


def test_pagando_200_al_mes():
    assert simular_pagos(1000, 0.10, 200) == (8, 456.41)


def test_pagando_256_al_mes():
    assert simular_pagos(1000, 0.10, 256) == (6, 332.36)
