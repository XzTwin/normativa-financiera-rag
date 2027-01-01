"""Mide si el asistente encuentra la norma correcta y si responde bien.

Las preguntas están en evaluacion/preguntas.toml, cada una con los artículos que la responden y
lo que tendría que decir. Medir la búsqueda es gratis y tarda segundos. Medir las respuestas usa
el modelo, así que tarda varios minutos.
"""

import json
import re
import time
import tomllib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from normativa_financiera_rag.agente import LIMITE_DE_USO, Agente, Respuesta, Turno
from normativa_financiera_rag.buscador import Resultado, sin_tildes
from normativa_financiera_rag.cifras import menciona

ESPERA = 30  # segundos, cuando el servicio pide ir más lento
INTENTOS = 6

INSTRUCCIONES_JUEZ = """\
Revisas las respuestas de un asistente sobre derechos del usuario financiero en el Perú. Compara
su respuesta con la correcta, que ya fue comprobada en la norma.

En la primera línea escribe solo una de estas palabras:
CORRECTA si dice lo esencial de la respuesta correcta. Puede traer más detalles o decirlo de otra
forma.
INCOMPLETA si va en el sentido correcto, pero le falta algo que cambia lo que la persona haría.
INCORRECTA si contradice la respuesta correcta o no contesta lo que se preguntó.

En la segunda línea explica por qué, en una oración."""


@dataclass(frozen=True)
class Caso:
    """Una pregunta con su respuesta conocida. Los campos están explicados en preguntas.toml."""

    texto: str
    tipo: str = "norma"
    grupo: str = "ajuste"
    articulos: Sequence[str] = ()
    respuesta: str = ""
    datos: Sequence[str] = ()
    prohibido: Sequence[str] = ()
    calculo: dict | None = None
    antes: Sequence[str] = ()

    @property
    def historial(self) -> list[Turno]:
        return [Turno(*self.antes)] if self.antes else []


@dataclass
class Revision:
    """Cómo le fue a una pregunta."""

    caso: Caso
    respuesta: Respuesta
    problemas: list[str]
    nota: str = ""
    razon: str = ""


def cargar_casos(archivo: Path) -> list[Caso]:
    with archivo.open("rb") as abierto:
        return [Caso(**datos) for datos in tomllib.load(abierto)["pregunta"]]


def medir_busqueda(
    casos: Sequence[Caso], encontrar: Callable[[str, list[Turno]], list[Resultado]]
) -> dict[str, int | None]:
    """Devuelve en qué puesto salió el primer artículo correcto de cada pregunta."""
    puestos = {}
    for caso in casos:
        ids = [r.articulo.id for r in encontrar(caso.texto, caso.historial)]
        aciertos = [puesto for puesto, i in enumerate(ids, start=1) if i in caso.articulos]
        puestos[caso.texto] = min(aciertos, default=None)
    return puestos


def acierto(puestos: Sequence[int | None], hasta: int) -> float:
    """Qué parte de las preguntas tuvo un artículo correcto entre los primeros."""
    return sum(p is not None and p <= hasta for p in puestos) / len(puestos)


def revisar(caso: Caso, respuesta: Respuesta) -> list[str]:
    """Compara la respuesta con lo que se sabe y devuelve lo que salió mal."""
    if respuesta.modo == "busqueda":
        return [respuesta.aviso]
    problemas = []
    if caso.tipo == "fuera" and respuesta.modo != "sin_respuesta":
        problemas.append("contestó algo que no le toca")
    if caso.articulos and not {f.id for f in respuesta.fuentes} & set(caso.articulos):
        problemas.append("no citó un artículo que responda la pregunta")
    for dato in caso.datos:
        if not any(_dice(respuesta.texto, forma) for forma in dato.split("|")):
            problemas.append(f"no dijo: {dato}")
    for frase in caso.prohibido:
        if _dice(respuesta.texto, frase):
            problemas.append(f"no debía decir: {frase}")
    if caso.calculo is not None:
        problemas += _revisar_calculo(caso.calculo, respuesta)
    return problemas


def _revisar_calculo(esperado: dict, respuesta: Respuesta) -> list[str]:
    resultados = [calculo["resultado"] for calculo in respuesta.calculos]
    if not esperado:
        return ["calculó sin tener los datos"] if resultados else []
    if not any(_contiene(resultado, esperado) for resultado in resultados):
        return ["la cuenta no es la correcta" if resultados else "no usó la calculadora"]
    calladas = [str(c) for c in _cifras(esperado) if not menciona(respuesta.texto, c)]
    return [f"no dijo el resultado: {', '.join(calladas)}"] if calladas else []


def _contiene(completo: dict, parte: dict) -> bool:
    return all(
        _contiene(completo.get(clave, {}), valor)
        if isinstance(valor, dict)
        else completo.get(clave) == valor
        for clave, valor in parte.items()
    )


def _cifras(datos: dict) -> Iterator[float]:
    for valor in datos.values():
        if isinstance(valor, dict):
            yield from _cifras(valor)
        elif not isinstance(valor, str):
            yield valor


def _dice(texto: str, frase: str) -> bool:
    """Busca una frase sin mirar tildes ni signos. "5 días" no aparece en "15 días"."""
    return f" {_simple(frase)}" in f" {_simple(texto)}"


