#!/usr/bin/env python3
"""Prepare Chinese text for Fish Audio: simplify, find polyphones, tag, compare.

Only polyphonic characters that are actually misread need pinyin. Homophones
sound identical and never need conversion. Do not convert a whole script.

The input is never modified. Results go to stdout or to a NEW --out file;
--out refuses to overwrite the input or any existing file.

Requires: pip install pypinyin opencc-python-reimplemented

Pipeline (each step reads the previous working file and writes a new one):
  simplify  original.txt -> base.txt        (Traditional -> Simplified; 2026年 -> 二零二六年)
  scan      base.txt                        (review polyphones)
  apply     base.txt --set 3=hang2 ... -> tagged.txt
  (add emotion cues by hand -> directed.txt)
  compare   tagged.txt directed.txt --ignore-cues   (must be identical)

Examples:
  python3 pinyin_tag.py simplify --text-file original.txt --out base.txt
  python3 pinyin_tag.py scan --text-file base.txt
  python3 pinyin_tag.py apply --text-file base.txt --set 3=hang2 --out tagged.txt
  python3 pinyin_tag.py compare original.txt base.txt
  python3 pinyin_tag.py compare tagged.txt directed.txt --ignore-cues

Indexes are 0-based character positions in the exact text given to scan/apply.
Output tag format: <|phoneme_start|>hang2<|phoneme_end|>, one tag per character.
"""
from __future__ import annotations

import signal as _signal
import sys as _sys

# Quiet Ctrl-C everywhere, including while the modules below are still being imported.
_signal.signal(_signal.SIGINT, lambda *_: (print("Interrupted.", file=_sys.stderr), _sys.exit(130)))

import argparse
import difflib
import os
import re
import sys

try:
    from pypinyin import Style, lazy_pinyin, pinyin
except ImportError:
    print("Error: pypinyin is required. Install the dependencies with: pip install -r requirements.txt "
          "(in the skill folder), or: pip install pypinyin opencc-python-reimplemented", file=sys.stderr)
    sys.exit(2)

import zh_years  # noqa: E402  (bundled next to this script)

CJK = re.compile(r"[㐀-䶿一-鿿]")
TAG = "<|phoneme_start|>{}<|phoneme_end|>"
TONE3 = dict(style=Style.TONE3, neutral_tone_with_five=True)

# Characters whose readings are commonly misjudged even when the suggestion
# equals the single-character default (curated by hand, not from a dataset).
# Example from testing: 还款 was suggested hai2 (should be huan2).
WATCH = set("还得行长重乐觉差曾数传为背干着著地荷降薄载假调量率省属朝藏种只转便单"
            "還長樂覺數傳為幹乾載調種轉單屬藏")
# Both Traditional and Simplified forms are checked (Traditional text keeps 還/長/覺...).
WATCH_BOTH = lambda ch, basis_ch: ch in WATCH or basis_ch in WATCH  # noqa: E731

# Tone-sandhi characters: the surface reading (yi2, bu2) is produced by the model; tagging is wrong.
SANDHI_IGNORE = set("一不")
MAX_EXPAND_WORD = 4  # longer dictionary phrases are not expanded (their stored readings can be wrong)

# Confirmed pypinyin errors found in testing (Simplified forms; applied for suggestions only).
PHRASE_FIXES = {
    "还款": "huan2 kuan3", "还钱": "huan2 qian2", "还债": "huan2 zhai4", "归还": "gui1 huan2",
    "多得数不清": "duo1 de5 shu3 bu4 qing1", "数不清": "shu3 bu4 qing1",
    "睡不着": "shui4 bu4 zhao2",
    "还没": "hai2 mei2",
}
ZHE_SHOU_VERBS = "带拿握抱提戴举牵拉攥捏摸端托扛背"

# 长 is deliberately NOT patched with phrase rules: 长 is zhang3 (elder, grow) or chang2 (length)
# depending on meaning, and pypinyin is right as often as any rule. scan always shows it.

# Single-character default overrides (tone-marked, as pypinyin expects).
SINGLE_FIXES = {"没": "méi,mò"}

# 著 is left unchanged by OpenCC. For reading decisions only, treat 著 as 着 (zhe5/zhao2/zhuo2)
# unless it sits inside a word where it is zhu4. The output text is never changed.
ZHU_WORDS = ("著名", "著作", "著述", "著稱", "著称", "著者", "著錄", "著录")  # zhu4 wherever they occur
# Words that END in 著 (zhu4). They only count when the next character does not start a verb
# phrase such as 著急/著眼/著涼, so 明顯著急 is not read as 顯著.
ZHU_SUFFIX_WORDS = ("顯著", "显著", "卓著", "昭著", "專著", "专著", "名著", "編著", "编著", "論著", "论著",
                    "譯著", "译著", "遺著", "遗著", "原著", "巨著", "偉著", "伟著", "土著")
