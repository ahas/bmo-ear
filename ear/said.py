"""How a failure's sentence and a log line are said."""

from __future__ import annotations

import sys


def to_log(line: str) -> None:
    print(f"ear: {line}", file=sys.stderr, flush=True)


def with_detail(sentence: str, detail: str) -> str:
    """The sentence, followed by the detail where there is one."""
    return f"{sentence}: {detail}" if detail else sentence
