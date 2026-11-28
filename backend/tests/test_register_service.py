"""Commit math, idempotency, risk recompute, the REST endpoints and the voice register mode."""

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.exceptions import ApiError
from app.main import app
from app.register.models import RegisterLine
from app.register.service import DRAFT_TTL_S, RegisterService, read_back, reply_intent
from tests.test_voice_fakes import FakeTts, make_session

ARV = "Anti-Rabies Vaccine (ARV)"
KOTA = "kota_phc_4"


@pytest.fixture
def service() -> RegisterService:
    svc = deps.get_register_service()
    svc._logistics().reset()  # a clean overlay for every test
    return svc


def _units(service: RegisterService, name: str, facility: str = KOTA) -> int:
    return int(service._balances(facility).get(name, {}).get("units_remaining", 0))


@pytest.mark.anyio
async def test_draft_previews_balances_and_reads_them_back(service):
    before = _units(service, ARV)
    draft = await service.draft_from_transcript(KOTA, "ARV 200 vial received, 4 issued")
    (line,) = draft.lines
    assert (line.before, line.after) == (before, before + 196)
    assert draft.parser == "rules"
    assert draft.read_back == [
        f"Anti-Rabies Vaccine: received 200, issued 4, new balance {before + 196}.",
        "Confirm?",
    ]
    assert _units(service, ARV) == before  # a draft writes nothing


@pytest.mark.anyio
async def test_arv_delivery_moves_kota_4_out_of_critical(service):
    draft = await service.draft_from_transcript(KOTA, "ARV ke 200 vial aaye")
    result = service.commit(draft.draft_id)
    assert result.risk_before == "critical"
    assert result.risk_after != "critical"
    (line,) = result.lines
    assert line.after == line.before + 200
    assert line.days_after > 6 > line.days_before
    assert _units(service, ARV) == line.after


@pytest.mark.anyio
async def test_balance_never_goes_below_zero(service):
    draft = await service.draft_from_transcript(KOTA, "ARV 5000 vial issued")
    (line,) = service.commit(draft.draft_id).lines
    assert line.after == 0
    assert _units(service, ARV) == 0


@pytest.mark.anyio
async def test_commit_is_idempotent_by_draft_id(service):
    draft = await service.draft_from_transcript(KOTA, "ORS 40 received, 25 issued, 3 expired")
    before = _units(service, "ORS")
    first = service.commit(draft.draft_id)
    second = service.commit(draft.draft_id)
    assert first.already_committed is False and second.already_committed is True
    assert _units(service, "ORS") == before + 12
    assert next(r.draft_id for r in service.history(KOTA)) == draft.draft_id
    assert len([r for r in service.history(KOTA) if r.draft_id == draft.draft_id]) == 1


@pytest.mark.anyio
async def test_edited_lines_win_and_unknown_lines_are_skipped(service):
    draft = await service.draft_from_transcript(KOTA, "Azithromycin 20 aaye, ORS 10 aaye")
    before = _units(service, "ORS")
    edited = [line.model_copy(update={"received": 30}) if line.medicine_name else line for line in draft.lines]
    result = service.commit(draft.draft_id, edited)
    assert _units(service, "ORS") == before + 30
    assert result.skipped == ["not in catalogue: azithromycin"]


@pytest.mark.anyio
async def test_empty_and_expired_drafts_are_refused(service):
    draft = await service.draft_from_transcript(KOTA, "Azithromycin 20 aaye")
    with pytest.raises(ApiError) as empty:
        service.commit(draft.draft_id)
    assert empty.value.code == "empty_draft"

    now = [100.0]
    service.clock = lambda: now[0]
    old = await service.draft_from_transcript(KOTA, "ORS 10 aaye")
    now[0] += DRAFT_TTL_S + 1
    with pytest.raises(ApiError) as gone:
        service.commit(old.draft_id)
    assert gone.value.code == "draft_not_found"
    service.clock = __import__("time").monotonic


