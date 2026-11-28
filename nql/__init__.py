"""NQL — Natural Query Language.

Offline-first, lightweight, plug-and-play Natural Language → SQL engine.
"""
from .api import NQL
from .engine import ERPBot
from .config import Config
from .language import QuestionNormalizer
from .models import ChatResponse

__version__ = "3.0.0"

__all__ = ["NQL", "ERPBot", "Config", "ChatResponse", "QuestionNormalizer", "__version__"]
