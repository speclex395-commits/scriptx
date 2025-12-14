from dataclasses import dataclass
from typing import Optional, Dict, Any

@dataclass
class OCRResult:
    raw_text: str
    normalized_text: str
    is_formula: bool
    latex: Optional[str]
    sympy_expr: Optional[Any]
    confidence: float
    engine_votes: Dict[str, str]
    flags: Dict[str, Any]
