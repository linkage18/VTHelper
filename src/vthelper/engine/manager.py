from typing import Optional
from loguru import logger


class ASREngine:
    """Speech recognition engine wrapper (delegates to old system)."""
    def __init__(self, engine=None):
        self._engine = engine

    async def start(self):
        pass  # Engine managed by WebSocket service

    async def close(self):
        self._engine = None


class TTSEngine:
    """Text-to-speech engine wrapper (delegates to old system)."""
    def __init__(self, engine=None):
        self._engine = engine

    async def start(self):
        pass  # Engine managed by WebSocket service

    async def close(self):
        self._engine = None


class VADEngine:
    """Voice activity detection engine."""
    def __init__(self, config: dict):
        self.config = config
        self._engine = None

    async def start(self):
        from open_llm_vtuber.vad.vad_factory import VADFactory
        model = self.config.get("vad_model")
        if model:
            self._engine = VADFactory.get_vad_engine(model, **self.config.get(model, {}))
            logger.info("VAD engine started")

    async def close(self):
        self._engine = None


class Live2DEngine:
    """Live2D model manager (delegates to old system)."""
    def __init__(self):
        self._model = None

    async def start(self):
        pass  # Managed by WebSocket service

    async def close(self):
        self._model = None


class EngineManager:
    """Manages all I/O engines lifecycle."""

    def __init__(self, config: dict):
        self._config = config
        self.asr: Optional[ASREngine] = None
        self.tts: Optional[TTSEngine] = None
        self.vad: Optional[VADEngine] = None
        self.live2d: Optional[Live2DEngine] = None

    async def start(self):
        logger.info("EngineManager started (engines managed by WebSocket service)")

    async def stop(self):
        for name, engine in [("TTS", self.tts), ("ASR", self.asr),
                              ("VAD", self.vad), ("Live2D", self.live2d)]:
            if engine:
                await engine.close()
        logger.info("All engines stopped")
