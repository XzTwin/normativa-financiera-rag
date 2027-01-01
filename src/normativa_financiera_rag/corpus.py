"""Arma el corpus: baja cada norma, le saca el texto y la separa por artículos.

Se corre con `uv run rag corpus` y usa tres archivos de la carpeta corpus/:

- fuentes.toml: qué documentos oficiales bajar y cómo leer cada uno.
- tablas.toml: los anexos que son tablas, porque un PDF no guarda filas ni columnas.
- cambios.toml: lo que la SBS modificó después de publicar su último texto ordenado.

El resultado es articulos.jsonl, con una línea por artículo. Va en el repo, así que para usar el
asistente no hace falta volver a correr esto.
"""

import json
import re
import tomllib
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import NamedTuple

ORDINALES = (
    "Primera|Segunda|Tercera|Cuarta|Quinta|Sexta|S[ée]p?tima|Octava|Novena|"
    "D[ée]cima(?: (?:Primera|Segunda|Tercera|Cuarta|Quinta|Sexta|S[ée]p?tima))?|"
    "Und[ée]cima|Duod[ée]cima|[ÚU]nica"
)
ARTICULO = re.compile(r"^[“\"]?Art[íi]culo\s+([IVX]+|\d+(?:-[A-Z])?)\s*[°º]?\s*[.\-–]+\s*(.*)$")
DISPOSICION = re.compile(rf"^({ORDINALES})\s*[.\-–]+\s*(.*)$", re.IGNORECASE)
ANEXO = re.compile(r"^ANEXO\s+(?:N[°º]\s*)?(\d+(?:\s*[\-–]\s*[A-Z])?)\b[\s.\-–:]*(.*)$")
NIVEL = re.compile(r"^(T[ÍI]TULO|CAP[ÍI]TULO|SUBCAP[ÍI]TULO)\s+(?:PRELIMINAR|[IVX]+)$")
DISPOSICIONES = re.compile(r"^DISPOSICI[OÓ]N(?:ES)?\s+(?:COMPLEMENTARIA|FINAL|TRANSITORIA)")
PARA_ID = str.maketrans("áéíóú ", "aeiou-")
# "4.2 Los reclamos", "a) La red", "(i) Existe" o "- Otros": cada uno va en su propia línea.
INCISO = re.compile(
    r"^(?:\d+(?:\.\d+)*(?:-[A-Z])?[.)]?\s+[^\sa-záéíóúñ]|(?:[a-zñ]|\(?[ivx]+)[.)]\s|[−•\-]\s)"
)


@dataclass(frozen=True)
class Articulo:
    id: str
    norma: str
    titulo: str
    seccion: str
    texto: str
    url: str
    actualizado: str
    nota: str = ""


class Linea(NamedTuple):
    """Una línea del PDF. Los títulos se reconocen porque empiezan en negrita."""

    negrita: str
    normal: str

    @property
    def texto(self) -> str:
        return f"{self.negrita} {self.normal}".strip()

    @property
    def es_titulo(self) -> bool:
        return bool(self.negrita) and not self.normal and not INCISO.match(self.negrita)


