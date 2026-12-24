"""Puerta de entrada de la app: límite de intentos del PIN y clave de los enlaces personales."""

from __future__ import annotations

import hmac
import threading
import time
from collections import deque
from collections.abc import Callable

# (fallos permitidos, segundos): 5 cada 15 minutos y 20 al día. A ese ritmo, recorrer el millón
# de combinaciones de un PIN de 6 números tomaría más de cien años.
LIMITES = ((5, 15 * 60), (20, 24 * 60 * 60))
LARGO_MINIMO_CLAVE = 32


def iguales(a: str, b: str) -> bool:
    """Compara sin revelar en el tiempo de respuesta cuántos caracteres coinciden."""
    return hmac.compare_digest(a.encode("utf-8", "surrogatepass"), b.encode("utf-8", "surrogatepass"))


def clave_valida(clave: str) -> str | None:
    """La clave de los enlaces, o None si falta o es tan corta que podría adivinarse."""
    clave = clave.strip()
    return clave if len(clave) >= LARGO_MINIMO_CLAVE else None


class LimiteIntentos:
    """Cuenta los PIN fallidos de todos los visitantes juntos.

    No se separa por persona ni por sesión porque bastaría con abrir otra pestaña para empezar
    de cero. Los enlaces personales no pasan por aquí: siguen abriendo durante un bloqueo.
    """

    def __init__(self, limites=LIMITES, reloj: Callable[[], float] = time.monotonic):
        self._limites, self._reloj = limites, reloj
        self._fallos: deque[float] = deque(maxlen=max(n for n, _ in limites))
        self._candado = threading.Lock()

    def espera(self) -> float:
        """Segundos que faltan para poder probar otro PIN (0 si ya se puede)."""
        with self._candado:
            return self._espera()

    def _espera(self) -> float:
        ahora, fallos = self._reloj(), list(self._fallos)
        return max([0.0] + [fallos[-n] + ventana - ahora for n, ventana in self._limites if len(fallos) >= n])

    def probar(self, intento: str, pin: str) -> bool:
        """True si el PIN es correcto. Durante un bloqueo, ni el correcto entra."""
        with self._candado:  # comprobar y anotar juntos: varios intentos simultáneos no se cuelan
            if self._espera() > 0:
                return False
            if iguales(intento.strip(), pin):
                return True
            self._fallos.append(self._reloj())
            return False


# Vive en el módulo y no en st.cache_resource, que cualquier visitante puede vaciar.
INTENTOS = LimiteIntentos()
