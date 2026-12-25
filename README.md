# fishaudio-tts

An Agent Skill and Python CLI toolkit for [Fish Audio](https://fish.audio/?fpr=byxut3) Text-to-Speech (TTS), with a dedicated Chinese script workflow (Traditional & Simplified Chinese), polyphone (多音字) checking, bundled Chinese pronunciation dictionaries, emotion cues, and `--dry-run` pre-send validation.

> [!TIP]
> **Get Started with Fish Audio:** Sign up via our link 👉 **[https://fish.audio/?fpr=byxut3](https://fish.audio/?fpr=byxut3)** to create an account and generate your `FISH_API_KEY`. *(Affiliate link — using it helps support this open-source project at no extra cost to you.)*

## Features

- **Zero-dependency TTS CLI (`scripts/tts.py`)**: Uses only the Python 3.8+ standard library (`opencc-python-reimplemented` is optional for Traditional/Simplified language checks).
- **Pre-send `--dry-run` validation**: Verifies model selection (`s2.1-pro`, `s2.1-pro-free`, `drama-3`, `s2-pro`), voice/speaker mapping (`<|speaker:N|>`), phoneme tag syntax, cue syntax, character/byte counts, and output path safety before any billed API call.
- **Bundled Chinese Pronunciation Dictionaries (`dictionaries/`)**:
  - `zh-custom.json`: Curated Taiwan Traditional & Simplified terms, tech/AI vocabulary, spoken-Taiwan overrides, and guard keys.
  - `zh-polyphones.json`: Common polyphonic words in both Simplified and Taiwan Traditional (`s2tw`) forms.
  - Auto-loaded for Han-character text and pruned before send so only matched rules are included (or expanded inline with `--expand-dictionary`).
- **Chinese Script Pipeline (`scripts/pinyin_tag.py`)**:
  - `simplify`: Traditional-to-Simplified conversion with 4-digit year normalization.
  - `years`: 4-digit year normalization while keeping Traditional text.
  - `scan`: Polyphone detection and watch-list flagging.
  - `apply`: Word-level `<|phoneme_start|>...<|phoneme_end|>` tagging.
  - `split` / `compare`: Long-text splitting and cue-ignoring diff checks.
- **Custom Taiwan Dictionary Builder (`scripts/build_zh_tw_dict.py`)**: Optional personal dictionary builder from《兩岸常用詞典》(`兩岸詞典.csv`).
- **Agent Skill Ready (`SKILL.md` + `references/`)**: Compatible with Claude Code, Antigravity, and other Agent Skills-compatible tools.

## Requirements

- Python 3.8+ (tested on Python 3.12)
- `scripts/tts.py` and `scripts/fish_dict.py` require **no external packages**.
- `scripts/pinyin_tag.py`, `scripts/build_zh_dict.py`, and `scripts/build_zh_tw_dict.py` require:

```bash
pip install -r requirements.txt
```

## Quick Start

1. **Get an API key** from [Fish Audio](https://fish.audio/?fpr=byxut3) and set it as an environment variable (never hardcode it in scripts or commits):

   ```bash
   export FISH_API_KEY="your_api_key_here"
   ```

2. **Run a dry-run check first** (no API call, no cost, no key required):

   ```bash
   python3 scripts/tts.py \
     --text "他帶著手機去銀行還款，行長說這件事很重要。" \
     --language zh-TW \
     --out output.mp3 \
     --dry-run
   ```

3. **Synthesize audio** (remove `--dry-run` after reviewing the summary):

   ```bash
   python3 scripts/tts.py \
     --text "他帶著手機去銀行還款，行長說這件事很重要。" \
     --language zh-TW \
     --out output.mp3
   ```

For the full Chinese script workflow (polyphone scanning, pinyin phoneme tagging, and director emotion cues), see [SKILL.md](SKILL.md).

## Project Structure

```text
fishaudio-tts/
├── SKILL.md                  # Agent Skill instructions and full workflow
├── requirements.txt          # Python dependencies for pinyin/dictionary scripts
├── dictionaries/             # Bundled Chinese pronunciation dictionaries & NOTICE.md
├── references/               # Fish Audio API, emotion control, and phoneme docs
├── scripts/                  # CLI tools (tts.py, pinyin_tag.py, fish_dict.py, builders)
└── tests/                    # Unit tests
```

## Running Tests

```bash
python3 -m unittest discover -s tests
```

*(Note: builder tests in `tests/test_fish_dict.py` require `pypinyin` and `opencc-python-reimplemented`; they are skipped automatically if not installed.)*

## License

- This project is licensed under the [MIT License](LICENSE).
- Third-party dictionary data notices are documented in [dictionaries/NOTICE.md](dictionaries/NOTICE.md).
