"""La página web y la API. No guarda preguntas ni respuestas."""

from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from normativa_financiera_rag.agente import Agente, Turno

PAGINA = Path(__file__).parent / "web" / "index.html"


class TurnoAnterior(BaseModel):
    pregunta: Annotated[str, StringConstraints(max_length=1000)]
    respuesta: Annotated[str, StringConstraints(max_length=6000)]


class Pregunta(BaseModel):
    pregunta: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
    ]
    historial: list[TurnoAnterior] = []


def crear_app(agente: Agente | None = None) -> FastAPI:
    @asynccontextmanager
    async def al_iniciar(app: FastAPI):
        app.state.agente = agente or Agente()
        yield

    app = FastAPI(title="Derechos del usuario financiero en Perú", lifespan=al_iniciar)

    @app.get("/", include_in_schema=False)
    def pagina() -> FileResponse:
        return FileResponse(PAGINA)

    @app.get("/api/estado")
    def estado(request: Request) -> dict:
        actual: Agente = request.app.state.agente
        return {
            "modelo": actual.ajustes.modelo_chat if actual.modelo else None,
            "busca_por_significado": actual.busca_por_significado,
            "articulos": len(actual.articulos),
            "normas": sorted({a.norma for a in actual.articulos}),
        }

    @app.post("/api/preguntar")
    def preguntar(datos: Pregunta, request: Request) -> dict:
        historial = [Turno(t.pregunta, t.respuesta) for t in datos.historial]
        return asdict(request.app.state.agente.responder(datos.pregunta, historial))

    return app
