# ruff: noqa: SIM905  (word tables read better as spaced strings)
"""Drafts, read-back, confirm and history for the voice stock register.

Drafts live in memory for 15 minutes. A commit is idempotent by draft id and writes
through the same stock overlay that a delivery confirmation uses, so days of cover,
facility risk and recommendations all recompute from one source.
"""

import threading
import time
import unicodedata
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from app.core.exceptions import ApiError
from app.logistics.catalog import medicines
from app.register import parser
from app.register.models import CommitResult, CommittedLine, RegisterDraft, RegisterLine
from app.services.forecast_service import ForecastService

DRAFT_TTL_S = 15 * 60
HISTORY_SIZE = 20

CONFIRM_WORDS = frozenset("confirm haan han ha yes save theek thik sahi ok okay हाँ हां कन्फर्म कंफर्म ठीक सेव सही".split())
CANCEL_WORDS = frozenset("cancel nahi nahin nahee galat no discard रद्द नहीं गलत कैंसल कैंसिल".split())
_REPLY_FILLERS = frozenset("hai karo kar do kardo it is please ji है करो कर दो दें करें".split())


def reply_intent(text: str) -> str | None:
    """"confirm", "cancel" or None. Only a short reply with no quantities counts."""
    # Speech-to-text writes loan words with a nukta (कन्फ़र्म, ग़लत); match without it.
    words = [unicodedata.normalize("NFD", w).replace("़", "") for w in parser._words(parser._clean(text))]
    if not words or len(words) > 5 or any(w.isdigit() for w in words):
        return None
    if any(w not in CONFIRM_WORDS | CANCEL_WORDS | _REPLY_FILLERS for w in words):
        return None
    if CANCEL_WORDS & set(words):
        return "cancel"
    return "confirm" if CONFIRM_WORDS & set(words) else None


def read_back(lines: list[RegisterLine], language: str) -> list[str]:
    """One sentence per line, then the question."""
    hindi = language.startswith("hi")
    words = (("आए", "दिए", "खराब") if hindi else ("received", "issued", "wasted"))
    sentences, writable = [], 0
    for line in lines:
        if line.medicine_name is None:
            heard = line.note.split(": ", 1)[-1] if line.note else line.raw_span
            sentences.append(
                f"{heard}: catalogue में नहीं है, इसलिए नहीं लिखा जाएगा।" if hindi
                else f"{heard}: not in the catalogue, so it will not be written."
            )
            continue
        name = line.medicine_name.split(" (")[0]
        if not line.has_quantity:
            sentences.append(
                f"{name}: समझ नहीं आया कि आए, दिए या खराब।" if hindi
                else f"{name}: I did not hear whether it was received, issued or wasted."
            )
            continue
        writable += 1
        parts = [
            f"{value} {word}" if hindi else f"{word} {value}"
            for value, word in zip((line.received, line.issued, line.wasted), words, strict=True)
            if value
        ]
        balance = f"नया balance {line.after}।" if hindi else f"new balance {line.after}."
        sentences.append(f"{name}: {', '.join(parts)}, {balance}")
    if writable:
        sentences.append("Confirm करें?" if hindi else "Confirm?")
    elif not sentences:
        sentences.append(
            "कोई stock line सुनाई नहीं दी। फिर से बोलिए।" if hindi
            else "I did not hear any stock lines. Please say them again."
        )
    return sentences


@dataclass
class _Stored:
    draft: RegisterDraft
    created: float
    result: CommitResult | None = None


