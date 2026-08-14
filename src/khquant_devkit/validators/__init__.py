"""Static validators for khQuant development artifacts."""

from .config_validator import validate_config
from .strategy_validator import validate_strategy

__all__ = ["validate_config", "validate_strategy"]
