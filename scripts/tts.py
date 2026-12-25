#!/usr/bin/env python3
"""Fish Audio TTS command-line tool (standard library only, no SDK needed).

Examples:
  python3 tts.py --text "你好，世界" --language zh-TW --out hello.mp3
  python3 tts.py --text-file script.txt --voice <reference_id> --format wav --out out.wav
  python3 tts.py --text "[calm] Hello" --model drama-3 --speed 1.1 --out a.mp3
  python3 tts.py --text-file final.txt --voice A --voice B --out talk.mp3 --dry-run

The API key is read from the FISH_API_KEY environment variable and is never
accepted on the command line. The tool never modifies its input file and
refuses to overwrite an existing output file unless --overwrite is given.
Optional: pip install opencc-python-reimplemented enables the
Traditional/Simplified vs --language check. Python 3.8+.
"""
from __future__ import annotations

import signal as _signal
import sys as _sys

# Quiet Ctrl-C everywhere, including while the modules below are still being imported.
_signal.signal(_signal.SIGINT, lambda *_: (print("Interrupted.", file=_sys.stderr), _sys.exit(130)))

import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fish_dict  # noqa: E402  (bundled next to this script)
import zh_years  # noqa: E402

URL = "https://api.fish.audio/v1/tts"
KNOWN_MODELS = {"s2.1-pro", "s2.1-pro-free", "drama-3", "s2-pro", "s1", "s3-pro"}
# Supported sample rates per format (API reference, "Audio formats supported").
SAMPLE_RATES = {"mp3": {32000, 44100}, "wav": {8000, 16000, 24000, 32000, 44100},
                "pcm": {8000, 16000, 24000, 32000, 44100}, "opus": {48000}}
DICT_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
MARKERS = fish_dict.MARKERS

HAN = r"\u3400-\u4dbf\u4e00-\u9fff"
KANA = r"\u3041-\u3096\u30a1-\u30fa\u30fc-\u30ff"  # excludes the middle dot U+30FB
HAN_RE = re.compile(f"[{HAN}]")
KANA_RE = re.compile(f"[{KANA}]")
PHONEME_TOKEN = re.compile(r"<\|phoneme_start\|>|<\|phoneme_end\|>")
PHONEME = re.compile(r"<\|phoneme_start\|>(.*?)<\|phoneme_end\|>", re.S)
SPEAKER = re.compile(r"<\|speaker:(\d+)\|>")
ANGLE_PIPE_TAG = re.compile(r"<\|[^|\n]*\|>")
# A bracket is a cue only when it holds a letter or Han character; [1] is plain text.
CUES = re.compile(
    rf"\[[^\]\n]*[A-Za-z{HAN}][^\]\n]*\]"
    r"|</?[a-z]+>"
    r"|<\|speaker:\d+\|>"
)
BRACKET_CUE = re.compile(rf"\[[^\]\n]*[A-Za-z{HAN}][^\]\n]*\]")
PAREN_CUE = re.compile(r"\([a-z][a-z-]*(?: [a-z-]+){0,6}\)")
PAIRED = re.compile(r"<(/?)([a-z]+)>")
DRAMA_TAGS = {"whisper", "emphasis", "soft", "fast", "slow", "stress", "forceful"}
LANG_TAGS = {"french", "spanish", "german", "japanese", "chinese", "korean", "italian"}
# Languages with dedicated normalization rules (docs table); some regional tags are excluded.
NORM_BASES = {"en", "zh", "ja", "ko", "es", "fr", "de", "it", "pt", "ru", "ar", "tr", "tl", "fil", "sv", "ms"}
NORM_EXCLUDED = {"zh-hk", "yue", "pt-pt", "es-419", "es-us", "id"}
# Characters that OpenCC s2t would convert but that are normal Traditional text too.
SHARED = set("台里后范余准云采系面才只制板松征周干发向表谷须钟价术郁凶夸冲吃床岳痴群峰皂斗灶秘唇丰")
TRAD_LANGS = {"zh-tw", "zh-hant", "zh-hant-tw"}
SIMP_LANGS = {"zh", "zh-cn", "zh-sg", "zh-hans", "zh-hans-cn", "zh-hans-sg"}


def opencc(config: str):
    try:
        from opencc import OpenCC
    except ImportError:
        return None
    return OpenCC(config).convert


