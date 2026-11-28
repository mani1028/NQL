import re
from typing import Tuple
from .models import OutputMode

class CommandParser:
    """Parses commands and output mode preferences from user queries."""
    
    COMMAND_MAP = {
        "/table": OutputMode.TABLE,
        "/list": OutputMode.LIST,
        "/json": OutputMode.JSON,
        "/csv": OutputMode.CSV,
        "/markdown": OutputMode.MARKDOWN,
        "/md": OutputMode.MARKDOWN,
        "/sql": OutputMode.SQL,
        "/raw": OutputMode.RAW,
        "/explain": OutputMode.EXPLAIN,
        "/chart": OutputMode.CHART
    }
    
    NL_PATTERNS = {
        r"as a? table": OutputMode.TABLE,
        r"in a? table": OutputMode.TABLE,
        r"as a? list": OutputMode.LIST,
        r"in a? list": OutputMode.LIST,
        r"as json": OutputMode.JSON,
        r"in json": OutputMode.JSON,
        r"show sql": OutputMode.SQL
    }

    @classmethod
    def parse(cls, question: str) -> Tuple[str, OutputMode]:
        # 1. Check for slash commands
        for cmd, mode in cls.COMMAND_MAP.items():
            if question.lower() == cmd or re.match(re.escape(cmd) + r"\s", question, re.IGNORECASE):
                # Strip command from question
                clean_q = question[len(cmd):].strip()
                return clean_q, mode
        
        # 2. Check for NL patterns
        q_low = question.lower()
        for pattern, mode in cls.NL_PATTERNS.items():
            if re.search(pattern, q_low):
                # Strip pattern from question for better NLP matching
                clean_q = re.sub(pattern, "", question, flags=re.IGNORECASE).strip()
                # Remove common joining words if left behind
                clean_q = re.sub(r"\s+(?:in|as|of)\s*$", "", clean_q, flags=re.IGNORECASE).strip()
                return clean_q, mode
                
        return question, OutputMode.AUTO