def _simple(texto: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", sin_tildes(texto.lower())))


def medir_respuestas(
    casos: Sequence[Caso], agente: Agente, con_juez: bool, avisar: Callable[[str], None]
) -> list[Revision]:
    """Hace cada pregunta al asistente y la revisa."""
    revisiones = []
    for numero, caso in enumerate(casos, start=1):
        respuesta = _con_paciencia(caso, agente, avisar)
        revision = Revision(caso, respuesta, revisar(caso, respuesta))
        if con_juez and caso.respuesta and respuesta.modo != "busqueda":
            revision.nota, revision.razon = _juzgar(caso, respuesta, agente)
        revisiones.append(revision)
        marca = "; ".join(revision.problemas) or "bien"
        avisar(f"{numero:3} de {len(casos)}  {caso.texto[:60]!r}: {marca}")
    return revisiones


def _con_paciencia(caso: Caso, agente: Agente, avisar: Callable[[str], None]) -> Respuesta:
    """Espera cuando el servicio gratuito pide ir más lento."""
    for _ in range(INTENTOS):
        respuesta = agente.responder(caso.texto, caso.historial)
        if LIMITE_DE_USO not in respuesta.aviso:
            break
        avisar(f"  El servicio pide ir más lento. Espero {ESPERA} segundos.")
        time.sleep(ESPERA)
    return respuesta


def _juzgar(caso: Caso, respuesta: Respuesta, agente: Agente) -> tuple[str, str]:
    """Le pide a un modelo que compare la respuesta con la correcta."""
    pedido = (
        f"Pregunta: {caso.texto}\n\nRespuesta correcta: {caso.respuesta}\n\n"
        f"Respuesta del asistente: {respuesta.texto}"
    )
    mensajes = [
        {"role": "system", "content": INSTRUCCIONES_JUEZ},
        {"role": "user", "content": pedido},
    ]
    escrito = agente.modelo.conversar(mensajes, []).choices[0].message.content or ""
    nota, _, razon = escrito.strip().partition("\n")
    nota = re.sub(r"\W", "", nota).lower()
    return (nota, razon.strip()) if nota in ("correcta", "incompleta", "incorrecta") else ("", "")


def tabla_de_busqueda(casos: Sequence[Caso], medidas: dict[str, dict[str, int | None]]) -> str:
    """Arma la tabla de la búsqueda. Una fila por cada forma de buscar y grupo de preguntas."""
    filas = [
        "| Búsqueda | Preguntas | Primero | Entre los 3 | Entre los 6 |",
        "|---|---|---|---|---|",
    ]
    for nombre, puestos in medidas.items():
        for grupo in dict.fromkeys(caso.grupo for caso in casos):
            suyos = [puestos[caso.texto] for caso in casos if caso.grupo == grupo]
            notas = " | ".join(f"{acierto(suyos, hasta):.0%}" for hasta in (1, 3, 6))
            filas.append(f"| {nombre} | {len(suyos)} de {grupo} | {notas} |")
    return "\n".join(filas)


def tabla_de_respuestas(revisiones: Sequence[Revision]) -> str:
    """Arma la tabla de las respuestas, con una fila por tipo de pregunta."""
    por_tipo = defaultdict(list)
    for revision in revisiones:
        por_tipo[revision.caso.tipo].append(revision)
    filas = ["| Preguntas | Pasaron todo | Notas del juez |", "|---|---|---|"]
    for tipo, suyas in por_tipo.items():
        bien = sum(not r.problemas for r in suyas)
        notas = Counter(r.nota for r in suyas if r.nota)
        juez = ", ".join(f"{cuantas} {nota}" for nota, cuantas in notas.most_common()) or "-"
        filas.append(f"| {tipo} | {bien} de {len(suyas)} ({bien / len(suyas):.0%}) | {juez} |")
    segundos = sorted(r.respuesta.segundos for r in revisiones)
    lento = segundos[min(len(segundos) - 1, int(len(segundos) * 0.95))]
    leidos = sum(r.respuesta.tokens.entrada for r in revisiones) / len(revisiones)
    escritos = sum(r.respuesta.tokens.salida for r in revisiones) / len(revisiones)
    filas += ["", f"Tiempo por respuesta: {median(segundos):.1f} s la mitad, {lento:.1f} s el 95%."]
    filas.append(f"Tokens por respuesta: lee {leidos:,.0f} y escribe {escritos:,.0f} en promedio.")
    return "\n".join(filas)


def guardar(revisiones: Sequence[Revision], modelo: str, archivo: Path) -> None:
    """Guarda cada respuesta con su revisión, para poder leerlas y comparar entre versiones."""
    filas = [
        {
            "pregunta": r.caso.texto,
            "tipo": r.caso.tipo,
            "grupo": r.caso.grupo,
            "problemas": r.problemas,
            "nota": r.nota,
            "razon": r.razon,
            "respuesta": r.respuesta.texto,
            "citas": [f.id for f in r.respuesta.fuentes],
            "calculos": r.respuesta.calculos,
            "tokens": asdict(r.respuesta.tokens),
            "segundos": r.respuesta.segundos,
        }
        for r in revisiones
    ]
    archivo.parent.mkdir(parents=True, exist_ok=True)
    contenido = {"modelo": modelo, "respuestas": filas}
    archivo.write_text(json.dumps(contenido, ensure_ascii=False, indent=1), encoding="utf-8")
