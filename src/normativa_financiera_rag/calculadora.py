"""Cálculos de préstamos. Son aproximados: no incluyen seguros ni comisiones."""

from datetime import date

MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


def tasa_mensual_desde_tea(tea: float) -> float:
    """Convierte la TEA que muestra el banco en la tasa de un mes de 30 días."""
    return (1 + tea) ** (30 / 360) - 1


def tasa_mensual_desde_cuota(monto: float, cuota: float, numero_cuotas: int) -> float:
    """Encuentra la tasa de un préstamo del que solo se sabe la cuota.

    Prueba tasas cada vez más cercanas hasta que las cuotas, traídas a valor de hoy, suman
    lo que prestó el banco.
    """
    total = cuota * numero_cuotas
    if total < monto * 0.995:
        raise ValueError("Las cuotas suman menos que el préstamo. Revisa los datos.")
    if total <= monto:
        return 0.0

    baja, alta = 0.0, 10.0
    for _ in range(80):
        tasa = (baja + alta) / 2
        valor_de_hoy = cuota * (1 - (1 + tasa) ** -numero_cuotas) / tasa
        if valor_de_hoy > monto:
            baja = tasa
        else:
            alta = tasa
    return tasa


def cuota_fija(monto: float, tasa_mensual: float, numero_cuotas: int) -> float:
    """Calcula la cuota de un préstamo de cuotas iguales."""
    if tasa_mensual == 0:
        return monto / numero_cuotas
    return monto * tasa_mensual / (1 - (1 + tasa_mensual) ** -numero_cuotas)


def simular_pagos(
    monto: float, tasa_mensual: float, pago: float, extras: dict[int, float] | None = None
) -> tuple[int, float]:
    """Devuelve en cuántos meses se termina el préstamo y cuánto interés se paga.

    `extras` son pagos adicionales por mes: {3: 500} es poner 500 más en el mes 3.
    """
    if pago <= monto * tasa_mensual:
        raise ValueError("Ese pago no cubre ni el interés del primer mes.")

    extras = extras or {}
    saldo = monto
    meses = 0
    intereses = 0.0

    while saldo > 0.005:  # menos de medio céntimo ya es cero
        meses += 1
        interes = saldo * tasa_mensual
        pago_del_mes = min(pago + extras.get(meses, 0), saldo + interes)
        saldo = saldo + interes - pago_del_mes
        intereses += interes

    return meses, round(intereses, 2)


def calcular_ahorro(
    monto: float, tasa_mensual: float, cuota: float, pago: float
) -> tuple[int, float]:
    """Devuelve cuántos meses y cuánto interés te ahorras si pagas más que la cuota."""
    meses_cuota, intereses_cuota = simular_pagos(monto, tasa_mensual, cuota)
    meses_pago, intereses_pago = simular_pagos(monto, tasa_mensual, pago)
    return meses_cuota - meses_pago, round(intereses_cuota - intereses_pago, 2)


def tipo_de_pago(pago: float, cuota: float) -> str:
    """Dice cómo llama el reglamento de la SBS (artículo 29) a un pago mayor que la cuota."""
    if pago > cuota * 2:
        return "pago anticipado"
    return "adelanto de cuotas" if pago > cuota else "pago normal"


def _plan(meses: int, intereses: float, monto: float, hoy: date) -> dict:
    mes = hoy.month - 1 + meses
    return {
        "meses": meses,
        "ultimo_pago": f"{MESES[mes % 12]} de {hoy.year + mes // 12}",
        "intereses": intereses,
        "total_pagado": round(monto + intereses, 2),
    }


def simular_prestamo(
    monto: float,
    cuota: float | None = None,
    numero_cuotas: int | None = None,
    tea: float | None = None,
    pago_mensual: float | None = None,
    pago_unico: float = 0,
    mes_pago_unico: int = 1,
    moneda: str = "S/",
    hoy: date | None = None,
) -> dict:
    """Compara seguir pagando la cuota con pagar más, todos los meses o una sola vez.

    La TEA va en porcentaje: 35.5 es 35.5%. Si se saben la cuota y el número de cuotas, la
    tasa sale de ahí, porque es lo que el banco cobra de verdad.
    """
    hoy = hoy or date.today()
    if monto <= 0:
        raise ValueError("El monto del préstamo tiene que ser mayor que cero.")
    if cuota and numero_cuotas:
        tasa = tasa_mensual_desde_cuota(monto, cuota, numero_cuotas)
    elif tea is not None and (cuota or numero_cuotas):
        tasa = tasa_mensual_desde_tea(tea / 100)
        cuota = cuota or cuota_fija(monto, tasa, numero_cuotas)
    else:
        raise ValueError(
            "Faltan datos. Además del monto necesito dos de estos tres: "
            "la cuota, el número de cuotas y la TEA."
        )

    pago = pago_mensual or cuota
    meses, intereses = simular_pagos(monto, tasa, cuota)
    meses_nuevo, intereses_nuevo = simular_pagos(monto, tasa, pago, {mes_pago_unico: pago_unico})
    resultado = {
        "moneda": moneda,
        "tasa_mensual_pct": round(tasa * 100, 2),
        "tea_pct": round(((1 + tasa) ** 12 - 1) * 100, 2),
        "cuota": round(cuota, 2),
        "plan_normal": _plan(meses, intereses, monto, hoy),
        "plan_pagando_mas": _plan(meses_nuevo, intereses_nuevo, monto, hoy),
        "ahorro_intereses": round(intereses - intereses_nuevo, 2),
        "meses_menos": meses - meses_nuevo,
        "tipo_de_pago": [
            {"pago_del_mes": round(p, 2), "nombre": tipo_de_pago(p, cuota)}
            for p in sorted({pago, pago + pago_unico})
            if p > cuota
        ],
    }
    adelantos = [t["pago_del_mes"] for t in resultado["tipo_de_pago"] if "adelanto" in t["nombre"]]
    if adelantos:
        resultado["aviso"] = (
            f"{moneda} {adelantos[0]:,.2f} no pasa de dos cuotas, así que el banco lo toma como "
            "adelanto de cuotas y los intereses no bajan. Para lograr este ahorro, paga más de "
            f"{moneda} {cuota * 2:,.2f} en el mes o pide, antes o al pagar, que lo apliquen como "
            "pago anticipado."
        )
    if pago_unico and pago == cuota and mes_pago_unico < meses_nuevo:
        resultado["si_prefieres_bajar_la_cuota"] = _bajar_cuota(
            monto, tasa, cuota, meses, pago_unico, mes_pago_unico
        )
    return resultado


def _bajar_cuota(
    monto: float, tasa: float, cuota: float, meses: int, pago_unico: float, mes: int
) -> dict:
    """La otra opción tras un pago grande: el mismo plazo con una cuota más chica."""
    saldo = monto
    for _ in range(mes):
        saldo += saldo * tasa - cuota
    intereses_antes = mes * cuota - (monto - saldo)
    saldo -= pago_unico
    cuota_nueva = cuota_fija(saldo, tasa, meses - mes)
    _, intereses_despues = simular_pagos(saldo, tasa, cuota_nueva)
    _, intereses_normal = simular_pagos(monto, tasa, cuota)
    return {
        "cuota_nueva": round(cuota_nueva, 2),
        "meses": meses,
        "ahorro_intereses": round(intereses_normal - intereses_antes - intereses_despues, 2),
    }
