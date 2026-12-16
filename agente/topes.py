"""Topes de uso para cuando el chat está abierto en internet. En memoria: vale para una sola instancia."""
import threading
import time

POR_DIA = 200                 # preguntas en total por día
POR_PERSONA_DIA = 40          # preguntas por dirección IP por día
POR_PERSONA_MINUTO = 6


class Topes:
    def __init__(self, reloj=time.time):
        self._reloj = reloj
        self._candado = threading.Lock()
        self._dia = None
        self._total = 0
        self._personas: dict[str, list[float]] = {}

    def rechazo(self, persona: str) -> str | None:
        """Cuenta la pregunta y devuelve None, o devuelve el motivo para no atenderla."""
        with self._candado:
            ahora = self._reloj()
            dia = int((ahora - 5 * 3600) // 86400)          # el día empieza a medianoche de Lima (UTC-5)
            if dia != self._dia:
                self._dia, self._total, self._personas = dia, 0, {}
            if self._total >= POR_DIA:
                return "Por hoy se acabaron las preguntas gratis de todos. Vuelve mañana."
            suyas = self._personas.get(persona, [])
            if len(suyas) >= POR_PERSONA_DIA:
                return "Llegaste al máximo de preguntas por hoy. Vuelve mañana."
            if sum(ahora - t < 60 for t in suyas) >= POR_PERSONA_MINUTO:
                return "Vas muy rápido. Espera un minuto y vuelve a preguntar."
            self._personas[persona] = [*suyas, ahora]
            self._total += 1
            return None