ZHU_NOT_BEFORE = "急想手重陸火涼迷眼膽"

# Emotion cues and tags. A bracket counts as a cue only if it contains a letter or a
# Han character, so footnote markers like [1] are treated as ordinary text.
CUES = re.compile(
    r"\[[^\]\n]*[A-Za-z\u3400-\u9fff][^\]\n]*\]"     # [emotion] / [direction]
    r"|</?[a-z]+>"                                      # drama-3 paired tags
    r"|<\|speaker:\d+\|>"                              # speaker turns
)
PAREN_CUES = re.compile(r"\([a-z][a-z-]*(?: [a-z-]+){0,6}\)")           # s1 style (happy), (break)


def die(msg: str, code: int = 2):
    print(f"Error: {msg}", file=sys.stderr)
    raise SystemExit(code)


def read_source(a) -> str:
    if getattr(a, "text", None) is not None:
        return a.text
    if a.text_file == "-":
        return sys.stdin.read()
    return read_file(a.text_file)


def read_file(path: str) -> str:
    try:
        with open(path, encoding="utf-8", newline="") as f:  # newline="" keeps CRLF as-is
            return f.read()
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    except UnicodeDecodeError:
        die(f"{path} is not valid UTF-8")


def write_new(out: str, content: str, src_file: str | None, overwrite: bool = False) -> None:
    """Write a working copy. Never overwrite the input or any existing file."""
    if src_file and src_file != "-" and os.path.exists(out) and os.path.exists(src_file):
        if os.path.samefile(out, src_file):  # also catches hard links and symlinks
            die("--out must not be the input file (or a link to it); write to a separate temp file")
    if os.path.isdir(out):
        die(f"--out is a directory: {out}")
    if os.path.islink(out):
        die(f"--out is a symbolic link: {out}; write to a regular file path")
    if os.path.exists(out) and not overwrite:
        die(f"{out} already exists; choose a new path or pass --overwrite-out "
            "(only for a working copy you created)")
    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        die(f"directory does not exist: {parent}")
    import tempfile
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".pt-", suffix=".tmp", dir=parent)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(tmp, 0o666 & ~mask)
        if overwrite:
            os.replace(tmp, out)  # replaces the directory entry; a hard link elsewhere is untouched
            tmp = None
        else:
            try:
                os.link(tmp, out)  # atomic and exclusive: fails if another run created out meanwhile
            except FileExistsError:
                die(f"{out} was created by another process; choose a new path")
            except OSError:  # filesystem without hard links: exclusive create instead
                created = False
                try:
                    with open(out, "x", encoding="utf-8", newline="") as f:
                        created = True  # from here on the file at out is ours
                        f.write(content)
                except FileExistsError:
                    die(f"{out} was created by another process; choose a new path")
                except OSError:
                    if created and os.path.exists(out):
                        os.remove(out)  # only our own partial file
                    raise
    except OSError as e:
        die(f"cannot write {out}: {e.strerror}")
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError as e:
                print(f"warning: could not remove the temporary file {tmp}: {e.strerror}", file=sys.stderr)


def opencc_t2s():
    try:
        from opencc import OpenCC
    except ImportError:
        return None
    return OpenCC("t2s").convert


def to_simplified_strict(text: str) -> str:
    conv = opencc_t2s()
    if conv is None:
        die("OpenCC is required (pip install opencc-python-reimplemented)")
    out = conv(text)
    if len(out) != len(text):
        die("conversion changed the text length; index-based tagging would drift")
    return out


_PHRASES_LOADED = False
_WARNED_OPENCC = False


def load_phrase_fixes() -> None:
    global _PHRASES_LOADED
    if _PHRASES_LOADED:
        return
    from pypinyin import load_phrases_dict
    from pypinyin.contrib.tone_convert import to_tone
    fixes = dict(PHRASE_FIXES)
    # 带着手机 would otherwise be segmented as 带 + 着手 (zhuo2 shou3, "to begin"). After a verb of
    # holding or carrying, 着 is the aspect marker zhe5.
    for v in ZHE_SHOU_VERBS:
        fixes[f"{v}着手"] = f"{lazy_pinyin(v, **TONE3)[0]} zhe5 shou3"
    load_phrases_dict({w: [[to_tone(x)] for x in r.split()] for w, r in fixes.items()})
    from pypinyin import load_single_dict
    load_single_dict({ord(c): v for c, v in SINGLE_FIXES.items()})
    _PHRASES_LOADED = True


