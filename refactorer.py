"""
refactorer.py
-------------
Core refactoring engine for the Clean Code Bot.

This module owns the interaction with the Anthropic API and orchestrates
the full pipeline:

    raw file  →  security validation  →  CoT prompt  →  API call  →  clean code
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import anthropic

from security import InputValidator, ValidationResult, RiskLevel
from prompt_templates import (
    PromptContext,
    DocStyle,
    build_cot_prompt,
    doc_style_for,
    extract_code_from_response,
    SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------

_EXT_TO_LANGUAGE: dict[str, str] = {
    ".py":    "Python",
    ".js":    "JavaScript",
    ".jsx":   "JavaScript",
    ".ts":    "TypeScript",
    ".tsx":   "TypeScript",
    ".java":  "Java",
    ".c":     "C",
    ".cpp":   "C++",
    ".cc":    "C++",
    ".cs":    "C#",
    ".go":    "Go",
    ".rb":    "Ruby",
    ".php":   "PHP",
    ".swift": "Swift",
    ".kt":    "Kotlin",
    ".rs":    "Rust",
    ".scala": "Scala",
    ".r":     "R",
    ".m":     "Objective-C",
    ".sh":    "Bash",
    ".bash":  "Bash",
    ".sql":   "SQL",
    ".html":  "HTML",
    ".css":   "CSS",
}


def detect_language(filename: str) -> str:
    """Return the human-readable language name based on file extension."""
    suffix = Path(filename).suffix.lower()
    return _EXT_TO_LANGUAGE.get(suffix, "Unknown")


# ---------------------------------------------------------------------------
# Result objects
# ---------------------------------------------------------------------------


@dataclass
class RefactorResult:
    """Encapsulates the full outcome of a refactoring run."""
    success: bool
    original_file: str
    refactored_code: str = ""
    full_response: str = ""       # includes CoT analysis block
    error_message: str = ""
    tokens_used: int = 0
    duration_seconds: float = 0.0

    @property
    def analysis_block(self) -> str:
        """Return only the CoT analysis/plan comment from the response."""
        lines = self.full_response.splitlines()
        in_block = False
        block_lines: list[str] = []
        for line in lines:
            if line.strip().startswith("/*") or line.strip().startswith("#"):
                in_block = True
            if in_block:
                block_lines.append(line)
            if in_block and ("*/" in line or (line.strip().startswith("#") and len(block_lines) > 1 and not line.strip().startswith("#"))):
                break
        return "\n".join(block_lines) if block_lines else ""


# ---------------------------------------------------------------------------
# Refactorer
# ---------------------------------------------------------------------------


class CodeRefactorer:
    """
    Drives the complete refactoring pipeline using the Anthropic Claude API.

    Parameters
    ----------
    api_key:
        Anthropic API key.  Defaults to the ``ANTHROPIC_API_KEY`` env var.
    model:
        Claude model identifier to use.
    max_tokens:
        Maximum tokens for the response.
    temperature:
        Sampling temperature (0 = deterministic, good for code tasks).
    """

    DEFAULT_MODEL: str = "claude-sonnet-4-20250514"
    DEFAULT_MAX_TOKENS: int = 8_192

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = 0.2,
    ) -> None:
        resolved_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not resolved_key:
            raise ValueError(
                "No Anthropic API key provided.  "
                "Set the ANTHROPIC_API_KEY environment variable or pass --api-key."
            )
        self._client = anthropic.Anthropic(api_key=resolved_key)
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._validator = InputValidator()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def refactor_file(
        self,
        file_path: str | Path,
        focus_areas: Optional[list[str]] = None,
        show_analysis: bool = False,
    ) -> RefactorResult:
        """
        Refactor a source-code file end-to-end.

        Parameters
        ----------
        file_path:
            Path to the source file to refactor.
        focus_areas:
            Optional list of extra quality goals (e.g. "improve error handling").
        show_analysis:
            If True the CoT analysis block is preserved in the output.

        Returns
        -------
        RefactorResult
            Contains the refactored code and run metadata.
        """
        path = Path(file_path)

        # ── 1. Read file ────────────────────────────────────────────────
        try:
            raw_content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return RefactorResult(
                success=False,
                original_file=str(path),
                error_message=f"Cannot read file: {exc}",
            )

        # ── 2. Extension check ──────────────────────────────────────────
        ext_result = self._validator.validate_file_extension(path.name)
        if not ext_result.is_valid:
            return RefactorResult(
                success=False,
                original_file=str(path),
                error_message=ext_result.issues[0],
            )

        # ── 3. Content validation + sanitisation ────────────────────────
        val_result: ValidationResult = self._validator.validate_and_sanitize(raw_content)
        if not val_result.is_valid:
            return RefactorResult(
                success=False,
                original_file=str(path),
                error_message=(
                    "Security validation failed:\n"
                    + "\n".join(f"  • {i}" for i in val_result.issues)
                ),
            )

        if val_result.risk_level == RiskLevel.SUSPICIOUS:
            logger.warning(
                "Content was sanitised before sending: %s",
                "; ".join(val_result.issues),
            )

        safe_content: str = val_result.sanitized_content or raw_content

        # ── 4. Detect language & build prompt ───────────────────────────
        language = detect_language(path.name)
        doc_style: DocStyle = doc_style_for(path.suffix)

        ctx = PromptContext(
            source_code=safe_content,
            language=language,
            filename=path.name,
            doc_style=doc_style,
            focus_areas=focus_areas or [],
        )

        user_prompt = build_cot_prompt(ctx)
        logger.debug("Prompt length: %d chars", len(user_prompt))

        # ── 5. Call the API ─────────────────────────────────────────────
        t0 = time.perf_counter()
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
        except anthropic.APIStatusError as exc:
            return RefactorResult(
                success=False,
                original_file=str(path),
                error_message=f"Anthropic API error ({exc.status_code}): {exc.message}",
            )
        except anthropic.APIConnectionError as exc:
            return RefactorResult(
                success=False,
                original_file=str(path),
                error_message=f"Connection error: {exc}",
            )

        duration = time.perf_counter() - t0
        full_response: str = response.content[0].text
        tokens_used: int = response.usage.input_tokens + response.usage.output_tokens

        # ── 6. Extract code ─────────────────────────────────────────────
        refactored = extract_code_from_response(full_response, language)

        return RefactorResult(
            success=True,
            original_file=str(path),
            refactored_code=refactored,
            full_response=full_response if show_analysis else "",
            tokens_used=tokens_used,
            duration_seconds=duration,
        )
