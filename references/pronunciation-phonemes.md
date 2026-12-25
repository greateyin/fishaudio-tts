## Fine-grained Control

> Source: https://docs.fish.audio/developer-guide/core-features/fine-grained-control

> Advanced control over speech generation

- [Try it live in the API playground](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) — Put your phoneme or paralanguage tags into the `text` field and send a real
> request to hear the result.

- [Use pronunciation dictionaries](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/pronunciation-dictionaries.md) — Create, preview, and publish pronunciation rules in the web app, then reuse
> them across TTS requests.

### Getting Started

To use fine-grained control, you can use either our SDK, API, or Playground.

SDK/API: Phoneme tags are preserved by text normalization, so you can keep the default normalization behavior for pronunciation control. Set `"normalize": false` only when you want to prevent normalization from rewriting the surrounding text, such as numbers, dates, or URLs.

Normalization detects the language of each text chunk. To choose the rules yourself, for example Mexican rather than Spain Spanish readings, set the API field `"language"` to a BCP-47 tag such as `"es-MX"`. It affects only normalization and word timestamps, not the voice or accent. See [Language](https://docs.fish.audio/features/text-to-speech.md#language) and [Supported normalization languages](https://docs.fish.audio/features/text-to-speech.md#supported-normalization-languages).

Playground: You can use V1.6 Control Model, without setting any other options.

> [!NOTE]
>
> Disabling normalization may reduce the stability of reading numbers, dates,
> and URLs. You'll need to handle these cases manually for best results.

### Phoneme Control

Phoneme control allows you to specify exact pronunciations for words, characters, or short phrases. Wrap the desired pronunciation in `<|phoneme_start|>` and `<|phoneme_end|>` tags.

The replacement scope depends on the language:

* English: replace one word with CMU Arpabet.
* Chinese: replace one character or syllable with tone-number pinyin.
* Japanese: replace a short Japanese word or phrase with OpenJTalk-style romaji and pitch accent markers.

- [English](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/english.md) — CMU Arpabet examples for names, homographs, acronyms, and technical terms.
- [Chinese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/chinese.md) — Tone-number pinyin examples for multi-character words, tones, and polyphonic
> characters.

- [Japanese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/japanese.md) — OpenJTalk romaji phonemes with pitch accent digits.

#### Quick Examples

English:

```text
I am an <|phoneme_start|>EH1 N JH AH0 N IH1 R<|phoneme_end|>.
```

Chinese:

```text
我是一个<|phoneme_start|>gong1<|phoneme_end|><|phoneme_start|>cheng2<|phoneme_end|><|phoneme_start|>shi1<|phoneme_end|>。
```

Japanese:

```text
<|phoneme_start|>ha0shi1ga0<|phoneme_end|>見えます。
```

### Paralanguage

Paralanguage controls allow you to add natural speech elements and pauses to make the generated speech sound more human-like. There are two main types of controls:

#### Pause Words

You can use common pause words like "um", "uh", "嗯", "啊" to control the rhythm of the speech.

#### Special Effects

The following special effects can be added using parentheses:

| Effect | Description | First Available | Stage |
| - | - | - | - |
| `(break)` | Short pause | V1.6 | Experimental |
| `(long-break)` | Extended pause | V1.6 | Experimental |
| `(breath)` | Breathing sound | V1.6 | Experimental |
| `(laugh)` | Laughter sound | V1.6 | Experimental |
| `(cough)` | Coughing sound | V1.6 | Experimental |
| `(lip-smacking)` | Lip smacking sound | V1.6 | Experimental |
| `(sigh)` | Sighing sound | V1.6 | Experimental |

> [!WARNING]
>
> The effects `(laugh)`, `(cough)`, `(lip-smacking)`, and `(sigh)` are
> developing. You may need to repeat them multiple times for better results.

Example:

```text
I am, um, an (break) engineer.
```

You can combine paralanguage and phoneme control in the same text:

```text
I am, um, an (break) <|phoneme_start|>EH1 N JH AH0 N IH1 R<|phoneme_end|>.
```

---

## Pronunciation Dictionaries

> Source: https://docs.fish.audio/developer-guide/core-features/fine-grained-control/pronunciation-dictionaries

> Create, preview, and publish pronunciation dictionaries in the web app and use them in TTS requests

### Overview

Pronunciation dictionaries are available in the [Fish Audio web app](https://fish.audio/app/pronunciation-dictionary) and the [TTS API](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md). Use them when the same names, brands, acronyms, or technical terms appear across many requests and you want consistent pronunciation without adding phoneme tags to every script, or when a term should always be read as different text.

Create and publish a dictionary in the web app or [with the API](#manage-dictionaries-with-the-api), then reference its dictionary ID and version ID in your TTS requests. For rules that only apply to one request, send an [inline dictionary](#inline-dictionaries) instead.

- [Open pronunciation dictionaries](https://fish.audio/app/pronunciation-dictionary) — Create rules, preview how they sound, and publish reusable versions.

### When To Use It

Use a pronunciation dictionary for:

* Product names, brand names, people names, or place names that are often misread.
* Acronyms and technical terms such as `SQL`, `Kubernetes`, or internal project names.
* Scripts where the same word list is reused across batches or episodes.
* Homographs when a larger phrase can remove ambiguity, such as `read endpoint` versus `read yesterday`.
* Abbreviations, symbols, or spellings that should be spoken as other words, such as `Dr.` read as `Doctor` or `km/h` read as `kilometers per hour`. Use an [alias rule](#rule-types) for these.

Avoid broad entries for common words unless every occurrence should be read the same way. If pronunciation depends on context, use a longer phrase as the key or place a [phoneme tag](https://docs.fish.audio/developer-guide/core-features/fine-grained-control.md#phoneme-control) directly in the text.

### Create and Publish a Dictionary

1. Sign in to [Pronunciation dictionary](https://fish.audio/app/pronunciation-dictionary) and select **New Dictionary**. Enter a name and an optional description, then select **Create Dictionary**.
2. Select **Add a new rule**. Enter the written word or phrase in **Input**. Choose the rule type: **Phoneme** to enter its phoneme pronunciation in **Output**, or **Alias** to enter the replacement text that should be spoken instead. Turn on **Case sensitive** if capitalization should affect matching.
3. Select a voice and model, then use **Play preview** on a rule to hear its pronunciation. Previewing a rule does not publish your edits.
4. Select **Publish New Version** to save the rules as an immutable version.
5. Open the dictionary's **More actions** menu and copy **Dictionary ID** and **Latest Version ID**. Use these as `id` and `version` in the [TTS request below](#use-a-published-dictionary).

> [!NOTE]
>
> Unpublished edits do not change a published version. After publishing an
> update, change the `version` in your TTS request to use it. Requests pinned to
> an older version keep using that version's rules.

Open **Version history** to inspect published versions and compare their rules.

#### Import and Export Rules

You can upload an existing `.pls`, `.xml`, or `.txt` file when creating a dictionary, or use **Import PLS** in the editor. In a PLS file, `<phoneme>` entries become phoneme rules and `<alias>` entries become alias rules. PLS files exported from Fish Audio before alias rules existed stored every rule as `<alias>`; they still import as phoneme rules. Imported pronunciations must use one of the [phoneme formats below](#phoneme-values). IPA values are imported as written, with one pair of surrounding `/` delimiters removed; importing a file does not convert between formats, so IPA rules only take effect on models that accept IPA.

For a `.txt` file, put one rule on each line, separating the input and output with a comma or tab:

```text
Kubernetes,K UW2 B ER0 N EH1 T IY0 Z
SQL,EH1 S K Y UW1 EH1 L
```

Text imports create phoneme rules and default to case-insensitive matching. Review the rules, preview them, and publish any changes before using the version in TTS. To export a published dictionary as a PLS file, select **Download** from its **More actions** menu.

### Manage Dictionaries with the API

Everything the web app does with dictionaries is also available through the [pronunciation dictionary API](https://docs.fish.audio/api-reference/endpoint/pronunciation-dictionary/list-dictionaries.md), authenticated with your [API key](https://docs.fish.audio/developer-guide/getting-started/api-key.md). An API key works on the dictionaries of the team it belongs to.

Create a dictionary, then publish its first version. The response of each call includes an `id`:

```bash
curl --request POST https://api.fish.audio/v1/pronunciation-dictionaries \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --data '{"name": "Product names"}'

curl --request POST https://api.fish.audio/v1/pronunciation-dictionaries/YOUR_DICTIONARY_ID/versions \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --data '{
    "expected_latest_version_id": null,
    "items": [
      { "key": "Kubernetes", "value": "K UW2 B ER0 N EH1 T IY0 Z" },
      { "key": "k8s", "value": "Kubernetes", "type": "alias" }
    ]
  }'
```

The `id` of the dictionary and the `id` of the new version are the `id` and `version` you send in [TTS requests](#use-a-published-dictionary).

* A version holds the complete rule list. To change rules, publish a new version with every rule it should contain; published versions never change.
* Set `expected_latest_version_id` to the dictionary's current `latest_version_id` (`null` for the first version). If someone published in the meantime, the request returns 409: fetch the new latest version, merge its rules with your changes, and publish again.
* Deleting a version is not possible for the latest version of a dictionary.

### Write Pronunciation Rules

Each rule maps the written text (`key`, shown as **Input** in the web app) to a `value` (shown as **Output**). The rule's `type` decides what the value means:

```json
{
  "key": "Kubernetes",
  "value": "K UW2 B ER0 N EH1 T IY0 Z",
  "case_sensitive": false,
  "type": "phoneme"
}
```

#### Rule Types

| `type` | `value` is | During synthesis, the key is replaced by |
| - | - | - |
| `phoneme` (default) | A phoneme string | The phonemes, read exactly as written |
| `alias` | Plain replacement text | The replacement text, read like any other text in the request |

`type` is optional and defaults to `phoneme`, so rules created before alias rules existed keep working unchanged. Use `alias` when a term should be spoken as different words rather than with a specific pronunciation:

```json
{
  "key": "km/h",
  "value": "kilometers per hour",
  "case_sensitive": false,
  "type": "alias"
}
```

Alias values go through the same text normalization as the rest of the request, so numbers, dates, and symbols in a value are read the same way they would be in the input text.

#### Keys

`key` is a literal substring to match in the TTS input, not a regular expression or a whole-word pattern. Use the spelling, spacing, and punctuation you expect in the text. A short key can also match inside a longer word, so include enough context to avoid unintended replacements.

`case_sensitive` defaults to `false`, which ignores ASCII capitalization when matching. Set it to `true` when a rule should only match the exact capitalization you entered. Managed dictionaries reject duplicate keys; when case sensitivity is off, keys that differ only by case count as duplicates.

#### Phoneme Values

For a `phoneme` rule, `value` is the phoneme string that should replace the key during synthesis. Do not include `<|phoneme_start|>` or `<|phoneme_end|>`; the synthesis pipeline wraps phoneme values internally.

Use the same phoneme notation as manual phoneme control:

| Language | Value format | Example |
| - | - | - |
| [English](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/english.md) | CMU Arpabet | `K UW2 B ER0 N EH1 T IY0 Z` |
| [Chinese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/chinese.md) | Tone-number pinyin | `chong2` |
| [Japanese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/japanese.md) | OpenJTalk-style romaji with pitch digits | `ha0shi1ga0` |
| Any language, on drama-3 models | IPA | `kuːbərˈnɛtiːz` |

### Use a Published Dictionary

After publishing a dictionary, pass its dictionary ID and version ID in `pronunciation_dictionary`. Set `FISH_API_KEY` to your [API key](https://docs.fish.audio/developer-guide/getting-started/api-key.md), and replace the placeholder IDs with the values copied from the web app:

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{
    "text": "Our Kubernetes service reads SQL.",
    "reference_id": "YOUR_VOICE_ID",
    "format": "mp3",
    "pronunciation_dictionary": [
      {
        "id": "YOUR_DICTIONARY_ID",
        "version": "YOUR_VERSION_ID"
      }
    ]
  }' \
  --output speech.mp3
```

`reference_id` selects the voice; it is separate from the dictionary ID. Find a voice ID in the [Voice Library](https://fish.audio/app/discovery).

Always send an explicit `version`. Use the copied version ID, not the display number such as `V1` or the string `latest`. Publishing a new version does not automatically update existing requests.

### Inline Dictionaries

Pass inline dictionaries directly in a TTS request when the rules are request-specific:

```json
{
  "text": "Our Kubernetes service reads SQL from DynamoDB.",
  "reference_id": "YOUR_VOICE_ID",
  "pronunciation_dictionary": [
    {
      "items": [
        {
          "key": "Kubernetes",
          "value": "K UW2 B ER0 N EH1 T IY0 Z",
          "case_sensitive": false
        },
        {
          "key": "SQL",
          "value": "EH1 S K Y UW1 EH1 L",
          "case_sensitive": true
        },
        {
          "key": "DynamoDB",
          "value": "D AY1 N AH0 M OW0 D IY1 B IY1",
          "case_sensitive": false
        },
        {
          "key": "k8s",
          "value": "Kubernetes",
          "type": "alias"
        }
      ]
    }
  ]
}
```

Inline dictionaries are best for temporary overrides, generated scripts, or per-customer terms that you do not need to manage as reusable platform resources.

### Request Limits and Matching

The TTS API accepts either managed references or inline dictionaries in one request. Do not mix both forms in the same `pronunciation_dictionary` array.

Send pronunciation dictionaries with `application/json` or `application/msgpack`. Nested dictionary arrays are not representable in `multipart/form-data`.

| Limit | Maximum |
| - | - |
| Dictionaries per request | 3 |
| Rules per dictionary | 5,000 |
| Characters per `key` | 256 |
| Characters per `value` | 1,024 |

Keys and values must be nonempty and must not contain `<|phoneme_start|>` or `<|phoneme_end|>` markers. Alias rules have extra limits: an alias `key` cannot start or end with whitespace and cannot contain control characters, `<|`, `|>`, `(`, `)`, `[`, or `]`, and an alias `value` cannot contain `<|` or `|>`.

Dictionaries are combined in the order you send them. When the same key appears more than once, the first entry wins. For overlapping matches, the earliest match in the text wins; if matches start at the same position, the longest key wins. Phoneme and alias rules are matched together under these rules, regardless of type. Replacements are applied during synthesis, and replacement values are not matched again, so an alias value that contains another key is not replaced a second time.

Alias rules change the billed length. Usage is billed on the text that is actually synthesized, with alias replacements applied: an alias that expands a short key into a longer value is billed for the longer text, and an alias that shortens the text is billed for the shorter text. Keys that are not replaced, for example because a longer key matched first, do not change the billed length. Phoneme rules never change the billed length.

> [!NOTE]
>
> If a dictionary ID or version ID cannot be resolved, the API skips that
> reference and continues synthesis. A successful audio response does not prove
> that the dictionary was applied. Check the IDs and listen to representative
> text when testing a new version.

### Practical Tips

* Write `key` as the listener-facing surface form, not as a regex or pattern.
* For phoneme rules, write `value` as phonemes only, without marker tokens.
* For alias rules, write `value` as the text a listener should hear; use a phoneme rule when you need to control how a word is pronounced.
* Use narrow keys for context-sensitive words; use phrase keys when a single word is ambiguous.
* Keep dictionaries scoped by product, customer, language, or domain so broad rules do not surprise unrelated scripts.
* Test a new dictionary version with representative text before using it in production traffic.

---

## Chinese Phoneme Control

> Source: https://docs.fish.audio/developer-guide/core-features/fine-grained-control/chinese

> Control Chinese pronunciation with tone-number pinyin

### Overview

Chinese phoneme control uses pinyin with tone numbers, also known as tone3 pinyin. Wrap one syllable in each `<|phoneme_start|>` and `<|phoneme_end|>` tag.

```text
我是一个<|phoneme_start|>gong1<|phoneme_end|><|phoneme_start|>cheng2<|phoneme_end|><|phoneme_start|>shi1<|phoneme_end|>。
```

This format is especially useful for polyphonic characters, names, and domain-specific terms where the default reading may be ambiguous.

### Tone Numbers

Put the tone number at the end of each pinyin syllable:

| Tone | Example | Description |
| - | - | - |
| 1 | `ma1` | High level |
| 2 | `ma2` | Rising |
| 3 | `ma3` | Dipping |
| 4 | `ma4` | Falling |
| 5 | `ma5` | Neutral |

Use lowercase pinyin and keep punctuation outside the phoneme tag.

### Multi-character Words

For a multi-character word, place adjacent phoneme tags in the same order as the original characters:

```text
Standard: 我是一个工程师。
With phoneme control: 我是一个<|phoneme_start|>gong1<|phoneme_end|><|phoneme_start|>cheng2<|phoneme_end|><|phoneme_start|>shi1<|phoneme_end|>。
```

You can also tag only the ambiguous character and leave the rest of the sentence unchanged:

```text
请把这个字读作<|phoneme_start|>hang2<|phoneme_end|>。
```

### Polyphonic Characters

For polyphonic characters, choose the pinyin that matches the phrase meaning:

```text
重庆: <|phoneme_start|>chong2<|phoneme_end|><|phoneme_start|>qing4<|phoneme_end|>
重要: <|phoneme_start|>zhong4<|phoneme_end|><|phoneme_start|>yao4<|phoneme_end|>
```

```text
银行: <|phoneme_start|>yin2<|phoneme_end|><|phoneme_start|>hang2<|phoneme_end|>
行走: <|phoneme_start|>xing2<|phoneme_end|><|phoneme_start|>zou3<|phoneme_end|>
```

```text
音乐: <|phoneme_start|>yin1<|phoneme_end|><|phoneme_start|>yue4<|phoneme_end|>
快乐: <|phoneme_start|>kuai4<|phoneme_end|><|phoneme_start|>le4<|phoneme_end|>
```

### Generate Pinyin

The training pipeline uses the `pypinyin` dictionary and converts entries to tone3 pinyin. The helper below mirrors that behavior for single characters:

```bash
pip install pypinyin
```

```python
from pypinyin.contrib.tone_convert import to_tone3
from pypinyin.pinyin_dict import pinyin_dict


def chinese_char_to_pinyin(char: str) -> str | None:
    pinyin = pinyin_dict.get(ord(char))
    if pinyin is None:
        return None
    if "," in pinyin:
        raise ValueError(f"{char} has multiple readings; choose one manually")
    return to_tone3(pinyin)


print(chinese_char_to_pinyin("工"))
# gong1
```

Phrase-level words can require a phrase dictionary or manual selection. For example, `重` should be `chong2` in `重庆` but `zhong4` in `重要`.

### Practical Tips

* Use one phoneme tag per Chinese character or syllable.
* Keep Chinese punctuation, brackets, and spaces outside the tag.
* Choose readings manually for names and polyphonic characters.
* Use `ma5`-style tone 5 when you need to mark a neutral tone explicitly.

---

## English Phoneme Control

> Source: https://docs.fish.audio/developer-guide/core-features/fine-grained-control/english

> Control English pronunciation with CMU Arpabet

### Overview

English phoneme control uses CMU Arpabet, the pronunciation format used by CMUdict.

Wrap the pronunciation for one word in `<|phoneme_start|>` and `<|phoneme_end|>`, and keep surrounding punctuation outside the tag.

```text
I am an <|phoneme_start|>EH1 N JH AH0 N IH1 R<|phoneme_end|>.
```

> [!NOTE]
>
> drama-3 models also accept IPA inside phoneme tags, for example
> `<|phoneme_start|>ˈɛndʒəˈnɪr<|phoneme_end|>`. Other models do not support IPA;
> convert IPA pronunciations to CMU Arpabet before using phoneme control with
> them.

### CMU Arpabet

CMU Arpabet is written as space-separated uppercase symbols. Vowels can include stress digits:

* `0` for unstressed vowels.
* `1` for primary stress.
* `2` for secondary stress.

For the full symbol inventory, see the CMUdict [`cmudict.symbols`](https://github.com/cmusphinx/cmudict/blob/master/cmudict.symbols) list. You can also look up words on the [CMU Pronouncing Dictionary](http://www.speech.cs.cmu.edu/cgi-bin/cmudict) page.

Example:

```text
Standard: I am an engineer.
With phoneme control: I am an <|phoneme_start|>EH1 N JH AH0 N IH1 R<|phoneme_end|>.
```

You can omit stress digits when you only need a rough pronunciation, but CMUdict-style output with stress digits usually gives the model the clearest signal.

### Common Examples

Use phoneme control when spelling alone is ambiguous:

```text
The <|phoneme_start|>R IY1 D<|phoneme_end|> endpoint returns the current state.
The book was <|phoneme_start|>R EH1 D<|phoneme_end|> yesterday.
```

```text
The <|phoneme_start|>B EY1 S<|phoneme_end|> line is too loud.
The <|phoneme_start|>B AE1 S<|phoneme_end|> swam upstream.
```

```text
The <|phoneme_start|>P OW1 L IH0 SH<|phoneme_end|> team joined the call.
Please <|phoneme_start|>P AA1 L IH0 SH<|phoneme_end|> the final mix.
```

Use it for product names, acronyms, and technical terms:

```text
Deploy with <|phoneme_start|>K UW2 B ER0 N EH1 T IY0 Z<|phoneme_end|>.
The query uses <|phoneme_start|>EH1 S K Y UW1 EH1 L<|phoneme_end|>.
```

### Generate CMU Arpabet

The training pipeline uses CMUdict-style pronunciations. You can generate the same format with the `cmudict` package:

```bash
pip install cmudict
```

```python
import cmudict


entries = cmudict.dict()


def cmu_pronunciation(word: str) -> str | None:
    phones = entries.get(word.lower())
    if not phones:
        return None
    return " ".join(phones[0])


print(cmu_pronunciation("engineer"))
# EH1 N JH AH0 N IH1 R
```

CMUdict may contain multiple pronunciations for the same word. Listen to the result and choose the variant that matches your intended accent or context.

### Practical Tips

* Replace only the word whose pronunciation needs control.
* Strip punctuation before dictionary lookup, then place punctuation after the tag.
* Use CMU Arpabet for English phoneme tags.
* For names and brands, write the pronunciation that you want the listener to hear, not necessarily the spelling.

---

## Japanese Phoneme Control

> Source: https://docs.fish.audio/developer-guide/core-features/fine-grained-control/japanese

> Control Japanese pronunciation with romaji phonemes and pitch accent markers

### Overview

Japanese phoneme control uses OpenJTalk-style romaji phonemes plus pitch accent information. This is useful for Japanese homographs that have the same plain phoneme sequence but different pitch accents, such as `端が`, `箸が`, and `橋が`.

```text
Standard: 橋が見えます。
With phoneme control: <|phoneme_start|>ha0shi1ga0<|phoneme_end|>見えます。
```

Unlike Chinese, Japanese phoneme control is usually applied to a short word or phrase, not one tag per character.

### Format

Put the pitch level digit immediately after each vowel-bearing mora:

* `0` means the current mora is low.
* `1` means the current mora is high.
* `N` can also carry a pitch digit.
* Consonants are written without spaces before the vowel they belong to, for example `ha`, `shi`, and `ga`.
* Use OpenJTalk phoneme symbols such as `a`, `i`, `u`, `e`, `o`, `N`, `cl`, `ky`, `sh`, `ch`, and `ts`.

The following examples all share the plain phoneme sequence `h a sh i g a`, but the pitch markers disambiguate the word:

* `端が` (end + subject marker): `<|phoneme_start|>ha0shi1ga1<|phoneme_end|>`
* `箸が` (chopsticks + subject marker): `<|phoneme_start|>ha1shi0ga0<|phoneme_end|>`
* `橋が` (bridge + subject marker): `<|phoneme_start|>ha0shi1ga0<|phoneme_end|>`

> [!NOTE]
>
> Japanese pitch accent depends on the dictionary, reading, and dialect.
> Generate the phoneme string from the same text you send to TTS, then listen
> and adjust the digits when you need a specific accent.

### Relation to ttslearn Prosody Symbols

The [ttslearn Japanese Tacotron recipe](https://r9y9.github.io/ttslearn/latest/notebooks/ch10_Recipe-Tacotron.html#%E3%83%95%E3%83%AB%E3%82%B3%E3%83%B3%E3%83%86%E3%82%AD%E3%82%B9%E3%83%88%E3%83%A9%E3%83%99%E3%83%AB%E3%81%8B%E3%82%89%E3%81%AE%E9%9F%B3%E7%B4%A0%E5%88%97%E3%81%8A%E3%82%88%E3%81%B3%E9%9F%BB%E5%BE%8B%E8%A8%98%E5%8F%B7%E3%81%AE%E6%8A%BD%E5%87%BA) shows how to extract phonemes and prosody symbols from OpenJTalk full-context labels. That recipe prints symbols such as `[` for a pitch rise and `]` for a pitch fall.

Fish Audio phoneme tags should not contain literal `[` or `]`. Convert that prosody into digit notation, such as `ha0shi1ga0`.

### Generate Japanese Phonemes

You can generate Japanese phoneme strings with `pyopenjtalk`. The converter below follows the same full-context label logic used in training:

```bash
pip install pyopenjtalk
```

```python
import re

import pyopenjtalk


JAPANESE_VOWELS = "aiueoAIUEON"


def japanese_to_romaji_with_accent(sentence: str) -> str:
    text = ""
    labels = pyopenjtalk.extract_fullcontext(sentence)
    level = -1

    for index, label in enumerate(labels):
        phoneme = re.search(r"\-([^\+]*)\+", label).group(1)
        if phoneme in ["sil", "pau"]:
            continue

        text += phoneme

        a1 = int(re.search(r"/A:(\-?[0-9]+)\+", label).group(1))
        a2 = int(re.search(r"\+(\d+)\+", label).group(1))
        a3 = int(re.search(r"\+(\d+)/", label).group(1))

        next_phoneme = re.search(r"\-([^\+]*)\+", labels[index + 1]).group(1)
        if next_phoneme in ["sil", "pau"]:
            a2_next = -1
        else:
            a2_next = int(re.search(r"\+(\d+)\+", labels[index + 1]).group(1))

        # Accent phrase boundary
        if a3 == 1 and a2_next == 1:
            if level >= 0:
                text += str(level)
            level = -1
        # Falling
        elif a1 == 0 and a2_next == a2 + 1:
            level = 0
            text += "1"
        # Rising
        elif a2 == 1 and a2_next == 2:
            level = 1
            text += "0"
        elif phoneme in JAPANESE_VOWELS:
            if level < 0:
                level = 0
            text += str(level)

    return text


print(japanese_to_romaji_with_accent("橋が"))
# ha0shi1ga0
```

Then place the result inside the phoneme tags:

```text
<|phoneme_start|>ha0shi1ga0<|phoneme_end|>
```

Minimal request body:

```json
{
  "text": "<|phoneme_start|>ha0shi1ga0<|phoneme_end|>見えます。"
}
```

### Processing Longer Text

For long Japanese text, split on punctuation and tag short Japanese runs instead of wrapping an entire paragraph. The training augmentation used short segments and skipped empty or very long spans.

Good:

```text
<|phoneme_start|>ha0shi1ga0<|phoneme_end|>、見えます。
```

Avoid:

```text
<|phoneme_start|>very long paragraph with multiple clauses...<|phoneme_end|>
```

If your text contains symbols that OpenJTalk should read as words, normalize them before conversion. For example, the training preprocessor converted `％` to `パーセント` before extracting phonemes.

---

