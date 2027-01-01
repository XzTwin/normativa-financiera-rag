"""Manda a Application Insights cuánto tarda y cuánto falla cada pedido.

Solo se activa en Azure, donde existe la variable de abajo. Además de los pedidos viajan los
mensajes del registro, que nunca incluyen lo que escribió la persona (ver api._registrar).
"""

import os


def activar() -> None:
    """Tiene que correr antes de importar api.py, porque le agrega el medidor a FastAPI."""
    if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(logger_name="normativa_financiera_rag")
