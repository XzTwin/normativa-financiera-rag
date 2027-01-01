"""Encuentra los artículos que hablan de lo que se pregunta.

Junta dos búsquedas. BM25 compara palabras y acierta con términos exactos, como "membresía".
Los embeddings comparan significado y aciertan cuando la persona lo dice con otras palabras.
RRF une las dos listas mirando solo el puesto de cada resultado. El significado pesa más: las
preguntas de evaluacion/ mostraron que, con el mismo peso, las palabras lo estorbaban.
"""

import hashlib
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import log

import numpy as np
import snowballstemmer

from normativa_financiera_rag.corpus import Articulo

LARGO_TROZO = 1200  # caracteres por trozo al buscar
LARGO_LECTURA = 4500  # caracteres por artículo que lee el modelo
CANDIDATOS = 40
K_RRF = 10
PESO_PALABRAS = 0.3  # el significado pesa 1

VACIAS = set(
    "a al algo ante como con cual cuando de del desde donde e el ella ellos en entre era es esa "
    "ese eso esta este esto estos fue ha han hasta hay la las le les lo los me mi mis muy no nos "
    "o para pero por porque puede pueden puedo que quien se ser si sin sobre son su sus tambien "
    "te tengo tiene todo tu tus un una uno unos y ya yo".split()
)
# Lo que dice la gente y cómo lo escribe la norma. "Cancelar" vale también para "cancelo".
SINONIMOS = {
    "banco": "empresa",
    "préstamo": "crédito",
    "plata": "dinero monto",
    "clonar": "fraude operaciones reconocidas",
    "robar": "sustracción operaciones responsabilidad",
    "estafar": "fraude operaciones reconocidas",
    "queja": "reclamo",
    "antes": "anticipado",
    "demora": "plazo",
    "membresía": "comisión",
    "cerrar": "resolución contractual contrato",
    "cierro": "resolución contractual contrato",
    "cancelar": "resolución contractual contrato",
    "negar": "denegatoria solicitud",
    "rechazar": "denegatoria solicitud",
    "infocorp": "centrales riesgo",
}

# Lo mismo, cuando hace falta más de una palabra para entenderlo.
FRASES = {
    r"\b(pag\w+|abon\w+) (de )?mas\b": "pago anticipado adelanto cuotas",
    r"\bpor adelantado\b": "pago anticipado adelanto cuotas",
}

_stemmer = snowballstemmer.stemmer("spanish")


def sin_tildes(texto: str) -> str:
    """Quita las tildes: "comisión" y "comision" tienen que encontrarse."""
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def palabras(texto: str) -> list[str]:
    """Separa un texto en palabras, sin las que no dicen nada (de, la, que)."""
    encontradas = re.findall(r"[^\W_]+", texto.lower())
    return [p for p in encontradas if sin_tildes(p) not in VACIAS]


def raices(lista: list[str]) -> list[str]:
    """Deja solo la raíz de cada palabra: "comisiones" y "comisión" pasan a ser la misma."""
    # El stemmer cree que "reclamos" es un verbo, como "pagamos", y lo separa de "reclamo".
    singulares = [re.sub(r"^(reclam|pr[eé]stam|tram)os$", r"\1o", p) for p in lista]
    return [sin_tildes(p) for p in _stemmer.stemWords(singulares)]


_SINONIMOS = {raices([palabra])[0]: raices(otras.split()) for palabra, otras in SINONIMOS.items()}


@dataclass(frozen=True)
class Trozo:
    """Una parte de un artículo. Se busca por trozos, pero se lee el artículo."""

    articulo: int
    orden: int
    texto: str
    ejemplos: str = ""  # preguntas de la calle que responde (ver ejemplos.py)

    @property
    def para_buscar(self) -> str:
        return f"{self.texto}\n{self.ejemplos}".strip()


@dataclass(frozen=True)
class Resultado:
    articulo: Articulo
    texto: str
    puntaje: float


def huella(texto: str) -> str:
    """Identifica un texto. Si cambia aunque sea una letra, la huella es otra."""
    return hashlib.sha256(texto.encode()).hexdigest()


def trocear(
    articulos: Sequence[Articulo], ejemplos: Mapping[str, str] | None = None
) -> list[Trozo]:
    """Parte los artículos largos en trozos, sin cortar un inciso por la mitad."""
    ejemplos = ejemplos or {}
    trozos = []
    for i, articulo in enumerate(articulos):
        grupos = [""]
        for parrafo in articulo.texto.split("\n"):
            if grupos[-1] and len(grupos[-1]) + len(parrafo) > LARGO_TROZO:
                grupos.append("")
            grupos[-1] = f"{grupos[-1]}\n{parrafo}".strip()
        trozos += [
            Trozo(i, orden, texto, ejemplos.get(huella(texto), ""))
            for orden, texto in enumerate(grupos)
        ]
    return trozos


