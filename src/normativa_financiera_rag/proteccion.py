"""Cuida los datos de la persona y la forma del mensaje antes de que lleguen al modelo.

Una pregunta puede traer un DNI, una tarjeta o una clave que no hacen falta para responder. Se
tapan antes de buscar, de llamar al modelo y de escribir registros. Los nombres y las direcciones
no se detectan: no tienen una forma fija.
"""

import re

TAPADO = "***"

# Cada dato con su nombre, para poder avisarle a la persona qué se ocultó.
_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CLAVE = re.compile(
    r"\b(clave|contraseña|contrasena|pin|cvv|cvc|token|código de seguridad|codigo de seguridad)"
    r"((?: (?:de|del|la|el|mi|web|app|tarjeta|cuenta|internet|cajero|banco|secreta|digital))*"
    r"(?:\s*[:=]\s*| es | era | )\s*)((?=\S*\d)[^\s,.;]{3,})",
    re.IGNORECASE,
)
_CELULAR = re.compile(r"(?<![\d.,])(?:\+?51[ -]?)?9\d{2}[ -]?\d{3}[ -]?\d{3}(?!\d|[.,]\d)")
# Diez o más cifras seguidas, con espacios o guiones: una tarjeta, una cuenta o un CCI.
_NUMERO_LARGO = re.compile(r"(?<![\d.,])\d(?:[ -]?\d){9,}(?!\d|[.,]\d)")
_DNI = re.compile(r"(?<![\d.,])\d{8}(?!\d|[.,]\d)")
# "S/ 12000000" y "12000000 soles" son montos.
_PLATA_ANTES = re.compile(r"(?:s/\.?|\$)\s*$", re.IGNORECASE)
_PLATA_DESPUES = re.compile(r"\s*(?:soles|d[oó]lares)", re.IGNORECASE)

# El mensaje al modelo se arma con estas marcas. Si alguien las escribe, podría hacer pasar un
# texto suyo por una norma o por un resultado de la calculadora.
_MARCAS = re.compile(
    r"</?\s*(?:documentos?|calculo|cálculo|system|assistant)\b[^>]*>", re.IGNORECASE
)


def limpiar(texto: str) -> tuple[str, list[str]]:
    """Deja un texto listo para el modelo. Devuelve también qué datos personales se taparon."""
    ocultos: list[str] = []

    def tapar(nombre: str):
        def cambiar(encontrado: re.Match) -> str:
            todo, inicio, fin = encontrado.string, encontrado.start(), encontrado.end()
            if _PLATA_ANTES.search(todo[:inicio]) or _PLATA_DESPUES.match(todo[fin:]):
                return encontrado.group()
            ocultos.append(_que_numero(encontrado.group()) if nombre == "número" else nombre)
            return TAPADO

        return cambiar

    def tapar_clave(encontrado: re.Match) -> str:
        ocultos.append("clave")
        return f"{encontrado[1]}{encontrado[2]}{TAPADO}"

    texto = _MARCAS.sub(" ", texto).strip()
    texto = _CORREO.sub(tapar("correo"), texto)
    texto = _CLAVE.sub(tapar_clave, texto)
    texto = _CELULAR.sub(tapar("celular"), texto)
    texto = _NUMERO_LARGO.sub(tapar("número"), texto)
    texto = _DNI.sub(tapar("DNI"), texto)
    return texto, list(dict.fromkeys(ocultos))


def explicar_ocultos(ocultos: list[str]) -> str:
    """Le dice a la persona qué se tapó y por qué."""
    *primeros, ultimo = [f"tu {nombre}" for nombre in ocultos]
    lista = f"{', '.join(primeros)} y {ultimo}" if primeros else ultimo
    return f"Oculté {lista} antes de buscar. No hace falta que escribas esos datos."


def _que_numero(numero: str) -> str:
    """Distingue una tarjeta de una cuenta con el dígito de control (algoritmo de Luhn)."""
    cifras = [int(c) for c in numero if c.isdigit()]
    dobles = [d * 2 - 9 if d > 4 else d * 2 for d in cifras[-2::-2]]
    valida = (sum(cifras[-1::-2]) + sum(dobles)) % 10 == 0
    return "número de tarjeta" if 13 <= len(cifras) <= 19 and valida else "número de cuenta"
