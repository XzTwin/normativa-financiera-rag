"""Revisa que las cifras de una respuesta salgan de algún lado.

Un modelo de IA puede escribir "te ahorras S/ 240" sin haber usado la calculadora, y suena igual
de seguro que si fuera cierto. Aquí se compara cada número de la respuesta con los que había en
la pregunta, en los artículos que leyó y en los resultados de la calculadora.
"""

import re
from collections.abc import Iterable

NUMERO = re.compile(r"\d+(?:[.,]\d+)*")
MILES = re.compile(r"(\d+(?:[.,]\d+)?) ?(?:mil|k)\b")
CITA = re.compile(r"\[[\d.,\s]+\]")
PRESTAMO = re.compile(r"cuota|pr[eé]stamo|cr[eé]dito|deuda|debo|me prestaron", re.IGNORECASE)
# Del 0 al 9 no se revisan: casi siempre son "dos opciones" o el número de una lista.
MINIMO = 10

_ENTEROS = (
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
    "dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro "
    "veinticinco veintiséis veintisiete veintiocho veintinueve"
).split()
EN_LETRAS = {palabra: valor for valor, palabra in enumerate(_ENTEROS)} | {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
    "cien": 100,
    "ciento": 100,
    "doscientos": 200,
    "trescientos": 300,
    "cuatrocientos": 400,
    "quinientos": 500,
    "seiscientos": 600,
    "setecientos": 700,
    "ochocientos": 800,
    "novecientos": 900,
    "un": 1,
    "una": 1,
}


def sin_respaldo(respuesta: str, fuentes: Iterable[str]) -> list[str]:
    """Devuelve las cifras de la respuesta que no están en ninguna fuente, tal como se leen."""
    conocidas = {valor for fuente in fuentes for valor in _leer(fuente)}
    encontradas = []
    for escrita in dict.fromkeys(NUMERO.findall(CITA.sub("", respuesta))):
        valores = _valores(escrita)
        # "S/ 1,278" vale si la calculadora dijo 1277.91: es la misma cifra redondeada.
        respaldada = any(round(c, decimales) == v for v, decimales in valores for c in conocidas)
        if not respaldada and max(valores)[0] >= MINIMO:
            encontradas.append(escrita)
    return encontradas


def menciona(texto: str, cifra: float) -> bool:
    """Dice si un texto trae esa cifra, exacta, redondeada o en letras."""
    escritas = [valor for escrita in NUMERO.findall(texto) for valor in _valores(escrita)]
    return cifra in _leer(texto) or any(round(cifra, d) == valor for valor, d in escritas)


def datos_supuestos(datos: dict, dicho: Iterable[str]) -> list[str]:
    """Devuelve los datos de un préstamo que el modelo puso sin que la persona los haya dado."""
    conocidas = {valor for texto in dicho for valor in _leer(texto)}
    en_meses = conocidas | {valor * 12 for valor in conocidas}  # "dos años" son 24 cuotas
    return [
        campo
        for campo in ("monto", "cuota", "numero_cuotas", "tea")
        if datos.get(campo)
        and float(datos[campo]) not in (en_meses if campo == "numero_cuotas" else conocidas)
    ]


def trae_un_prestamo(pregunta: str, previas: str = "") -> bool:
    """Dice si la pregunta trae números de un préstamo, sola o junto con las anteriores."""
    todo = f"{previas} {pregunta}"
    nuevos = [n for n in _leer(pregunta) if n >= MINIMO]
    return bool(nuevos and PRESTAMO.search(todo) and sum(n >= MINIMO for n in _leer(todo)) > 1)


def _leer(texto: str) -> set[float]:
    """Todos los números de un texto, en cifras o en letras ("cuarenta y cinco")."""
    texto = texto.lower()
    numeros = {valor for escrita in NUMERO.findall(texto) for valor, _ in _valores(escrita)}
    numeros |= {valor * 1000 for escrita in MILES.findall(texto) for valor, _ in _valores(escrita)}
    suma = 0
    for palabra in [*re.findall(r"[^\W\d_]+", texto), ""]:
        if palabra == "mil":
            suma = (suma or 1) * 1000
        elif palabra in EN_LETRAS:
            suma += EN_LETRAS[palabra]
        elif palabra != "y" and suma:
            numeros.add(float(suma))
            suma = 0
    return numeros


def _valores(escrita: str) -> set[tuple[float, int]]:
    """Lee un número con punto o con coma, y cuántos decimales tiene en cada caso.

    Nadie dice si "3.000" son tres mil o tres, así que se devuelven las dos lecturas.
    """
    valores = set()
    for miles, decimal in ((",", "."), (".", ",")):
        entero, *decimales = escrita.replace(miles, "").split(decimal)
        if len(decimales) <= 1:
            valores.add((float(".".join([entero, *decimales])), len("".join(decimales))))
    return valores
