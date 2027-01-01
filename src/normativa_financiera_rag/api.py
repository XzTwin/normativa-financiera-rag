"""La página web y la API. No guarda preguntas ni respuestas."""

import json
import logging
import re
from base64 import b64encode
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from normativa_financiera_rag.agente import Agente, Respuesta, Turno
from normativa_financiera_rag.limites import Limite

PAGINA = Path(__file__).parent / "web" / "index.html"
MUY_RAPIDO = "Hiciste muchas preguntas seguidas. Espera un minuto y vuelve a probar."
CUPO_DEL_DIA = (
    "Hoy ya se usaron todas las respuestas con IA. Mientras tanto te muestro los artículos."
)

uso = logging.getLogger(f"{__name__}.uso")


class Opinion(BaseModel):
    sirvio: bool
    citas: Annotated[list[str], Field(max_length=30)] = []


class TurnoAnterior(BaseModel):
    pregunta: Annotated[str, StringConstraints(max_length=1000)]
    respuesta: Annotated[str, StringConstraints(max_length=6000)]


class Pregunta(BaseModel):
    pregunta: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
    ]
    historial: Annotated[list[TurnoAnterior], Field(max_length=10)] = []


def crear_app(agente: Agente | None = None) -> FastAPI:
    agente = agente or Agente()
    ajustes = agente.ajustes
    por_persona = Limite(ajustes.preguntas_por_minuto, segundos=60)
    opiniones = Limite(ajustes.preguntas_por_minuto, segundos=60)
    ids = {articulo.id for articulo in agente.articulos}
    por_dia = Limite(ajustes.preguntas_por_dia, segundos=24 * 60 * 60)
    politica = _politica(PAGINA.read_text(encoding="utf-8"))

    app = FastAPI(title="Derechos del usuario financiero en Perú")

    @app.get("/", include_in_schema=False)
    def pagina() -> FileResponse:
        return FileResponse(
            PAGINA,
            headers={"Content-Security-Policy": politica, "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/estado")
    def estado() -> dict:
        return {
            "modelo": ajustes.modelo_chat if agente.modelo else None,
            "busca_por_significado": agente.busca_por_significado,
            "articulos": len(agente.articulos),
            "normas": sorted({a.norma for a in agente.articulos}),
        }

    @app.post("/api/preguntar")
    def preguntar(datos: Pregunta, request: Request) -> dict:
        if not por_persona.permitir(_quien(request, ajustes.proxies)):
            raise HTTPException(status_code=429, detail=MUY_RAPIDO)
        historial = [Turno(t.pregunta, t.respuesta) for t in datos.historial]
        sin_modelo = CUPO_DEL_DIA if agente.modelo and not por_dia.permitir() else ""
        respuesta = agente.responder(datos.pregunta, historial, sin_modelo)
        _registrar(respuesta)
        return asdict(respuesta)

    @app.post("/api/opinion", status_code=204)
    def opinar(datos: Opinion, request: Request) -> None:
        if opiniones.permitir(_quien(request, ajustes.proxies)):
            citas = [cita for cita in datos.citas if cita in ids]
            uso.info(json.dumps({"tipo": "opinion", "sirvio": datos.sirvio, "citas": citas}))

    return app


def _quien(request: Request, proxies: int) -> str:
    """La dirección de quien pregunta, para contar sus preguntas.

    Detrás de un proxy todos llegan con la misma dirección, y la real viene en una cabecera. Cada
    proxy agrega la suya al final. Lo que está más a la izquierda lo pudo escribir cualquiera.
    """
    reenviadas = request.headers.get("x-forwarded-for", "").split(",")
    if proxies and len(reenviadas) >= proxies:
        return reenviadas[-proxies].strip()
    return request.client.host if request.client else "desconocido"


def _registrar(respuesta: Respuesta) -> None:
    """Deja una línea por pregunta para medir el uso. No incluye lo que se preguntó."""
    datos = {
        "tipo": "pregunta",
        "modo": respuesta.modo,
        "segundos": respuesta.segundos,
        "tokens_entrada": respuesta.tokens.entrada,
        "tokens_salida": respuesta.tokens.salida,
        "citas": [fuente.id for fuente in respuesta.fuentes],
        "calculos": len(respuesta.calculos),
        "datos_ocultos": len(respuesta.ocultos),
    }
    uso.info(json.dumps(datos, ensure_ascii=False))


def _politica(pagina: str) -> str:
    """Le dice al navegador que solo ejecute el código de esta página y solo hable con ella.

    Si algún día una respuesta lograra meter código, el navegador no lo correría.
    """

    def huella(etiqueta: str) -> str:
        contenido = re.search(f"<{etiqueta}>(.*?)</{etiqueta}>", pagina, re.DOTALL)[1]
        return f"'sha256-{b64encode(sha256(contenido.encode()).digest()).decode()}'"

    return (
        f"default-src 'none'; script-src {huella('script')}; style-src {huella('style')}; "
        "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    )
