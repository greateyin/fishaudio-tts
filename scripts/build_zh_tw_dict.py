#!/usr/bin/env python3
"""Build a Fish Audio dictionary with Taiwan (MOE) readings for Traditional and Simplified text.

Emits both the original Traditional form (正體字形) and its OpenCC t2s Simplified form when they
differ, with Taiwan readings where they differ from mainland ones (垃圾 le4 se4, 星期 xing1 qi2,
質量/质量 zhi2 liang4).

Input: 兩岸詞典.csv from https://github.com/g0v/moedict-data-csld (《兩岸常用詞典》, 中華文化總會,
CC BY-NC-ND 4.0: non-commercial, no derivatives). The generated file is derived from that data:
keep it for your own use and do not redistribute it (it is not shipped with this skill).

Example:
  python3 build_zh_tw_dict.py --csv 兩岸詞典.csv --freq jieba/dict.txt \\
      --out ~/.config/fishaudio-tts/zh-tw-readings.json \\
      --skip-words 包括,综合,蜗牛,一会,概括,囊括,简括,搜括 \\
      --skip-char-reading 播:bo4,综:zong4,蜗:gua1
Needs pypinyin and opencc-python-reimplemented. Python 3.8+.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

from opencc import OpenCC
from pypinyin import Style
from pypinyin.pinyin_dict import pinyin_dict
from pypinyin.style import convert

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_zh_dict import AMBIGUOUS_WORDS, FUNCTION_CHARS, HAN_WORD, STANDALONE, load_freq  # noqa: E402

SOURCE = ("《兩岸常用詞典》（中華文化總會，CC BY-NC-ND 4.0）via g0v/moedict-data-csld; "
          "jieba dict.txt (MIT) frequencies. Personal use only; do not redistribute.")
EXCLUDED_WORDS = AMBIGUOUS_WORDS | {"一会"}


def bopomofo_table() -> dict:
    """Bopomofo syllable (pypinyin's form, neutral tone mark at the end) -> tone3 pinyin."""
    table = {}
    for readings in pinyin_dict.values():
        for py in readings.split(","):
            for syl in (py, convert(py, Style.NORMAL, True)):  # also the neutral-tone form
                bpmf = convert(syl, Style.BOPOMOFO, True)
                tone3 = convert(syl, Style.TONE3, True, neutral_tone_with_five=True)
                if not tone3[-1].isdigit():
                    tone3 += "5"
                table.setdefault(bpmf, tone3.replace("ü", "v"))
    return table


def to_tone3(bopomofo: str, table: dict) -> list | None:
    """'ㄌㄜˋ　ㄙㄜˋ' -> ['le4', 'se4']; None when a syllable is unknown (erhua, typos)."""
    out = []
    for syl in bopomofo.replace("丨", "ㄧ").split():
        if syl.startswith("˙"):
            syl = syl[1:] + "˙"
        if syl not in table:
            return None
        out.append(table[syl])
    return out


def usable(key: str, sylls: list | None) -> bool:
    return (sylls is not None and len(sylls) == len(key) and bool(HAN_WORD.fullmatch(key))
            and key not in EXCLUDED_WORDS and not FUNCTION_CHARS & set(key)
            and not (len(key) == 2 and key[0] in STANDALONE))


SANDHI = set("一不")


def real_difference(key: str, taiwan: list, mainland: list | None, *, skip_neutral_only: bool = False) -> bool:
    """Compare readings, ignoring automatic tone sandhi and optionally mainland neutral tones."""
    if mainland is None or len(mainland) != len(taiwan):
        return False
    for char, tw, ml in zip(key, taiwan, mainland):
        if char in SANDHI or tw == ml:
            continue
        if skip_neutral_only and ml.endswith("5") and tw[-1] in "1234" and tw[:-1] == ml[:-1]:
            continue
        return True
    return False


def parse_skip_char_reading(raw: str) -> set:
    """Parse '播:bo4,综:zong4,蜗:gua1' into {(char, reading)} pairs."""
    pairs = set()
    for token in raw.replace(",", " ").split():
        char, sep, reading = token.partition(":")
        if not sep or len(char) != 1 or not reading:
            raise ValueError(f"invalid --skip-char-reading entry {token!r}; expected CHAR:READING (e.g. 播:bo4)")
        pairs.add((char, reading))
    return pairs


def load_freqs(paths: list, min_freq: int) -> dict:
    """Merge one or more jieba-style frequency files, keeping the highest frequency per word."""
    merged: dict = {}
    for path in paths:
        for word, n in load_freq(path, min_freq).items():
            if n > merged.get(word, 0):
                merged[word] = n
    return merged


def collect(path: str, table: dict, *, skip_neutral_only: bool = False,
            skip_char_reading: set | None = None) -> tuple[dict, list]:
    """Return eligible Taiwan readings (both Traditional and Simplified keys) and ambiguous Simplified keys."""
    t2s = OpenCC("t2s")
    skip_cr = set(skip_char_reading or ())
    if skip_cr:
        # Match either Traditional or Simplified form of the skipped character.
        skip_cr |= {(t2s.convert(c), r) for c, r in skip_cr}
    all_tw: dict = {}
    diff_tw: dict = {}
    trad_by_simp: dict = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            trad = row["正體字形"]
            key = t2s.convert(trad)
            sylls = to_tone3(row["臺灣音讀"], table)
            if not usable(key, sylls):
                continue
            reading = " ".join(sylls)
            all_tw.setdefault(key, set()).add(reading)
            if skip_cr and (any((c, s) in skip_cr for c, s in zip(key, sylls))
                            or any((c, s) in skip_cr for c, s in zip(trad, sylls))):
                continue
            mainland = to_tone3(row["大陸音讀"], table)
            if real_difference(key, sylls, mainland, skip_neutral_only=skip_neutral_only):
                diff_tw[key] = reading
                if trad != key and HAN_WORD.fullmatch(trad):
                    trad_by_simp.setdefault(key, []).append(trad)
    ambiguous = sorted(key for key, readings in all_tw.items() if len(readings) > 1)
    for key in ambiguous:
        diff_tw.pop(key, None)
        trad_by_simp.pop(key, None)
    out: dict = {}
    for key, reading in diff_tw.items():
        out[key] = reading
        for trad in trad_by_simp.get(key, ()):
            out.setdefault(trad, reading)
    return out, ambiguous


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", required=True, help="兩岸詞典.csv (g0v/moedict-data-csld)")
    p.add_argument("--freq", action="append", required=True,
                   help="jieba-style frequency file (repeatable, e.g. dict.txt + dict.txt.big)")
    p.add_argument("--out", required=True, help="new JSON file (refuses to overwrite)")
    p.add_argument("--min-freq", type=int, default=20, help="minimum jieba frequency of a word")
    p.add_argument("--max-rules", type=int, default=5000)
    p.add_argument("--skip-words", default="", help="space- or comma-separated words to leave out")
    p.add_argument("--skip-char-reading", default="",
                   help="comma- or space-separated CHAR:READING pairs to skip (e.g. 播:bo4,综:zong4,蜗:gua1)")
    p.add_argument("--skip-neutral-only", action="store_true",
                   help="omit words whose only difference is a mainland neutral tone for the same syllable")
    a = p.parse_args()
    out = os.path.expanduser(a.out)
    if os.path.lexists(out):
        print(f"Error: {out} exists; choose a new name", file=sys.stderr)
        return 2
    if not 1 <= a.max_rules <= 5000:
        print("Error: --max-rules must be 1-5000", file=sys.stderr)
        return 2
    try:
        skip_cr = parse_skip_char_reading(a.skip_char_reading)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    t2s = OpenCC("t2s")
    skip = set(a.skip_words.replace(",", " ").split())
    skip |= {t2s.convert(w) for w in skip}
    freq = load_freqs(a.freq, a.min_freq)
    found, ambiguous = collect(a.csv, bopomofo_table(), skip_neutral_only=a.skip_neutral_only,
                               skip_char_reading=skip_cr)
    # Match frequency against either the key itself or its Simplified form so Traditional keys
    # survive when only a Simplified frequency list is supplied (and vice versa).
    kept = sorted(
        ((k, reading, max(freq.get(k, 0), freq.get(t2s.convert(k), 0)))
         for k, reading in found.items()
         if (k in freq or t2s.convert(k) in freq) and k not in skip and t2s.convert(k) not in skip),
        key=lambda kv: (-kv[2], kv[0]),
    )
    items = [{"key": k, "value": v} for k, v, _ in kept[:a.max_rules]]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "x", encoding="utf-8") as f:
        json.dump({"_source": SOURCE, "_skipped_ambiguous": ambiguous, "items": items},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Wrote {out}: {len(items)} rules ({len(found)} single-reading differences found, {len(ambiguous)} with "
          f"several Taiwan readings left out, {max(0, len(kept) - a.max_rules)} dropped by --max-rules)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
