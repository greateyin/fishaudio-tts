## Stream TTS to a file

> Source: https://docs.fish.audio/developer-guide/sdk-guide/cookbook/streaming-to-file

> Generate long audio and write it to disk chunk-by-chunk, without buffering it all in memory

### Prerequisites

> [accordion] Create a Fish Audio account
>
> Sign up for a free Fish Audio account to get started with our API.
>
> 1. [Sign up on fish.audio](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=sign-up)
> 2. Fill in your details to cre account, complete steps to verify your account.
> 3. Log in to your account and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=developer-dashboard)

> [accordion] Get your API key
>
> Once you have an account, you'll need an API key to authenticate your requests.
>
> 1. Log in and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=get-api-key)
>
> 2. Click "Get your API key": the key is created in one click and shown only once
>
> 3. Copy your key and store it securely
>
> > [!WARNING]
> >
> > Keep your API key secret! Never commit it to version control or share it publicly.

### Recipe

For long text, use [`stream()`](https://docs.fish.audio/api-reference/sdk/python/resources#stream) and write each chunk as it arrives instead of holding the whole file in memory.

Install the Python SDK first: `pip install fish-audio-sdk`.

**Synchronous**

```python
from fishaudio import FishAudio

client = FishAudio()

with open("output.mp3", "wb") as f:
    for chunk in client.tts.stream(text="A very long passage of text...", model="s2.1-pro-free"):
        f.write(chunk)
```

**Asynchronous**

```python
import asyncio
from fishaudio import AsyncFishAudio

async def main():
    async with AsyncFishAudio() as client:
        audio_stream = await client.tts.stream(text="A very long passage of text...", model="s2.1-pro-free")
        with open("output.mp3", "wb") as f:
            async for chunk in audio_stream:
                f.write(chunk)

asyncio.run(main())
```

**JavaScript**

```javascript
import { FishAudioClient } from "fish-audio";
import { createWriteStream } from "fs";

const client = new FishAudioClient({ apiKey: process.env.FISH_API_KEY });

// convert() returns a ReadableStream<Uint8Array>. Iterate it and write each
// chunk as it arrives, so you never hold the whole file in memory.
const stream = await client.textToSpeech.convert(
  { text: "A very long passage of text...", format: "mp3" },
  "s2.1-pro-free"
);

const file = createWriteStream("output.mp3");
for await (const chunk of stream) {
  file.write(Buffer.from(chunk));
}
file.end();
```

### Collect instead of iterate

If you just want the full bytes, call `.collect()`:

```python
audio = client.tts.stream(text="Hello!", model="s2.1-pro-free").collect()  # -> bytes
```

> [!TIP]
>
> `convert()` already returns the complete audio as `bytes`. Reach for
> `stream()` when you want to start writing/forwarding bytes before generation
> finishes, or to avoid buffering large files.

### Related

* [Text-to-Speech guide](https://docs.fish.audio/features/text-to-speech.md)
* [Realtime: LLM tokens → speech](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/realtime-llm-to-speech.md)

---

## Telephony-grade audio (8 kHz) for IVR and phone

> Source: https://docs.fish.audio/developer-guide/sdk-guide/cookbook/telephony-8khz-audio

> Generate 8 kHz mono WAV/PCM that matches the narrowband sample rate phone networks expIVR and call-center playback

### Prerequisites

> [accordion] Create a Fish Audio account
>
> Sign up for a free Fish Audio account to get started with our API.
>
> 1. [Sign up on fish.audio](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=sign-up)
> 2. Fill in your details to create an account, complete steps to verify your account.
> 3. Log in to your account and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=developer-dashboard)

> [accordion] Get your API key
>
> Once you have an account, you'll need an API key to authenticate your requests.
>
> 1. Log in and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=get-api-key)
>
> 2. Click "Get your API key": the key is created in one click and shown only once
>
> 3. Copy your key and store it securely
>
> > [!WARNING]
> >
> > Keep your API key secret! Never commit it to version control or share it publicly.

### Recipe

Phone networks carry narrowband audio at 8 kHz. Generating at a higher rate just forces the carrier to downsample on the way through, wasting bandwidth and often softening the result. Synthesize at 8 kHz directly and the bytes are ready to hand to your IVR or SIP stack.

