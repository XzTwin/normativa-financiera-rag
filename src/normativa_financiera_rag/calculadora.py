def simular_pagos(monto: float, tasa_mensual: float, pago: float) -> tuple[int, float]:
    """Devuelve en cuántos meses se termina el préstamo y cuánto interés se paga."""
    saldo = monto
    meses = 0
    intereses = 0.0

    while saldo > 0.005:  # menos de medio céntimo ya es cero
        interes = saldo * tasa_mensual
        pago_del_mes = min(pago, saldo + interes)
        saldo = saldo + interes - pago_del_mes
        intereses += interes
        meses += 1

    return meses, round(intereses, 2)