def zhe_basis(text: str) -> str:
    """Replace 著 by 着 except inside ZHU_WORDS (same length, reading decisions only)."""
    if "著" not in text:
        return text
    covered = set()
    for w in ZHU_WORDS + ZHU_SUFFIX_WORDS:
        start = text.find(w)
        while start != -1:
            end = start + len(w)
            nxt = text[end] if end < len(text) else ""
            if w in ZHU_WORDS or nxt not in ZHU_NOT_BEFORE or nxt == "":
                covered.update(range(start, end))
            start = text.find(w, start + 1)
    return "".join("着" if ch == "著" and i not in covered else ch for i, ch in enumerate(text))


def reading_basis(text: str) -> str:
    """Simplified form used only to choose readings; never changes output text."""
    load_phrase_fixes()
    text = zhe_basis(text)
    conv = opencc_t2s()
    if conv is None:
        global _WARNED_OPENCC
        if CJK.search(text) and not _WARNED_OPENCC:
            _WARNED_OPENCC = True
            print("Warning: OpenCC not installed; suggestions for Traditional text "
                  "may be wrong (pip install opencc-python-reimplemented)", file=sys.stderr)
        return text
    out = conv(text)
    return out if len(out) == len(text) else text


def refuse_tagged(text: str) -> None:
    if "<|phoneme_start|>" in text or "<|phoneme_end|>" in text:
        die("text already contains phoneme tags; run scan/apply on the untagged "
            "base text so indexes stay meaningful")


def suggestions(text: str) -> list[str]:
    return lazy_pinyin(reading_basis(text), errors=lambda c: list(c), **TONE3)


def candidates(ch: str, alt: str | None = None) -> list[str]:
    out = list(pinyin(ch, heteronym=True, errors=lambda c: [c], **TONE3)[0])
    if alt and alt != ch:
        out += [x for x in pinyin(alt, heteronym=True, errors=lambda c: [c], **TONE3)[0] if x not in out]
    return out


def default_reading(ch: str) -> str:
    return pinyin(ch, heteronym=False, errors=lambda c: [c], **TONE3)[0][0]


def poly_positions(text: str):
    sug = suggestions(text)
    if len(sug) != len(text):
        die("could not align pinyin to characters; split the text and retry")
    basis = reading_basis(text)
    for i, ch in enumerate(text):
        if CJK.match(ch):
            c = candidates(basis[i], ch)
            if len(c) > 1:
                yield i, ch, sug[i], default_reading(basis[i]), c


def report_years(result) -> None:
    for line in zh_years.describe(result):
        print(line, file=sys.stderr)


def emit(a, out: str, summary: str) -> int:
    if a.out:
        write_new(a.out, out, a.text_file, a.overwrite_out)
        print(f"Wrote {a.out} ({summary})")
    else:
        print(out)
        print(f"({summary})", file=sys.stderr)
    return 0


def cmd_simplify(a) -> int:
    text = read_source(a)
    simplified = to_simplified_strict(text)
    years = zh_years.Result(simplified, (), ()) if a.keep_years else zh_years.convert_years(simplified)
    changed = sum(1 for x, y in zip(simplified, years.text) if x != y) + \
        sum(1 for x, y in zip(text, simplified) if x != y)
    report_years(years)
    return emit(a, years.text, f"{changed} character(s) converted")


def cmd_years(a) -> int:
    years = zh_years.convert_years(read_source(a))
    report_years(years)
    return emit(a, years.text, f"{len(years.converted)} year(s) converted")


def split_text(text: str, max_chars: int) -> list[str]:
    """Split at line ends, then sentence punctuation, then (last resort) by length.
    The parts always join back to exactly the input; no part is whitespace-only."""
    units: list[str] = []
    for line in text.splitlines(keepends=True):
        if len(line) <= max_chars:
            units.append(line)
            continue
        buf = ""
        for piece in re.findall(r".*?[。！？!?；;…]+[”」』)）\"']*|.+$", line, re.S):
            if len(buf) + len(piece) > max_chars and buf:
                units.append(buf)
                buf = ""
            while len(piece) > max_chars:  # no punctuation at all: hard split, never inside CRLF
                cut = max_chars
                if piece[cut - 1] == "\r" and piece[cut] == "\n":
                    cut -= 1
                units.append(piece[:cut])
                piece = piece[cut:]
            buf += piece
        if buf:
            units.append(buf)
    parts: list[str] = []
    cur = ""
    for u in units:
        if cur and len(cur) + len(u) > max_chars:
            parts.append(cur)
            cur = ""
        cur += u
    if cur:
        parts.append(cur)
    # Merge whitespace-only parts into a neighbour so every part holds speakable text.
    merged: list[str] = []
    for part in parts:
        if merged and not part.strip():
            merged[-1] += part
        else:
            merged.append(part)
    while len(merged) > 1 and not merged[0].strip():
        merged[1] = merged[0] + merged[1]
        del merged[0]
    return merged