def check_phonemes(text: str, errors: list, warnings: list, lang: str = "") -> None:
    """Sequential scan: tags must alternate start/end and hold plausible phonemes."""
    state = "closed"
    for m in PHONEME_TOKEN.finditer(text):
        is_start = m.group(0) == "<|phoneme_start|>"
        if is_start and state == "open":
            errors.append("nested or unclosed <|phoneme_start|> (a start tag follows another start tag)")
            return
        if not is_start and state == "closed":
            errors.append("<|phoneme_end|> without a matching <|phoneme_start|> (unbalanced or reversed tags)")
            return
        state = "open" if is_start else "closed"
    if state == "open":
        errors.append("unclosed <|phoneme_start|> tag (unbalanced)")
        return
    zh, ja, en = lang.startswith("zh") or lang == "yue", lang.startswith("ja"), lang.startswith("en")
    for m in PHONEME.finditer(text):
        body = m.group(1).strip()
        if not body:
            errors.append("empty phoneme tag")
        elif re.search(r"[\[\]<>|]", body):
            errors.append(f"phoneme tag contains a cue or markup, which would be read as phonemes: {body[:30]!r}")
        elif re.search(r"[，。、！？；：,.!?;:“”「」『』（）]", body):
            warnings.append(f"phoneme tag {body!r} contains punctuation; keep punctuation outside the tag")
        elif re.search(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]", body):
            warnings.append(f"phoneme tag {body!r} uses tone marks; write tone numbers (e.g. hang2)")
        elif zh and re.fullmatch(r"(?:[a-zü]+[1-5]\s*){2,}", body, re.I):
            warnings.append(f"phoneme tag {body!r} holds several syllables; use one tag per Chinese "
                            "character (e.g. <|phoneme_start|>yin2<|phoneme_end|><|phoneme_start|>hang2<|phoneme_end|>)")
        elif re.fullmatch(r"[A-Za-z]+\d{2,}", body) or re.fullmatch(r"[A-Za-z]+[6-9]", body):
            errors.append(f"invalid tone number in phoneme tag: {body!r} (use a single digit 1-5)")
        elif re.fullmatch(r"[A-Za-zü]+[1-5]", body) and "ü" in body:
            warnings.append(f"phoneme tag {body!r}: write ü as v ({body.replace('ü', 'v')}), the tone3 form "
                            "pypinyin produces and the Fish training pipeline uses")
        elif re.fullmatch(r"[A-Za-z]+0", body) and not (ja or en):
            warnings.append(f"phoneme tag {body!r}: tone 0 is used for Japanese accents; Chinese pinyin uses 1-5")
        elif re.fullmatch(r"[A-Za-z]+[1-5]", body) and not body.islower() and not en:
            warnings.append(f"phoneme tag {body!r}: Chinese pinyin should be lowercase, e.g. hang2")
        elif re.fullmatch(r"[A-Za-z]+", body) and not en:
            warnings.append(f"phoneme tag {body!r} has letters but no tone number "
                            "(Chinese pinyin needs one, e.g. hang2)")


def _protected_spans(text: str, model: str) -> list:
    """Return (start, end) spans for cues, tags, and existing phoneme spans."""
    patterns = [PHONEME, ANGLE_PIPE_TAG, BRACKET_CUE, PAIRED]
    if model == "s1":
        patterns.append(PAREN_CUE)
    return [m.span() for pattern in patterns for m in pattern.finditer(text)]


def load_dictionaries(a, errors: list, warnings: list, info: list, text: str = ""):
    """Build pronunciation_dictionary from --dictionary, --dictionary-file, FISH_DICTIONARY_FILE, or bundled dicts."""
    if a.dictionary and a.dictionary_file:
        errors.append("use --dictionary (published) or --dictionary-file (inline), not both: the API does not "
                      "accept both forms in one request")
        return None
    if a.dictionary:
        if fish_dict.default_files() and not a.no_default_dictionary:
            info.append(f"{fish_dict.ENV_VAR} is ignored because --dictionary (published) was given")
        if getattr(a, "expand_dictionary", False):
            warnings.append("--expand-dictionary applies only to inline dictionaries; ignored with --dictionary")
        return published_dictionaries(a, errors, info)
    paths = list(a.dictionary_file or [])
    lang = (a.language or "").strip().lower()
    is_zh_text = bool(fish_dict.HAN_RE.search(text)) and not lang.startswith("ja")
    if not paths and not a.no_default_dictionary:
        paths = fish_dict.default_files()
        if paths:
            info.append(f"default dictionaries from {fish_dict.ENV_VAR}: {', '.join(paths)} "
                        "(--no-default-dictionary turns them off)")
        elif is_zh_text:
            paths = fish_dict.bundled_files()
            if paths:
                info.append(f"auto-loaded bundled dictionaries: {', '.join(paths)} "
                            "(--no-default-dictionary turns them off)")
            else:
                warnings.append("Chinese text has no active pronunciation dictionaries; pass --dictionary-file "
                                f"or set {fish_dict.ENV_VAR} (or pass --no-default-dictionary to silence this)")
    if not paths:
        return None
    data = fish_dict.load_files(paths, errors, warnings, info)
    if data is not None:
        info.append(f"inline pronunciation dictionary: {sum(len(d['items']) for d in data)} rule(s) in "
                    f"{len(data)} dictionary(ies); alias rules change the billed length, phoneme rules do not")
    return data