class BM25:
    """Puntúa cada texto según las palabras que comparte con la consulta.

    Una palabra rara vale más que una común, y repetirla muchas veces suma cada vez menos.
    """

    def __init__(self, textos: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.cuentas = [Counter(t) for t in textos]
        largos = np.array([len(t) for t in textos], dtype=float)
        self.freno = k1 * (1 - b + b * largos / largos.mean())
        en_cuantos = Counter(p for cuenta in self.cuentas for p in cuenta)
        n = len(textos)
        self.rareza = {p: log(1 + (n - c + 0.5) / (c + 0.5)) for p, c in en_cuantos.items()}

    def puntajes(self, consulta: list[str]) -> np.ndarray:
        total = np.zeros(len(self.cuentas))
        for palabra in set(consulta) & self.rareza.keys():
            veces = np.array([cuenta[palabra] for cuenta in self.cuentas], dtype=float)
            total += self.rareza[palabra] * veces * (self.k1 + 1) / (veces + self.freno)
        return total


class Buscador:
    def __init__(
        self,
        articulos: Sequence[Articulo],
        vectores: np.ndarray | None = None,
        ejemplos: Mapping[str, str] | None = None,
    ):
        self.articulos = articulos
        self.trozos = trocear(articulos, ejemplos)
        self.vectores = vectores
        textos = [
            palabras(
                f"{articulos[t.articulo].titulo}\n{articulos[t.articulo].seccion}\n{t.para_buscar}"
            )
            for t in self.trozos
        ]
        # "interes" sin tilde se busca como "interés", que es como aparece en las normas.
        self.escritura: dict[str, str] = {}
        for palabra, _ in Counter(p for t in textos for p in t).most_common():
            self.escritura.setdefault(sin_tildes(palabra), palabra)
        self.bm25 = BM25([raices(t) for t in textos])

    def _terminos(self, consulta: str) -> list[str]:
        simple = sin_tildes(consulta.lower())
        frases = " ".join(otras for frase, otras in FRASES.items() if re.search(frase, simple))
        escritas = [self.escritura.get(sin_tildes(p), p) for p in palabras(consulta)]
        propias = raices(escritas + frases.split())
        return propias + [raiz for propia in propias for raiz in _SINONIMOS.get(propia, [])]

    def buscar(
        self, consulta: str, cuantos: int = 6, vector: np.ndarray | None = None
    ) -> list[Resultado]:
        """Devuelve los artículos más cercanos a la consulta, del mejor al menos bueno."""
        puntos = self.puntuar(consulta, vector)
        por_articulo: dict[int, list[int]] = defaultdict(list)
        for trozo in sorted(puntos, key=puntos.get, reverse=True):
            por_articulo[self.trozos[trozo].articulo].append(trozo)
        return [
            Resultado(self.articulos[i], self._para_leer(trozos), puntos[trozos[0]])
            for i, trozos in list(por_articulo.items())[:cuantos]
        ]

    def puntuar(self, consulta: str, vector: np.ndarray | None) -> dict[int, float]:
        """Junta las dos búsquedas en un puntaje por trozo."""
        listas = [(PESO_PALABRAS, _mejores(self.bm25.puntajes(self._terminos(consulta))))]
        if vector is not None and self.vectores is not None:
            listas.append((1, _mejores(self.vectores @ vector)))

        puntos: dict[int, float] = defaultdict(float)
        for peso, lista in listas:
            for puesto, trozo in enumerate(lista, start=1):
                puntos[trozo] += peso / (K_RRF + puesto)
        return puntos

    def _para_leer(self, encontrados: list[int]) -> str:
        """Arma el texto que leerá el modelo: el artículo entero o, si es largo, lo mejor."""
        indice = self.trozos[encontrados[0]].articulo
        completo = self.articulos[indice].texto
        if len(completo) <= LARGO_LECTURA:
            return completo

        elegidos: list[int] = []
        vecinos = [t for e in encontrados for t in (e, e - 1, e + 1)]
        for t in vecinos:
            es_del_articulo = 0 <= t < len(self.trozos) and self.trozos[t].articulo == indice
            if not es_del_articulo or t in elegidos:
                continue
            if sum(len(self.trozos[e].texto) for e in [*elegidos, t]) > LARGO_LECTURA:
                break
            elegidos.append(t)

        partes, anterior = [], -1
        for t in sorted(elegidos or encontrados[:1]):
            if self.trozos[t].orden != anterior + 1:
                partes.append("[...]")
            partes.append(self.trozos[t].texto)
            anterior = self.trozos[t].orden
        if (t + 1) < len(self.trozos) and self.trozos[t + 1].articulo == indice:
            partes.append("[...]")
        return "\n".join(partes)


def _mejores(puntajes: np.ndarray) -> list[int]:
    orden = np.argsort(-puntajes, kind="stable")[:CANDIDATOS]
    return [int(i) for i in orden if puntajes[i] > 0]
