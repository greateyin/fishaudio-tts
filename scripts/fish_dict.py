"""Pronunciation dictionaries for tts.py: load, validate, and preview which rules match.

Standard library only. Matching follows the Fish Audio docs ("Request Limits and
Matching"): dictionaries are combined in order, the first entry of a duplicate key
wins, the earliest match in the text wins, and at the same position the longest key
wins. Replacement values are not matched again.
"""
from __future__ import annotations

import json
import os
import re

MARKERS = ("<|phoneme_start|>", "<|phoneme_end|>")
MAX_DICTS = 3
MAX_RULES = 5000
ENV_VAR = "FISH_DICTIONARY_FILE"
PINYIN_TONE_MARKS = re.compile(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]")
INVALID_PINYIN_TONE = re.compile(r"[a-zü]+(?:[0-9]{2,}|[6-9])")
PHONEME_PUNCTUATION = re.compile(r"[，。、！？；：,.!?;:“”「」『』（）]")
IPA_SYMBOLS = re.compile(r"[\u0250-\u02afˈˌː]")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
PINYIN_VALUE_RE = re.compile(r"[a-z]+[1-5](?:\s+[a-z]+[1-5])*")


def fold(key: str, case_sensitive: bool) -> str:
    """The API folds ASCII letters only when a rule is case-insensitive."""
    return key if case_sensitive else "".join(c.lower() if c.isascii() else c for c in key)


def default_files() -> list:
    """Paths from FISH_DICTIONARY_FILE (os.pathsep-separated), empty entries dropped."""
    raw = os.environ.get(ENV_VAR, "")
    return [p for p in (s.strip() for s in raw.split(os.pathsep)) if p]


def bundled_files(skill_root: str | None = None, *, home: str | None = None) -> list:
    """Existing bundled/local Chinese dictionaries in priority order."""
    if skill_root is None:
        skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home_dir = os.path.expanduser("~") if home is None else os.path.expanduser(home)
    candidates = [
        os.path.join(skill_root, "dictionaries", "zh-custom.json"),
        os.path.join(home_dir, ".config", "fishaudio-tts", "zh-tw-readings.json"),
        os.path.join(skill_root, "dictionaries", "zh-polyphones.json"),
    ]
    return [p for p in candidates if os.path.isfile(p)]


