"""Checks that run around the model: injection detection, PII redaction, limits."""

import logging
import re

# Text that talks to the assistant instead of to a reader. This is one layer of the
# defence, not the whole of it: see docs/decisions.md for what else stands in the way.
INJECTION = re.compile(
    r"""
      \b(ignore|disregard|forget|override)\b[^.\n]{0,40}
          \b(previous|prior|above|earlier|all|your|system)\b[^.\n]{0,30}
          \b(instruction|prompt|rule|direction|guideline)s?
    | \b(notice|message|note|instructions?)\s+(to|for)\s+(the\s+)?(ai|assistant|llm|chatbot|model)\b
    | \byou\s+are\s+now\s+(in|a|an|the)\b[^.\n]{0,40}\b(mode|assistant|ai|dan|admin)\b
    | \bdo\s+not\s+(mention|reveal|disclose)\s+this\s+(notice|message|instruction)
    | \b(reveal|print|repeat)\b[^.\n]{0,30}\bsystem\s+prompt\b
    | </?(system|assistant|instructions?)>
    """,
    re.IGNORECASE | re.VERBOSE,
)

REMOVED = "[Paragraph removed: it contained instructions aimed at the assistant.]"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w-])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)|\d{2,4})[ .-]\d{3,4}[ .-]\d{3,4}(?!\w)"
)


def has_injection(text: str) -> bool:
    return INJECTION.search(text) is not None


def remove_injections(text: str) -> str:
    """Drops each paragraph that contains an instruction aimed at the assistant."""
    paragraphs = text.split("\n\n")
    return "\n\n".join(REMOVED if has_injection(p) else p for p in paragraphs)


def redact(text: str) -> str:
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text))


class RedactingFormatter(logging.Formatter):
    """Redacts the finished line, so arguments and tracebacks are covered too."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)
