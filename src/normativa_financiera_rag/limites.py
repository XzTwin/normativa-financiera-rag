"""Cuántas preguntas se aceptan en un tiempo dado.

Protege la cuota del modelo de IA, que se paga o se acaba. La cuenta vive en memoria: alcanza
mientras haya un solo servidor.
"""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock


class Limite:
    def __init__(self, cuantos: int, segundos: float, reloj: Callable[[], float] = time.monotonic):
        self.cuantos = cuantos
        self.segundos = segundos
        self.reloj = reloj
        self.pedidos: dict[str, deque[float]] = defaultdict(deque)
        self.candado = Lock()

    def permitir(self, quien: str = "todos") -> bool:
        """Anota un pedido y dice si todavía está dentro del límite."""
        with self.candado:
            ahora = self.reloj()
            for nombre in list(self.pedidos):
                suyos = self.pedidos[nombre]
                while suyos and ahora - suyos[0] >= self.segundos:
                    suyos.popleft()
                if not suyos:
                    del self.pedidos[nombre]
            if len(self.pedidos[quien]) >= self.cuantos:
                return False
            self.pedidos[quien].append(ahora)
            return True