def read_file(path: str) -> list:
    """Return the dictionaries in one JSON file as a list of {"items": [...]}; raise ValueError."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"cannot read JSON from {path}: {e}") from e
    if isinstance(data, dict) and "pronunciation_dictionary" in data:
        data = data["pronunciation_dictionary"]
    if isinstance(data, dict):
        data = [data]
    if isinstance(data, list) and data and all(isinstance(x, dict) and "key" in x for x in data):
        data = [{"items": data}]  # a bare list of rules is one dictionary
    if not isinstance(data, list) or not all(isinstance(d, dict) and isinstance(d.get("items"), list)
                                             for d in data):
        raise ValueError(f"{path} must hold a dictionary {{\"items\": [...]}}, a list of them, or a list "
                         "of {key, value, type?, case_sensitive?} rules")
    # Keep only "items": other top-level fields (such as a "_source" note) are not sent.
    return [{"items": d["items"]} for d in data]


def _check_alias(where: str, key: str, val: str, errors: list, warnings: list) -> None:
    if key != key.strip() or re.search(r"[\x00-\x1f\x7f()\[\]]", key) or "<|" in key or "|>" in key:
        errors.append(f"{where}: an alias key must not start or end with whitespace or contain "
                      "control characters, <|, |>, (, ), [ or ]")
    elif re.search(r"[<>]", key):
        warnings.append(f"{where}: the API schema also forbids < and > in alias keys (the guide "
                        "forbids only <| and |>); the request may be rejected")
    if "<|" in val or "|>" in val:
        errors.append(f"{where}: an alias value must not contain <| or |>")


def _check_phoneme(where: str, value: str, warnings: list) -> None:
    stripped = value.strip()
    if IPA_SYMBOLS.search(value) or (stripped.startswith("/") and stripped.endswith("/")):
        return  # IPA may use dots for syllable boundaries and diacritics for tone.
    if PINYIN_TONE_MARKS.search(value):
        warnings.append(f"{where}: use tone numbers instead of pinyin tone marks (e.g. hang2)")
    tokens = PHONEME_PUNCTUATION.sub(" ", value).split()
    if any("ü" in token and re.fullmatch(r"[a-zü]+[0-9]*", token) for token in tokens):
        warnings.append(f"{where}: write pinyin ü as v (e.g. lv4)")
    if any(INVALID_PINYIN_TONE.fullmatch(token) for token in tokens):
        warnings.append(f"{where}: invalid pinyin tone number; use a single digit 1-5")
    if PHONEME_PUNCTUATION.search(value):
        warnings.append(f"{where}: phoneme value contains punctuation; keep it outside the value")


def _check_rule(where: str, r, errors: list, warnings: list) -> bool:
    """Validate one rule; return True when it is usable for matching."""
    if not isinstance(r, dict) or set(r) - {"key", "value", "type", "case_sensitive"}:
        errors.append(f"{where}: a rule is an object with key, value, type?, case_sensitive? only")
        return False
    key, val = r.get("key"), r.get("value")
    typ = "phoneme" if r.get("type") is None else r.get("type")
    if not isinstance(key, str) or not 1 <= len(key) <= 256:
        errors.append(f"{where}: key must be text of 1-256 characters")
        return False
    if not isinstance(val, str) or not 1 <= len(val) <= 1024:
        errors.append(f"{where}: value must be text of 1-1,024 characters")
        return False
    if typ not in ("phoneme", "alias"):
        errors.append(f"{where}: type must be phoneme or alias")
    if "case_sensitive" in r and not isinstance(r["case_sensitive"], bool):
        errors.append(f"{where}: case_sensitive must be true or false")
    if any(m in key or m in val for m in MARKERS):
        errors.append(f"{where}: key and value must not contain phoneme markers (the engine adds them)")
    if typ == "alias":
        _check_alias(where, key, val, errors, warnings)
    elif typ == "phoneme":
        _check_phoneme(where, val, warnings)
    return True


def validate(data: list, errors: list, warnings: list, info: list | None = None) -> None:
    """Check limits and every rule. A duplicate key inside one dictionary is a warning; a key that an
    earlier dictionary already has is an intended override and only counted in `info`."""
    if not data:
        warnings.append("the dictionary files hold no dictionaries; nothing is applied")
    if len(data) > MAX_DICTS:
        errors.append(f"{len(data)} dictionaries in total; at most {MAX_DICTS} per request")
    ci_seen: dict = {}
    cs_seen: dict = {}
    overridden = 0
    for n, d in enumerate(data, 1):
        if not d["items"]:
            warnings.append(f"dictionary {n} has no rules; it does nothing")
        if len(d["items"]) > MAX_RULES:
            errors.append(f"dictionary {n}: {len(d['items'])} rules; at most {MAX_RULES:,} per dictionary")
        for r in d["items"]:
            where = f"dictionary {n}, rule {r.get('key')!r}" if isinstance(r, dict) else f"dictionary {n}"
            if not _check_rule(where, r, errors, warnings):
                continue
            key = r["key"]
            folded = fold(key, False)
            prior = ci_seen.get(folded)
            if r.get("case_sensitive") or not re.search(r"[A-Za-z]", key):
                exact = cs_seen.get(key)
                if exact is not None:
                    prior = exact if prior is None else min(prior, exact)
            if prior == n:
                warnings.append(f"{where}: duplicate key; the first entry wins")
            elif prior is not None:
                overridden += 1
            if r.get("case_sensitive"):
                cs_seen.setdefault(key, n)
            else:
                ci_seen.setdefault(folded, n)
    if overridden and info is not None:
        info.append(f"{overridden} key(s) also appear in an earlier dictionary; the earlier one wins")


def load_files(paths: list, errors: list, warnings: list, info: list | None = None) -> list | None:
    """Read and validate several dictionary files; their dictionaries are sent in file order."""
    data: list = []
    failed = False
    for path in paths:
        try:
            data.extend(read_file(path))
        except ValueError as e:
            errors.append(f"dictionary file: {e}")
            failed = True
    if data or not failed:
        validate(data, errors, warnings, info)
    return None if failed else data


def _index(data: list) -> dict:
    """First character -> [(matching key, insertion order, rule)]."""
    first: dict = {}
    order = 0
    for d in data:
        for r in d["items"]:
            if not isinstance(r, dict) or not all(isinstance(r.get(field), str) and r[field]
                                                  for field in ("key", "value")):
                continue
            k = fold(r["key"], bool(r.get("case_sensitive")))
            first.setdefault(k[0], []).append((k, order, r))
            order += 1
    return first


def find_matches(text: str, data: list) -> list:
    """Simulate the API's matching: [(position, rule)] in text order, without overlaps."""
    index = _index(data)
    folded = fold(text, False)
    out, i = [], 0
    while i < len(text):
        candidates = index.get(text[i], [])
        if folded[i] != text[i]:
            candidates = candidates + index.get(folded[i], [])
        hit = None
        for k, order, r in candidates:
            src = text if r.get("case_sensitive") else folded
            if src.startswith(k, i) and (hit is None or (-len(k), order) < (-len(hit[0]), hit[1])):
                hit = (k, order, r)
        if hit:
            out.append((i, hit[2]))
            i += len(hit[0])
        else:
            i += 1
    return out