def _umask() -> int:
    m = os.umask(0)
    os.umask(m)
    return m


def cmd_split(a) -> int:
    text = read_source(a)
    if a.max_chars < 200:
        die("--max-chars must be at least 200")
    if not text.strip():
        die("the input is empty or whitespace only; nothing to split")
    out = os.path.abspath(a.out_dir)
    if os.path.lexists(out) and (not os.path.isdir(out) or os.path.islink(out) or os.listdir(out)):
        die(f"{a.out_dir} exists and is not an empty directory; choose a new directory")
    if not os.path.isdir(os.path.dirname(out)):
        die(f"parent directory does not exist: {os.path.dirname(out)}")
    parts = split_text(text, a.max_chars)
    if "".join(parts) != text:  # verify BEFORE writing anything
        die("internal error: the parts do not add up to the input; nothing was written")
    import shutil
    import signal
    import stat
    import tempfile
    tmpdir = None
    done = False
    pre_mode = stat.S_IMODE(os.stat(out).st_mode) if os.path.isdir(out) else None
    old = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # run the cleanup below on SIGTERM
    try:
        tmpdir = tempfile.mkdtemp(prefix=".split-", dir=os.path.dirname(out))  # unique name, never reused
        width = max(4, len(str(len(parts))))
        for n, part in enumerate(parts, 1):
            with open(os.path.join(tmpdir, f"part-{n:0{width}d}.txt"), "w", encoding="utf-8", newline="") as f:
                f.write(part)
        mode = stat.S_IMODE(os.stat(out).st_mode) if os.path.isdir(out) else 0o777 & ~_umask()
        os.chmod(tmpdir, mode)
        if os.path.isdir(out):
            os.rmdir(out)  # the empty directory the user pre-created
            try:
                os.rename(tmpdir, out)
            except OSError:
                os.mkdir(out)  # put the user's empty directory back
                os.chmod(out, mode)  # chmod, because mkdir's mode argument is reduced by the umask
                raise
        else:
            os.rename(tmpdir, out)
        done = True
    except OSError as e:
        die(f"could not write the parts: {e.strerror}; nothing was written")
    except (KeyboardInterrupt, SystemExit) as e:  # Ctrl-C arrives as SystemExit(130) via the quiet handler
        code = e.code if isinstance(e, SystemExit) and isinstance(e.code, int) else 130
        if tmpdir and not os.path.exists(tmpdir) and os.path.isdir(out):
            done = True  # interrupted just after the rename: the parts are complete
            print(f"Interrupted after the parts were written to {a.out_dir}; they are complete.", file=sys.stderr)
            sys.exit(code)
        if isinstance(e, KeyboardInterrupt):
            die("interrupted; nothing was written", 130)
        raise
    finally:
        old_int = signal.signal(signal.SIGINT, signal.SIG_IGN)  # finish the cleanup even if signalled again
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if tmpdir and not done and os.path.exists(tmpdir):  # also on Ctrl-C, SIGTERM and errors
            shutil.rmtree(tmpdir, ignore_errors=True)  # only our own unique directory
        if pre_mode is not None and not done and not os.path.lexists(out):
            os.mkdir(out)  # a signal landed between rmdir and rename: put the user's empty dir back
            os.chmod(out, pre_mode)
        signal.signal(signal.SIGINT, old_int)
        signal.signal(signal.SIGTERM, old)
    print(f"Wrote {len(parts)} file(s) to {a.out_dir} (largest {max(len(x) for x in parts)} characters; "
          "--max-chars limits the text of each part; blank lines around it are kept so the parts "
          "re-join exactly, which can make a part longer)")
    return 0


