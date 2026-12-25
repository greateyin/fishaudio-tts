"""Write four-digit years digit by digit so Fish reads 2026年 as 二零二六年, not 两千零二十六年.

Standard library only. A number counts as a year when it has four digits starting with 1 or 2
and is followed by 年 (2026年, 1990年代, 2025-2026年) or preceded by 西元/公元/西历/西曆
(西元2026). Durations stay as written (2000年来, 5000年历史, 1200年左右). A round year
such as 2000年前/后 is ambiguous (the year 2000 or two thousand years), so it is left as
written and reported unless 西元/公元 precedes it. Each digit maps to one character, so the
text length never changes and later index-based steps stay aligned.
"""
from __future__ import annotations

import re
from typing import NamedTuple

SPOKEN_DIGITS = str.maketrans("0123456789０１２３４５６７８９", "零一二三四五六七八九" * 2)
D = "[0-9０-９]"
YEAR = rf"[12１２]{D}{{3}}"
PREFIX = r"(?:西元|公元|西历|西曆)"
DURATION_AFTER = r"(?:来|來|之久|多|左右|光景|的?历史|的?歷史)"
YEAR_RE = re.compile(
    rf"(?P<pre>{PREFIX}[ \t]*)?"
    rf"(?<!{D})(?<![0-9][.,])(?P<y1>{YEAR})"
    rf"(?:(?P<sep>[ \t]*[-–—~～〜至到][ \t]*)(?P<y2>{YEAR}))?"
    rf"(?!{D})(?P<nian>[ \t]?年(?!{DURATION_AFTER}))?"
)


class Change(NamedTuple):
    start: int
    original: str
    spoken: str


class Result(NamedTuple):
    text: str
    converted: tuple
    skipped: tuple


def _is_round_before_qian_hou(m: re.Match, text: str) -> bool:
    last = m.group("y2") or m.group("y1")
    return last.translate(SPOKEN_DIGITS).endswith("零零") and text[m.end():m.end() + 1] in ("前", "后", "後")


def convert_years(text: str) -> Result:
    """Return the converted text plus the conversions made and the ambiguous years skipped."""
    pieces, converted, skipped, last = [], [], [], 0
    for m in YEAR_RE.finditer(text):
        if not (m.group("pre") or m.group("nian")):
            continue
        original = m.group(0)
        if not m.group("pre") and _is_round_before_qian_hou(m, text):
            skipped.append(Change(m.start(), original, original))
            continue
        spoken = original.translate(SPOKEN_DIGITS)
        converted.append(Change(m.start(), original, spoken))
        pieces.extend((text[last:m.start()], spoken))
        last = m.end()
    pieces.append(text[last:])
    return Result("".join(pieces), tuple(converted), tuple(skipped))


def describe(result: Result, limit: int = 10) -> list:
    """Human-readable report lines for stderr."""
    lines = []
    if result.converted:
        shown = ", ".join(f"{c.original}→{c.spoken}" for c in result.converted[:limit])
        more = f" (+{len(result.converted) - limit} more)" if len(result.converted) > limit else ""
        lines.append(f"years read digit by digit: {len(result.converted)} ({shown}{more})")
    for s in result.skipped[:limit]:
        lines.append(f"left as written (year or duration?): {s.original!r} at {s.start}; "
                     "write it as 二零零零年 by hand if it is a year")
    return lines
