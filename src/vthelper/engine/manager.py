from typing import Optional
from loguru import logger


class ASREngine:
    """Speech recognition engine wrapper."""
    def __init__(self, config: dict):
        self.config = config
        self._engine = None

    async def start(self):
        from open_llm_vtuber.asr.asr_factory import ASRFactory
        asr_model = self.config.get("asr_model", "sherpa_onnx_asr")
        asr_cfg = self.config.get(asr_model, {})
        self._engine = ASRFactory.get_asr_engine(asr_model, **asr_cfg)
        logger.info("ASR engine started")

    async def transcribe(self, audio) -> str:
        return self._engine.transcribe(audio)

    async def close(self):
        self._engine = None


class TTSEngine:
    """Text-to-speech engine wrapper."""
    def __init__(self, config: dict):
        self.config = config
        self._engine = None

    async def start(self):
        from open_llm_vtuber.tts.tts_factory import TTSFactory
        model = self.config.get("tts_model", "edge_tts")
        model_config = self.config.get(model, {})
        self._engine = TTSFactory.get_tts_engine(model, **model_config)
        logger.info(f"TTS engine started: {model}")

    async def speak(self, text: str) -> str:
        return await self._engine.async_generate_audio(text)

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
    """Live2D model manager + expression mapping."""
    def __init__(self, config: dict):
        self.config = config
        self._model = None
        self._expression_map = {}

    async def start(self):
        from open_llm_vtuber.live2d_model import Live2dModel
        self._model = Live2dModel()
        model_name = self.config.get("live2d_model_name", "mao_pro")
        self._model.set_model(model_name)
        self._expression_map = self._model.emo_map
        logger.info(f"Live2D engine started: {model_name}")

    def set_expression(self, name: str):
        if self._model and name in self._expression_map:
            self._expression_map.get(name)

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
        cc = self._config.get("character_config", {})
        if cc.get("asr_config", {}).get("asr_model"):
            self.asr = ASREngine(cc.get("asr_config", {}))
            await self.asr.start()
        if cc.get("tts_config", {}).get("tts_model"):
            self.tts = TTSEngine(cc.get("tts_config", {}))
            await self.tts.start()
        if cc.get("vad_config", {}).get("vad_model"):
            self.vad = VADEngine(cc.get("vad_config", {}))
            await self.vad.start()
        if cc.get("live2d_model_name"):
            self.live2d = Live2DEngine(cc)
            await self.live2d.start()

    async def stop(self):
        for name, engine in [("TTS", self.tts), ("ASR", self.asr),
                              ("VAD", self.vad), ("Live2D", self.live2d)]:
            if engine:
                await engine.close()
        logger.info("All engines stopped")