def bajar(fuente: dict, carpeta: Path) -> Path:
    """Descarga el documento original, salvo que ya esté en la carpeta."""
    destino = carpeta / f"{fuente['id']}.pdf"
    if not destino.exists():
        carpeta.mkdir(parents=True, exist_ok=True)
        pedido = urllib.request.Request(fuente["url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pedido, timeout=60) as respuesta:
            destino.write_bytes(respuesta.read())
    return destino


def leer_pdf(ruta: Path, letra: list[float], columnas: int = 1) -> list[Linea]:
    """Saca las líneas de un PDF, columna por columna.

    `letra` es el tamaño mínimo y máximo del texto de la norma. Lo que esté fuera de ese rango
    son notas al pie, llamadas, encabezados y números de página.
    """
    import pdfplumber

    minima, maxima = letra
    lineas = []
    with pdfplumber.open(ruta) as pdf:
        for pagina in pdf.pages:
            ancho = pagina.width / columnas
            for n in range(columnas):
                columna = pagina.crop((n * ancho, 0, (n + 1) * ancho, pagina.height))
                cuerpo = columna.filter(
                    lambda x: x["object_type"] != "char" or minima <= x["size"] <= maxima
                )
                lineas += [_separar_negrita(x) for x in cuerpo.extract_text_lines()]
    return lineas


def _separar_negrita(linea: dict) -> Linea:
    texto = linea["text"]
    letras = ["Bold" in x["fontname"] for x in linea["chars"] if not x["text"].isspace()]
    if sum(letras) > 0.9 * len(letras):  # a veces una letra suelta del título no está en negrita
        return Linea(texto, "")
    posiciones = [i for i, letra in enumerate(texto) if not letra.isspace()]
    corte = posiciones[letras.index(False)]
    return Linea(texto[:corte].strip(), texto[corte:].strip())


def _en_lista(clave: str, lista: str) -> bool:
    """Busca un artículo en una lista como "iv 1-3 90". El 90 incluye al 90-A."""
    numero = re.match(r"\d+", clave)
    for parte in lista.split():
        rango = re.fullmatch(r"(\d+)(?:-(\d+))?", parte)
        if parte == clave:
            return True
        if numero and rango and int(rango[1]) <= int(numero[0]) <= int(rango[2] or rango[1]):
            return True
    return False


def recortar(lineas: list[Linea], tramos: list[list[str]]) -> list[Linea]:
    """Se queda con lo que está entre dos frases: el reglamento, sin los considerandos."""
    elegidas: list[Linea] = []
    i = 0
    for desde, hasta in tramos:
        while not lineas[i].texto.startswith(desde):
            i += 1
        while i < len(lineas) and not (hasta and lineas[i].texto.startswith(hasta)):
            elegidas.append(lineas[i])
            i += 1
    return elegidas


def unir_parrafos(lineas: Iterable[str]) -> str:
    """Junta las líneas cortadas por el ancho de la página. Cada inciso queda en su línea."""
    parrafos: list[str] = []
    for linea in lineas:
        linea = linea.removeprefix("“ ")
        termino = parrafos and parrafos[-1].endswith((".", ":", ";", "”")) and linea[0].isupper()
        if not parrafos or termino or INCISO.match(linea):
            parrafos.append(linea)
        else:
            parrafos[-1] += f" {linea}"
    # El Peruano pone entre comillas lo que se modificó, y a veces solo queda la que cierra.
    return "\n".join(
        re.sub(r"”(\.?)$", r"\1", p) if p.count("”") > p.count("“") else p for p in parrafos
    )


def _encabezado(linea: Linea, disposicion: str) -> tuple[str, str, str] | None:
    """Reconoce dónde empieza un artículo, una disposición o un anexo: (clave, nombre, título)."""
    if m := ARTICULO.match(linea.negrita):
        return m[1].lower(), f"Artículo {m[1]}", m[2]
    if m := ANEXO.match(linea.negrita):
        numero = re.sub(r"\s*[\-–]\s*", "-", m[1])
        return f"anexo-{numero.lower()}", f"Anexo {numero}", m[2]
    if m := DISPOSICION.match(linea.negrita):
        clave = f"disposicion-{disposicion}-{m[1]}".lower().translate(PARA_ID)
        return clave, f"{m[1].capitalize()} Disposición {disposicion.capitalize()}", m[2]
    return None


def separar(lineas: list[Linea], fuente: dict) -> list[Articulo]:
    """Corta la norma en artículos y anota en qué título y capítulo está cada uno."""
    articulos: list[Articulo] = []
    seccion: dict[str, str] = {}
    disposicion = ""  # "final" o "transitoria", cuando ya se llegó a esa parte
    i = 0

    def es_corte(linea: Linea) -> bool:
        patrones = (NIVEL, DISPOSICIONES)
        return bool(
            _encabezado(linea, disposicion) or any(p.match(linea.negrita) for p in patrones)
        )

    def tomar(sigue: Callable[[Linea], bool]) -> list[str]:
        nonlocal i
        tomadas = []
        while i < len(lineas) and sigue(lineas[i]) and not es_corte(lineas[i]):
            tomadas.append(lineas[i].texto)
            i += 1
        return tomadas

    while i < len(lineas):
        linea = lineas[i]
        i += 1
        if m := NIVEL.match(linea.negrita):
            nivel = m[1].replace("Í", "I")
            if nivel == "TITULO":
                seccion.clear()
            if nivel == "CAPITULO":
                seccion.pop("SUBCAPITULO", None)
            seccion[nivel] = " ".join(tomar(lambda x: x.es_titulo)).capitalize()
        elif DISPOSICIONES.match(linea.negrita):
            nombre = " ".join([linea.texto, *tomar(lambda x: x.es_titulo)])
            seccion = {"TITULO": nombre.capitalize()}
            disposicion = "final" if "FINAL" in nombre else nombre.split()[-1].rstrip("S").lower()
        elif encabezado := _encabezado(linea, disposicion):
            clave, nombre, titulo = encabezado
            titulo = " ".join([titulo, *tomar(lambda x: x.es_titulo)]).strip(" .”")
            if clave.startswith("anexo"):
                seccion = {"TITULO": "Anexos"}
                titulo = titulo.capitalize()
            texto = unir_parrafos(filter(None, [linea.normal, *tomar(lambda x: True)]))
            sobra = _en_lista(clave, fuente.get("omitir", ""))
            # Un artículo derogado se queda sin texto.
            if texto and not sobra and _en_lista(clave, fuente.get("solo", clave)):
                articulos.append(
                    Articulo(
                        id=f"{fuente['id']}-{clave}",
                        norma=fuente["norma"],
                        titulo=f"{nombre}. {titulo}".strip(" ."),
                        seccion=" > ".join(filter(None, seccion.values())),
                        texto=texto,
                        url=fuente["url"],
                        actualizado=fuente["actualizado"],
                    )
                )
    return articulos


def aplicar(cambio: dict, articulos: dict[str, Articulo]) -> None:
    """Pone en su artículo un cambio de cambios.toml o una tabla de tablas.toml."""
    clave = cambio["articulo"]
    if "como" in cambio:
        articulos[clave] = replace(articulos[cambio["como"]], id=clave, nota="")
    articulo = articulos[clave]

    texto = cambio.get("texto", articulo.texto).strip()
    if "antes" in cambio:
        # Si no aparece exactamente una vez, el original ya es otro y hay que revisarlo a mano.
        if (veces := texto.count(cambio["antes"])) != 1:
            raise ValueError(f"{clave}: el texto que cambia aparece {veces} veces")
        texto = texto.replace(cambio["antes"], cambio["despues"].strip())
    if "agregar" in cambio:
        texto = f"{texto}\n{cambio['agregar'].strip()}"

    nota = cambio.get("nota", "")
    articulos[clave] = replace(
        articulo,
        titulo=cambio.get("titulo", articulo.titulo),
        seccion=cambio.get("seccion", articulo.seccion),
        texto=texto,
        nota=articulo.nota if nota in articulo.nota else f"{articulo.nota}\n{nota}".strip(),
    )


def armar(carpeta: Path, originales: Path) -> list[Articulo]:
    """Rehace el corpus completo a partir de los documentos oficiales."""
    articulos: dict[str, Articulo] = {}
    for fuente in _leer_toml(carpeta / "fuentes.toml")["fuente"]:
        lineas = leer_pdf(bajar(fuente, originales), fuente["letra"], fuente.get("columnas", 1))
        for mal, bien in fuente.get("arreglos", {}).items():
            lineas = [Linea(x.negrita.replace(mal, bien), x.normal) for x in lineas]
        for articulo in separar(recortar(lineas, fuente["tramos"]), fuente):
            if articulo.id in articulos:
                raise ValueError(f"{articulo.id} aparece dos veces")
            articulos[articulo.id] = articulo

    for tabla in _leer_toml(carpeta / "tablas.toml")["tabla"]:
        aplicar(tabla, articulos)

    publicados = _leer_toml(carpeta / "cambios.toml")
    for cambio in publicados["cambio"]:
        resolucion = publicados["resoluciones"][cambio["resolucion"]]
        nota = cambio.get("nota", resolucion["nota"])
        aplicar(cambio | {"nota": f"{nota} {resolucion['enlace']}"}, articulos)
    return list(articulos.values())


def _leer_toml(ruta: Path) -> dict:
    return tomllib.loads(ruta.read_text(encoding="utf-8"))


def guardar(articulos: list[Articulo], ruta: Path) -> None:
    """Escribe un artículo por línea."""
    lineas = (json.dumps(asdict(a), ensure_ascii=False) for a in articulos)
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def cargar(ruta: Path) -> list[Articulo]:
    """Lee corpus/articulos.jsonl."""
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    return [Articulo(**json.loads(linea)) for linea in lineas if linea]
