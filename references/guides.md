## Text to Speech

> Source: https://docs.fish.audio/features/text-to-speech

> Turn text into lifelike speech

Generate natural speech from text with the `s2.1-pro`, `s2-pro`, and deprecated `s1` models, from the API directly, the Python library, or JavaScript.

- [Use it in the web app](https://fish.audio/app/text-to-speech) — No code: type, pick a voice, generate.
- [API reference](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) — Every parameter for `POST /v1/tts`.
- [Cookbooks](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/streaming-to-file.md) — Ready-made recipes: streaming, telephony, and more.

### When to use it

- Voiceovers & narration — Audiobooks, explainers, ads, and video narration.
- Conversational AI — Speak an assistant's replies. Pair with [streaming](https://docs.fish.audio/features/realtime-streaming.md) for low latency.
- Accessibility & IVR — Read content aloud, phone menus, notifications.
- Custom voices — Speak in a [cloned voice](https://docs.fish.audio/features/voice-cloning.md) you own.

### Quick start

Send text, get back audio. Choose your implementation:

Install the Python SDK first: `pip install fish-audio-sdk`.

**Python**

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()  # reads FISH_API_KEY
audio = client.tts.convert(text="Hello from Fish Audio!")
save(audio, "out.mp3")
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{ "text": "Hello from Fish Audio!", "format": "mp3" }' \
  --output out.mp3
```

**JavaScript**

```javascript
import { FishAudioClient } from "fish-audio";
import { writeFile } from "fs/promises";

const client = new FishAudioClient({ apiKey: process.env.FISH_API_KEY });

const stream = await client.textToSpeech.convert({
  text: "Hello from Fish Audio!",
});

const chunks = [];
for await (const chunk of stream) chunks.push(Buffer.from(chunk));
await writeFile("hello.mp3", Buffer.concat(chunks));
```

### Use a specific voice

Pass a **voice model id** (`reference_id`). Find ids in the [Voice Library](https://docs.fish.audio/overview/platform.md) or create your own via [Voice Cloning](https://docs.fish.audio/features/voice-cloning.md).

**Python**

```python
audio = client.tts.convert(
    text="This uses a specific voice.",
    reference_id="9a9cf47702da476aa4629e2506d4a857",
)
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{
    "text": "This uses a specific voice.",
    "reference_id": "9a9cf47702da476aa4629e2506d4a857",
    "format": "mp3"
  }' \
  --output out.mp3
```

### Implementation details

#### Models

* **`s2.1-pro`**: recommended for production, with improved quality, latency, and throughput over S2-Pro.
* **`s2.1-pro-free`**: the same model at \$0 for testing, prototyping, development, and smaller businesses, without TTFA or DPA guarantees.
* **`drama-3`**: model you direct in plain language, with sounds, pauses, and paired tags for specific words. See [Drama 3](https://docs.fish.audio/features/text-to-speech/drama-3.md).
* **`s2-pro`**: previous-generation S2 model with multi-speaker and natural-language expression control.
* **`s1`**: previous generation, `(parenthesis)` emotion tags. S1 is deprecated and will be retired on December 31, 2026. After that date, requests that specify `s1` are served by `s2.1-pro`. See [Migrate from S1](https://docs.fish.audio/developer-guide/models-pricing/migrate-from-s1.md).

In the API, select with the `model` request header; requests without it use `s2.1-pro`. The Python SDK always sends a model and defaults to `model="s2.1-pro"` (`fish-audio-sdk` 1.4.0 and later; earlier versions default to `s2-pro`). The JavaScript SDK defaults to `s2.1-pro` (`fish-audio` 0.2.0 and later). See [Choosing a Model](https://docs.fish.audio/developer-guide/models-pricing/choosing-a-model.md).

#### Output formats

`mp3` (default), `wav`, `pcm`, `opus`. Set `format` (and optionally `mp3_bitrate`, `sample_rate`).

**Python**

```python
from fishaudio.types import TTSConfig

audio = client.tts.convert(
    text="High quality",
    config=TTSConfig(format="wav", sample_rate=44100),
)
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{ "text": "High quality", "format": "wav", "sample_rate": 44100 }' \
  --output out.wav
```

#### Speed & prosody

Adjust speech speed (0.5–2.0) and volume.

**Python**

```python
audio = client.tts.convert(text="Speaking faster.", speed=1.5)
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{ "text": "Speaking faster.", "prosody": { "speed": 1.5 } }' \
  --output out.mp3
```

#### Generation methods (Python)

The Python SDK exposes these ways to generate, depending on whether you have the full text upfront, how you want to consume the audio, and whether you need word timings:

| Method | Returns | Use it for |
| - | - | - |
| `tts.convert()` | complete audio `bytes` | most cases: you have the text, you want the file |
| `tts.stream()` | `AudioStream` (iterate chunks, or `.collect()`) | memory-efficient transfer of large audio; write chunks to disk as they arrive |
| `tts.stream_websocket()` | iterator of audio `bytes` | text arriving in real time (LLM tokens, live captions) |
| `tts.convert_with_timestamps()` / `tts.stream_with_timestamps()` | audio with word timings | captions and word highlighting; see [Word timestamps](#word-timestamps) |

```python
# Memory-efficient: write each chunk as it arrives instead of buffering
audio_stream = client.tts.stream(text="A very long passage...")
with open("out.mp3", "wb") as f:
    for chunk in audio_stream:
        f.write(chunk)
```

For real-time text streaming with `stream_websocket()`, see [Realtime Streaming](https://docs.fish.audio/features/realtime-streaming.md).

#### Word timestamps

`tts.convert_with_timestamps()` returns the audio together with the time each word is spoken, for captions, highlighting words during playback, or editing on a timeline. It needs `fish-audio-sdk` 1.6.0 or later (`pip install -U fish-audio-sdk`), takes the same arguments as `convert()`, and calls [`POST /v1/tts/stream/with-timestamp`](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech-stream-with-timestamps).

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()
result = client.tts.convert_with_timestamps(text="Hello! Welcome to Fish Audio.")
save(result.audio, "hello.mp3")

for segment in result.segments:
    print(f"{segment.start:.2f}-{segment.end:.2f}  {segment.text}")
if result.duration is not None:
    print(f"{result.duration:.2f} seconds")
```

```text
0.00-0.56  Hello
0.96-1.44  Welcome
1.44-1.60  to
1.60-1.92  Fish
1.92-2.56  Audio
2.69 seconds
```

* `start` and `end` are seconds from the start of `result.audio`, also for long text that is generated in several chunks.
* A segment is usually one word without punctuation. Text written without spaces, such as Chinese, comes back one character per segment, and numbers follow the spoken reading after [normalization](#language): `$42.50` gives the segments `42` and `50`. Don't expect segments to match your input text.
* When the API can't time the text, for example text that is only punctuation or a sound tag such as `[sigh]`, the audio is still complete, but `segments` is `[]` and `duration` is `None`. In a long text, only some parts can lack timings: `segments` then has the timed words, and `duration` is `None` if the end of the audio has no timings. `duration` is the length the API reports, not one measured from the audio.

To use audio and timings while they arrive, call `tts.stream_with_timestamps()`. Each event carries the next piece of audio in `event.audio`, which can be empty, and `stream.segments` holds the timings received so far on the timeline of the complete audio:

```python
with client.tts.stream_with_timestamps(text="A long passage...", format="opus") as stream:
    with open("out.opus", "wb") as f:
        for event in stream:
            f.write(event.audio)
            if stream.segments:
                latest = stream.segments[-1]
                print(f"timed up to {latest.end:.2f}s: {latest.text}")
```

* Read `stream.segments` again after each event instead of keeping an earlier copy: later events can still correct the last entries.
* Leaving the `with` block closes the connection, so you can stop early with `break`. Without `with`, call `stream.close()`.
* `stream.collect()` returns the same result as `convert_with_timestamps()`. Call it instead of iterating, not after: once iteration has started it raises `RuntimeError`.
* With `AsyncFishAudio`, await both methods and iterate with `async with await client.tts.stream_with_timestamps(...) as stream:` and `async for event in stream:`.

`stream_websocket()` doesn't return timestamps; for timestamps over a WebSocket, use the [WebSocket endpoint](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech-live-with-timestamps.md) directly. To write captions from the segments, see [Generate speech with SRT/VTT captions](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/speech-with-captions.md).

#### Instant voice cloning (reference audio)

Instead of a saved `reference_id`, pass raw audio plus its transcript to clone a voice on the fly, with no training step. Best with a clean 10–30s sample.

```python
from fishaudio.types import ReferenceAudio

with open("sample.wav", "rb") as f:
    audio = client.tts.convert(
        text="Spoken in the reference voice.",
        references=[ReferenceAudio(audio=f.read(), text="Transcript of the sample.")],
    )
```

To reuse a voice across many requests, [clone it once](https://docs.fish.audio/features/voice-cloning.md) and pass the resulting `reference_id` instead.

#### Format & bitrate

Pick a format for your delivery channel, and tune bitrate to trade size against quality:

| Format | Notes |
| - | - |
| `mp3` (default) | good size/quality balance; set `mp3_bitrate` to `64`, `128`, or `192` |
| `wav` | uncompressed, highest quality; set `sample_rate` (e.g. `44100`) |
| `pcm` | raw samples, no container; for low-latency playback and telephony pipelines |
| `opus` | efficient for streaming; bitrate is automatic (`opus_bitrate=-1000`) |

```python
from fishaudio.types import TTSConfig

audio = client.tts.convert(
    text="Smaller file, lower bitrate.",
    config=TTSConfig(format="mp3", mp3_bitrate=64),
)
```

#### Latency & chunk length

`latency` trades stability for speed; `chunk_length` controls how much text the engine batches before it starts generating.

* `latency="balanced"` (default): lower time-to-first-audio (\~300ms). Good for interactive use.
* `latency="normal"`: most stable output, at slightly higher latency.
* `chunk_length` (`100`–`300`, default `200`): smaller chunks start audio sooner; larger chunks are more efficient for long text.

**Python**

```python
from fishaudio.types import TTSConfig

audio = client.tts.convert(
    text="Quick, responsive output.",
    config=TTSConfig(latency="balanced", chunk_length=150),
)
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{ "text": "Quick, responsive output.", "latency": "balanced", "chunk_length": 150 }' \
  --output out.mp3
```

#### Direct API (MessagePack)

`POST /v1/tts` also accepts a MessagePack body (`Content-Type: application/msgpack`), the path the [API reference](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) is built around. Use it to send binary reference audio in the request without base64 overhead, or when you don't want the SDK.

```python
import os
import httpx
import ormsgpack

payload = {"text": "Hello from the direct API.", "reference_id": "YOUR_VOICE_ID", "format": "mp3"}

resp = httpx.post(
    "https://api.fish.audio/v1/tts",
    content=ormsgpack.packb(payload),
    headers={
        "Authorization": f"Bearer {os.environ['FISH_API_KEY']}",
        "Content-Type": "application/msgpack",
        "model": "s2-pro",
    },
)
with open("out.mp3", "wb") as f:
    f.write(resp.content)
```

If the `model` header is omitted or set to an unrecognized value, the request falls back to `s2.1-pro`. JSON and MessagePack accept the same fields.

#### Advanced generation tuning

For finer control, `TTSConfig` exposes the model's sampling parameters. The defaults are well-tuned. Reach for these only when you need to dial in determinism or curb artifacts.

```python
from fishaudio.types import TTSConfig, Prosody

config = TTSConfig(
    prosody=Prosody(speed=1.1, volume=0),
    temperature=0.7,            # lower = more deterministic
    top_p=0.7,
    repetition_penalty=1.2,     # >1.0 curbs repeated sounds
    max_new_tokens=1024,        # cap audio length per chunk
    normalize=True,             # expand numbers/dates for natural reading
)

audio = client.tts.convert(text="Carefully tuned output.", config=config)
```

Define a `TTSConfig` once and pass it to many `convert()` calls. See the [full field list](https://docs.fish.audio/api-reference/sdk/python/types.md#ttsconfig-objects) for every parameter and default.

#### Language

`language` is an optional BCP-47 tag for the language of your text, such as `en`, `es-MX`, `zh-CN`, or `zh-TW`. It is case-insensitive, and `_` is read as `-`.

It is used only by text normalization (how numbers, dates, units, and symbols are spelled out before synthesis) and by word-timestamp alignment. It is not passed to the speech model and does not change the voice, accent, or audio quality. A wrong tag only changes how those tokens are spelled out.

The official SDKs don't expose `language` yet, so send it in the request body:

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --data '{ "text": "La entrada cuesta $300.", "language": "es-MX" }' \
  --output out.mp3
```

* **Default**: omit `language`, or send `"auto"` or an empty string, and the language is detected for each text chunk. This is the same behavior as before the field was added.
* **Regional conventions**: Spanish without a region follows Spain conventions, so `$300` becomes "trescientos dólares" and decimals use a comma. Send `es-MX` for Mexican readings ("pesos", "punto"). For Traditional Chinese, send `zh-TW`, which uses its own rules. Portuguese follows Brazilian conventions, with or without the `BR` region.
* **Tags without rules**: a tag with no dedicated normalization rules skips normalization instead of failing. See [Supported normalization languages](#supported-normalization-languages).
* **Mixed-language text**: leave `language` unset.
* **`normalize: false`**: `language` then only affects word timestamps.
* **Validation**: values longer than 35 characters, or containing anything other than letters, digits, `-`, and `_`, are rejected with HTTP 400.

The same field is accepted by `POST /v1/tts` (JSON and MessagePack), the with-timestamps HTTP and SSE routes, and the [WebSocket](https://docs.fish.audio/api-reference/endpoint/websocket/tts-live.md) start event as `request.language`. On WebSocket, it applies to the whole session.

#### Supported normalization languages

Text normalization has dedicated rules for the languages below. Tags match case-insensitively, and `_` is read as `-`.

| Language | `language` tags |
| - | - |
| English | `en`, `en-US`, `en-GB`, `en-AU`, `en-CA`, `en-IE`, `en-NZ` |
| Chinese (Simplified) | `zh`, `zh-CN`, `zh-SG`, `zh-Hans`, `zh-Hans-CN`, `zh-Hans-SG` |
| Chinese (Traditional) | `zh-TW`, `zh-Hant`, `zh-Hant-TW` |
| Japanese | `ja`, `ja-JP` |
| Korean | `ko`, `ko-KR` |
| Spanish (Spain) | `es`, `es-ES` |
| Spanish (Mexico) | `es-MX` |
| French | `fr`, `fr-FR`, `fr-CA`, `fr-BE`, `fr-CH` |
| German | `de`, `de-DE`, `de-AT`, `de-CH` |
| Italian | `it`, `it-IT`, `it-CH` |
| Portuguese (Brazil) | `pt`, `pt-BR` |
| Russian | `ru`, `ru-RU` |
| Arabic | `ar`, `ar-SA`, `ar-AE`, `ar-EG` |
| Turkish | `tr`, `tr-TR` |
| Tagalog (Filipino) | `tl`, `tl-PH`, `fil`, `fil-PH` |
| Swedish | `sv`, `sv-SE`, `sv-FI` |
| Malay | `ms`, `ms-MY` |

Each row has its own rules, so the tag you pick changes the readings. For example, with `es` or `es-ES`, `$300` is read as "trescientos dólares" and the `0.9` in `0.9%` as "cero coma nueve". With `es-MX`, they are read as "trescientos pesos" and "cero punto nueve". In the same way, `zh-TW` uses Traditional Chinese rules, not the Simplified Chinese ones.

* Any other tag skips normalization, with no error, and the text is still synthesized as written. Today that includes `zh-HK`, `yue`, `pt-PT`, `es-419`, `es-US`, and `id`.
* With `language` unset, the language of each chunk is auto-detected among the languages above. Chinese written mostly in Traditional characters uses the Traditional Chinese rules. Portuguese, Turkish, Tagalog, and Malay are detected only when the detection is confident, so set `language` for short texts in these languages. Malay is close to Indonesian, so many longer Malay sentences are missed as well, and a missed sentence can have its numbers read with another language's rules; for text entirely in Malay, set `language` to `ms` regardless of length. Chunks whose language can't be detected are synthesized without normalization.
* The list grows over time as normalization rules are added.

### Going further

- [Stream as it generates](https://docs.fish.audio/features/realtime-streaming.md) — Lowest latency for conversational and live apps.
- [Emotion & expression](https://docs.fish.audio/developer-guide/core-features/emotions.md) — Direct delivery with tags and prosody.
- [Full API parameters](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) — Every field, type, and default.
- [Python reference](https://docs.fish.audio/api-reference/sdk/python/resources.md) — `tts.convert` / `stream` / `stream_websocket`.

---

## Drama 3

> Source: https://docs.fish.audio/features/text-to-speech/drama-3

> Text-to-speech model you can direct

Drama 3 is our latest text-to-speech model built for voice direction and content creation. Alongside your script, you describe how each line should be performed, add sounds and pauses, and limit a delivery to specific words.

### What's new

* Direct a performance in plain language, including a language other than the script.
* Add a sound or a pause where it happens, or limit a delivery to specific words.
* Switch language for a phrase, or pin a pronunciation with phoneme tags.
* Keep your current `POST /v1/tts` request and set the model header to `drama-3`.

### Voice cast

Choosing a voice that fits the role is key to getting the best out of Drama 3. These public voices are used in the examples on this page:

| Name | Language | ID |
| - | - | - |
| [Adrian](https://fish.audio/app/text-to-speech/?modelId=bf322df2096a46f18c579d0baa36f41d) | EN-US, male | `bf322df2096a46f18c579d0baa36f41d` |
| [Delia](https://fish.audio/app/text-to-speech/?modelId=c70cfb98867a4bfb9ae20d2401257b92) | EN-US, female | `c70cfb98867a4bfb9ae20d2401257b92` |
| [Sheila](https://fish.audio/app/text-to-speech/?modelId=f3a2b90078d54a65af4b95f63bc7798e) | EN-US, female | `f3a2b90078d54a65af4b95f63bc7798e` |

### How to use

To use Drama 3, set the `model` header to `drama-3` on your existing `POST /v1/tts` request.

> [!WARNING]
>
> If the `model` header is missing or misspelled, the request doesn't fail: it
> falls back to `s2.1-pro`.

### Pricing

Drama 3 is billed by the size of your input text, at \$50.00 / M UTF-8 bytes. Through November 30, 2026 (until December 1, 00:00 PT / 08:00 UTC), the launch promotion price is \$10.00 / M UTF-8 bytes, 80% off. See [Pricing & Rate Limits](https://docs.fish.audio/developer-guide/models-pricing/pricing-and-rate-limits.md).

### Direct the performance

Directions are plain text in your script, and you can mix them freely in the same line. They work the same way in API requests and in the web app.

#### Describe the delivery in your own words

Put a direction in square brackets before the words it applies to. Write it the way you'd brief a voice actor: emotion, intent, pacing, or who the character is talking to.

Sheila

\[barely holding it together, forcing a smile] I'm fine. Really. Go on without me.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-01.mp3" preload="metadata" />

#### Add sounds and pauses

Put a sound or pause in brackets exactly where it should happen, such as a sigh, a laugh, a breath, or a short pause.

Sheila

I'm fine. \[shaky breath] Really. \[small laugh] Go on without me.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-02.mp3" preload="metadata" />

#### Write directions in any language

Directions can be in English or your own language, and they don't have to match the language of the script.

Sheila

\[像是在强忍着眼泪，却努力笑着] I'm fine. Really. Go on without me.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-03.mp3" preload="metadata" />

#### Change only specific words

Wrap words in a paired tag, such as `<whisper>…</whisper>`, to change the delivery of those words only. Supported tags: `<whisper>`, `<emphasis>`, `<soft>`, `<fast>`, `<slow>`, `<stress>`, `<forceful>`.

Sheila

I'm fine. Really. \<whisper>Go on without me.\</whisper>

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-04.mp3" preload="metadata" />

#### Switch language mid-line (Experimental)

Wrap a phrase in a language tag to switch language for those words only. This is useful for a tutor, a conversation, or any line that mixes two languages.

Examples:

Sheila

She looked at the menu and said \<french>Je voudrais une table pour deux, s'il vous plaît.\</french> The waiter smiled.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-french.mp3" preload="metadata" />

Delia

Welcome to Madrid. \<spanish>Bienvenidos a nuestra casa.\</spanish> Make yourself at home.

<audio src="https://docs.fish.audio/snippets/drama-3/delia-spanish.mp3" preload="metadata" />

Adrian

In Berlin they greet you with \<german>Guten Morgen, wie geht's?\</german> and they actually mean it.

<audio src="https://docs.fish.audio/snippets/drama-3/adrian-german.mp3" preload="metadata" />

Adrian

He bowed and said \<japanese>ありがとうございました\</japanese> before he left.

<audio src="https://docs.fish.audio/snippets/drama-3/adrian-japanese.mp3" preload="metadata" />

Delia

My grandmother always told me \<chinese>慢慢来\</chinese>, which means take your time.

<audio src="https://docs.fish.audio/snippets/drama-3/delia-chinese.mp3" preload="metadata" />

Sheila

The song starts with \<korean>안녕하세요\</korean> and then the beat drops.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-korean.mp3" preload="metadata" />

Sheila

\<italian>Che bella giornata!\</italian> That's what my neighbor yells every morning.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-italian.mp3" preload="metadata" />

* Use a voice cloned from a speaker fluent in both languages.
* Wrap only the words that change language.
* Try the pair you need. Accuracy varies by language and voice.

> [!WARNING]
>
> Language tags are experimental. They are not guaranteed for every language or voice, and the model may switch language on its own when the text is already multilingual.

### Pronunciation

Drama 3 works with the phoneme tags already supported on other models. To pin down how a name or term is pronounced, wrap its phonemes in `<|phoneme_start|>` and `<|phoneme_end|>`. In English (CMU Arpabet), the digit on a vowel is its stress: `1` is primary and `0` is unstressed. These two takes are the same word and the same voice, with the stress on a different syllable.

Sheila, stress on the first syllable

I am an \<|phoneme\_start|>EH1 N JH AH0 N IH0 R\<|phoneme\_end|>.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-phoneme-first.mp3" preload="metadata" />

Sheila, stress on the last syllable

I am an \<|phoneme\_start|>EH0 N JH AH0 N IH1 R\<|phoneme\_end|>.

<audio src="https://docs.fish.audio/snippets/drama-3/sheila-phoneme-last.mp3" preload="metadata" />

The symbol set depends on the language:

| Language | Phonemes |
| - | - |
| [English](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/english.md) | CMU Arpabet |
| [Chinese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/chinese.md) | pinyin |
| [Japanese](https://docs.fish.audio/developer-guide/core-features/fine-grained-control/japanese.md) | romaji |

### Multi-speaker dialogue

Drama 3 works with multi-speaker dialogue the same way current models do. Generate a whole scene in one request: pass one voice ID per speaker as an array in `reference_id`, and start each turn with a speaker tag. `<|speaker:0|>` uses the first voice, `<|speaker:1|>` the second, and so on. Directions and paired tags from this page work inside each turn. See `reference_id` in the [Text to Speech API](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md).

This scene uses three public voices: [Delia](https://fish.audio/app/text-to-speech/?modelId=c70cfb98867a4bfb9ae20d2401257b92) narrates, [Adrian](https://fish.audio/app/text-to-speech/?modelId=bf322df2096a46f18c579d0baa36f41d) is the captain, and [Sheila](https://fish.audio/app/text-to-speech/?modelId=f3a2b90078d54a65af4b95f63bc7798e) is the engineer.

```text
Narrator: [calm, measured storyteller voice] The ship had been silent for three days.
Captain: [low, gravelly, tired but in control] Status report.
Engineer: [fast, nervous, stumbling over words] Uh, sir, so, the thing is, the reactor is, it is not, it is not great.
Captain: [slow, dangerously quiet] Define "not great."
Engineer: [voice breaking, close to panic] It is going to <emphasis>blow</emphasis>.
```

The names in the script above are for reading. The request sends the same lines as one `text` string, with a speaker tag instead of a name: `<|speaker:0|>` is the narrator, `<|speaker:1|>` is the captain, and `<|speaker:2|>` is the engineer.

```bash
curl --fail --show-error --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: drama-3" \
  --data '{
    "text": "<|speaker:0|>[calm, measured storyteller voice] The ship had been silent for three days.<|speaker:1|>[low, gravelly, tired but in control] Status report.<|speaker:2|>[fast, nervous, stumbling over words] Uh, sir, so, the thing is, the reactor is, it is not, it is not great.<|speaker:1|>[slow, dangerously quiet] Define \"not great.\"<|speaker:2|>[voice breaking, close to panic] It is going to <emphasis>blow</emphasis>.",
    "reference_id": ["c70cfb98867a4bfb9ae20d2401257b92", "bf322df2096a46f18c579d0baa36f41d", "f3a2b90078d54a65af4b95f63bc7798e"],
    "format": "mp3"
  }' \
  --output dialogue.mp3
```

Delia, Adrian, Sheila

<audio src="https://docs.fish.audio/snippets/drama-3/ship.mp3" preload="metadata" />

### Edit a recording

To change a few words in a take you already have, without re-recording it, use [Audio Infill](https://docs.fish.audio/features/text-to-speech/audio-infill.md). Send the take, the full revised transcript, and the span to replace to `POST /v1/audio/infill`. Drama 3 regenerates only that span in the speaker's voice and returns the whole take.

### Support

Need help? Check out these resources:

* [API Reference](https://docs.fish.audio/api-reference/introduction.md) - Complete API documentation
* [Create a Voice Clone](https://docs.fish.audio/api-reference/endpoint/model/create-model.md) - Create a voice clone model
* [Generate Speech](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) - Generate realistic speech
* [Real-time Streaming](https://docs.fish.audio/features/realtime-streaming.md) - WebSocket for real-time streaming
* [Discord Community](https://discord.com/invite/dF9Db2Tt3Y) - Get help from the community
* [Support Email](mailto:support@fish.audio) - Contact our support team

---

## Audio Infill

> Source: https://docs.fish.audio/features/text-to-speech/audio-infill

> Apply a script change to an existing recording with drama-3: regenerate only the changed span in the speaker's voice and get the whole take back

Audio infill applies a script change to a recording you already have, without re-recording it. Send the take, the full revised transcript, and the span to replace. Drama 3 regenerates only that span, in the speaker's voice taken from the audio around it, and returns the whole take.

- [API reference](https://docs.fish.audio/api-reference/endpoint/openapi-v1/audio-infill.md) — Every field, rule, and error for `POST /v1/audio/infill`.
- [Drama 3](https://docs.fish.audio/features/text-to-speech/drama-3.md) — The model that regenerates the span.

### Before you start

* An API key in the `FISH_API_KEY` environment variable. See [Get Your API Key](https://docs.fish.audio/developer-guide/getting-started/api-key.md).
* The take, as an audio file.
* The full transcript of the take, with the change already applied.
* Where the words to replace start and end in the take, in seconds or in frames. The endpoint doesn't search for the words, so you supply the positions, for example from the word timestamps of [Speech to Text](https://docs.fish.audio/features/speech-to-text.md#read-the-timestamps).

Every request needs the `model: drama-3` header. Only `drama-3` serves this endpoint.

### Edit a take

Say the script changes "chamber A" to "chamber B", and in `take.wav` the words to replace run from 2.1 s to 2.9 s. Send the take, the whole revised line as `transcript`, and the start and end of the span:

```bash
curl --fail --show-error --request POST https://api.fish.audio/v1/audio/infill \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "model: drama-3" \
  --form "audio=@take.wav" \
  --form-string "transcript=Next, load the wafer into chamber B and run the standard CVD recipe." \
  --form "prefix_seconds=2.1" \
  --form "suffix_seconds=2.9" \
  --form "format=mp3" \
  --output edited.mp3
```

* `transcript` is the full text of the result, not only the new words. It is sent to the model as written, without text normalization.
* `--form-string` sends `transcript` as plain text: curl reads a `--form` value that starts with `<` or `@` as a file.
* Positions are absolute, counted from the start of the take.

#### Give positions in frames

Positions can also be frames, at 44100 / 2048 (about 21.53) frames per second. Seconds are rounded to the nearest frame, `frames = round(seconds × 44100 / 2048)`, so 2.1 s is frame 45 and 2.9 s is frame 62. This request makes the same edit:

```bash
curl --fail --show-error --request POST https://api.fish.audio/v1/audio/infill \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "model: drama-3" \
  --form "audio=@take.wav" \
  --form-string "transcript=Next, load the wafer into chamber B and run the standard CVD recipe." \
  --form "prefix_frames=45" \
  --form "suffix_frames=62" \
  --form "format=mp3" \
  --output edited.mp3
```

Give each side in frames or in seconds, not both.

#### Choose the span

* To insert new speech without replacing any, give the same position for the start and the end.
* To change the first or the last words of a take, start the span at 0 or end it at the end of the take. Replacing the whole take returns 400: with no original audio left, there is no voice to continue.
* For the best results, keep at least 0.75 s of the original on each side of the span and replace at least 0.2 s.

### Join two clips

When the speech before and after the new words is in two separate files, send them as `prefix_audio` and `suffix_audio`, with no positions. Drama 3 generates the speech between them. Here `first.wav` says "Close the chamber door." and `second.wav` says "Then start the recipe.", and `transcript` covers both clips and the new sentence between them:

```bash
curl --fail --show-error --request POST https://api.fish.audio/v1/audio/infill \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "model: drama-3" \
  --form "prefix_audio=@first.wav" \
  --form "suffix_audio=@second.wav" \
  --form-string "transcript=Close the chamber door. Wait for the pressure to stabilize. Then start the recipe." \
  --form "format=mp3" \
  --output joined.mp3
```

* Send `prefix_audio` alone to continue a clip.
* `suffix_audio` without `prefix_audio` returns 400.
* Don't combine `prefix_audio` or `suffix_audio` with `audio`.

### What you get back

The response is the whole take as one audio file in `format` (`mp3` by default). The output fields `format`, `sample_rate`, `mp3_bitrate`, and `opus_bitrate` work as on [`/v1/tts`](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech).

The kept parts are re-synthesized together with the new span rather than copied byte for byte, so on a human recording they also pass through the model's audio codec.

To find where the new span is in the result, send `Accept: text/event-stream`. The stream reports the span's start and end in seconds. See [Stream events](https://docs.fish.audio/api-reference/endpoint/openapi-v1/audio-infill.md#stream-events).

### Current limitations

* **Length of the new span:** the model decides how long the regenerated span is, up to 1024 frames (about 47 s). There is no way to request an exact length yet, so the span can come out shorter or longer than the speech it replaces. If your audio has to stay in sync with picture, such as video or lip-sync, check the length of the result.
* **Positions only:** the endpoint does not find and replace words by text. You supply where the span starts and ends.

### Support

Need help? Check out these resources:

* [API Reference](https://docs.fish.audio/api-reference/introduction.md) - Complete API documentation
* [Create a Voice Clone](https://docs.fish.audio/api-reference/endpoint/model/create-model.md) - Create a voice clone model
* [Generate Speech](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech.md) - Generate realistic speech
* [Real-time Streaming](https://docs.fish.audio/features/realtime-streaming.md) - WebSocket for real-time streaming
* [Discord Community](https://discord.com/invite/dF9Db2Tt3Y) - Get help from the community
* [Support Email](mailto:support@fish.audio) - Contact our support team

---

## Realtime Streaming

> Source: https://docs.fish.audio/features/realtime-streaming

> Stream audio as it generates for the lowest latency

Start playing audio before the whole clip is ready. Fish Audio streams speech in chunks, so your users hear the first words in a fraction of a second, essential for voice agents and live narration. Two modes: **HTTP streaming** for text you already have, and **WebSocket** for text that arrives incrementally (like LLM tokens).

> [!TIP]
>
> This page covers text to speech. To transcribe live audio, see [Realtime
> Speech to Text](https://docs.fish.audio/features/speech-to-text/realtime.md).

- [API reference](https://docs.fish.audio/api-reference/endpoint/websocket/tts-live.md) — The live TTS WebSocket protocol.
- [Cookbooks](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/realtime-llm-to-speech.md) — LLM-to-speech and voice agents.
- [Best practices](https://docs.fish.audio/developer-guide/best-practices/real-time-streaming.md) — Tuning latency for production.

### When to use it

- Voice agents — Conversational AI where time-to-first-audio matters.
- LLM to speech — Speak tokens as your model produces them.
- Live narration — Long-form content that should start playing immediately.
- Interactive apps — Anywhere a few hundred milliseconds of latency is noticeable.

### Stream text you already have

When you have the full string, stream the audio chunks as they generate and write or play them immediately.

Install the Python SDK first: `pip install fish-audio-sdk`.

**Python**

```python
from fishaudio import FishAudio

client = FishAudio()  # reads FISH_API_KEY

with open("out.mp3", "wb") as f:
    for chunk in client.tts.stream(text="Streaming keeps latency low."):
        f.write(chunk)  # or send to a speaker / socket as it arrives

# Or collect the whole stream into one bytes object:
audio = client.tts.stream(text="Streaming keeps latency low.").collect()
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2-pro" \
  --no-buffer \
  --data '{ "text": "Streaming keeps latency low.", "format": "mp3" }' \
  --output out.mp3
```

**JavaScript**

```javascript
import { FishAudioClient } from "fish-audio";
import { createWriteStream } from "fs";

const client = new FishAudioClient({ apiKey: process.env.FISH_API_KEY });

// convert() returns a ReadableStream<Uint8Array>. Write each chunk the
// moment it arrives instead of waiting for the whole clip.
const stream = await client.textToSpeech.convert(
  { text: "Streaming keeps latency low.", format: "mp3" },
  "s2-pro"
);

const file = createWriteStream("out.mp3");
for await (const chunk of stream) {
  file.write(Buffer.from(chunk)); // or forward to a speaker / socket as it arrives
}
file.end();
```

`--no-buffer` tells curl to write each chunk as it arrives instead of waiting for the full response.

### Stream from an LLM

When text arrives token by token, feed a generator to `stream_websocket`. It opens a WebSocket, sends text as you produce it, and yields audio chunks back, so speech keeps pace with your model.

**Python**

```python
from fishaudio import FishAudio
from fishaudio.utils import play

client = FishAudio()

def llm_tokens():
    # Replace with your real streaming LLM call
    for token in ["The ", "first ", "move ", "sets ", "everything ", "in ", "motion."]:
        yield token

for chunk in client.tts.stream_websocket(llm_tokens(), reference_id="YOUR_VOICE_ID"):
    play(chunk)  # play each chunk the moment it arrives
```

**API (WebSocket)**

```bash
# Token-level streaming uses the WebSocket endpoint, not curl.
# The Python SDK's stream_websocket() handles the protocol for you.
# To build it directly, see the WebSocket reference:
#   /api-reference/endpoint/websocket/tts-live
```

### Implementation details

#### Which mode to use

* **HTTP streaming (`tts.stream`)**: you have the full text up front and want low time-to-first-audio. Simplest option.
* **WebSocket (`tts.stream_websocket`)**: text is still being produced (LLM output, live captions). Lets you start speaking before the sentence is finished.

#### Lower the latency further

* Use a streaming-friendly format like `mp3` or `pcm`.
* Keep the connection warm for back-to-back generations.
* Pair with a cloned voice via `reference_id` (see [Voice Cloning](https://docs.fish.audio/features/voice-cloning.md)).

### Control where audio generates

The WebSocket buffers incoming text and generates audio once it has enough context for natural-sounding speech, so you don't need to batch tokens yourself. When you *do* want a clean break (end of a sentence, a deliberate pause, or the end of a turn), yield a `FlushEvent` to force generation immediately. Wrap text in a `TextEvent` if you prefer explicit events over bare strings.

```python
from fishaudio import FishAudio
from fishaudio.types import TextEvent, FlushEvent

client = FishAudio()

def script():
    yield TextEvent(text="First sentence. ")
    yield "Second sentence. "
    yield FlushEvent()        # generate everything buffered so far, now
    yield "Third sentence."

for chunk in client.tts.stream_websocket(script(), reference_id="YOUR_VOICE_ID"):
    ...  # play or forward each chunk
```

### Tune latency vs. quality

Both streaming paths take a `latency` mode:

* `latency="balanced"` (default): lowest time-to-first-audio. Use it for voice agents and live LLM output.
* `latency="normal"`: slightly higher latency, best audio quality. Use it for narration where you can afford a beat.

```python
for chunk in client.tts.stream_websocket(llm_tokens(), latency="balanced"):
    ...
```

For finer control, pass a `TTSConfig` with chunk tuning. Smaller chunks emit audio sooner (lower latency); larger chunks give the model more context (smoother prosody):

```python
from fishaudio.types import TTSConfig

config = TTSConfig(
    latency="balanced",
    chunk_length=200,       # target tokens per generated chunk
    min_chunk_length=100,   # don't emit a chunk shorter than this
)

for chunk in client.tts.stream(text="...", config=config):
    ...
```

### Stream asynchronously

For asyncio apps, `AsyncFishAudio` exposes the same streaming methods. `stream_websocket` accepts an async generator, so you can pipe an async LLM client straight into speech.

```python
import asyncio
from fishaudio import AsyncFishAudio

async def main():
    client = AsyncFishAudio()

    async def llm_tokens():
        async for token in your_async_llm():
            yield token

    # stream_websocket is an async generator: iterate it, don't await the call
    async for chunk in client.tts.stream_websocket(
        llm_tokens(), reference_id="YOUR_VOICE_ID", latency="balanced"
    ):
        ...  # play or forward each chunk

asyncio.run(main())
```

### Direct API (no SDK)

Token-level streaming runs over the WebSocket endpoint. The SDK's `stream_websocket()` handles framing for you. To speak the protocol directly, send MessagePack frames over the socket; the same `application/msgpack` payload format also works for one-shot HTTP streaming, which is faster to serialize than JSON for large reference audio:

```python
import os
import httpx
import ormsgpack

payload = {"text": "Streaming keeps latency low.", "format": "mp3", "latency": "balanced"}

with httpx.stream(
    "POST",
    "https://api.fish.audio/v1/tts",
    headers={
        "Authorization": f"Bearer {os.environ['FISH_API_KEY']}",
        "Content-Type": "application/msgpack",
        "model": "s2-pro",
    },
    content=ormsgpack.packb(payload),
) as r:
    for chunk in r.iter_bytes():
        ...  # write each chunk as it arrives
```

For the full WebSocket frame sequence, see the [live TTS protocol reference](https://docs.fish.audio/api-reference/endpoint/websocket/tts-live.md).

### Going further

- [Text to Speech](https://docs.fish.audio/features/text-to-speech.md) — Voices, formats, and prosody for every generation.
- [WebSocket reference](https://docs.fish.audio/api-reference/endpoint/websocket/tts-live.md) — The live TTS protocol, message by message.
- [Streaming best practices](https://docs.fish.audio/developer-guide/best-practices/real-time-streaming.md) — Tuning latency for production voice apps.
- [Python reference](https://docs.fish.audio/api-reference/sdk/python/resources.md) — `tts.stream` and `tts.stream_websocket`.

---

## Real-time Voice Streaming

> Source: https://docs.fish.audio/developer-guide/best-practices/real-time-streaming

> Stream voice generation in real-time for interactive applications

### Overview

Real-time streaming lets you generate speech as you type or speak, perfect for chatbots, virtual assistants, and live applications.

### When to Use Streaming

**Perfect for:**

* Live chat applications
* Virtual assistants
* Interactive storytelling
* Real-time translations
* Gaming dialogue

**Not ideal for:**

* Pre-recorded content
* Batch processing

### Getting Started

#### Web Playground

Try real-time streaming instantly:

1. Visit [fish.audio](https://fish.audio)
2. Enable "Streaming Mode"
3. Start typing and hear voice generation in real-time

#### Using the SDK

Stream text as it's being written:

Install the Python SDK first: `pip install fish-audio-sdk`.

> [tab] Python
>
> ```python
> from fishaudio import FishAudio
>
> # Initialize client
> client = FishAudio(api_key="your_api_key")
>
> # Stream text word by word
> def stream_text():
>     text = "Hello, this is being generated in real time"
>     for word in text.split():
>         yield word + " "
>
> # Generate speech as text streams
> audio_stream = client.tts.stream_websocket(
>     stream_text(),
>     reference_id="your_voice_model_id",
>     temperature=0.7,  # Controls variation
>     top_p=0.7,  # Controls diversity
>     latency="balanced"
> )
>
> with open("output.mp3", "wb") as f:
>     for audio_chunk in audio_stream:
>         f.write(audio_chunk)
> ```

> [tab] JavaScript
>
> ```javascript
> import { FishAudioClient, RealtimeEvents } from "fish-audio";
> import { writeFile } from "fs/promises";
> import path from "path";
>
> const apiKey = "your_api_key";
> const referenceId = "your_voice_model_id";
>
> async function* makeTextStream() {
>   const chunks = [
>     "Hello from Fish Audio! ",
>     "This is a realtime text-to-speech test. ",
>     "We are streaming multiple chunks over WebSocket.",
>   ];
>   for (const chunk of chunks) {
>     yield chunk;
>     await new Promise((r) => setTimeout(r, 200));
>   }
> }
>
> async function main() {
>   const client = new FishAudioClient({ apiKey });
>
>   // For realtime, set text to "" and stream content via makeTextStream
>   const request = {
>     text: "",
>     reference_id: referenceId,
>   };
>
>   const connection = await client.textToSpeech.convertRealtime(
>     request,
>     makeTextStream()
>   );
>
>   // Collect audio and write to a file when the stream ends
>   const chunks = [];
>   connection.on(RealtimeEvents.OPEN, () => console.log("WebSocket opened"));
>   connection.on(RealtimeEvents.AUDIO_CHUNK, (audio) => {
>     if (audio instanceof Uint8Array || Buffer.isBuffer(audio)) {
>       chunks.push(Buffer.from(audio));
>     }
>   });
>   connection.on(RealtimeEvents.ERROR, (err) =>
>     console.error("WebSocket error:", err)
>   );
>   connection.on(RealtimeEvents.CLOSE, async () => {
>     const outPath = path.resolve(process.cwd(), "out.mp3");
>     await writeFile(outPath, Buffer.concat(chunks));
>     console.log("Saved to", outPath);
>   });
> }
>
> main().catch((err) => {
>   console.error(err);
>   process.exit(1);
> });
> ```

### Configuration Options

#### Speed vs Quality

**Latency Modes:**

* **Normal:** Best quality, \~500ms latency
* **Balanced:** Good quality, \~300ms latency

> [tab] Python
>
> ```python
> # Use latency parameter with stream_websocket
> audio_stream = client.tts.stream_websocket(
>     text_chunks(),
>     reference_id="model_id",
>     latency="balanced"  # For faster response
> )
> ```

> [tab] JavaScript
>
> ```javascript
> const request = {
>   text: "",
>   reference_id: "model_id",
>   latency: "balanced", // For faster response
> };
> ```

#### Voice Control

**Temperature** (0.1 - 1.0):

* Lower: More consistent, predictable
* Higher: More varied, expressive

**Top-p** (0.1 - 1.0):

* Lower: More focused
* Higher: More diverse

### Real-time Applications

#### Chatbot Integration

Stream responses as they're generated:

> [tab] Python
>
> ```python
> def chatbot_response(user_input):
>     # Get AI response (streaming)
>     ai_text = get_ai_response(user_input)
>
>     # Convert to speech in real-time
>     audio_stream = client.tts.stream_websocket(ai_text)
>     for audio_chunk in audio_stream:
>         play_audio(audio_chunk)
> ```

> [tab] JavaScript
>
> ```javascript
> async function chatbotResponse(userInput) {
>   // Get AI response (streaming)
>   const aiTextStream = getAiResponse(userInput); // async iterable of strings
>
>   // Convert to speech in real-time
>   for await (const textChunk of aiTextStream) {
>     for await (const audioChunk of ttsStream(textChunk)) {
>       playAudio(audioChunk);
>     }
>   }
> }
> ```

#### Live Translation

Translate and speak simultaneously:

> [tab] Python
>
> ```python
> def live_translate(source_audio):
>     # Transcribe source audio
>     text = transcribe(source_audio)
>
>     # Translate text
>     translated = translate(text, target_language)
>
>     # Stream translated speech
>     for chunk in stream_text(translated):
>         generate_speech(chunk)
> ```

> [tab] JavaScript
>
> ```javascript
> async function liveTranslate(sourceAudio) {
>   // Transcribe source audio
>   const text = await transcribe(sourceAudio);
>
>   // Translate text
>   const translated = await translate(text, targetLanguage);
>
>   // Stream translated speech
>   for await (const chunk of streamText(translated)) {
>     generateSpeech(chunk);
>   }
> }
> ```

### Best Practices

#### Text Buffering

**Do:**

* Send complete words with spaces
* Use punctuation for natural pauses
* Buffer 5-10 words for smoothness

**Don't:**

* Send individual characters
* Forget spaces between words
* Send huge chunks at once

#### Connection Management

1. **Keep connections alive** for multiple generations
2. **Handle disconnections** gracefully
3. **Implement retry logic** for reliability

#### Audio Playback

For smooth playback:

* Buffer 2-3 audio chunks
* Use cross-fading between chunks
* Handle network delays gracefully

### Common Use Cases

#### Interactive Story

> [tab] Python
>
> ```python
> def interactive_story():
>     story_parts = [
>         "Once upon a time,",
>         "in a land far away,",
>         "there lived a brave knight..."
>     ]
>
>     for part in story_parts:
>         # Generate and play each part
>         stream_speech(part)
>         # Wait for user input
>         user_choice = get_user_input()
>         # Continue based on choice
> ```

> [tab] JavaScript
>
> ```javascript
> function interactiveStory() {
>   const storyParts = [
>     "Once upon a time,",
>     "in a land far away,",
>     "there lived a brave knight...",
>   ];
>
>   for (const part of storyParts) {
>     // Generate and play each part
>     streamSpeech(part);
>     // Wait for user input
>     const userChoice = getUserInput();
>     // Continue based on choice
>   }
> }
> ```

#### Virtual Assistant

> [tab] Python
>
> ```python
> def virtual_assistant():
>     while True:
>         # Listen for wake word
>         if detect_wake_word():
>             # Start streaming response
>             response = process_command()
>             stream_speech(response)
> ```

> [tab] JavaScript
>
> ```javascript
> async function virtualAssistant() {
>   while (true) {
>     // Listen for wake word
>     if (detectWakeWord()) {
>       // Start streaming response
>       const response = processCommand();
>       streamSpeech(response);
>     }
>   }
> }
> ```

#### Live Commentary

> [tab] Python
>
> ```python
> def live_commentary(event_stream):
>     for event in event_stream:
>         # Generate commentary
>         commentary = generate_commentary(event)
>         # Stream immediately
>         stream_speech(commentary)
> ```

> [tab] JavaScript
>
> ```javascript
> async function liveCommentary(eventStream) {
>   for await (const event of eventStream) {
>     // Generate commentary
>     const commentary = generateCommentary(event);
>     // Stream immediately
>     streamSpeech(commentary);
>   }
> }
> ```

### Troubleshooting

#### Audio Gaps

**Problem:** Gaps between audio chunks\

**Solution:**

* Increase buffer size
* Use balanced latency mode
* Check network connection

#### Delayed Response

**Problem:** Long wait before audio starts\

**Solution:**

* Use balanced latency mode
* Send initial text immediately
* Reduce chunk size

#### Choppy Playback

**Problem:** Audio cuts in and out\

**Solution:**

* Buffer more chunks before playing
* Check network stability
* Use consistent chunk sizes

### Advanced Features

#### Dynamic Voice Switching

Change voices mid-stream:

> [tab] Python
>
> ```python
> # Start with one voice
> def text1():
>     yield "Hello from voice one."
>
> audio1 = client.tts.stream_websocket(text1(), reference_id="voice1")
> for chunk in audio1:
>     play_audio(chunk)
>
> # Switch to another
> def text2():
>     yield "And now voice two!"
>
> audio2 = client.tts.stream_websocket(text2(), reference_id="voice2")
> for chunk in audio2:
>     play_audio(chunk)
> ```

> [tab] JavaScript
>
> ```javascript
> // Start with one voice
> const request1 = { reference_id: "voice1" };
> streamSpeech("Hello from voice one.", request1);
>
> // Switch to another
> const request2 = { reference_id: "voice2" };
> streamSpeech("And now voice two!", request2);
> ```

#### Emotion Injection

Add emotions dynamically:

> [tab] Python
>
> ```python
> def emotional_speech(text, emotion):
>     emotional_text = f"({emotion}) {text}"
>     stream_speech(emotional_text)
> ```

> [tab] JavaScript
>
> ```javascript
> function emotionalSpeech(text, emotion) {
>   const emotionalText = `(${emotion}) ${text}`;
>   streamSpeech(emotionalText);
> }
> ```

#### Speed Control

Adjust speaking speed:

> [tab] Python
>
> ```python
> from fishaudio.types import Prosody
>
> # Use speed and volume with stream_websocket
> audio_stream = client.tts.stream_websocket(
>     text_chunks(),
>     speed=1.5  # 1.5x speed
> )
> # Note: For full prosody control including volume, use TTSConfig
> ```

> [tab] JavaScript
>
> ```javascript
> const request = {
>   text: "",
>   prosody: {
>     speed: 1.5, // 1.5x speed
>     volume: 0,  // Normal volume
>   },
> };
> ```

### Performance Tips

1. **Pre-load voices** for instant start
2. **Use connection pooling** for multiple streams
3. **Monitor latency** and adjust settings
4. **Cache common phrases** for instant playback

### Get Support

Need help with streaming?

* **Discord Community:** [Join our Discord](https://discord.gg/fish-audio)
* **Email Support:** [support@fish.audio](mailto:support@fish.audio)
* **Status Page:** [status.fish.audio](https://status.fish.audio)

---

