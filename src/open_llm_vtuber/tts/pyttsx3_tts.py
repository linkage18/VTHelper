import os
import sys
import threading

import pyttsx3
from loguru import logger

from .tts_interface import TTSInterface

current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(current_dir)


class TTSEngine(TTSInterface):
    """
    pyttsx3 TTS engine.
    
    Note: pyttsx3 uses Windows COM (SAPI), which is thread-affine.
    The engine must be created and used on the same thread.
    We init the engine lazily on the first call to avoid COM threading issues.
    """

    def __init__(self):
        self._engine = None
        self._lock = threading.Lock()
        self.temp_audio_file = "temp"
        self.file_extension = "wav"
        self.new_audio_dir = "cache"

        if not os.path.exists(self.new_audio_dir):
            os.makedirs(self.new_audio_dir)

    def _get_engine(self):
        """Get or create the pyttsx3 engine on the current thread."""
        if self._engine is None:
            with self._lock:
                if self._engine is None:
                    self._engine = pyttsx3.init()
                    # Set female Chinese voice
                    try:
                        for v in self._engine.getProperty('voices'):
                            if 'huihui' in v.id.lower() or 'zh' in v.languages:
                                self._engine.setProperty('voice', v.id)
                                break
                        self._engine.setProperty("rate", 150)
                        self._engine.setProperty("volume", 1.0)
                    except Exception:
                        pass
        return self._engine

    def generate_audio(self, text, file_name_no_ext=None):
        """Generate audio file using pyttsx3.
        
        This runs in a thread via async_generate_audio.
        The engine is created lazily per-thread to avoid COM threading issues.
        """
        logger.debug(f"Start Generating {file_name_no_ext}")
        file_name = self.generate_cache_file_name(file_name_no_ext, self.file_extension)

        engine = self._get_engine()
        with self._lock:
            engine.save_to_file(text=text, filename=file_name)
            engine.runAndWait()

        logger.info(f"Finished Generating {file_name}")
        return file_name