def cmd_scan(a) -> int:
    if a.limit < 0:
        die("--limit must be 0 (all) or a positive number")
    if a.summary and a.limit:
        die("--limit and --summary cannot be combined; --summary already prints one row per reading")
    text = read_source(a)
    refuse_tagged(text)
    shown = hidden = 0
    basis = reading_basis(text)
    tally: dict = {}
    for i, ch, sug, dflt, cands in poly_positions(text):
        basis_ch = basis[i]
        if ch in SANDHI_IGNORE and not a.all:
            hidden += 1
            continue
        changed = sug != dflt
        watch = WATCH_BOTH(ch, basis_ch)
        if not (a.all or changed or watch):
            hidden += 1
            continue
        flags = ",".join(f for f, on in (("differs-from-default", changed), ("watch", watch)) if on) or "-"
        if a.summary:
            key = (ch, sug, dflt)
            if key not in tally:
                tally[key] = [0, re.sub(r"[\t\r\n]", " ", text[max(0, i - 4): i + 5])]
            tally[key][0] += 1
            shown += 1
            continue
        if a.limit and shown >= a.limit:
            shown += 1
            continue
        ctx = re.sub(r"[\t\r\n]", " ", text[max(0, i - 4): i + 5])
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if ch in "著着" and nxt in "手书書想":
            flags += ",check-segmentation"  # e.g. 带著手机 may be read as the word 着手 (zhuo2)
        print(f"{i}\t{ch}\tsuggested={sug}\tdefault={dflt}\tflags={flags}\t"
              f"candidates={','.join(cands)}\tcontext=...{ctx}...")
        shown += 1
    if a.summary:
        print("count\tchar\tsuggested\tdefault\tfirst-context")
        for (ch, sug, dflt), (n, ctx) in sorted(tally.items(), key=lambda kv: -kv[1][0]):
            print(f"{n}\t{ch}\t{sug}\t{dflt}\t...{ctx}...")
    if not shown:
        print("No polyphonic characters need review.")
    if a.limit and shown > a.limit:
        print(f"(printed the first {a.limit} of {shown}; use --limit 0 for all, --summary for counts)",
              file=sys.stderr)
    note = (f" {hidden} polyphone(s) hidden (suggestion equals the default reading, not on the watch "
            "list, or tone-sandhi 一/不); --all lists them, including characters whose extra readings are rare."
            if hidden else "")
    print(f"\n{shown} flagged.{note} Suggestions can be wrong, including for watch-list characters.",
          file=sys.stderr)
    return 0


def expand_to_words(text: str, basis: str, chosen: dict):
    """Tag every character of each word that contains a chosen character.

    Listening tests with the real API showed that a lone tag disturbs its
    untagged neighbours (a tagged 行 made the untagged 长 of 行长 sound like
    chang2), while the official examples tag whole words. Segmentation uses
    pypinyin's built-in mmseg on a small window around each chosen character
    (keeps long texts fast). Only words of 2 to MAX_EXPAND_WORD characters
    are expanded: pypinyin's dictionary also holds long set phrases (有中国特色
    的社会主义, 中国农业银行) whose stored readings can be wrong for a word
    inside them (特色 as te4 shai3). Inside such a phrase a 2-4
    character word that contains the chosen character is used instead (银行
    in 中国农业银行), found by backward maximum matching over pypinyin's
    phrase dictionary and kept only if its readings agree with the long
    phrase; if there is none, only a directly repeated
    identical character (行行) is tagged, and otherwise the index is reported.
    A neighbour that repeats a chosen character of the SAME word gets that
    reading (nearest one if several); 一 and 不 are never tagged (tone
    sandhi); other neighbours get the reading of the word on its own.
    Returns (tags, added, copied, skipped): added maps neighbour index ->
    reading, copied is the set of neighbour indexes whose reading was copied
    from a chosen character, skipped lists chosen indexes left alone.
    """
    try:
        from pypinyin.seg.mmseg import seg
        from pypinyin.constants import PHRASES_DICT
    except Exception:
        return chosen, {}, set(), []
    out = dict(chosen)
    added: dict[int, str] = {}
    copied: set = set()
    skipped: list[int] = []
    done_words: set = set()
    margin = 12

    def sub_word(i: int, rng: range):
        """Word of 2-4 characters around i inside a long phrase, or None.

        Backward maximum matching over pypinyin's phrase dictionary (more
        accurate than forward matching for Chinese: 协商|会议, not 协|商会|议).
        The word is used only if its readings for the other characters agree
        with the long phrase's own readings (rejects 落了 la4 inside
        ...石头落了地, where the phrase reads 落 luo4)."""
        end = rng.stop
        while end > rng.start:
            n = next((m for m in range(min(MAX_EXPAND_WORD, end - rng.start), 1, -1)
                      if basis[end - m:end] in PHRASES_DICT), 1)
            if end - n <= i < end:
                if n < 2:
                    return None
                sub = range(end - n, end)
                whole = lazy_pinyin(basis[rng.start:rng.stop], errors=lambda c: list(c), **TONE3)
                part = lazy_pinyin(basis[sub.start:sub.stop], errors=lambda c: list(c), **TONE3)
                if len(whole) != len(rng) or len(part) != n:
                    return None
                if any(part[k - sub.start] != whole[k - rng.start] for k in sub if k != i):
                    return None
                return sub
            end -= n
        return None

    for i in sorted(chosen):
        lo, hi = max(0, i - margin), min(len(basis), i + margin + 1)
        window = basis[lo:hi]
        words = list(seg.cut(window))
        if "".join(words) != window:
            continue
        pos = lo
        for w in words:
            rng = range(pos, pos + len(w))
            pos += len(w)
            if i not in rng or len(w) < 2:
                continue
            if len(w) > MAX_EXPAND_WORD:
                sub = sub_word(i, rng)
                if sub is None:
                    # Only copy the reading to a directly repeated character (行行, 长长), which shares it.
                    rep = [k for k in (i - 1, i + 1) if k in rng and k not in out and text[k] == text[i]
                           and text[k] not in SANDHI_IGNORE]
                    for k in rep:
                        out[k] = added[k] = chosen[i]
                        copied.add(k)
                    if not rep:
                        skipped.append(i)
                    break
                rng = sub
            if (rng.start, rng.stop) in done_words:
                break
            done_words.add((rng.start, rng.stop))
            word = basis[rng.start:rng.stop]
            sug = lazy_pinyin(word, errors=lambda c: list(c), **TONE3)
            if len(sug) != len(word):
                break
            in_word = [c for c in rng if c in chosen]
            for k in rng:
                if k in out or not CJK.match(text[k]) or text[k] in SANDHI_IGNORE:
                    continue
                same = [c for c in in_word if text[c] == text[k]]
                if same:
                    out[k] = added[k] = chosen[min(same, key=lambda c: abs(c - k))]
                    copied.add(k)
                else:
                    out[k] = added[k] = sug[k - rng.start]
            break
    return out, added, copied, skipped


