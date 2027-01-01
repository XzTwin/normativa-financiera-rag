"""Preguntas de ejemplo para cada parte de las normas, escritas por un modelo.

Un artículo se titula "Cómputo de plazos" y la gente pregunta "¿cuánto se demora el banco en
responder mi reclamo?". Junto a cada trozo se guardan unas preguntas de la calle que ese trozo
responde, y la búsqueda también mira ahí. El modelo las escribe una sola vez, leyendo solo la
norma: no conoce las preguntas de evaluacion/.
"""

import json
import re
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from normativa_financiera_rag.buscador import Trozo, huella
from normativa_financiera_rag.corpus import Articulo
from normativa_financiera_rag.modelo import Modelo

A_LA_VEZ = 4
PEDIDO = """\
{norma}. {titulo}

{texto}

---
Escribe 4 preguntas que haría un cliente de un banco y que el texto de arriba responde. Escríbelas
como en un chat, cortas y con palabras de todos los días: la persona cuenta lo que le pasó o lo que
quiere hacer, y no conoce los términos de la norma. No menciones artículos, normas ni "la empresa":
di "el banco". Una pregunta por línea, sin números. Si el texto no le sirve de nada a un cliente,
escribe solo NINGUNA."""


def cargar(archivo: Path) -> dict[str, str]:
    """Lee las preguntas guardadas, por la huella del trozo. Si la norma cambia, ya no aplican."""
    if not archivo.exists():
        return {}
    lineas = [json.loads(linea) for linea in archivo.read_text("utf-8").splitlines()]
    return {linea["huella"]: "\n".join(linea["preguntas"]) for linea in lineas}


def escribir(
    articulos: Sequence[Articulo],
    trozos: Sequence[Trozo],
    modelo: Modelo,
    archivo: Path,
    avisar: Callable[[str], None],
) -> None:
    """Le pide al modelo las preguntas de los trozos que todavía no tienen y las va guardando."""
    hechas = cargar(archivo)
    faltan = [trozo for trozo in trozos if huella(trozo.texto) not in hechas]

    def pedir(trozo: Trozo) -> dict:
        articulo = articulos[trozo.articulo]
        pedido = PEDIDO.format(norma=articulo.norma, titulo=articulo.titulo, texto=trozo.texto)
        completa = modelo.conversar([{"role": "user", "content": pedido}], [])
        preguntas = _separar(completa.choices[0].message.content or "")
        return {"id": articulo.id, "huella": huella(trozo.texto), "preguntas": preguntas}

    with archivo.open("a", encoding="utf-8") as abierto, ThreadPoolExecutor(A_LA_VEZ) as grupo:
        for numero, linea in enumerate(grupo.map(pedir, faltan), start=1):
            abierto.write(json.dumps(linea, ensure_ascii=False) + "\n")
            abierto.flush()
            avisar(f"{numero} de {len(faltan)}  {linea['id']}")


def _separar(escrito: str) -> list[str]:
    lineas = [re.sub(r"^[\s*•\-\d.)]+", "", linea).strip() for linea in escrito.splitlines()]
    return [linea for linea in lineas if linea and "NINGUNA" not in linea.upper()][:4]