def published_dictionaries(a, errors: list, info: list) -> list:
    refs = []
    for item in a.dictionary:
        did, sep, ver = item.partition(":")
        if not sep or not DICT_ID.fullmatch(did) or not DICT_ID.fullmatch(ver):
            errors.append(f"--dictionary {item!r}: use DICTIONARY_ID:VERSION_ID (letters, digits, _ and -, "
                          "max 128 each)")
            continue
        if ver.lower() == "latest" or re.fullmatch(r"V\d+", ver):
            errors.append(f"--dictionary {item!r}: send the copied version ID, not 'latest' or a display "
                          "number such as V1")
            continue
        refs.append({"id": did, "version": ver})
    if len(a.dictionary) > 3:
        errors.append(f"{len(a.dictionary)} dictionaries given; at most 3 per request")
    info.append("an unresolvable dictionary ID or version is skipped silently by the API; listen to check "
                "the rules were applied")
    return refs


def report_matches(text: str, data, warnings: list, info: list, *, model: str, from_default: bool) -> None:
    """Preview which inline rules the API will apply (same matching order as the docs)."""
    if not data:
        return
    matches = fish_dict.find_matches(text, data)
    if not matches:
        hint = "check that keys use the same script (Simplified or Traditional) as the text"
        if from_default and not HAN_RE.search(text):
            hint = f"use --no-default-dictionary to skip {fish_dict.ENV_VAR} for this request"
        warnings.append(f"no dictionary rule matches the text; {hint}")
        return

    info.append(f"dictionary rules matched in the text ({len(matches)}): {fish_dict.summarize(matches)}")
    patterns = [PHONEME, SPEAKER, BRACKET_CUE, PAIRED]
    if model == "s1":
        patterns.append(PAREN_CUE)
    spans = iter(sorted(m.span() for pattern in patterns for m in pattern.finditer(text)))
    span = next(spans, None)
    overlaps = {}
    for pos, rule in matches:
        while span is not None and span[1] <= pos:
            span = next(spans, None)
        if span is None:
            break
        if span[0] < pos + len(rule["key"]):
            overlaps[rule["key"]] = None
    if overlaps:
        keys = ", ".join(repr(key) for key in overlaps)
        warnings.append(f"dictionary keys {keys} match inside cues or tags; Fish uses raw substring "
                        "matching and may alter the cue or tag")