def cmd_apply(a) -> int:
    text = read_source(a)
    refuse_tagged(text)
    basis = reading_basis(text)
    chosen: dict[int, str] = {}
    for item in a.set or []:
        m = re.fullmatch(r"(\d+)=([a-z]+[1-5])", item)
        if not m:
            die(f"bad --set '{item}'; use INDEX=pinyin with tone number, e.g. 3=hang2")
        idx, py = int(m.group(1)), m.group(2)
        if idx >= len(text) or not CJK.match(text[idx]):
            shown = repr(text[idx]) if idx < len(text) else "past the end of the text"
            die(f"index {idx} is not a Chinese character in the text (it is {shown})")
        if idx in chosen and chosen[idx] != py:
            die(f"index {idx} ({text[idx]}) was set twice with different readings")
        cands = candidates(basis[idx], text[idx])
        if py not in cands and not a.force_reading:
            die(f"'{py}' is not a known reading of {text[idx]} (candidates: "
                f"{','.join(cands)}); pass --force-reading if you are sure")
        chosen[idx] = py
    if a.accept_suggestions:
        if not a.only_chars:
            die("--accept-suggestions needs --only-chars CHARS (for example --only-chars 重). Blanket use "
                "is blocked: in QA samples from a classical novel, between 2 and about 7 of every 15 "
                "differing suggestions were wrong (知了 le5, 相逢 xiang1, 当晚 dang1, 百般都会 dou1), and a "
                "wrong tag overrides a reading the model would have got right from context")
        allowed = set(a.only_chars)
        t2s = opencc_t2s()
        if t2s:
            try:
                from opencc import OpenCC
                allowed |= set(t2s(a.only_chars)) | set(OpenCC("s2t").convert(a.only_chars))
            except ImportError:
                pass
        if not any(c in text for c in allowed):
            die(f"none of --only-chars {a.only_chars!r} occurs in the text")
        for i, ch, sug, dflt, _c in poly_positions(text):
            if ch in allowed and ch not in SANDHI_IGNORE and sug != dflt:
                chosen.setdefault(i, sug)
    if not chosen:
        die("nothing to tag: use --set INDEX=pinyin (from scan), or --accept-suggestions with "
            "--only-chars. --accept-suggestions only tags occurrences whose suggestion differs from the "
            "default reading and never tags 一 or 不 (tone sandhi); none qualified")
    added: dict = {}
    copied: set = set()
    skipped: list = []
    if not a.only_chosen:
        chosen, added, copied, skipped = expand_to_words(text, basis, chosen)
    result = "".join(TAG.format(chosen[i]) if i in chosen else ch for i, ch in enumerate(text))
    if added:
        def unusual(k: int, v: str) -> bool:
            # Not flagged: readings copied from a chosen character, and neutral-tone forms of the
            # default reading (觉得 de5, 一会儿 er5), which are ordinary and would only add noise.
            d = default_reading(basis[k])
            return k not in copied and v != d and not (v.endswith("5") and v[:-1] == d[:-1])
        items = [f"{k}{text[k]}={v}" + ("(!)" if unusual(k, v) else "") for k, v in sorted(added.items())]
        more = f" ... and {len(items) - 20} more" if len(items) > 20 else ""
        print("Neighbour tags added from the same words (suggestions, not reviewed): "
              + ", ".join(items[:20]) + more, file=sys.stderr)
        n_diff = sum(1 for x in items if x.endswith("(!)"))
        if n_diff:
            print(f"Warning: {n_diff} neighbour tag(s) marked (!) differ from the character's default "
                  "reading; check them, or use --only-chosen", file=sys.stderr)
    if skipped:
        shown = ", ".join(f"{i}{text[i]}" for i in skipped[:20])
        more = f" ... and {len(skipped) - 20} more" if len(skipped) > 20 else ""
        print(f"Not expanded (inside a dictionary phrase longer than {MAX_EXPAND_WORD} characters with no "
              f"usable shorter pypinyin phrase-dictionary word around it (none found, or its readings "
              f"disagree with the phrase); only the chosen character is tagged): {shown}{more}", file=sys.stderr)
    if a.out:
        write_new(a.out, result, a.text_file, a.overwrite_out)
        print(f"Wrote {a.out} ({len(chosen)} tag(s))")
    else:
        print(result)
    return 0


