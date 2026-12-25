---
name: fishaudio-tts
description: "Generate speech with Fish Audio text-to-speech (TTS): call POST /v1/tts, choose a model (s2.1-pro, s2-pro, drama-3), pick or clone a voice, control emotion cues and pronunciation, stream audio, get word timestamps for captions, and patch recordings with audio infill. Also covers a Chinese-script workflow: Traditional-to-Simplified conversion, polyphone (多音字) checking, pinyin phoneme tags, long-text splitting, and dry-run checks before anything is sent. Use for narration, voiceover, audiobooks, podcasts, read-aloud text and multi-speaker dialogue with Fish Audio, or when the user mentions fish.audio, fish-audio-sdk, reference_id or drama-3. Not for speech-to-text or other vendors' TTS."
license: MIT
compatibility: "Python 3.8+. scripts/tts.py and scripts/fish_dict.py use the standard library. scripts/pinyin_tag.py, scripts/build_zh_dict.py, and scripts/build_zh_tw_dict.py need pypinyin and opencc-python-reimplemented. Real synthesis requires network access and FISH_API_KEY."
metadata:
  source: https://docs.fish.audio (captured 2026-11-30)
---

# Fish Audio TTS

## Ground rules

- Read the API key only from the `FISH_API_KEY` environment variable. Never put it in code, command lines, logs, or commits.
- Calling the API sends text to Fish Audio and is billed (except `s2.1-pro-free`, which is $0 for testing and smaller businesses, without TTFA or DPA guarantees). Confirm the text may leave the machine, and test on a short sample before long or batch jobs.
- Select the model with the `model` HTTP header. A missing or misspelled value does not fail; it silently falls back to `s2.1-pro`, so double-check it.
- The docs change over time. When a field or price is uncertain, defer to https://docs.fish.audio.

## Quick start

Prefer the bundled script (no install needed):

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/tts.py" --text "Hello, welcome." --out hello.mp3
```

This one-line form is for throwaway tests. For anything else follow the workflow below, including the `--dry-run` check and the user's approval, before the first real request. Add `--dry-run` to any command to run the checks without sending.

Common options: `--voice <reference_id>` (repeat for multi-speaker), `--model`, `--format mp3|wav|pcm|opus`, `--sample-rate`, `--speed 0.5-2.0`, `--language`, `--text-file`, `--latency normal|balanced|low`, `--dictionary ID:VERSION` or `--dictionary-file rules.json` (repeatable; defaults from `FISH_DICTIONARY_FILE`, or auto-loaded bundled Chinese dictionaries for Han text, see [Bundled Chinese dictionaries](#bundled-chinese-dictionaries)), `--expand-dictionary`, `--feature quality-guard`. See `--help` for the full list.

When the code belongs in the user's project, use the Python SDK (`pip install fish-audio-sdk`):

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()  # reads FISH_API_KEY
save(client.tts.convert(text="Hello", reference_id="VOICE_ID"), "out.mp3")
```

## Workflow and pre-send checks

Follow the steps in order. Never skip the dry-run and approval steps (5 and 6): a real request sends text to Fish Audio and is billed.

Standard pipeline for Chinese scripts (skip the Chinese-only steps for other languages):

```
Traditional text -> Simplified -> polyphone check -> pinyin tags -> director's emotion tags -> dry-run -> user approval -> Fish Audio API
```

Set these once so every command below runs from any directory (`CLAUDE_SKILL_DIR` is filled in when this skill loads):

```bash
PY=python3                # must be a Python that has pypinyin and opencc (a venv python is fine)
PT="${CLAUDE_SKILL_DIR}/scripts/pinyin_tag.py"
TTS="${CLAUDE_SKILL_DIR}/scripts/tts.py"
W="$(mktemp -d)"          # working directory for every conversion
```

If `CLAUDE_SKILL_DIR` is empty in your shell, replace it with the skill's absolute path. Check the interpreter first with `"$PY" -c "import pypinyin, opencc"`; if it fails, install the two packages into a virtual environment and point `PY` at it. Files used below: `$W/base.txt` (step 2 output, or a copy of the original when you keep Traditional text), `$W/tagged.txt` (step 3), `$W/directed.txt` (step 4).

