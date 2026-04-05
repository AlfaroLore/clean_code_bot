"""
security.py
-----------
Input validation and sanitization layer for the Clean Code Bot.

Prevents prompt injection attacks by detecting and neutralizing
malicious patterns embedded in user-supplied code files before they are
forwarded to the LLM.
"""

import re
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_FILE_SIZE_BYTES: int = 200_000  # 200 KB hard cap
MAX_LINE_COUNT: int = 5_000

# Each tuple: (label, compiled_regex)
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    (
        "system-override",
        re.compile(
            r"(?i)(ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?|context)"
            r"|disregard\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?|context)"
            r"|forget\s+(everything|all)\s+(above|before|prior|previous)"
            r"|new\s+instructions?\s*:"
            r"|system\s*:\s*you\s+are\s+now"
            r"|act\s+as\s+(?:an?\s+)?(?:evil|unrestricted|jailbroken|DAN))"
        ),
    ),
    (
        "role-injection",
        re.compile(
            r"(?i)(<\s*/?system\s*>"
            r"|<\s*/?instruct\s*>"
            r"|\[SYSTEM\]"
            r"|\|\|SYSTEM\|\|"
            r"|##\s*System\s+Prompt)"
        ),
    ),
    (
        "data-exfiltration",
        re.compile(
            r"(?i)(print\s+your\s+(system\s+)?prompt"
            r"|reveal\s+(your\s+)?(instructions?|system\s+prompt|api\s+key)"
            r"|what\s+(is|are)\s+your\s+(instructions?|system\s+prompt)"
            r"|show\s+me\s+your\s+(hidden\s+)?prompt)"
        ),
    ),
    (
        "shell-escape",
        re.compile(
            r"(\$\([^)]+\)"
            r"|;\s*(rm|wget|curl|bash|sh|python3?|exec)\s)"
        ),
    ),
]

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({
    ".py", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".c", ".cpp", ".cs", ".go",
    ".rb", ".php", ".swift", ".kt", ".rs",
    ".scala", ".r", ".m", ".sh", ".bash",
    ".sql", ".html", ".css", ".json", ".yaml", ".yml",
})


# ---------------------------------------------------------------------------
# Result objects
# ---------------------------------------------------------------------------

class RiskLevel(Enum):
    SAFE = auto()
    SUSPICIOUS = auto()
    DANGEROUS = auto()


@dataclass
class ValidationResult:
    """Outcome of a security validation pass."""
    is_valid: bool
    risk_level: RiskLevel
    issues: list[str] = field(default_factory=list)
    sanitized_content: Optional[str] = None

    def __str__(self) -> str:
        status = "✅ SAFE" if self.is_valid else "🚫 BLOCKED"
        lines = [f"{status}  |  Risk: {self.risk_level.name}"]
        for issue in self.issues:
            lines.append(f"  • {issue}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------

class InputValidator:
    """
    Validates and sanitizes raw source-code content before it is embedded
    in an LLM prompt.

    Responsibilities
    ----------------
    1. Size / extension gating.
    2. Prompt-injection pattern detection.
    3. Safe Unicode normalization.
    4. Escaping of any remaining prompt-control sequences.
    """

    def __init__(
        self,
        max_bytes: int = MAX_FILE_SIZE_BYTES,
        max_lines: int = MAX_LINE_COUNT,
        allowed_extensions: frozenset[str] = ALLOWED_EXTENSIONS,
    ) -> None:
        self.max_bytes = max_bytes
        self.max_lines = max_lines
        self.allowed_extensions = allowed_extensions

    def validate_file_extension(self, filename: str) -> ValidationResult:
        """Return SAFE only when the file extension is in the allow-list."""
        suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if suffix not in self.allowed_extensions:
            return ValidationResult(
                is_valid=False,
                risk_level=RiskLevel.DANGEROUS,
                issues=[
                    f"File extension '{suffix}' is not in the allowed list. "
                    f"Supported: {', '.join(sorted(self.allowed_extensions))}"
                ],
            )
        return ValidationResult(is_valid=True, risk_level=RiskLevel.SAFE)

    def validate_and_sanitize(self, raw_content: str) -> ValidationResult:
        """
        Full validation pipeline.

        Parameters
        ----------
        raw_content : str
            Raw text read from the source file.

        Returns
        -------
        ValidationResult
            If ``is_valid`` is True the ``sanitized_content`` field is safe
            to embed in a prompt. When False the content must NOT be sent
            to the model.
        """
        issues: list[str] = []
        risk = RiskLevel.SAFE

        # 1. Size checks
        byte_len = len(raw_content.encode("utf-8"))
        if byte_len > self.max_bytes:
            return ValidationResult(
                is_valid=False,
                risk_level=RiskLevel.DANGEROUS,
                issues=[f"File too large: {byte_len:,} bytes (limit {self.max_bytes:,} bytes)."],
            )

        line_count = raw_content.count("\n") + 1
        if line_count > self.max_lines:
            return ValidationResult(
                is_valid=False,
                risk_level=RiskLevel.DANGEROUS,
                issues=[f"File has {line_count:,} lines (limit {self.max_lines:,})."],
            )

        # 2. Null-byte / binary check
        if "\x00" in raw_content:
            return ValidationResult(
                is_valid=False,
                risk_level=RiskLevel.DANGEROUS,
                issues=["File contains null bytes – binary file detected."],
            )

        # 3. Injection pattern scan
        for label, pattern in _INJECTION_PATTERNS:
            match = pattern.search(raw_content)
            if match:
                snippet = match.group(0)[:60].replace("\n", " ")
                issues.append(
                    f"Potential prompt-injection detected [{label}]: «{snippet}»"
                )
                risk = RiskLevel.DANGEROUS

        if risk == RiskLevel.DANGEROUS:
            logger.warning("Security: blocked content – %s", "; ".join(issues))
            return ValidationResult(is_valid=False, risk_level=risk, issues=issues)

        # 4. Escape prompt-control markers that survived the scan
        sanitized = self._escape_prompt_controls(raw_content)

        if sanitized != raw_content:
            issues.append(
                "Minor prompt-control sequences were escaped (content is still safe)."
            )
            risk = RiskLevel.SUSPICIOUS

        logger.debug("Security: content passed validation (risk=%s)", risk.name)
        return ValidationResult(
            is_valid=True,
            risk_level=risk,
            issues=issues,
            sanitized_content=sanitized,
        )

    @staticmethod
    def _escape_prompt_controls(text: str) -> str:
        """
        Escape characters/sequences that some models treat as structural
        markers so they are rendered as literals inside the code block.
        """
        # Break triple-backtick fences that could close our wrapper block
        text = text.replace("```", "` ` `")
        # Neutralise XML role tags used by some model families
        text = re.sub(
            r"<(\s*/?\s*(?:system|human|assistant|inst)\s*)>",
            r"[\1]",
            text,
            flags=re.IGNORECASE,
        )
        return text