def normalize(s: str):
    """Remove whitespace except between two ASCII letters/digits. Returns (text, offset map)."""
    out, idx = [], []
    for m in re.finditer(r"\s+|\S", s):
        tok = m.group(0)
        if tok.isspace():
            before = s[m.start() - 1] if m.start() else ""
            after = s[m.end()] if m.end() < len(s) else ""
            if before.isascii() and before.isalnum() and after.isascii() and after.isalnum():
                out.append(" ")
                idx.append(m.start())
        else:
            out.append(tok)
            idx.append(m.start())
    return "".join(out), idx


def strip_cues(s: str, parens: bool):
    """Remove cues; return (stripped text, original index of each kept character)."""
    drop = [False] * len(s)
    for rx in (CUES, PAREN_CUES) if parens else (CUES,):
        for m in rx.finditer(s):
            for k in range(m.start(), m.end()):
                drop[k] = True
    keep = [i for i, d in enumerate(drop) if not d]
    return "".join(s[i] for i in keep), keep


TOKEN = re.compile(r"<\|phoneme_start\|>.*?<\|phoneme_end\|>|.", re.S)
MAX_DIFF_TOKENS = 2500


def clip(t: str, n: int = 80) -> str:
    return t if len(t) <= n else t[:n] + f"... (+{len(t) - n} chars)"


def cmd_compare(a) -> int:
    left, right = read_file(a.a), read_file(a.b)
    lkeep = list(range(len(left)))
    if a.ignore_cues:
        bad = [m.group(0)[:40] for m in re.finditer(r"<\|phoneme_start\|>.*?<\|phoneme_end\|>", right, re.S)
               if CUES.search(m.group(0)) or "[" in m.group(0)]
        if bad:
            print(f"A cue or bracket sits inside a phoneme tag in file B: {bad[0]!r} "
                  f"({len(bad)} tag(s)); it would be read as phonemes.")
            return 1
        # Strip from both sides so literal bracketed words already in the text do not count
        # as changes. Free-form [directions] cannot be told apart from content added by the
        # director; review them by eye.
        left, lkeep = strip_cues(left, a.parens_cues)
        right, _ = strip_cues(right, a.parens_cues)
    l, lmap = normalize(left)
    r, _ = normalize(right)
    if l == r:
        print("IDENTICAL" + (" (emotion cues removed from both files; whitespace between CJK ignored)"
                             if a.ignore_cues else " (whitespace between CJK ignored)"))
        return 0
    # Phoneme tags count as one token so heavily tagged text stays small.
    lt, rt = TOKEN.findall(l), TOKEN.findall(r)
    loff = [0]
    for t in lt:
        loff.append(loff[-1] + len(t))

    def where(token_index: int) -> int:
        c = loff[token_index] if token_index < len(loff) else len(l)
        c = lmap[c] if c < len(lmap) else len(lkeep)
        return lkeep[c] if c < len(lkeep) else len(read_file(a.a))

    pre = 0
    while pre < min(len(lt), len(rt)) and lt[pre] == rt[pre]:
        pre += 1
    suf = 0
    while suf < min(len(lt), len(rt)) - pre and lt[-1 - suf] == rt[-1 - suf]:
        suf += 1
    lm, rm = lt[pre:len(lt) - suf], rt[pre:len(rt) - suf]
    # difflib is quadratic and degrades badly on highly repetitive text, so large or repetitive
    # regions get a summary instead of a detailed diff (it could otherwise run for minutes).
    repetitive = len(lm) > 300 and len(set(lm)) < len(lm) // 25
    if len(lm) > MAX_DIFF_TOKENS or len(rm) > MAX_DIFF_TOKENS or repetitive:
        print(f"Files differ over a large region (A: {len(lm)} tokens, B: {len(rm)} tokens) starting at "
              f"character offset {where(pre)} in file A; too large for a detailed diff.")
        return 1 if a.ignore_cues else 0
    sm = difflib.SequenceMatcher(None, lm, rm, autojunk=False)
    n = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        n += 1
        if n <= a.max_changes:
            print(f"{op}: {clip(''.join(lm[i1:i2]))!r} -> {clip(''.join(rm[j1:j2]))!r}  "
                  f"(character offset {where(pre + i1)} in file A)")
    print(f"{n} changed region(s)" + ("" if n <= a.max_changes else f", showing first {a.max_changes}")
          + ("" if a.ignore_cues else "; exit code is 0 unless --ignore-cues is used"))
    return 1 if a.ignore_cues else 0