def preflight(a, text: str):
    """Checks to run before anything is sent. Returns (errors, warnings, info)."""
    errors, warnings, info = [], [], []
    plain = PHONEME.sub("x", text)  # each phoneme tag stands for one spoken character
    spoken = PHONEME_TOKEN.sub("", CUES.sub("", plain))
    if a.model == "s1":
        spoken = PAREN_CUE.sub("", spoken)
    nbytes = len(text.encode("utf-8"))
    spoken_n = len(re.sub(r"\s+", "", spoken))
    info.append(f"{spoken_n} spoken characters (whitespace excluded; {len(text)} including tags, cues "
                f"and whitespace), {nbytes} UTF-8 bytes")
    if a.model == "drama-3":
        info.append("drama-3 is billed by input size in UTF-8 bytes; the byte count above includes tags and cues "
                    "(a safe upper estimate)")
    if spoken_n >= 10000:
        warnings.append(f"{spoken_n} characters in one request. The Fish docs in references/ state no "
                        "maximum text length, so split long text into sections with "
                        "`pinyin_tag.py split --text-file FILE --out-dir NEWDIR --max-chars 3000`, synthesize "
                        "one section first, and join the audio files afterwards (for example "
                        "`ffmpeg -f concat -safe 0 -i list.txt -c copy joined.mp3`, if ffmpeg is installed)")
    found = re.search(r"https?://\S+|www\.\S+|[\w.+-]+@[\w-]+\.[\w.]+", spoken)
    if found:
        warnings.append(f"text contains a URL or email address ({found.group(0)[:40]!r}) that would be read "
                        "aloud; remove page headers, footers and link text first")
    labels = [m.group(0) for m in re.finditer(
        r"(?m)^[ \t\u3000]*(?![0-9]+[：:])([A-Za-z0-9\u3400-\u9fff]{1,8}(?: [A-Za-z0-9]{1,8})?)[：:](?![ \t]*[0-9“「『\"'])",
        spoken) if not re.search(r"[说說道曰云問问答叹嘆笑]$", m.group(1))]
    if len(labels) >= 3:
        warnings.append(f"{len(labels)} lines start with a 'label:' such as {labels[0].strip()!r}; speaker "
                        "labels would be read aloud. Replace them with <|speaker:N|> tags")
    if not re.search(r"\w", spoken):
        warnings.append("no speakable text after removing cues and tags; the request would still be "
                        "billed and may return audio without timestamps")

    # model, speed
    if a.model not in KNOWN_MODELS:
        errors.append(f"unknown model '{a.model}'; the API would silently fall back to s2.1-pro")
    elif a.model == "s1":
        warnings.append("s1 is deprecated (served by s2.1-pro after 2026-12-31) and uses (parenthesis) cues")
        if len(a.voice or []) > 1 or SPEAKER.search(text):
            errors.append("multi-speaker dialogue (several --voice values or <|speaker:N|> tags) works with the "
                          "S2 family and drama-3, not s1")
    elif a.model == "s3-pro":
        warnings.append("s3-pro is listed in the API schema's model enum, but the guides in references/ do not "
                        "describe it (cue syntax, pricing); test on a short sample first")
    if a.sample_rate is not None and a.sample_rate not in SAMPLE_RATES[a.format]:
        errors.append(f"--sample-rate {a.sample_rate} is not supported for {a.format}; use one of "
                      f"{', '.join(str(x) for x in sorted(SAMPLE_RATES[a.format]))}")
    if a.mp3_bitrate and a.format != "mp3":
        warnings.append(f"--mp3-bitrate only applies to mp3; it is ignored for {a.format}")
    if a.opus_bitrate is not None and a.format != "opus":
        warnings.append(f"--opus-bitrate only applies to opus; it is ignored for {a.format}")
    if a.speed is not None and not 0.5 <= a.speed <= 2.0:
        errors.append("--speed must be between 0.5 and 2.0")
    for name, val in (("--temperature", a.temperature), ("--top-p", a.top_p)):
        if val is not None and not 0.0 <= val <= 1.0:
            errors.append(f"{name} {val} is outside 0-1, the range the API schema allows")
    if a.volume is not None and not math.isfinite(a.volume):
        errors.append("--volume must be a finite number")
    if a.volume is not None and math.isfinite(a.volume) and not -60 <= a.volume <= 60:
        warnings.append(f"--volume {a.volume} dB is unusually large")

    # phoneme tags
    check_phonemes(text, errors, warnings, (a.language or "").strip().lower())

    # cues vs model
    brackets = BRACKET_CUE.findall(plain)
    if a.model == "s1" and brackets:
        warnings.append(f"[bracket] cues such as {brackets[0]} are S2/drama-3 syntax; s1 uses (parenthesis) cues")
    paren = PAREN_CUE.search(plain)
    if a.model != "s1" and paren:
        warnings.append(f"{paren.group(0)} looks like s1 syntax; with {a.model} it may be read aloud. "
                        "Use [bracket] cues")
    fn = re.search(r"[\[［]\d+[\]］]", plain)
    if fn:
        warnings.append(f"text contains the footnote marker {fn.group(0)}; footnote markers may be read aloud "
                        "or treated as cues. Remove them before sending")
    opens, closes = {}, {}
    for m in PAIRED.finditer(plain):
        closing, name = m.group(1) == "/", m.group(2)
        bucket = closes if closing else opens
        bucket[name] = bucket.get(name, 0) + 1
        if not closing:
            if name not in DRAMA_TAGS | LANG_TAGS:
                warnings.append(f"unknown tag <{name}>: not a documented drama-3 tag, so it may be read aloud")
            elif a.model != "drama-3":
                warnings.append(f"<{name}> paired tags are drama-3 only; with {a.model} they may be read aloud")
    for name in sorted(set(opens) | set(closes)):
        if opens.get(name, 0) != closes.get(name, 0):
            warnings.append(f"<{name}> opening and closing tags are not balanced")

    # speakers and voices
    speakers = {int(x) for x in SPEAKER.findall(text)}
    nvoices = len(a.voice or [])
    if speakers:
        if nvoices == 0:
            warnings.append("speaker tags present but no --voice given; no voice is selected per speaker")
        elif max(speakers) >= nvoices:
            errors.append(f"speaker tag index {max(speakers)} needs {max(speakers) + 1} voices; got {nvoices}")
        elif nvoices > max(speakers) + 1:
            warnings.append(f"{nvoices} voices given but speaker tags only use indexes 0-{max(speakers)}")
        for i in sorted(speakers):
            if i < nvoices:
                n = len(re.findall(rf"<\|speaker:{i}\|>", text))
                info.append(f"speaker {i} -> voice {a.voice[i]} ({n} turn(s))")
    elif nvoices > 1:
        warnings.append("several --voice values but no <|speaker:N|> tags in the text")
    elif nvoices == 0:
        info.append("no --voice: the default voice will be used")

    # language
    if a.language is not None and a.language != a.language.strip():
        errors.append(f"--language {a.language!r} has leading or trailing whitespace; the API allows only "
                      "letters, digits, - and _ (HTTP 400)")
    lang = (a.language or "").strip()
    if lang and lang.lower() != "auto":
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,35}", lang):
            errors.append(f"--language '{lang}' is not a valid BCP-47-style tag (letters, digits, - and _, "
                          "max 35 chars); the API would reject it with HTTP 400")
        else:
            lowered = lang.lower().replace("_", "-")
            if not re.fullmatch(r"[a-z]{2,3}", lowered.split("-")[0]):
                warnings.append(f"--language '{lang}' does not look like a language code (expected e.g. "
                                "zh-TW, en, ja); it would only skip normalization")
            if lowered in NORM_EXCLUDED or lowered.split("-")[0] not in NORM_BASES:
                info.append(f"language {lang} has no dedicated normalization rules; numbers and dates are "
                            "synthesized as written")
    lang = lang.lower().replace("_", "-")
    has_han, has_kana = HAN_RE.search(plain), KANA_RE.search(plain)
    if has_han or has_kana:
        if not lang or lang == "auto":
            warnings.append("CJK text without --language; set zh-TW, zh-CN or ja (it affects number/date "
                            "reading only). A few English words or digits inside Chinese text do not make it "
                            "mixed-language")
        elif lang.startswith("en"):
            warnings.append(f"--language {a.language} but the text contains CJK characters")
        elif has_kana and lang.startswith("zh"):
            warnings.append(f"--language {a.language} but the text contains Japanese kana")
        if lang.startswith("zh") or lang == "yue":
            han_only = CUES.sub("", PHONEME.sub("", text))
            t2s, s2t = opencc("t2s"), opencc("s2t")
            if t2s and s2t:
                # Compare how many Han characters change under each conversion. Counts alone mislead:
                # 乾/於 stay after Traditional->Simplified conversion, and 吃/床/群/峰 are normal in
                # Traditional text. Only a clear majority of one script counts.
                hans = [c for c in han_only if HAN_RE.match(c)]
                total = max(len(hans), 1)
                trad_n = sum(1 for c in hans if t2s(c) != c)
                simp_n = sum(1 for c in hans if c not in SHARED and s2t(c) != c)
                trad_r, simp_r = trad_n / total, simp_n / total
                looks_trad = trad_n >= 2 and trad_r > 3 * simp_r
                looks_simp = simp_n >= 2 and simp_r > 3 * trad_r
                if lang in TRAD_LANGS and looks_simp:
                    warnings.append(f"--language {a.language} (Traditional) but the text looks Simplified; "
                                    "use zh-CN, or keep the text Traditional")
                elif lang in SIMP_LANGS and looks_trad:
                    warnings.append(f"--language {a.language} (Simplified) but the text looks Traditional; "
                                    "use zh-TW, or convert the text with pinyin_tag.py simplify")
                elif trad_n >= 10 and simp_n >= 10 and min(trad_r, simp_r) >= 0.05:
                    warnings.append(f"text mixes Traditional-only ({trad_r:.0%}) and Simplified-only "
                                    f"({simp_r:.0%}) characters; it may be partly converted")
            else:
                info.append("OpenCC not installed: skipped the Traditional/Simplified vs --language check")
        years = zh_years.convert_years(spoken) if has_han and not lang.startswith("ja") else None
        if years and years.converted:
            first = years.converted[0]
            warnings.append(f"{len(years.converted)} four-digit year(s) written in digits, such as "
                            f"{first.original!r}; Fish reads them as amounts (两千零二十六). Write them digit "
                            f"by digit ({first.spoken!r}) with pinyin_tag.py simplify, or pinyin_tag.py years "
                            "for Traditional text")
        if has_han and not PHONEME.search(text):
            info.append("no phoneme tags: if the text has polyphonic Chinese characters, run "
                        "scripts/pinyin_tag.py scan and review before sending")
    return errors, warnings, info


