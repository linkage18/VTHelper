import os
from pathlib import Path
from typing import Any, Dict, Optional
from loguru import logger


class AppConfig:
    """Layered configuration loader. Default → Global → Project → Env."""

    def __init__(self, config_path: str = "conf.yaml"):
        self.config_path = Path(config_path)
        self._data: Dict[str, Any] = {}

    def load(self) -> Dict[str, Any]:
        from open_llm_vtuber.config_manager import read_yaml, validate_config

        if not self.config_path.exists():
            raise FileNotFoundError(f"Config not found: {self.config_path}")

        config = validate_config(read_yaml(str(self.config_path)))
        self._data = config.model_dump()
        logger.info(f"Config loaded from {self.config_path}")
        return self._data

    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split(".")
        val = self._data
        for k in keys:
            if isinstance(val, dict):
                val = val.get(k)
            else:
                return default
        return val if val is not None else default

    def get_harness_permission(self) -> Dict[str, str]:
        """Get permission rules from harness config."""
        return self.get("harness.permission", {}) or {}