def main() -> int:
    p = argparse.ArgumentParser(description="Chinese text preparation for Fish Audio")
    sub = p.add_subparsers(dest="cmd", required=True)

    def src(s):
        g = s.add_mutually_exclusive_group(required=True)
        g.add_argument("--text")
        g.add_argument("--text-file", help="UTF-8 file (- for stdin); never modified")

    s = sub.add_parser("simplify", help="Traditional -> Simplified into a new file")
    src(s)
    s.add_argument("--out")
    s.add_argument("--overwrite-out", action="store_true")
    s.add_argument("--keep-years", action="store_true",
                   help="leave four-digit years as digits (by default 2026年 becomes 二零二六年 so it is "
                        "read digit by digit, not as 两千零二十六)")
    s.set_defaults(fn=cmd_simplify)

    s = sub.add_parser("years", help="only rewrite four-digit years digit by digit (2026年 -> 二零二六年), "
                                     "for text kept in Traditional script")
    src(s)
    s.add_argument("--out")
    s.add_argument("--overwrite-out", action="store_true")
    s.set_defaults(fn=cmd_years)

    s = sub.add_parser("split", help="split long text into numbered part files in a NEW directory")
    src(s)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--max-chars", type=int, default=3000)
    s.set_defaults(fn=cmd_split)

    s = sub.add_parser("scan", help="list polyphonic characters worth reviewing")
    src(s)
    s.add_argument("--all", action="store_true",
                   help="also list characters whose suggestion equals the default")
    s.add_argument("--summary", action="store_true",
                   help="print counts per (character, suggested, default) instead of every occurrence")
    s.add_argument("--limit", type=int, default=0, help="print at most N occurrences (0 = all)")
    s.set_defaults(fn=cmd_scan)

    s = sub.add_parser("apply", help="wrap chosen characters in phoneme tags")
    src(s)
    s.add_argument("--set", action="append", metavar="INDEX=PINYIN")
    s.add_argument("--accept-suggestions", action="store_true",
                   help="tag the suggestions that differ from the default reading, for the characters in "
                        "--only-chars only (skips 一/不); review scan first")
    s.add_argument("--only-chars", help="characters --accept-suggestions may tag, e.g. 重长")
    s.add_argument("--force-reading", action="store_true",
                   help="allow a reading that is not in the candidate list")
    s.add_argument("--only-chosen", action="store_true",
                   help="tag only the chosen characters. By default the other characters of the same 2-4 "
                        "character word are tagged too (inside a longer dictionary phrase, the 2-4 "
                        "character word around the chosen one), except 一 and 不, because a lone tag "
                        "made neighbouring characters misread in listening tests")
    s.add_argument("--out", help="new file to write (never the input)")
    s.add_argument("--overwrite-out", action="store_true")
    s.set_defaults(fn=cmd_apply)

    s = sub.add_parser("compare", help="compare two files; with --ignore-cues, verify only cues were added")
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("--ignore-cues", action="store_true",
                   help="strip emotion cues, speaker tags and paired tags from BOTH files first; exit 1 if different")
    s.add_argument("--parens-cues", action="store_true",
                   help="also strip s1-style (parenthesis) cues from both files")
    s.add_argument("--max-changes", type=int, default=30)
    s.set_defaults(fn=cmd_compare)

    a = p.parse_args()
    return a.fn(a)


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
        print("Interrupted; nothing was written.", file=sys.stderr)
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
