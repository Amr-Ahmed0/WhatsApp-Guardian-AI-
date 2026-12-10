# WhatsApp Guardian AI — content analyzers (Phase 1).
"""Modular analyzers, one per content type.

Each analyzer returns the same standardized result (see schemas.py).
No analyzer classifies a message as safe or malicious on its own —
that is the risk engine in Phase 2. Analyzers only extract content
and report the indicators they actually found.
"""

from .engine import analyze_file, analyze_text_message
from .schemas import AnalysisResult, Indicator

__all__ = ["AnalysisResult", "Indicator", "analyze_file", "analyze_text_message"]
