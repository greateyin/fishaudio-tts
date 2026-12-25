#!/usr/bin/env python3
"""Build a Fish Audio pronunciation dictionary for common Chinese polyphone words.

Inputs (both MIT licensed, download them yourself):
  --phrases  large_pinyin.txt from https://github.com/mozillazg/phrase-pinyin-data
  --freq     dict.txt from https://github.com/fxsjy/jieba (word, frequency, POS)

Target characters are the polyphones in pinyin_tag.py's watch list plus every Simplified
character that OpenCC t2s makes out of Traditional characters with different readings
(乾/幹 -> 干, 髮/發 -> 发, 臟/髒 -> 脏 ...), plus --extra-chars. For each target, common
words (2-4 characters, frequency >= --min-freq, exactly one reading in the phrase data)
are kept for EVERY reading, not only the rare one: the API matches the earliest key
first, so 若干 (gan1) in the dictionary stops 干事 (gan4) from matching inside 若干事项.

Example:
  python3 build_zh_dict.py --phrases large_pinyin.txt --freq dict.txt \\
      --out ../dictionaries/zh-polyphones.json
Needs pypinyin and opencc-python-reimplemented. Python 3.8+.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from opencc import OpenCC
from pypinyin import Style, pinyin
from pypinyin.contrib.tone_convert import to_tone3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pinyin_tag import PHRASE_FIXES, WATCH  # noqa: E402

HAN_WORD = re.compile(r"[一-鿿]{2,4}")
# Function characters cross word boundaries (带着手机 would match 着手 zhuo2, 慢慢地上楼 地上 di4);
# the model reads them from context, so they are never targets.
FUNCTION_CHARS = set("着了得地的")
# Words whose reading depends on meaning; the phrase data lists only one, so pinning them is wrong
# half the time (同行 tong2 hang2 colleague / tong2 xing2 travel together).
AMBIGUOUS_WORDS = set("同行 一行 便宜 地道 大发 干将 转向 转动 好事 朝阳 大夫 行头 背包 调头 "
                      "长发 发难 重创 种种 只身 单于 重重 累累 调档 单行 相差 行会 干重 "
                      "上行 成行 上调 外传 大乐 小调 有数".split())
# These short keys conflict with readings inside 各有所长, 刀耕火种 and 枪杆子.
SUBSTRING_CONFLICTS = {"所长", "火种", "杆子"}
# Single characters that often stand alone before the next word. A 2-character key starting with one
# of them can swallow the first character of that word: 并重 in 并重新评估 (chong2 read as zhong4).
STANDALONE = set("并也都就还又再不很最更太才已将把被让给对在从向往和与跟及或而但却只仅便即刚总共正能会要可该应极较")
SAFE_STANDALONE_WORDS = {"还款", "还钱", "还债"}
TONE3 = re.compile(r"[a-z]+[1-5]")
SOURCES = ("phrase-pinyin-data (MIT, mozillazg) readings; jieba dict.txt (MIT) frequencies; "
           "OpenCC t2s character merges")


def merged_chars() -> set:
    """Simplified characters whose Traditional sources have different default readings."""
    t2s = OpenCC("t2s")
    sources: dict = {}
    for code in range(0x4E00, 0xA000):
        t = chr(code)
        s = t2s.convert(t)
        if len(s) == 1:
            sources.setdefault(s, set()).add(t)
    out = set()
    for s, ts in sources.items():
        variants = ts | {s}
        if len(variants) < 2 or not "\u4e00" <= s <= "\u9fff":
            continue
        readings = {pinyin(t, style=Style.TONE3, neutral_tone_with_five=True)[0][0] for t in variants}
        if len({reading for reading in readings if TONE3.fullmatch(reading)}) > 1:
            out.add(s)
    return out


def load_freq(path: str, min_freq: int) -> dict:
    freq = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2 and HAN_WORD.fullmatch(parts[0]) and int(parts[1]) >= min_freq:
                freq[parts[0]] = int(parts[1])
    return freq


def load_readings(path: str, wanted: dict) -> dict:
    """word -> set of tone3 readings, only for words in `wanted`."""
    readings: dict = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or ": " not in line:
                continue
            word, _, py = line.rstrip("\n").partition(": ")
            if word not in wanted:
                continue
            sylls = py.split()
            if len(sylls) != len(word):
                continue
            tone3 = " ".join(to_tone3(s, v_to_u=False, neutral_tone_with_five=True) for s in sylls)
            readings.setdefault(word, set()).add(tone3)
    return readings


def char_readings(entries: list, ch: str) -> dict:
    """reading of `ch` -> total frequency of the words that read it that way."""
    share: dict = {}
    for word, reading, n in entries:
        for c, syl in zip(word, reading.split()):
            if c == ch:
                share[syl] = share.get(syl, 0) + n
    return share


def build(a) -> dict:
    t2s = OpenCC("t2s")
    targets = ({c for c in WATCH if t2s.convert(c) == c} | merged_chars()
               | set(a.extra_chars)) - set(a.skip_chars) - FUNCTION_CHARS
    freq = load_freq(a.freq, a.min_freq)
    candidates = {w: n for w, n in freq.items() if any(c in targets for c in w)}
    readings = load_readings(a.phrases, candidates)
    for word in candidates.keys() & PHRASE_FIXES.keys():
        readings[word] = {PHRASE_FIXES[word]}
    entries = [(w, next(iter(r)), candidates[w]) for w, r in readings.items()
               if len(r) == 1 and w not in AMBIGUOUS_WORDS and w not in SUBSTRING_CONFLICTS
               and not FUNCTION_CHARS & set(w)
               and (len(w) != 2 or w[0] not in STANDALONE or w in SAFE_STANDALONE_WORDS)]
    kept_chars = []
    for ch in sorted(targets):
        share = char_readings(entries, ch)
        total = sum(share.values())
        default_r = pinyin(ch, style=Style.TONE3, neutral_tone_with_five=True)[0][0].replace("ü", "v")
        if total and ((len(share) > 1 and min(share.values()) / total >= a.min_share)
                      or (len(share) == 1 and next(iter(share)) != default_r)):
            kept_chars.append(ch)
    kept = [(w, r, n) for w, r, n in entries
            if w in SAFE_STANDALONE_WORDS or any(c in kept_chars for c in w)]
    kept.sort(key=lambda e: (-e[2], e[0]))
    s2tw = OpenCC("s2tw")
    expanded = []
    seen: set = set()
    for w, r, _ in kept:
        if w not in seen:
            seen.add(w)
            expanded.append({"key": w, "value": r})
        tw = s2tw.convert(w)
        if tw != w and tw not in seen:
            seen.add(tw)
            expanded.append({"key": tw, "value": r})
    items = expanded[:a.max_rules]
    return {"_source": SOURCES, "_chars": "".join(kept_chars),
            "_settings": {"min_freq": a.min_freq, "min_share": a.min_share, "max_rules": a.max_rules,
                          "dropped_for_cap": max(0, len(expanded) - a.max_rules)},
            "items": items}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--phrases", required=True, help="large_pinyin.txt (phrase-pinyin-data)")
    p.add_argument("--freq", required=True, help="jieba dict.txt")
    p.add_argument("--out", required=True, help="new JSON file (refuses to overwrite)")
    p.add_argument("--min-freq", type=int, default=100, help="minimum jieba frequency of a word")
    p.add_argument("--min-share", type=float, default=0.0,
                   help="keep a character only if its rarest reading covers this share of its word frequency")
    p.add_argument("--max-rules", type=int, default=5000, help="the API allows 5,000 rules per dictionary")
    p.add_argument("--extra-chars", default="", help="more Simplified characters to cover")
    p.add_argument("--skip-chars", default="", help="characters to leave out")
    a = p.parse_args()
    if not 1 <= a.max_rules <= 5000:
        print("Error: --max-rules must be 1-5000", file=sys.stderr)
        return 2
    if os.path.lexists(a.out):
        print(f"Error: {a.out} exists; choose a new name", file=sys.stderr)
        return 2
    result = build(a)
    with open(a.out, "x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
        f.write("\n")
    s = result["_settings"]
    print(f"Wrote {a.out}: {len(result['items'])} rules for {len(result['_chars'])} characters "
          f"({result['_chars']}); {s['dropped_for_cap']} dropped by --max-rules", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