def place_file(tmp: str, out: str, overwrite: bool) -> str:
    """Move the finished download into place without replacing an existing file of any name."""
    if overwrite:
        os.replace(tmp, out)
        return out
    root, ext = os.path.splitext(out)
    candidate, n = out, 0
    while True:
        try:
            os.link(tmp, candidate)  # atomic and exclusive
            break
        except FileExistsError:
            n += 1
            candidate = f"{root}-{n}{ext}"
        except OSError:  # no hard links on this filesystem: exclusive create and copy instead
            created = False
            try:
                with open(tmp, "rb") as src:
                    with open(candidate, "xb") as dst:
                        created = True  # from here on the file at candidate is ours
                        shutil.copyfileobj(src, dst)
                break
            except FileExistsError:
                n += 1
                candidate = f"{root}-{n}{ext}"
            except OSError:
                if created and os.path.exists(candidate):
                    os.remove(candidate)  # only our own partial copy, never a pre-existing file
                raise
    try:
        os.remove(tmp)
    except OSError:
        pass  # main() removes the temp file in its finally block
    if candidate != out:
        print(f"warning: {out} appeared during the download; saved the audio as {candidate} instead",
              file=sys.stderr)
    return candidate


def check_output_path(a) -> str | None:
    out = os.path.abspath(a.out)
    if os.path.isdir(out):
        return f"--out is a directory: {a.out}"
    parent = os.path.dirname(out)
    if not os.path.isdir(parent):
        return f"output directory does not exist: {parent}"
    if not os.access(parent, os.W_OK):
        return f"output directory is not writable: {parent}"
    if os.path.lexists(out):
        if a.text_file and a.text_file != "-" and os.path.exists(a.text_file) \
                and os.path.exists(out) and os.path.samefile(out, a.text_file):
            return "--out must not be the input text file (or a link to it)"
        if not a.overwrite:
            return f"{a.out} already exists; choose a new path or pass --overwrite"
    return None