Set the sample rate on [`TTSConfig`](https://docs.fish.audio/api-reference/sdk/python/types#ttsconfig-objects) (it is not a top-level argument) and write the WAV to disk.

Install the Python SDK first: `pip install fish-audio-sdk`.

**Synchronous**

```python
from fishaudio import FishAudio
from fishaudio.types import TTSConfig
from fishaudio.utils import save

client = FishAudio()

audio = client.tts.convert(
    text="Thank you for calling. Press one to speak with an agent.",
    config=TTSConfig(format="wav", sample_rate=8000),
    model="s2.1-pro-free",
)

save(audio, "out.wav")
```

**Asynchronous**

```python
import asyncio
from fishaudio import AsyncFishAudio
from fishaudio.types import TTSConfig
from fishaudio.utils import save

async def main():
    async with AsyncFishAudio() as client:
        audio = await client.tts.convert(
            text="Thank you for calling. Press one to speak with an agent.",
            config=TTSConfig(format="wav", sample_rate=8000),
            model="s2.1-pro-free",
        )
    save(audio, "out.wav")

asyncio.run(main())
```

**JavaScript**

```javascript
import { FishAudioClient } from "fish-audio";
import { writeFile } from "fs/promises";

const client = new FishAudioClient({ apiKey: process.env.FISH_API_KEY });

const stream = await client.textToSpeech.convert(
  {
    text: "Thank you for calling. Press one to speak with an agent.",
    format: "wav",
    sample_rate: 8000,
  },
  "s2.1-pro-free"
);

const chunks = [];
for await (const chunk of stream) chunks.push(Buffer.from(chunk));

await writeFile("out.wav", Buffer.concat(chunks));
```

The output is a mono 8 kHz WAV, the standard for G.711 PCM telephony. For a headerless stream to feed straight into a SIP or RTP pipeline, switch to raw PCM with `format="pcm"`; the sample rate stays on `TTSConfig`.

```python
audio = client.tts.convert(
    text="Thank you for calling. Press one to speak with an agent.",
    config=TTSConfig(format="pcm", sample_rate=8000),
    model="s2.1-pro-free",
)
```

**API (curl)**

```bash
curl --request POST https://api.fish.audio/v1/tts \
  --header "Authorization: Bearer $FISH_API_KEY" \
  --header "Content-Type: application/json" \
  --header "model: s2.1-pro-free" \
  --data '{ "text": "Thank you for calling. Press one to speak with an agent.", "format": "wav", "sample_rate": 8000 }' \
  --output out.wav
```

> [!TIP]
>
> 8 kHz discards everything above \~4 kHz, so plosives and sibilance lose detail.
> Keep prompts short and articulate, and reserve higher sample rates (16/24 kHz)
> for VoIP or recordings that never touch the legacy phone network.

### Related

* [Text-to-Speech guide](https://docs.fish.audio/features/text-to-speech.md)
* [Stream TTS to a file](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/streaming-to-file.md)

---

## Generate speech with SRT/VTT captions

> Source: https://docs.fish.audio/developer-guide/sdk-guide/cookbook/speech-with-captions

> Generate narration with word-level timestamps from the Python SDK, group the words into caption cues, and write the audio with matching SRT and WebVTT files

### Prerequisites

> [accordion] Create a Fish Audio account
>
> Sign up for a free Fish Audio account to get started with our API.
 [Sign up on fish.audio](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=sign-up)
> 2. Fill in your details to create an account, complete steps to verify your account.
> 3. Log in to your account and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=developer-dashboard)

> [accordion] Get your API key
>
> Once you have an account, you'll need an API key to authenticate your requests.
>
> 1. Log in and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=get-api-key)
>
> 2. Click "Get your API key": the key is created in one click and shown only once
>
> 3. Copy your key and store it securely
>
> > [!WARNING]
> >
> > Keep your API key secret! Never commit it to version control or share it publicly.

This recipe needs `fish-audio-sdk` 1.6.0 or later: `pip install -U fish-audio-sdk`.

### Recipe