Exit codes are 0 for success, 1 for `compare --ignore-cues` differences (and for lost output), and 2 for refusals and input errors; the shell snippets in this skill assume bash (read a piped command's exit code with `${PIPESTATUS[0]}`, which zsh does not provide; use `$pipestatus[1]` there). Both scripts need Python 3.8+ (written for 3.8+, tested on 3.12). `pinyin_tag.py` needs `pip install pypinyin opencc-python-reimplemented`; `tts.py` needs only the standard library (OpenCC is optional and enables the Traditional/Simplified language check).

### Originals are read-only

Never edit, overwrite, or reformat the user's source file or input text, and never write conversions back to it.

- Copy or read the input into `$W` and do every conversion there: `base.txt`, `tagged.txt`, `directed.txt`. Each step reads the previous working file and writes a new one.
- Use `Write` for new working files only; do not use `Edit` on the original.
- Both scripts refuse an `--out` that is the input file or a link (hard link or symlink) to it, refuse to overwrite any existing file (`--overwrite-out` for `pinyin_tag.py`, `--overwrite` for `tts.py`; use them only for a working copy or audio file you created), and refuse a directory. `tts.py` checks the output path before sending (also in `--dry-run`), downloads into its own uniquely named temporary file in the output directory, and places it only after a complete download without replacing any existing file: if the output name appears during the download, the audio is saved as `name-1.ext` (or the next free number) and the warning names it. An existing file of any name is never touched. `pinyin_tag.py` also refuses a symbolic link as `--out`.
- Shell redirection (`> file`) and `--out` with stdin input are not guarded; never point them at the original.
- Line endings (CRLF) are preserved in working files.
- Save the audio to a separate path the user chose, never next to or over the source unless they ask. Delete `$W` when finished unless the user wants to keep it.

### Steps

1. Choose the model, voice(s), and `language`. Prepare the text as a working copy, `cp original.txt "$W/input.txt"`, and edit only that copy: clean it now, before step 2, because anything left in would be read aloud or treated as a cue, and removing it later would shift every index:
   - remove `[1]`-style footnote markers (for example `sed -E -i 's/\[[0-9]+\]//g' "$W/input.txt"`, which edits only the working copy; never run `sed -i` on the original), and page headers or footers, site URLs, e-mail addresses and "loading" boilerplate (typical for downloaded e-books; the dry-run warns about URLs and e-mail);
   - replace each speaker label such as `客服：` or `旁白：` with its speaker tag right away (`<|speaker:0|>`, `<|speaker:1|>`, one index per voice, in the order you will pass `--voice`), so the speaker of every turn is never lost; the dry-run warns only when three or more lines still start with `label:`, so one or two leftover labels such as `旁白：` pass silently: check for them yourself. The check is a heuristic: it skips times (`10:30`), lines where a colon is followed by a digit or an opening quote, and attributions ending in 说/道/曰, but it can still flag key-value lines (`注意：`, `Step 1:`, `他想：`) when three or more occur, and it does not see labels such as `小明（笑）：`, `Dr. Smith:` or `【旁白】：`.
   Use `$W/input.txt`, not the original, as the input of step 2 onward.
2. Chinese only, choose the script for the working copy.
   - To keep Traditional text (recommended when the source is Traditional): run `"$PY" "$PT" years --text-file "$W/input.txt" --out "$W/base.txt"` (or `cp "$W/input.txt" "$W/base.txt"` if there are no 4-digit years) and pass `--language zh-TW`. The bundled dictionaries carry both Taiwan Traditional and Simplified keys and are auto-loaded for Han text (so do **not** pass `--no-default-dictionary` just because the text is Traditional). Note that `--language zh-TW` alone only affects number/date normalization and timestamps—it does **not** switch readings to Taiwan Mandarin; the active dictionaries and phoneme tags provide Taiwan readings. `scan` and `apply` use OpenCC to guide readings on Traditional working copies.
   - To convert Traditional to Simplified: run `"$PY" "$PT" simplify --text-file "$W/input.txt" --out "$W/base.txt"` and pass `--language zh-CN`. For a Taiwanese audience, keep `~/.config/fishaudio-tts/zh-tw-readings.json` before `zh-polyphones.json` to apply Taiwan readings to Simplified keys too. OpenCC keeps the text length and regional vocabulary (軟體 becomes 软体). 著 is left as is. `simplify` also writes four-digit years digit by digit (`2026年` and `西元2026` become `二零二六年` and `西元二零二六`; Fish otherwise reads 两千零二十六), keeps the length, and lists each change on stderr. It leaves durations (`2000年来`, `5000年历史`) and round years before 前/后 (`2000年前`, ambiguous) as written and reports the latter; pass `--keep-years` to skip this. The dry-run warns about years still written in digits. Show the character changes with `"$PY" "$PT" compare "$W/input.txt" "$W/base.txt"`.
3. Chinese only, review polyphones with `"$PY" "$PT" scan --text-file "$W/base.txt"`. Use the [bundled dictionaries](#bundled-chinese-dictionaries) for recurring terms in both Traditional and Simplified text. Reserve manual phoneme tags for unresolved readings and words that need their surrounding context. Preview the dictionary matches on the final working text in step 5.
   - It lists characters whose suggested reading differs from the single-character default, plus a hand-curated watch list of commonly misread characters, written in both Traditional and Simplified forms (还/還 得 行 长/長 重 乐/樂 觉/覺 差 曾 著/着 地 and others). Tone-sandhi 一 and 不 are skipped because the model produces their surface tone. `--all` lists every character that `pypinyin` knows several readings for, including rare ones.
   - Suggestions come from `pypinyin` plus a few built-in corrections (还款, 还没, 睡不着, 数不清, and 没 defaults to `mei2`). 著 is treated as 着 for reading decisions except inside words such as 著名, 著作, 显著, 土著; the text itself is never changed. 长 is never patched: it is `zhang3` or `chang2` by meaning, so decide it yourself. A `check-segmentation` flag marks 著 before 手/书/想, where `pypinyin` may read a different word. 带/拿/握/抱/提/戴/举/牵/拉 + 著手 is patched to `zhe5` (带著手机), but other verbs can still come out as the word 着手 `zhuo2`, so check every flagged row.
   - Suggestions are only a hint and are often wrong for ordinary function words. In QA samples from a 356k-character Ming-dynasty novel, between 2 and about 7 of every 15 checked "differs from default" suggestions were wrong: 知了 → `liao3` (should be `le5`), 相逢 → `xiang4` (should be `xiang1`), 当晚 → `dang4` (should be `dang1`), 百般都会 → `du1` (should be `dou1`), 娘子 → `zi3`. The TTS model already reads most of these correctly from context, so a wrong tag makes the audio worse. Decide each reading yourself from meaning, and tag only characters that are actually misread (best evidence: synthesize a short sample and listen).
   - Apply: `"$PY" "$PT" apply --text-file "$W/base.txt" --set 2=chong2 --set 8=chang2 --out "$W/tagged.txt"`. A tag replaces the character at that index, and `apply` also tags the other characters of the same word (word boundaries from pypinyin's built-in segmenter; 银行还款 with `--set` on 行 and 还 becomes four tags, `yin2 hang2 huan2 kuan3`). This is deliberate: in a listening test with the real API, tagging only 行 and 还 made the untagged 款 of 还款 sound like 砍, and tagging only 行 made the untagged 长 of 行长 sound like 常. Only words of 2 to 4 characters are expanded: pypinyin's dictionary also holds long set phrases whose stored readings can be wrong for a word inside them (有中国特色的社会主义 would tag 特色 as `te4 shai3`), so inside a longer phrase a 2-4 character word around the chosen character is tagged instead (`银行` in 中国农业银行, `会议` in 政治协商会议, `社会主义` in 有中国特色的社会主义). That word comes from backward maximum matching over pypinyin's phrase dictionary (not a full word list, so common words such as 特色 can be missing) and is used only when its readings agree with the long phrase's; when there is none, only the chosen character and a directly adjacent identical character (行行出状元; this copy can cross a word boundary, as in 不吃吃罚酒) are tagged and stderr says `Not expanded`. Otherwise a repeated character takes the reading chosen in the same word, never one from elsewhere in the text. The 2-4 character word inside a long phrase can cross a natural word boundary (国家资本主义 → 家资) even though its readings agree with the phrase; check it in the stderr list. Pass `--only-chosen` to tag just the chosen characters, and listen to the result. `apply` shows the offending character when an index is wrong, rejects readings that are not candidates for that character (`--force-reading` overrides), a second different reading for the same index, and input that already contains phoneme tags, so always run `scan` and `apply` on the untagged text.
   - `--accept-suggestions` is blocked unless you also pass `--only-chars CHARS` (for example `--only-chars 重`); use it only for characters whose suggestions you have verified, and never as a blanket step. `--only-chars` accepts Traditional or Simplified forms of the characters, and 一 and 不 are never tagged. `--only-chars` limits which characters are chosen; `apply` then also tags the other characters of the same words (except 一/不), copying the reading when the same character repeats within that word and using the word's own reading otherwise. It lists those neighbour tags on stderr (first 20) and marks with `(!)` any whose reading differs from the character's default (for example `长=chang2` in 长处). Not marked: a repeated character that copies a reading you chose in the same word (长长 with `chang2`), and a neutral-tone form of the default (觉得 `de5`, 一会儿 `er5`), which is ordinary. Check them, or pass `--only-chosen`. It tags only occurrences whose suggestion differs from the character's default reading, so a character such as 还 or 沒 whose suggestion equals the default reports "nothing to tag"; use `--set` for those. For an overview use `scan --summary` (counts per character and reading) or `scan --limit 50`; `--summary` includes the first context of each (character, reading) pair.
   - Tag only the characters that are misread; never convert the whole script. Consecutive tags for adjacent characters are the documented format.
   - Long texts (about 10,000 characters or more; the dry-run warns): the Fish docs in `references/` state no maximum text length, so do not send a book in one request. Split with `"$PY" "$PT" split --text-file "$W/base.txt" --out-dir "$W/parts" --max-chars 3000` (the directory must be new or empty, its parent directory must already exist (otherwise it is refused with exit code 2), and it is created all at once, so a failed or interrupted run (errors, Ctrl-C, SIGTERM) leaves nothing behind, except after SIGKILL or power loss, which can leave a hidden `.split-*` directory next to it that you may delete; `--max-chars` must be at least 200 and limits the text of each part, with surrounding blank lines kept so that joining the parts reproduces the text exactly; it breaks at line ends and sentence punctuation, never inside a CRLF), then run steps 3 to 7 per part, starting with one part. Join the audio afterwards, for example with `ffmpeg -f concat -safe 0 -i list.txt -c copy joined.mp3` (if ffmpeg is installed), after listening to each part. Stress test on a 1 MB, 356k-character novel: `simplify` 1 s, `scan` about 9 s and 150 MB of memory, `apply --accept-suggestions` about 30 s (word expansion adds little time: a 300k-character text with one `--set` takes about 1.4 s, and a 136k-character text with 16,000 chosen characters about 14 s with expansion versus 11 s with `--only-chosen`), `compare` under 1 s, dry-run 2 s.
4. Act as the voice director and add expression last, after the pinyin tags, so the tags never split a phoneme tag:
   - Read the whole script first and decide each line's intent, speaker, and pacing.
   - S2 models: put a square-bracket cue before the sentence or phrase it applies to, such as `[calm]`, `[excited]`, `[whispering]`; sounds and pauses go where they happen, such as `[sighing]`. Bracket cues may also be short natural-language descriptions (`[warm and happy]`, `[in a hurry tone]`); they are not limited to a fixed set. See the tags in [references/emotion-control.md](references/emotion-control.md). `drama-3`: free-form `[direction]` or paired tags like `<whisper>...</whisper>` (paired tags are drama-3 only). `s1`: parentheses.
   - Be sparing: one cue per line or beat, only where the delivery should change. Do not stack contradictory cues, and never put a cue inside a phoneme tag (the dry-run rejects it).
   - Multi-speaker scripts: add `<|speaker:N|>` per turn, and give each speaker a consistent style.
   - Keep the original wording unchanged; the director only adds cues. Save as `$W/directed.txt`, then run `"$PY" "$PT" compare "$W/tagged.txt" "$W/directed.txt" --ignore-cues` (add `--parens-cues` for s1). It must print `IDENTICAL` (exit 1 otherwise). Limits to know: it removes cues from both files and ignores whitespace except between two ASCII letters or digits, and it cannot tell a free-form `[direction]` from bracketed content added to the text, so read the directed script yourself. Differences in a large region are summarized with the first offset instead of a detailed diff. Offsets are character positions in file A. A literal bracketed word that exists in the text (for example `[OK]`) is removed from both sides, so deleting it is not detected. Without `--ignore-cues` the exit code is always 0 and it only prints the changed regions.
5. Run `"$PY" "$TTS" --text-file "$W/directed.txt" --model ... --voice ... --language ... --out OUT.mp3 --dry-run` (always the final working file, never the original). It sends nothing and needs no API key. Errors block the request; warnings do not. It checks:
   - model is one of `s2.1-pro`, `s2.1-pro-free`, `drama-3`, `s2-pro`, `s3-pro`, `s1` (`s3-pro` and `s1` warn); `--speed` is 0.5-2.0; `--language` is a well-formed tag without surrounding spaces; `--sample-rate` is supported by the format (mp3 32000 or 44100; wav and pcm 8000, 16000, 24000, 32000 or 44100; opus 48000); several voices or `<|speaker:N|>` tags with `s1` are an error (multi-speaker needs the S2 family or drama-3);
   - pronunciation dictionaries: choose published (`--dictionary ID:VERSION`, using an actual version ID) or inline (repeat `--dictionary-file` for each file). With neither option, files in `FISH_DICTIONARY_FILE` are used; if that env var is unset and the text contains Han characters (and `--language` does not start with `ja`), `tts.py` automatically loads the bundled/local dictionaries (`zh-custom.json`, `~/.config/fishaudio-tts/zh-tw-readings.json` if present, `zh-polyphones.json`) unless `--no-default-dictionary` is passed. Each loaded file is validated against the API limits (up to 3 dictionaries, 5,000 rules each, keys 1-256 chars, values 1-1,024 chars), then **pruned before send** so only distinct rules actually matched in the text are sent in a single compact inline dictionary (or omitted if none match). Pass `--expand-dictionary` to instead expand matched Chinese phoneme rules directly into per-syllable `<|phoneme_start|>syl<|phoneme_end|>` tags in the text (skipping `[bracket]` cues, `<|...|>` tags, and existing phoneme spans, while keeping alias rules in `pronunciation_dictionary`). Validation checks phoneme markers and alias-key restrictions, and warns about duplicate keys within a dictionary and common pinyin formatting mistakes. The preview counts every distinct matched rule in first-appearance order and warns when no rules match, when Chinese text has zero active dictionaries, or when a key overlaps a cue or tag;
   - phoneme tags alternate start/end in order, are non-empty, contain no cues or markup, and have valid tone numbers (warnings: a missing tone number, tone marks such as `háng`, punctuation inside a tag, several syllables in one tag when `--language` is Chinese, and `ü`, which should be written `v` as in `lv4`, the tone3 form pypinyin and the Fish training pipeline use);
   - every `<|speaker:N|>` index has a matching `--voice`, with a per-speaker voice and turn summary;
   - cue syntax matches the model: `[bracket]` cues with s1, `(parenthesis)` cues with other models, paired tags outside drama-3, undocumented tags, and `[1]` footnotes are warnings;
   - CJK text has a `--language`, and when OpenCC is installed that Traditional/Simplified text matches `zh-TW`/`zh-CN` (warning); kana with a `zh` tag; a reminder if no phoneme tags were reviewed;
   - the text itself: URLs and e-mail addresses, three or more lines that start with a `label:`, `[n]` footnote markers, no speakable text, and 10,000 or more characters in one request (a warning that points at `split`);
   - numeric options are in range (`--temperature` and `--top-p` 0-1, errors as in the API schema; `--volume` beyond 60 dB, a warning);
   - the output path is a new file in an existing writable directory.
   It also prints `info:` lines (spoken-character and byte counts, speaker-to-voice mapping, default voice, normalization notes) and warns when more voices are given than the speaker tags use, or when Traditional-only and Simplified-only characters are both common (each at 5% or more of the Han characters).
   The summary shows spoken characters (whitespace excluded) separately from the total including tags and cues; for `drama-3` the docs bill "the size of your input text" in UTF-8 bytes; the byte count shown includes tags and cues, which is the safe upper estimate.
6. Show the user the dry-run summary (text preview, model, voices, counts, every warning) and get a go-ahead before the real request, unless they already approved sending this text. Fix every `error:` line; read each `warning:` and either fix it or say why it is fine.
7. Run the real request: the same `tts.py` command without `--dry-run`. It repeats the checks and refuses to send when any `error:` remains.
8. Check the output file, and have a human listen when pronunciation matters. The documented pinyin examples are Simplified; verify by ear that tags behave the same on Traditional text.

## Listening check (needs your API key and your ears)

Nothing in this skill can prove that a pinyin tag or an emotion cue sounds right: the checks above only confirm that the text, tags and request are well formed. Before relying on tags for a real job, spend one request on an A/B sample. Only the user can run the real request (they hold the key and pay for it), so offer this and do not run the real commands without their go-ahead.

Set up once (the same `PY`, `PT`, `TTS`, `W` as in the workflow section), then prepare the files; every command below is safe because it only checks or writes working files:

```bash
printf '他帶著手機去銀行還款，行長說這件事很重要。' > "$W/ab-input.txt"

# Simplified variant (language zh-CN)
"$PY" "$PT" simplify --text-file "$W/ab-input.txt" --out "$W/ab-base.txt"
"$PY" "$PT" scan --text-file "$W/ab-base.txt"
# In the scan output the first column is the character index; `suggested` is only a hint.
# This example pins three characters: the 行 in 银行 (index 7, hang2), the 还 in 还款 (index 8, huan2)
# and the 行 in 行长 (index 11, hang2, as in "bank president"); scan suggests the same three, and the
# single-character default for 行 is xing2. The other flagged rows (著 zhe5, 长 zhang3, 重 zhong4)
# already match their defaults, so they are not chosen (the 长 of 行长 still gets a tag as part of the word,
# as do 银 and 款; stderr lists them). Whether the model also reads the untagged
# characters correctly is part of what the listening test shows.
"$PY" "$PT" apply --text-file "$W/ab-base.txt" --set 7=hang2 --set 8=huan2 --set 11=hang2 --out "$W/ab-tagged.txt"

# Traditional variant (language zh-TW): same steps without simplify; the indexes can differ
cp "$W/ab-input.txt" "$W/ab-base-tw.txt"
"$PY" "$PT" scan --text-file "$W/ab-base-tw.txt"
"$PY" "$PT" apply --text-file "$W/ab-base-tw.txt" --set 7=hang2 --set 8=huan2 --set 11=hang2 --out "$W/ab-tagged-tw.txt"

# Checks only, nothing is sent (add the job's --model and --voice to each command):
for f in ab-base ab-tagged; do "$PY" "$TTS" --text-file "$W/$f.txt" --language zh-CN --no-default-dictionary --out "$W/$f.mp3" --dry-run; done
for f in ab-base-tw ab-tagged-tw; do "$PY" "$TTS" --text-file "$W/$f.txt" --language zh-TW --no-default-dictionary --out "$W/$f.mp3" --dry-run; done
```

With the user's approval, set the key without putting it on a command line or in shell history (`read -rs FISH_API_KEY; export FISH_API_KEY`), then run the same four `tts.py` commands without `--dry-run`. The audio lands in `$W` as `ab-base.mp3`, `ab-tagged.mp3`, `ab-base-tw.mp3`, `ab-tagged-tw.mp3` (a name that already exists is refused, so use new names for a second run). Listen to the plain and tagged files side by side, in the same voice. If a tagged word is still read wrongly, or a tag makes the audio worse, remove that tag. The Fish pinyin examples are Simplified, so tags on Traditional text are unverified: compare the `-tw` pair too. Report what you hear to the user rather than assuming it worked.

## Choosing a model

| Need | Model |
| - | - |
| General production use (default) | `s2.1-pro` |
| Testing and prototyping | `s2.1-pro-free` (no TTFA or DPA guarantees) |
| Plain-language direction, per-word tags, recording edits | `drama-3` (billed by input size; promo price through 2026-11-30, then $50 / M UTF-8 bytes) |
| Legacy | `s2-pro`; `s1` is deprecated, and after 2026-12-31 it is served by `s2.1-pro` |
| Listed in the API schema only | `s3-pro` appears in the `model` header enum, but the guides do not describe it; use it only when the user asks, after a short test |

## Expression and pronunciation

- S2 models use square-bracket cues such as `[happy]`, `[whispering]`, `[sighing]`, or free-form natural-language descriptions in brackets. Only the deprecated `s1` uses parentheses (and a fixed tag set). Tag lists are in [references/emotion-control.md](references/emotion-control.md).
- `drama-3` accepts free-form `[direction]` text, paired tags like `<whisper>...</whisper>`, and experimental language tags. See the Drama 3 section of [references/guides.md](references/guides.md).
- Multi-speaker dialogue (S2 family and `drama-3`, not `s1`): pass `reference_id` as an array and start each turn with `<|speaker:0|>`, `<|speaker:1|>`, and so on.
- Pinning pronunciation (Chinese pinyin, English CMU Arpabet, Japanese romaji, pronunciation dictionaries): [references/pronunciation-phonemes.md](references/pronunciation-phonemes.md).
- Chinese polyphonic characters (多音字): do not convert the whole script to pinyin. Generate with the default reading first, then wrap only the misread or ambiguous characters in `<|phoneme_start|>pinyin+tone<|phoneme_end|>`, one tag per character, with punctuation outside the tag. The Fish docs allow tagging just the ambiguous character; this skill tags the whole word by default (for example `银行` is `yin2 hang2`) because in a listening test a lone tag made untagged neighbours misread. Homophones (同音字) sound identical and never need tags. For terms that recur (names, brands), use a pronunciation dictionary instead of tagging every script: `tts.py --dictionary ID:VERSION` for a published one, or `--dictionary-file rules.json` with `{"items": [{"key": "重庆", "value": "chong2 qing4"}, {"key": "k8s", "value": "Kubernetes", "type": "alias"}]}` (a rule without `type` is a phoneme rule; `"type": "alias"` makes the value plain replacement text) (phoneme values are tone-number pinyin without markers; the docs show only a one-syllable Chinese value (`chong2`), so confirm by listening that a space-separated multi-syllable value works; keys are plain substrings, so include enough context). The API silently skips an unresolvable dictionary, so listen to check it was applied. On `drama-3`, phoneme values may also be IPA.
- Helper for the above is `scripts/pinyin_tag.py` (`simplify`, `split`, `scan`, `apply`, `compare`); the exact steps are in the workflow section. `pypinyin` alone misjudged Traditional 銀行 and 重慶; with OpenCC the suggestions were correct, but suggestions are never authoritative, so review them and listen.
- Set `language` (BCP-47, for example `zh-TW`, `en`, `ja`) for the main language of the text, including Chinese text that holds a few English words or digits. It affects how numbers and dates are read and word-timestamp alignment, **not** the voice and **not** Taiwan vs. Mainland character readings (use the bundled dictionaries or phoneme tags for Taiwan readings). Leave it unset only when the text is substantially in several languages.

## Bundled Chinese dictionaries

All three dictionaries carry **both Taiwan Traditional and Simplified keys** (tone-number pinyin with `v` for `ü`), so they work natively on Traditional (`--language zh-TW`) and Simplified (`--language zh-CN`) text without converting scripts first. At each text position the longest key wins; for equal-length matches, the earliest rule wins.

**Automatic loading & prune-before-send:** When neither `--dictionary`, `--dictionary-file`, nor `FISH_DICTIONARY_FILE` is set (and `--no-default-dictionary` is not passed), `tts.py` automatically discovers and loads existing dictionaries for Han-character text (unless `--language` starts with `ja`) in priority order:

1. `dictionaries/zh-custom.json` holds curated Taiwan and user terms (both Simplified and Taiwan Traditional keys), including tech/AI terms (`伺服器`, `微軟`, `演算法`, `資料夾`, `壓縮檔`, `數位`, `機率`, `瀏覽器`), business/news/geography (`供應鏈`, `成長率`, `勝率`, `良率`, `角色`, `氣氛`, `氛圍`, `亞洲`, `法國`, `俄羅斯`, `友誼`, `盡量`, `當下/當時/當年/當天`), lexicalized `得` (`值得`, `記得`, `獲得`, `覺得`, `取得`, `贏得`, `使得`), spoken-Taiwan overrides (`廣播/直播/傳播/轉播/播放/播出/重播/首播/散播` with `bo1`, `綜藝/綜合/綜上所述/綜觀/綜述` with `zong1`, `包括/概括/囊括` with `kuo4`, `蝸牛` with `wo1`, `部署` with `bu4 shu3`), `跌` (`die2`), `垃圾` (`le4 se4`), `企業` (`qi4 ye4`), `研究/研究所` (`yan2 jiu4`), guard keys (`心裡有數`, `心中有數`, `數不清`, `屈指可數`, `多重要`, `變成長期`, `線上行銷`, `馬上行動`, `執行長期/執行長達/...`, `會計畫/會計較/會計算`), and the alias `SpaceX` → `Space X`.
2. `~/.config/fishaudio-tts/zh-tw-readings.json` is optional for a Taiwanese audience (personal use only; not shipped). Build it with `scripts/build_zh_tw_dict.py` from `兩岸詞典.csv` at https://github.com/g0v/moedict-data-csld (《兩岸常用詞典》, CC BY-NC-ND 4.0); it emits both Traditional (`正體字形`) and Simplified keys, accepts repeatable `--freq` files, and supports `--skip-char-reading` (e.g. `--skip-char-reading 播:bo4,综:zong4,蜗:gua1`) to filter hyper-prescriptive MOE readings. If the prosody feels stiff, try `--skip-neutral-only`.
3. `dictionaries/zh-polyphones.json` covers common polyphonic characters in both Simplified and Taiwan Traditional (`s2tw`) forms, using phrase-pinyin-data readings and jieba frequencies. See [the license notices](dictionaries/NOTICE.md). The builder includes multiple readings across words because an earlier match such as `若干` prevents `干事` from matching across the word boundary in `若干事项`, and filters function characters (`着/了/得/地/的`), meaning-dependent words, and risky 2-character boundary traps (`上行`, `成行`, `上调`, `外传`, `大乐`, `小调`, `还清`, `还给`, etc.). Regenerate with `scripts/build_zh_dict.py` to change settings such as `--min-freq`, `--extra-chars`, or `--skip-chars`.

Before sending an inline request, `tts.py` validates the full loaded dictionaries and then **prunes** them to a single compact inline dictionary containing only the distinct rules actually matched in the text (or omits `pronunciation_dictionary` if nothing matches).

**Optional per-syllable expansion (`--expand-dictionary`):** By default, `tts.py` sends matched rules in `pronunciation_dictionary`. Pass `--expand-dictionary` to instead expand matched Chinese phoneme rules directly into per-syllable `<|phoneme_start|>syl<|phoneme_end|>` tags in the text (skipping `[bracket]` cues, `<|...|>` tags, and existing phoneme spans; alias rules remain in `pronunciation_dictionary`).

To override the automatic order in a shell (for example, to omit the Taiwan file for a mainland audience), set `FISH_DICTIONARY_FILE`:

```bash
export FISH_DICTIONARY_FILE="${CLAUDE_SKILL_DIR}/dictionaries/zh-custom.json:$HOME/.config/fishaudio-tts/zh-tw-readings.json:${CLAUDE_SKILL_DIR}/dictionaries/zh-polyphones.json"
```

Repeat `--dictionary-file` to replace the default for one request. Use `--no-default-dictionary` to turn off both `FISH_DICTIONARY_FILE` and auto-loaded bundled dictionaries for a request. A published `--dictionary` takes precedence over inline defaults.

Dry-run lists every distinct matched rule in the order it first matches and reports the occurrence count. For example, `他带着手机去银行还款，行长说这件事很重要。` (or its Traditional form `他帶著手機去銀行還款，行長說這件事很重要。`) matches `银行/銀行=yin2 hang2`, `还款/還款=huan2 kuan3`, `行长/行長=hang2 zhang3`, and `重要=zhong4 yao4`. When no rule matches, check the script of the dictionary keys. For non-Chinese requests using shell defaults, the warning points to `--no-default-dictionary`. Fish matches raw substrings, so review overlap warnings such as `高兴` matching inside `[高兴]` (or use `--expand-dictionary`, which skips cues and tags). Compare audio with and without the dictionaries before relying on their effect on pronunciation and prosody.

Run tests with `python3 -m unittest discover -s tests`. The builder tests require pypinyin and OpenCC.

## Reference map

Read only the file the task needs; do not load them all.

| Task | File |
| - | - |
| Concepts, formats, latency, cloning, streaming, timestamps | [references/guides.md](references/guides.md) |
| Emotion and sound tags | [references/emotion-control.md](references/emotion-control.md) |
| Pronunciation, phonemes, dictionaries | [references/pronunciation-phonemes.md](references/pronunciation-phonemes.md) |
| Every `POST /v1/tts` field | [references/api-tts.md](references/api-tts.md) |
| HTTP/SSE with word timestamps | [references/api-tts-timestamps.md](references/api-tts-timestamps.md) |
| Live WebSocket protocol | [references/api-websocket.md](references/api-websocket.md) |
| Editing a take (`/v1/audio/infill`) | [references/api-audio-infill.md](references/api-audio-infill.md) |
| File streaming, 8 kHz telephony, SRT/VTT, LLM-to-speech | [references/cookbooks.md](references/cookbooks.md) |

## Common pitfalls

- curl `--form` treats a value starting with `<` or `@` as a file; use `--form-string` for infill transcripts.
- Use WebSocket `stream_websocket()` when text arrives incrementally (LLM tokens); use `tts.stream()` when the full text is already available.
- Word timestamps need `fish-audio-sdk` 1.6.0 or later. Chinese returns one segment per character and numbers follow their spoken reading, so segments will not match the input text one to one.
- Text that is only punctuation or a sound tag may return complete audio with no timestamps.
- Infill regenerates only the chosen span, and the model decides its length; check the result length when audio must stay in sync with video.
- Telephony and IVR need 8 kHz output; see the cookbooks.

## Verification

After generating, confirm the output file exists and has a plausible size, and play it if a player is available. On a non-2xx response the script prints the status code and the first 500 characters of the error body.