def read_text(a) -> str:
    if a.text is not None:
        return a.text
    if a.text_file == "-":
        return sys.stdin.read()
    try:
        with open(a.text_file, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        print(f"Error: cannot read {a.text_file}: {e.strerror}", file=sys.stderr)
        raise SystemExit(2)
    except UnicodeDecodeError:
        print(f"Error: {a.text_file} is not valid UTF-8", file=sys.stderr)
        raise SystemExit(2)


def main() -> int:
    p = argparse.ArgumentParser(description="Fish Audio text-to-speech")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--text", help="Text to synthesize")
    src.add_argument("--text-file", help="UTF-8 file containing the text (- for stdin); never modified")
    p.add_argument("--out", required=True, help="Output audio file path (a new file)")
    p.add_argument("--overwrite", action="store_true",
                   help="Allow replacing an existing --out file (never the input)")
    p.add_argument("--model", default="s2.1-pro",
                   help="s2.1-pro (default), s2.1-pro-free, drama-3, s2-pro, s3-pro (API schema only), "
                        "s1 (deprecated)")
    p.add_argument("--voice", action="append",
                   help="reference_id; repeat for multi-speaker (use with <|speaker:N|>)")
    p.add_argument("--format", default="mp3", choices=["mp3", "wav", "pcm", "opus"])
    p.add_argument("--sample-rate", type=int, help="mp3: 32000/44100; wav, pcm: 8000/16000/24000/32000/44100; "
                   "opus: 48000 (default 44100, opus 48000)")
    p.add_argument("--mp3-bitrate", type=int, choices=[64, 128, 192])
    p.add_argument("--opus-bitrate", type=int, choices=[-1000, 24000, 32000, 48000, 64000],
                   help="bps; -1000 is automatic (the default)")
    p.add_argument("--speed", type=float, help="Speech speed, 0.5-2.0")
    p.add_argument("--volume", type=float, help="Volume adjustment (dB)")
    p.add_argument("--language", help="BCP-47 tag, e.g. zh-TW, zh-CN, en, ja; omit for text that is "
                   "substantially in several languages")
    p.add_argument("--latency", choices=["normal", "balanced", "low"],
                   help="normal: best quality; balanced (default): reduced latency; low: lowest latency")
    p.add_argument("--temperature", type=float)
    p.add_argument("--top-p", type=float)
    p.add_argument("--no-normalize", action="store_true", help="Disable text normalization (phoneme tags "
                   "are kept either way; disabling only stops rewriting of numbers, dates and URLs)")
    p.add_argument("--no-normalize-loudness", action="store_true",
                   help="Send prosody.normalize_loudness=false (S2 models; no effect on s1)")
    p.add_argument("--feature", action="append", help="Request feature flag, e.g. quality-guard (repeatable)")
    p.add_argument("--dictionary", action="append", metavar="ID:VERSION",
                   help="Published pronunciation dictionary (repeat, max 3); use the copied version ID")
    p.add_argument("--dictionary-file", action="append",
                   help="JSON file with inline pronunciation dictionaries (repeatable; max 3 dictionaries in "
                   "total, 5,000 rules each); cannot be combined with --dictionary. Default: the files in "
                   "FISH_DICTIONARY_FILE (separated by os.pathsep, ':' on macOS and Linux)")
    p.add_argument("--no-default-dictionary", action="store_true",
                   help="Ignore FISH_DICTIONARY_FILE and auto-loaded bundled dictionaries for this request")
    p.add_argument("--expand-dictionary", action="store_true",
                   help="Expand matched Chinese phoneme rules into per-syllable <|phoneme_start|>syl<|phoneme_end|> "
                        "tags in the text (keeps alias rules in pronunciation_dictionary)")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--dry-run", action="store_true",
                   help="Run pre-send checks and print the request summary; send nothing")
    a = p.parse_args()

    text = read_text(a)
    if not text.strip():
        print("Error: text is empty", file=sys.stderr)
        return 2

    errors, warnings, info = preflight(a, text)
    preflight_error_count = len(errors)
    dictionaries = load_dictionaries(a, errors, warnings, info, text=text)
    inline = bool(dictionaries) and all("items" in d for d in dictionaries)
    send_dictionaries = dictionaries
    if inline and len(errors) == preflight_error_count:
        report_matches(text, dictionaries, warnings, info, model=a.model, from_default=not a.dictionary_file)
        if a.expand_dictionary:
            text, send_dictionaries, expanded_count = fish_dict.expand_phonemes(
                text, dictionaries, skip_spans=_protected_spans(text, a.model))
            if expanded_count:
                info.append(f"expanded {expanded_count} matched Chinese phoneme occurrence(s) into inline "
                            "phoneme tags")
        else:
            send_dictionaries = fish_dict.prune_for_text(text, dictionaries)
    if a.feature and not all(f.strip() for f in a.feature):
        errors.append("--feature needs a non-empty flag name, e.g. quality-guard")
    warnings = list(dict.fromkeys(warnings))  # same message once, order kept
    errors = list(dict.fromkeys(errors))
    bad_path = check_output_path(a)
    if bad_path:
        errors.append(bad_path)
    for line in info:
        print(f"info: {line}", file=sys.stderr)
    for line in warnings:
        print(f"warning: {line}", file=sys.stderr)
    for line in errors:
        print(f"error: {line}", file=sys.stderr)
    if errors:
        print("Pre-send checks failed; nothing was sent.", file=sys.stderr)
        return 2

    body = {"text": text, "format": a.format}
    if a.voice:
        body["reference_id"] = a.voice[0] if len(a.voice) == 1 else a.voice
    if a.sample_rate:
        body["sample_rate"] = a.sample_rate
    if a.mp3_bitrate and a.format == "mp3":
        body["mp3_bitrate"] = a.mp3_bitrate
    prosody = {}
    if a.speed is not None:
        prosody["speed"] = a.speed
    if a.volume is not None:
        prosody["volume"] = a.volume
    if prosody:
        body["prosody"] = prosody
    if a.language:
        body["language"] = a.language
    if a.latency:
        body["latency"] = a.latency
    if a.temperature is not None:
        body["temperature"] = a.temperature
    if a.top_p is not None:
        body["top_p"] = a.top_p
    if a.no_normalize:
        body["normalize"] = False
    if a.opus_bitrate is not None and a.format == "opus":
        body["opus_bitrate"] = a.opus_bitrate
    if a.no_normalize_loudness:
        prosody["normalize_loudness"] = False
        body["prosody"] = prosody
    if a.feature:
        body["features"] = a.feature
    if send_dictionaries:
        body["pronunciation_dictionary"] = send_dictionaries

    if a.dry_run:
        shown = {k: v for k, v in body.items() if k != "text"}
        if "pronunciation_dictionary" in shown and inline:
            shown["pronunciation_dictionary"] = f"<{sum(len(d['items']) for d in send_dictionaries)} inline rule(s)>"
        print(f"Dry run OK; nothing was sent.\nmodel header: {a.model}\n"
              f"request (without text): {json.dumps(shown, ensure_ascii=False, allow_nan=False)}")
        print(f"text preview: {text[:200]!r}")
        return 0

    key = os.environ.get("FISH_API_KEY")
    if not key:
        print("Error: set the FISH_API_KEY environment variable first", file=sys.stderr)
        return 2

    req = urllib.request.Request(
        URL,
        data=json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "model": a.model,
        },
        method="POST",
    )
    part = None
    try:
        with urllib.request.urlopen(req, timeout=a.timeout) as r:
            fd, part = tempfile.mkstemp(prefix=".tts-", suffix=".part",
                                        dir=os.path.dirname(os.path.abspath(a.out)))
            with os.fdopen(fd, "wb") as f:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(part, 0o666 & ~mask)
        final = place_file(part, a.out, a.overwrite)  # part is removed in finally if it still exists
        a.out = final
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Request or write failed: {getattr(e, 'reason', e)}", file=sys.stderr)
        return 1
    finally:
        if part and os.path.exists(part):  # only our own unique temp file
            try:
                os.remove(part)
            except OSError as e:
                print(f"warning: could not remove the temporary file {part}: {e.strerror}", file=sys.stderr)

    print(f"Wrote {a.out} ({os.path.getsize(a.out)} bytes, model={a.model})")
    return 0