[`tts.convert_with_timestamps()`](https://docs.fish.audio/features/text-to-speech#word-timestamps) returns the audio together with timed segments, so the captions match the generated speech exactly. Segments are word-level (one character in Chinese and Japanese) and carry no punctuation, so the recipe groups consecutive segments into caption-sized cues before it writes them. Segment `start` / `end` are in **seconds**; SRT wants `HH:MM:SS,mmm` (comma), WebVTT wants `HH:MM:SS.mmm` (dot).

The recipe starts a new cue after a pause longer than 0.6 seconds, or when the cue would grow past 42 characters or 6 seconds. It joins words with a space, except between Chinese or Japanese characters. A segment can have `start` equal to `end`, so a cue with no duration gets a short one that ends no later than the next cue starts. If the next cue starts at the same millisecond, that cue is moved 1 ms later, so every cue ends after it starts and cues never overlap.

**Python**

```python
import re

from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()

MAX_CHARS = 42  # longest cue text, in characters
MAX_MS = 6000  # longest cue, in milliseconds
MAX_GAP_MS = 600  # a longer pause between words starts a new cue
MIN_MS = 500  # display time for a cue whose words have no duration

# Chinese and Japanese are written without spaces between words.
NO_SPACE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")

TEXT = (
    "Welcome to the museum. The east wing opens at nine and closes at six. "
    "Guided tours leave every hour from the nd the café on the "
    "second floor serves lunch until three."
)


def join_words(left: str, right: str) -> str:
    if NO_SPACE.match(left[-1]) and NO_SPACE.match(right[0]):
        return left + right
    return f"{left} {right}"


def group_cues(segments) -> list[dict]:
    """Group word-level segments into cues, with start and end in milliseconds."""
    cues = []
    for segment in segments:
        word = segment.text.strip()
        if not word:
            continue
        start, end = round(segent.start * 1000), round(segment.end * 1000)
        if cues:
            cue = cues[-1]
            text = join_words(cue["text"], word)
            if (
                start - cue["end"] <= MAX_GAP_MS
                and len(text) <= MAX_CHARS
                and end - cue["start"] <= MAX_MS
            ):
                cue["text"], cue["end"] = text, max(cue["end"], end)
                continue
        cues.append({"start": start, "end": end, "text": word})

    # A segment can have start == end. Give a cue with no duration a short one,
    # ending no later than the next cue starts, so every cue ends after it starts.
    for i, cue in enumerate(cues):
        if cue["end"] <= cue["start"]:
            end = cue["start"] + MIN_MS
            if i + 1 < len(cues):
                end = min(end, cues[i + 1]["start"])
            cue["end"] = max(end, cue["start"] + 1)
            # If the next cue starts at the same millisecond, move it 1 ms later
            # so the two cues don't overlap.
            if i + 1 < len(cues) and cues[i + 1]["start"] < cue["end"]:
                cues[i + 1]["start"] = cue["end"]
    return cues


def format_timestamp(ms: int, separator: str) -> str:
    """HH:MM:SS,mmm for SRT (separator ","), HH:MM:SS.mmm for WebVTT (".")."""
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{ms:03d}"


result = client.tts.convert_with_timestamps(text=TEXT, format="mp3")
save(result.audio, "narration.mp3")

# Text without words (only punctuation or a sound tag such as "[sigh]") still
# produces audio, but no timings. Parts of a long text can also lack timings.
if not result.segments:
    raise SystemExit("No word timings for this text; captions not written.")

cues = group_cues(result.segments)

# SRT: 1-based index, comma decimal separator, blank line between cues.
with open("narration.srt", "w", encoding="utf-8") as srt:
    for i, cue in enumerate(cues, start=1):
        start = format_timestamp(cue["start"], ",")
        end = format_timestamp(cue["end"], ",")
        srt.write(f"{i}\n{start} --> {end}\n{cue['text']}\n\n")

# WebVTT: same cues, "WEBVTT" header, dot decimal separator.
with open("narration.vtt", "w", encoding="utf-8") as vtt:
    vtt.write("WEBVTT\n\n")
    for cue in cues:
        start = format_timestamp(cue["start"], ".")
        end = format_timestamp(cue["end"], ".")
        vtt.write(f"{start} --> {end}\n{cue['text']}\n\n")

# duration is None when the end of the audio has no timings.
length = f"{result.duration:.2f}s" if result.duration is not None else "length not reported"
print(f"Wrote narration.mp3 ({length}) with {len(cues)} cues")
```

Play `narration.mp3` with `narration.vtt` as its text track, or load `narration.srt` next to it in a video editor. Tune `MAX_CHARS`, `MAX_MS`, and `MAX_GAP_MS` for your player and audience.

Captions show the words as they were spoken after [text normalization](https://docs.fish.audio/features/text-to-speech.md#language), without punctuation: `$42.50` becomes the two words `42` and `50`, not the text you sent. To show your original wording, keep your own sentences and use the segment times only to decide when each sentence starts and ends.

> [!TIP]
>
> Long text is generated in several chunks. The SDK already places every segment
> on the timeline of the complete audio, so you don't need to add
> `chunk_audio_offset_sec` yourself as the [API
> reference](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech-stream-with-timestamps.md)
> describes for raw requests.

### Related

* [Text to Speech: word timestamps](https://docs.fish.audio/features/text-to-speech.md#word-timestamps)
* [Transcribe audio to SRT/VTT captions](https://docs.fish.audio/developer-guide/sdk-guide/cookbook/transcribe-to-captions.md), the same cues from a recording instead of generated speech
* [Text to Speech Stream with Timestamps API](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech-stream-with-timestamps.md)

---

## Realtime: LLM tokens → speech

> Source: https://docs.fish.audio/developer-guide/sdk-guide/cookbook/realtime-llm-to-speech

> Pipe a streaming LLM response straight into speech over a WebSocket as tokens arrive

### Prerequisites

> [accordion] Create a Fish Audio account
>
> Sign up for a free Fish Audio account to get started with our API.
>
> 1. [Sign up on fish.audio](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=sign-up)
> 2. your details to create an account, complete steps to verify your account.
> 3. Log in to your account and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=developer-dashboard)

> [accordion] Get your API key
>
> Once you have an account, you'll need an API key to authenticate your requests.
>
> 1. Log in and open [Get Started](https://fish.audio/app/developers/get-started/?utm_source=docs\&utm_medium=prerequisites\&utm_content=get-api-key)
>
> 2. Click "Get your API key": the key is created in one click and shown only once
>
> 3. Copy your key and store it securely
>
> > [!WARNING]
> >
> > Keep your API key secret! Never commit it to version control or share it publicly.

### Recipe

[`stream_websocket()`](https://docs.fish.audio/api-reference/sdk/python/resources#stream_websocket) takes an iterable of text chunks and yields audio chunks in real time. Feed it your LLM's token stream and play or forward the audio as it's produced.

Install the Python SDK first: `pip install fish-audio-sdk`.

**Synchronous**

```python
from fishaudio import FishAudio
from fishaudio.utils import play

client = FishAudio()

def llm_tokens():
    # Replace with your real streaming LLM call
    for token in ["The ", "first ", "move ", "sets ", "everything ", "in ", "motion."]:
        yield token

audio_stream = client.tts.stream_websocket(llm_tokens(), reference_id="<voice-id>", model="s2.1-pro-free")
play(audio_stream)  # or: for chunk in audio_stream: send_to_client(chunk)
```

**Asynchronous**

```python
import asyncio
from fishaudio import AsyncFishAudio

async def llm_tokens():
    for token in ["The ", "first ", "move ", "sets ", "everything ", "in ", "motion."]:
        yield token

async def main():
    async with AsyncFishAudio() as client:
        audio_stream = client.tts.stream_websocket(llm_tokens(), model="s2.1-pro-free")
        with open("out.mp3", "wb") as f:
            async for chunk in audio_stream:
                f.write(chunk)

asyncio.run(main())
```

### Force generation at a boundary

By default the engine buffers text until it has enough for natural prosody. Yield a [`FlushEvent`](https://docs.fish.audio/api-reference/sdk/python/types#flushevent-objects) to force synthesis of what's buffered, useful for turn-taking in a conversation:

```python
from fishaudio.types import TextEvent, FlushEvent

def turns():
    yield TextEvent(text="Are you ready?")
    yield FlushEvent()              # speak the question now
    yield TextEvent(text="Let's begin.")
```

The SDK sends the start/stop frames for you.

> [!TIP]
>
> Errors mid-stream surface as `WebSocketError`. Reconnect with a fresh call
> rather than retrying on the same socket.

### Related

* [Realtime WebSocket guide](https://docs.fish.audio/features/realtime-streaming.md)
* [Errors & Retries](https://docs.fish.audio/developer-guide/sdk-guide/python/errors.md)
