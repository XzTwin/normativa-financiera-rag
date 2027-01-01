"""Comandos: rag servir, preguntar, evaluar, indexar, ejemplos y corpus."""

import argparse
import logging
import threading
import webbrowser
from collections import Counter

from openai import OpenAIError
from pydantic import SecretStr

from normativa_financiera_rag import corpus, ejemplos, evaluacion, telemetria
from normativa_financiera_rag.agente import Agente, _explicar
from normativa_financiera_rag.ajustes import RAIZ, Ajustes


def servir(argumentos: argparse.Namespace) -> None:
    """Abre la página en el navegador."""
    import uvicorn

    telemetria.activar()
    from normativa_financiera_rag.api import crear_app, uso

    uso.setLevel(logging.INFO)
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
    if not agente.busca_por_significado:
        raise SystemExit("No se pudo. Mira el aviso de arriba.")
    print("Listo.")


def evaluar(argumentos: argparse.Namespace) -> None:
    """Mide la búsqueda con las preguntas de evaluacion/. Con --respuestas, también al modelo."""
    casos = evaluacion.cargar_casos(RAIZ / "evaluacion" / "preguntas.toml")
    normas = [caso for caso in casos if caso.tipo == "norma"]
    ajustes = Ajustes()
    agente = Agente(ajustes)
    por_palabras = Agente(ajustes.model_copy(update={"api_key": SecretStr("")}))
    medidas = {"Por palabras": evaluacion.medir_busqueda(normas, por_palabras.encontrar)}
    if agente.busca_por_significado:
        nombre = "Por palabras y significado"
        medidas[nombre] = evaluacion.medir_busqueda(normas, agente.encontrar)
        if ajustes.ai_search:
            medidas["Azure AI Search"] = evaluacion.medir_busqueda(
                normas, _con_ai_search(agente).encontrar
            )
    print(evaluacion.tabla_de_busqueda(normas, medidas))

    if not argumentos.respuestas:
        return
    if not agente.modelo:
        print("\nPara medir las respuestas hace falta RAG_API_KEY en el archivo .env.")
        return
    elegidos = casos[:: max(1, len(casos) // argumentos.cuantas)] if argumentos.cuantas else casos
    print(f"\nAhora {len(elegidos)} preguntas al modelo {ajustes.modelo_chat}:\n")
    revisiones = evaluacion.medir_respuestas(elegidos, agente, argumentos.juez, print)
    archivo = RAIZ / "evaluacion" / "resultados" / f"{ajustes.modelo_chat.replace('/', '-')}.json"
    evaluacion.guardar(revisiones, ajustes.modelo_chat, archivo)
    print(f"\n{evaluacion.tabla_de_respuestas(revisiones)}\n\nEl detalle está en {archivo}")
    bien = 100 * sum(not revision.problemas for revision in revisiones) / len(revisiones)
    if argumentos.minimo and bien < argumentos.minimo:
        raise SystemExit(f"Solo {bien:.0f}% pasaron todo y el mínimo es {argumentos.minimo}%.")


def _con_ai_search(agente: Agente) -> Agente:
    """Otro agente igual, que busca en Azure AI Search."""
    from normativa_financiera_rag.buscador_azure import BuscadorAzure, conexion

    otro = Agente(agente.ajustes, agente.modelo)
    otro.buscador = BuscadorAzure(
        agente.articulos,
        agente.buscador.vectores,
        ejemplos.cargar(agente.ajustes.ejemplos),
        conexion(agente.ajustes.ai_search),
    )
    otro.buscador.subir()
    return otro


def escribir_ejemplos(_: argparse.Namespace) -> None:
    """Le pide al modelo preguntas de ejemplo para las partes de la norma que no tienen."""
    agente = Agente()
    if not agente.modelo:
        print("Para esto hace falta RAG_API_KEY en el archivo .env.")
        return
    trozos, archivo = agente.buscador.trozos, agente.ajustes.ejemplos
    ejemplos.escribir(agente.articulos, trozos, agente.modelo, archivo, print)
    print("Listo. Corre rag indexar para que la búsqueda por significado también las use.")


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

    comando = comandos.add_parser("evaluar", help=evaluar.__doc__)
    comando.add_argument("--respuestas", action="store_true", help="pregunta también al modelo")
    comando.add_argument("--juez", action="store_true", help="otro modelo revisa cada respuesta")
    comando.add_argument("--cuantas", type=int, help="solo una muestra de este tamaño")
    comando.add_argument("--minimo", type=int, help="falla si pasan menos de este porcentaje")
    comando.set_defaults(accion=evaluar)

    comandos.add_parser("indexar", help=indexar.__doc__).set_defaults(accion=indexar)
    comandos.add_parser("ejemplos", help=escribir_ejemplos.__doc__).set_defaults(
        accion=escribir_ejemplos
    )
    comandos.add_parser("corpus", help=armar_corpus.__doc__).set_defaults(accion=armar_corpus)

    argumentos = parser.parse_args()
    argumentos.accion(argumentos)