def test_reply_intent():
    assert reply_intent("haan confirm") == "confirm"
    assert reply_intent("Theek hai, save karo") == "confirm"
    assert reply_intent("हाँ") == "confirm"
    assert reply_intent("nahi, galat hai") == "cancel"
    assert reply_intent("paracetamol 20 aaye") is None
    assert reply_intent("haan 20 aaye") is None


def test_hindi_read_back():
    line = RegisterLine(medicine_name="ORS", received=5, before=1, after=6)
    assert read_back([line], "hi-IN") == ["ORS: 5 आए, नया balance 6।", "Confirm करें?"]


def test_rest_draft_commit_history_round_trip(service):
    client = TestClient(app)
    status = client.get("/api/v1/register/status").json()
    assert status["speech"] == [] and status["parser"] == "rules"  # no keys in tests
    draft = client.post(
        "/api/v1/register/draft",
        json={"facility_id": KOTA, "transcript": "Paracetamol 120 received 30 issued"},
    ).json()
    assert draft["lines"][0]["received"] == 120 and draft["lines"][0]["issued"] == 30
    done = client.post("/api/v1/register/commit", json={"draft_id": draft["draft_id"]}).json()
    assert done["lines"][0]["after"] - done["lines"][0]["before"] == 90
    history = client.get(f"/api/v1/register/history?facility_id={KOTA}").json()["entries"]
    assert history[0]["draft_id"] == draft["draft_id"]
    assert client.post(
        "/api/v1/register/draft", json={"facility_id": "nope", "transcript": "ORS 1 aaye"}
    ).status_code == 404


@pytest.mark.anyio
async def test_voice_register_mode_drafts_reads_back_and_commits_on_haan(service):
    session, frames, tts = make_session(
        tools={}, tts=FakeTts(), gemini_api_key=None, evon_base_url=None, sarvam_api_key=None
    )
    session.register, session.register_facility = service, KOTA
    before = _units(service, ARV)

    async def say(text: str):
        turn = await session.turns.start_turn(text, "en-IN")
        await turn.task

    await say("ARV 200 vial received")
    draft = frames.of("register_draft")[0]["draft"]
    assert draft["lines"][0]["after"] == before + 200
    assert tts.said[-1] == "Confirm?"
    assert _units(service, ARV) == before

    await say("haan confirm")
    result = frames.of("register_committed")[0]["result"]
    assert result["risk_after"] != "critical"
    assert _units(service, ARV) == before + 200
    assert session.register_draft_id is None


@pytest.mark.anyio
async def test_voice_register_cancel_writes_nothing(service):
    session, frames, _ = make_session(tools={}, gemini_api_key=None, evon_base_url=None)
    session.register, session.register_facility = service, KOTA
    before = _units(service, ARV)
    for text in ("ARV 10 issued", "nahi"):
        turn = await session.turns.start_turn(text, "en-IN")
        await turn.task
    assert frames.of("register_discarded")
    assert _units(service, ARV) == before


@pytest.mark.anyio
async def test_discard_on_screen_means_a_later_haan_saves_nothing(service):
    session, frames, _ = make_session(tools={}, gemini_api_key=None, evon_base_url=None)
    session.register, session.register_facility = service, KOTA
    before = _units(service, ARV)
    turn = await session.turns.start_turn("ARV 10 issued", "en-IN")
    await turn.task
    session.discard_register_draft(session.register_draft_id)
    turn = await session.turns.start_turn("haan confirm", "en-IN")
    await turn.task
    assert not frames.of("register_committed")
    assert _units(service, ARV) == before


@pytest.mark.parametrize("said, intent", [("हाँ कन्फ़र्म", "confirm"), ("हां कंफ़र्म", "confirm"), ("नहीं ग़लत", "cancel")])
def test_spoken_reply_with_nukta_spelling(said: str, intent: str) -> None:
    from app.register import service

    assert service.reply_intent(said) == intent