class RegisterService:
    def __init__(
        self,
        forecast: ForecastService,
        logistics: Callable[[], object],
        router=None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.forecast = forecast
        self.repo = forecast.repo
        self._logistics = logistics
        self.router = router
        self.clock = clock
        self._drafts: dict[str, _Stored] = {}
        self._history: deque[CommitResult] = deque(maxlen=HISTORY_SIZE)
        self._lock = threading.RLock()

    # ------------------------------------------------------------ helpers

    def _balances(self, facility_id: str) -> dict[str, dict]:
        return {m["medicine_name"]: m for m in self.repo.medicine_stock_for(facility_id)}

    def _preview(self, facility_id: str, lines: list[RegisterLine]) -> None:
        stock = self._balances(facility_id)
        for line in lines:
            if line.medicine_name is None:
                line.before = line.after = None
                continue
            line.before = int(stock.get(line.medicine_name, {}).get("units_remaining", 0))
            line.after = max(0, line.before + line.received - line.issued - line.wasted)

    def _expire(self) -> None:
        cutoff = self.clock() - DRAFT_TTL_S
        for draft_id in [k for k, v in self._drafts.items() if v.created < cutoff]:
            del self._drafts[draft_id]

    def _stored(self, draft_id: str) -> _Stored:
        self._expire()
        stored = self._drafts.get(draft_id)
        if stored is None:
            raise ApiError(404, "This draft has expired or does not exist", "draft_not_found")
        return stored

    # ------------------------------------------------------------ actions

    async def draft_from_transcript(
        self, facility_id: str, transcript: str, language: str | None = None
    ) -> RegisterDraft:
        facility = self.repo.facility(facility_id)  # 404 for an unknown id
        catalogue = medicines()
        units = {name: str(row.get("unit", "")) for name, row in catalogue.items()}
        lines, used = await parser.parse(self.router, transcript.strip(), list(catalogue), units)
        language = language if language and language != "auto" else (
            "hi-IN" if any("ऀ" <= c <= "ॿ" for c in transcript) else "en-IN"
        )
        with self._lock:
            self._expire()
            self._preview(facility_id, lines)
            draft = RegisterDraft(
                draft_id=uuid.uuid4().hex[:12],
                facility_id=facility_id,
                facility_name=facility["name"],
                lines=lines,
                transcript=transcript.strip(),
                language=language,
                parser=used,
                read_back=read_back(lines, language),
            )
            self._drafts[draft.draft_id] = _Stored(draft, self.clock())
        return draft

    def update(self, draft_id: str, lines: list[RegisterLine]) -> RegisterDraft:
        """Keep on-screen edits, so a spoken "confirm" saves them."""
        with self._lock:
            stored = self._stored(draft_id)
            if stored.result is None:
                self._preview(stored.draft.facility_id, lines)
                stored.draft = stored.draft.model_copy(update={"lines": lines})
            return stored.draft

    def discard(self, draft_id: str) -> None:
        with self._lock:
            stored = self._drafts.get(draft_id)
            if stored is not None and stored.result is None:
                del self._drafts[draft_id]

    def commit(
        self, draft_id: str, lines: list[RegisterLine] | None = None, *, mirror: object = None
    ) -> CommitResult:
        """Apply a draft once. `mirror` is a visitor's private demo world, which gets the
        same entry so its live stream reflects it."""
        with self._lock:
            stored = self._stored(draft_id)
            if stored.result is not None:
                return stored.result.model_copy(update={"already_committed": True})
            draft = stored.draft
            facility_id = draft.facility_id
            catalogue = medicines()
            totals: dict[str, list[int]] = {}
            skipped: list[str] = []
            for line in lines if lines is not None else draft.lines:
                name = line.medicine_name
                if name is None or name not in catalogue:
                    skipped.append(line.note or f"not in catalogue: {line.raw_span or name}")
                elif not line.has_quantity:
                    skipped.append(f"{name}: no quantity with an action")
                else:
                    row = totals.setdefault(name, [0, 0, 0])
                    row[0] += line.received
                    row[1] += line.issued
                    row[2] += line.wasted
            if not totals:
                raise ApiError(400, "There is nothing to write in this draft", "empty_draft")

            before = self._balances(facility_id)
            days_before = self._days(facility_id)
            risk_before = self.forecast.facility_risk_level(facility_id)
            changes, balances = [], {}
            for name, (received, issued, wasted) in totals.items():
                old = int(before.get(name, {}).get("units_remaining", 0))
                new = max(0, old + received - issued - wasted)
                balances[name] = (old, new)
                changes.append((name, new - old))

            logistics = self._logistics()
            logistics.record_register_entry(facility_id, changes, f"REG-{draft_id}")
            if mirror is not None and mirror is not logistics:
                mirror.record_register_entry(facility_id, changes, f"REG-{draft_id}")

            days_after = self._days(facility_id)
            result = CommitResult(
                draft_id=draft_id,
                facility_id=facility_id,
                facility_name=draft.facility_name,
                lines=[
                    CommittedLine(
                        medicine_name=name,
                        received=totals[name][0],
                        issued=totals[name][1],
                        wasted=totals[name][2],
                        before=balances[name][0],
                        after=balances[name][1],
                        days_before=days_before.get(name),
                        days_after=days_after.get(name),
                    )
                    for name in totals
                ],
                skipped=skipped,
                risk_before=risk_before,
                risk_after=self.forecast.facility_risk_level(facility_id),
                committed_at=logistics.now().isoformat(),
            )
            stored.result = result
            self._history.appendleft(result)
            return result

    def _days(self, facility_id: str) -> dict[str, float]:
        return {m["medicine_name"]: m["days_remaining"] for m in self.forecast.medicine_forecast(facility_id)}

    def history(self, facility_id: str | None = None) -> list[CommitResult]:
        with self._lock:
            return [r for r in self._history if facility_id in (None, r.facility_id)]
