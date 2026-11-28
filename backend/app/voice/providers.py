"""Speech provider chain: Gnani (Prisma, Timbre) first, Sarvam (saaras, bulbul) second.

A provider is used only when its key is set. The chain fails over on a connect error,
on HTTP 401, 403, 429 or 5xx, or when a socket closes before the first transcript or
audio chunk. It never switches in the middle of a turn that has already produced
output (the same rule as the LLM router). A failed provider is parked for 60 seconds.
Parking is shared by every voice session in the process.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import websockets

from app.core.config import Settings
from app.voice import gnani_stt, gnani_tts, sarvam_stt, sarvam_tts

logger = logging.getLogger("swasthyagrid.voice")

GNANI = "gnani"
SARVAM = "sarvam"
ORDER = (GNANI, SARVAM)
COOLDOWN_S = 60.0
FAILOVER_STATUSES = frozenset({401, 403, 429})
PREROLL_CHUNKS = 10  # about one second of browser audio, replayed after a switch

KEY_NOT_SET = "Speech key not set"

_LABELS = {
    "prisma-v2.5": "Gnani Prisma v2.5",
    "prisma-v3.0": "Gnani Prisma v3.0",
    "timbre-v2.5": "Gnani Timbre v2.5",
    "timbre-v3.0": "Gnani Timbre v3.0",
}


def status_of(exc: BaseException) -> int | None:
    """HTTP status carried by an exception from httpx, websockets or a TTS adapter."""
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return status if isinstance(status, int) else None


def should_failover(exc: BaseException) -> bool:
    status = status_of(exc)
    if status:
        return status in FAILOVER_STATUSES or status >= 500
    if status == 0:  # the TTS socket reported an error frame
        return True
    return isinstance(
        exc, (OSError, TimeoutError, httpx.TransportError, websockets.WebSocketException)
    )


class SpeechHealth:
    """Which providers are parked, and until when."""

    def __init__(self, *, cooldown_s: float = COOLDOWN_S, clock: Callable[[], float] = time.monotonic):
        self.cooldown_s = cooldown_s
        self.clock = clock
        self._down_until: dict[str, float] = {}

    def park(self, name: str) -> None:
        self._down_until[name] = self.clock() + self.cooldown_s

    def is_parked(self, name: str) -> bool:
        return self._down_until.get(name, 0.0) > self.clock()

    def reset(self) -> None:
        self._down_until.clear()


shared_health = SpeechHealth()


class SpeechChain:
    def __init__(self, settings: Settings, *, health: SpeechHealth | None = None):
        self.settings = settings
        self.health = health or shared_health

    # ------------------------------------------------------------ selection

    def _key(self, name: str) -> str | None:
        return self.settings.gnani_api_key if name == GNANI else self.settings.sarvam_api_key

    def names(self) -> list[str]:
        return [n for n in ORDER if self._key(n)]

    @property
    def configured(self) -> bool:
        return bool(self.names())

    def candidates(self) -> list[str]:
        """Configured providers that are not parked; all of them if every one is."""
        names = self.names()
        live = [n for n in names if not self.health.is_parked(n)]
        return live or names

    def next_after(self, current: str | None, tried: set[str]) -> str | None:
        for name in self.candidates():
            if name != current and name not in tried and not self.health.is_parked(name):
                return name
        return None

    def park(self, name: str, reason: object) -> None:
        logger.warning("speech provider %s failed (%s); parked for %.0fs", name, reason, self.health.cooldown_s)
        self.health.park(name)

    def stt_label(self, name: str) -> str:
        if name == GNANI:
            model = self.settings.gnani_stt_model
            return _LABELS.get(model, model)
        return f"Sarvam {self.settings.sarvam_stt_model}"

    def tts_label(self, name: str) -> str:
        if name == GNANI:
            model = self.settings.gnani_tts_model
            return _LABELS.get(model, model)
        return f"Sarvam {self.settings.sarvam_tts_model}"

    # ------------------------------------------------------------ factories

    async def open_stt_provider(
        self,
        name: str,
        *,
        language: str,
        on_event: Callable[[dict[str, Any]], Awaitable[None]],
        on_failed: Callable[[], Awaitable[None]],
        on_drop: Callable[[], Awaitable[bool]],
    ) -> Any:
        s = self.settings
        if name == GNANI:
            return await gnani_stt.open_stt_socket(
                api_key=s.gnani_api_key or "",
                language=language,
                model=s.gnani_stt_model,
                fmt=s.gnani_stt_format,
                url=s.gnani_stt_ws_url,
                on_event=on_event,
                on_failed=on_failed,
                on_drop=on_drop,
            )
        return await sarvam_stt.open_stt_socket(
            api_key=s.sarvam_api_key or "",
            language=language if language != "auto" else s.voice_language,
            model=s.sarvam_stt_model,
            on_event=on_event,
            on_failed=on_failed,
            on_drop=on_drop,
        )

    @staticmethod
    def parse_event(name: str, event: dict[str, Any]) -> Any:
        parser = gnani_stt if name == GNANI else sarvam_stt
        return parser.parse_stt_event(event)

    def build_tts_provider(self, name: str) -> Any:
        s = self.settings
        if name == GNANI:
            return gnani_tts.TtsStream(
                api_key=s.gnani_api_key or "",
                model=s.gnani_tts_model,
                voices={"en-IN": s.gnani_tts_voice_en, "hi-IN": s.gnani_tts_voice_hi},
                mode=s.gnani_tts_mode,
                sample_rate=s.gnani_tts_sample_rate,
                speed=s.gnani_tts_speed,
                ws_url=s.gnani_tts_ws_url,
                rest_url=s.gnani_tts_rest_url,
            )
        return sarvam_tts.TtsStream(
            api_key=s.sarvam_api_key or "",
            model=s.sarvam_tts_model,
            speaker=s.sarvam_speaker,
            mode=s.sarvam_tts_mode,
        )


class ChainStt:
    """The session's speech-to-text handle. Same `send_audio`, `flush` and `end` as a
    provider handle, with a switch to the next provider while nothing has been heard."""

    def __init__(
        self,
        chain: SpeechChain,
        *,
        language: str,
        on_event: Callable[[Any], Awaitable[None]],
        on_failed: Callable[[], Awaitable[None]],
        on_switch: Callable[[], Awaitable[None]] | None = None,
    ):
        self.chain = chain
        self.language = language
        self._on_event = on_event
        self._on_failed = on_failed
        self._on_switch = on_switch
        self.provider: str | None = None
        self.heard = False  # a transcript has arrived from the current provider
        self._handle: Any = None
        self._tried: set[str] = set()
        self._preroll: deque[str] = deque(maxlen=PREROLL_CHUNKS)
        self._lock = asyncio.Lock()
        self._closed = False

    @property
    def label(self) -> str | None:
        return self.chain.stt_label(self.provider) if self.provider else None

    async def start(self) -> None:
        last: BaseException | None = None
        for name in self.chain.candidates():
            self._tried.add(name)
            try:
                await self._open(name)
                return
            except Exception as exc:
                if not should_failover(exc):
                    raise
                self.chain.park(name, exc)
                last = exc
        raise last or RuntimeError("no speech provider configured")

    async def _open(self, name: str) -> None:
        async def on_event(raw: dict[str, Any]) -> None:
            if self.provider != name or self._closed:
                return
            ev = self.chain.parse_event(name, raw)
            if ev.kind in ("partial", "final") and ev.text:
                self.heard = True
                self._preroll.clear()
            if ev.kind == "error" and not self.heard and await self._switch(name, ev.message):
                return
            if ev.kind == "error" and name == SARVAM and not ev.fatal:
                return
            await self._on_event(ev)

        async def on_failed() -> None:
            self.heard = False
            if not await self._switch(name, "reconnect attempts exhausted"):
                await self._on_failed()

        async def on_drop() -> bool:
            if self.heard:
                return False  # the provider's own reconnect takes it from here
            return await self._switch(name, "socket closed before the first transcript")

        self.provider = name
        self.heard = False
        self._handle = await self.chain.open_stt_provider(
            name, language=self.language, on_event=on_event, on_failed=on_failed, on_drop=on_drop
        )

    async def _switch(self, failed: str, reason: object) -> bool:
        async with self._lock:
            if self._closed or self.provider != failed:
                return self.provider != failed
            target = self.chain.next_after(failed, self._tried)
            if target is None:
                return False
            self.chain.park(failed, reason)
            old, self._handle = self._handle, None
            self._tried.add(target)
            try:
                await self._open(target)
            except Exception as exc:
                self.chain.park(target, exc)
                self.provider, self._handle = failed, old
                return False
            if old is not None:
                await old.end()
            for chunk in list(self._preroll):
                await self._handle.send_audio(chunk)
        if self._on_switch is not None:
            await self._on_switch()
        return True

    async def send_audio(self, b64_audio: str) -> None:
        if not self.heard:
            self._preroll.append(b64_audio)
        if self._handle is not None:
            await self._handle.send_audio(b64_audio)

    async def flush(self) -> None:
        if self._handle is not None:
            await self._handle.flush()

    async def end(self) -> None:
        self._closed = True
        if self._handle is not None:
            await self._handle.end()


class ChainTts:
    """Looks like one TTS stream to the session. If a provider cannot produce any
    audio for a turn, the sentences are replayed on the next provider."""

    def __init__(self, chain: SpeechChain, *, build: Callable[[str], Any] | None = None):
        self.chain = chain
        self._build = build or chain.build_tts_provider
        self._streams: dict[str, Any] = {}
        self.provider: str | None = None
        self.served: str | None = None  # provider whose audio reached the client this turn
        self._sentences: list[str] = []
        self._tried: set[str] = set()
        self._emitted = False
        self._failure: BaseException | None = None
        self._language = "hi-IN"
        self._on_audio: Any = None
        self.closed = False

    def _stream(self, name: str | None = None) -> Any:
        name = name or self.provider or self.chain.candidates()[0]
        if name not in self._streams:
            stream = self._build(name)
            stream.on_failure = lambda exc, who=name: self._record_failure(who, exc)
            self._streams[name] = stream
        return self._streams[name]

    @property
    def current(self) -> str:
        return self.provider or self.chain.candidates()[0]

    @property
    def mode(self) -> str:
        return self._stream(self.current).mode

    @property
    def label(self) -> str:
        return self.chain.tts_label(self.current)

    @property
    def served_label(self) -> str | None:
        return self.chain.tts_label(self.served) if self.served else None

    def voice_for(self, language: str | None) -> str:
        return self._stream(self.current).voice_for(language)

    def _record_failure(self, name: str, exc: BaseException) -> None:
        if name != self.provider or not should_failover(exc):
            return
        self.chain.park(name, exc)
        if not self._emitted:
            self._failure = exc

    async def begin_turn(self, language: str, on_audio: Any) -> None:
        self._language, self._on_audio = language, on_audio
        self._sentences, self._tried = [], set()
        self._emitted, self._failure, self.served = False, None, None
        await self._begin_on(self.chain.candidates()[0])

    async def _begin_on(self, name: str) -> None:
        self.provider = name
        self._tried.add(name)

        async def on_audio(chunk: Any) -> None:
            if self.provider != name:
                return
            self._emitted, self.served = True, name
            await self._on_audio(chunk)

        try:
            await self._stream(name).begin_turn(self._language, on_audio)
        except Exception as exc:
            if not should_failover(exc):
                raise
            self.chain.park(name, exc)
            target = self.chain.next_after(name, self._tried)
            if target is None:
                raise
            await self._begin_on(target)

    async def _failover(self) -> bool:
        """Replay this turn on the next provider, only if nothing has been heard."""
        if self._failure is None or self._emitted:
            return False
        target = self.chain.next_after(self.provider, self._tried)
        self._failure = None
        if target is None:
            return False
        await self._stream(self.provider).cancel_turn()
        await self._begin_on(target)
        for sentence in self._sentences:
            await self._stream(target).say(sentence)
        return True

    async def say(self, sentence: str) -> None:
        await self._failover()
        self._sentences.append(sentence)
        await self._stream().say(sentence)

    async def end_turn(self) -> None:
        await self._stream().end_turn()
        while await self._failover():
            await self._stream().end_turn()

    async def cancel_turn(self) -> None:
        self._failure = None
        if self.provider is not None:
            await self._stream().cancel_turn()

    async def close(self) -> None:
        self.closed = True
        for stream in self._streams.values():
            await stream.close()
