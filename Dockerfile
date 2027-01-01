# Primera etapa: instala las dependencias exactas de uv.lock.
FROM python:3.12-slim-trixie AS instalacion
RUN pip install --no-cache-dir uv==0.14.0
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0 UV_NO_DEV=1
WORKDIR /app

# Las dependencias cambian poco. En una capa aparte, Docker no las baja en cada cambio del código.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --extra azure --no-install-project

COPY README.md ./
COPY src src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --extra azure

# Segunda etapa: solo lo necesario para correr, con un usuario sin permisos de administrador.
FROM python:3.12-slim-trixie
RUN useradd --create-home --uid 1000 rag && mkdir -p /app/data && chown rag /app/data
WORKDIR /app
COPY --from=instalacion /app/.venv .venv
COPY src src
COPY corpus corpus
# Si los vectores ya están calculados viajan en la imagen, y así arranca más rápido.
COPY --chown=rag data* data/
USER rag
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --start-period=30s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8000/api/estado', timeout=3)"]
CMD ["rag", "servir", "--host", "0.0.0.0", "--sin-navegador"]