class _TolerantStdout:
    """stdout that survives a closed pipe, so main() always runs to the end and returns its real exit code."""

    def __init__(self, real):
        self._real = real
        self.broken = False
        self.error = None  # the first real write error (for example a full disk), reported by _finish

    def write(self, text):
        if self.broken:
            return len(text)
        try:
            return self._real.write(text)
        except BrokenPipeError:
            self.broken = True
            return len(text)
        except OSError as e:  # keep running so main() returns its real exit code; _finish reports it
            self.broken, self.error = True, e
            return len(text)

    def flush(self):
        if self.broken:
            return
        try:
            self._real.flush()
        except BrokenPipeError:
            self.broken = True
        except OSError as e:
            self.broken, self.error = True, e

    def __getattr__(self, name):
        return getattr(self._real, name)


class _ClosedStream:
    """Stand-in when the process was started with stdout or stderr closed (`>&-`, `2>&-`).

    Python then sets sys.stdout/sys.stderr to None, and print(file=None) would silently write to the
    OTHER stream or drop the text. stdout: remember that output was lost so the exit code says so.
    stderr: discard diagnostics instead of letting them leak into stdout."""
    encoding = "utf-8"

    def __init__(self, name: str, report_loss: bool):
        self.name, self._report_loss = name, report_loss
        self.error = None
        self.broken = False

    def write(self, text):
        if self._report_loss and text and self.error is None:
            import errno
            self.error = OSError(errno.EBADF, f"{self.name} is closed")
            self.broken = True
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return False

    def fileno(self):
        raise ValueError(f"{self.name} is closed")


