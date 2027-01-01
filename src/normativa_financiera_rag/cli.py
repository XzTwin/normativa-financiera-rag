"""Comandos: rag servir, rag preguntar, rag indexar y rag corpus."""

import argparse
import logging
import threading
import webbrowser
from collections import Counter

from openai import OpenAIError

from normativa_financiera_rag import corpus
from normativa_financiera_rag.agente import Agente, _explicar
from normativa_financiera_rag.ajustes import Ajustes


def servir(argumentos: argparse.Namespace) -> None:
    """Abre la página en el navegador."""
    import uvicorn

    from normativa_financiera_rag.api import crear_app

    agente = _preparar()
    direccion = f"http://localhost:{argumentos.puerto}"
    print(f"\nListo: {direccion}\nPara apagarlo, presiona Ctrl+C.\n")
    if not argumentos.sin_navegador:
        threading.Timer(1, webbrowser.open, [direccion]).start()
    uvicorn.run(
        crear_app(agente), host=argumentos.host, port=argumentos.puerto, log_level="warning"
    )


def preguntar(argumentos: argparse.Namespace) -> None:
    """Responde una pregunta en la terminal."""
    respuesta = _preparar().responder(" ".join(argumentos.pregunta))
    if respuesta.aviso:
        print(f"Aviso: {respuesta.aviso}")
    print(f"\n{respuesta.texto}\n")
    for fuente in respuesta.fuentes:
        print(f"[{fuente.numero}] {fuente.norma}. {fuente.titulo}")
        print(f"    {fuente.url}")


def indexar(_: argparse.Namespace) -> None:
    """Calcula los vectores que falten para buscar por significado."""
    agente = _preparar()
    print("Listo." if agente.busca_por_significado else "No se pudo. Mira el aviso de arriba.")


def armar_corpus(_: argparse.Namespace) -> None:
    """Baja las normas otra vez y rehace corpus/articulos.jsonl."""
    ajustes = Ajustes()
    articulos = corpus.armar(ajustes.corpus.parent, ajustes.datos / "originales")
    corpus.guardar(articulos, ajustes.corpus)
    for norma, cuantos in Counter(a.norma for a in articulos).items():
        print(f"{cuantos:4} artículos de {norma}")


def _preparar() -> Agente:
    agente = Agente()
    if not agente.modelo:
        print("Sin clave en el archivo .env: solo voy a buscar artículos, sin redactar respuestas.")
    elif not agente.busca_por_significado:
        print("Preparando la búsqueda por significado. Solo pasa la primera vez:")
        try:
            agente.modelo.crear_vectores(agente.articulos, agente.buscador.trozos, print)
            agente.cargar_vectores()
        except OpenAIError as error:
            print(f"{_explicar(error)}\nSigo con la búsqueda por palabras.")
    return agente


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    parser = argparse.ArgumentParser(prog="rag", description="Derechos del usuario financiero")
    comandos = parser.add_subparsers(required=True, metavar="comando")

    comando = comandos.add_parser("servir", help=servir.__doc__)
    comando.add_argument("--puerto", type=int, default=8000)
    comando.add_argument("--host", default="127.0.0.1")
    comando.add_argument("--sin-navegador", action="store_true")
    comando.set_defaults(accion=servir)

    comando = comandos.add_parser("preguntar", help=preguntar.__doc__)
    comando.add_argument("pregunta", nargs="+")
    comando.set_defaults(accion=preguntar)

    comandos.add_parser("indexar", help=indexar.__doc__).set_defaults(accion=indexar)
    comandos.add_parser("corpus", help=armar_corpus.__doc__).set_defaults(accion=armar_corpus)

    argumentos = parser.parse_args()
    argumentos.accion(argumentos)