def summarize(matches: list, limit: int | None = None) -> str:
    """Count each matched rule, in the order it first matched."""
    counts: dict = {}
    for _, r in matches:
        kind = r.get("type")
        signature = (r["key"], r["value"], "phoneme" if kind is None else kind, bool(r.get("case_sensitive")))
        counts[signature] = counts.get(signature, 0) + 1
    shown = ", ".join(f"{key}{'=' if kind == 'phoneme' else '->'}{value} x{n}"
                      for (key, value, kind, _), n in list(counts.items())[:limit])
    more = f" (+{len(counts) - limit} more)" if limit is not None and len(counts) > limit else ""
    return shown + more


def _rule_priority_map(data: list) -> dict:
    """Map rule object id -> insertion order across dictionaries."""
    prio = {}
    order = 0
    for d in data:
        for r in d["items"]:
            prio[id(r)] = order
            order += 1
    return prio


def _dedup_rules(rules_list: list, prio: dict) -> list:
    """Deduplicate rules preserving first-match order and original priority for colliding folded keys."""
    seen: dict = {}
    ordered: list = []
    for r in rules_list:
        kind = "phoneme" if r.get("type") is None else r.get("type")
        sig = (r["key"], r["value"], kind, bool(r.get("case_sensitive")))
        if sig not in seen:
            seen[sig] = r
            ordered.append(r)
    # If two distinct matched rules share a folded key (e.g. case-sensitive vs insensitive),
    # keep the higher-priority (earlier in `data`) rule before the lower-priority one.
    by_folded: dict = {}
    for idx, r in enumerate(ordered):
        by_folded.setdefault(fold(r["key"], False), []).append(idx)
    for indices in by_folded.values():
        if len(indices) > 1:
            sorted_rules = sorted((ordered[i] for i in indices), key=lambda r: prio.get(id(r), 0))
            for i, r in zip(indices, sorted_rules):
                ordered[i] = r
    return ordered


def prune_for_text(text: str, data: list) -> list:
    """Return a single compact dictionary holding only the distinct rules matched in `text`."""
    if not data:
        return []
    matches = find_matches(text, data)
    if not matches:
        return []
    prio = _rule_priority_map(data)
    items = _dedup_rules([r for _, r in matches], prio)
    return [{"items": items}]


def is_zh_phoneme_rule(rule: dict) -> bool:
    """Return True for Chinese tone-number pinyin phoneme rules."""
    kind = rule.get("type")
    if kind is not None and kind != "phoneme":
        return False
    val = rule.get("value", "")
    return isinstance(val, str) and bool(PINYIN_VALUE_RE.fullmatch(val.strip()))


def expand_phonemes(text: str, data: list, *, skip_spans: list | None = None) -> tuple[str, list, int]:
    """Expand matched Chinese phoneme rules into per-syllable <|phoneme_start|>syl<|phoneme_end|> tags.

    Regions listed in `skip_spans` (sorted or unsorted (start, end) tuples) are copied verbatim.
    Non-expanded matched rules (such as aliases) are returned in a single compact dictionary list.
    Returns (expanded_text, remaining_dicts, expanded_count).
    """
    if not data:
        return text, [], 0
    # Merge overlapping skip_spans.
    merged: list = []
    for start, end in sorted(skip_spans or ()):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    out: list = []
    remaining_rules: list = []
    expanded_count = 0
    cursor = 0
    segments = []
    for start, end in merged:
        if cursor < start:
            segments.append((False, text[cursor:start]))
        segments.append((True, text[start:end]))
        cursor = end
    if cursor < len(text):
        segments.append((False, text[cursor:]))

    for protected, seg in segments:
        if protected or not seg:
            out.append(seg)
            continue
        matches = find_matches(seg, data)
        if not matches:
            out.append(seg)
            continue
        pos = 0
        for m_start, rule in matches:
            if m_start > pos:
                out.append(seg[pos:m_start])
            m_end = m_start + len(rule["key"])
            if is_zh_phoneme_rule(rule):
                tags = "".join(f"{MARKERS[0]}{syl}{MARKERS[1]}" for syl in rule["value"].strip().split())
                out.append(tags)
                expanded_count += 1
            else:
                out.append(seg[m_start:m_end])
                remaining_rules.append(rule)
            pos = m_end
        if pos < len(seg):
            out.append(seg[pos:])

    prio = _rule_priority_map(data)
    remaining = [{"items": _dedup_rules(remaining_rules, prio)}] if remaining_rules else []
    return "".join(out), remaining, expanded_count