def _silence_stream(stream) -> None:
    """Point a stream's file descriptor at /dev/null so Python cannot fail on it again at shutdown."""
    try:
        if stream is not None:
            fd = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(fd, stream.fileno())
            finally:
                os.close(fd)
    except (OSError, ValueError, AttributeError):
        pass


def _silence_stdout() -> None:
    _silence_stream(sys.stdout)


def _finish(code: int) -> int:
    """Flush stdout where errors can still be reported, and keep the real exit code."""
    err = None
    try:
        if sys.stdout is not None:
            sys.stdout.flush()
            err = getattr(sys.stdout, "error", None)  # a write error swallowed earlier by the wrapper
    except BrokenPipeError:  # the reader closed the pipe (for example `| head`): not an error
        _silence_stdout()
    except (OSError, ValueError) as e:  # for example a full disk: the output really was lost
        err = e
    if err is not None:
        try:
            print(f"error: could not write the output: {getattr(err, 'strerror', None) or err}", file=sys.stderr)
        except OSError:
            pass  # stderr is broken too: nothing more can be reported, the exit code still says it failed
        if hasattr(sys.stdout, "error"):
            sys.stdout.error = None  # report once, even though _finish runs again on SystemExit
        _silence_stdout()
        code = code or 1
    if sys.stderr is not None:
        sys.stderr.flush()  # the tolerant wrapper records a failure instead of raising
        if getattr(sys.stderr, "broken", False):
            _silence_stream(sys.stderr)  # otherwise the exit code becomes 120 at interpreter shutdown
    return code


if __name__ == "__main__":
    sys.stdout = _TolerantStdout(sys.stdout) if sys.stdout is not None else _ClosedStream("standard output", True)
    sys.stderr = _TolerantStdout(sys.stderr) if sys.stderr is not None else _ClosedStream("standard error", False)
    _code = 0
    try:
        _code = main()
        sys.exit(_finish(_code))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
    except SystemExit as _e:  # also covers argparse --help/errors, so output problems are reported too
        if _e.code is None:
            _code = 0
        elif isinstance(_e.code, int):
            _code = _e.code
        else:
            print(_e.code, file=sys.stderr)
            _code = 1
        sys.exit(_finish(_code))
    except BrokenPipeError:  # defensive: the wrapper above normally prevents this
        _silence_stdout()
        sys.exit(_code)
