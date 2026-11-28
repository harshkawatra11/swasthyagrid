"""The voice stock register parser. No network: the model is a fake."""

import json

import pytest

from app.llm.client import ChatResult
from app.logistics.catalog import medicines
from app.register import parser

CATALOG = list(medicines())

PARA = "Paracetamol"
ARV = "Anti-Rabies Vaccine (ARV)"
ASV = "Anti-Snake Venom (ASV)"
MET = "Metformin 500 mg"
AML = "Amlodipine 5 mg"
ATV = "Atorvastatin 10 mg"
TEL = "Telmisartan 40 mg"
GLM = "Glimepiride 1 mg"

# (utterance, {medicine: (received, issued, wasted)})
CASES = [
    ("Paracetamol ke 120 strip aaye, 30 diye", {PARA: (120, 30, 0)}),
    ("ORS 40 sachet received, 25 issued, 3 expired", {"ORS": (40, 25, 3)}),
    ("Metformin ke 50 strip aaye, 20 diye", {MET: (50, 20, 0)}),
    ("amlodipine 30 issued", {AML: (0, 30, 0)}),
    ("atorvastatin bees strip mile", {ATV: (20, 0, 0)}),
    ("telmisartan received one hundred twenty and issued forty five", {TEL: (120, 45, 0)}),
    ("ARV ke do sau vial aaye", {ARV: (200, 0, 0)}),
    ("पेरासिटामोल के १२० स्ट्रिप आए, ३० दिए", {PARA: (120, 30, 0)}),
    ("glimepiride paanch strip kharab ho gaye", {GLM: (0, 0, 5)}),
    ("anti snake venom received 10 aur oxytocin 6 diye", {ASV: (10, 0, 0), "Oxytocin": (0, 6, 0)}),
    ("Metformin 500 mg 50 aaye, 3 expire ho gaye", {MET: (50, 0, 3)}),
    ("aaj 15 strip amlodipin diye", {AML: (0, 15, 0)}),
    ("I got 60 ampoules of adrenaline and gave out nothing", {"Adrenaline (Epinephrine)": (60, 0, 0)}),
    ("tetanus ek sau pachas mile, das waste", {"Tetanus Toxoid (TT)": (150, 0, 10)}),
]


def _quantities(lines):
    return {
        line.medicine_name: (line.received, line.issued, line.wasted)
        for line in lines
        if line.medicine_name
    }


@pytest.mark.parametrize(("utterance", "expected"), CASES)
def test_rule_parser_reads_the_utterance(utterance, expected):
    assert _quantities(parser.rule_parse(utterance, CATALOG)) == expected


def test_there_are_enough_cases_and_chronic_basket_cases():
    chronic = {AML, TEL, MET, GLM, ATV}
    assert len(CASES) >= 12
    assert sum(1 for _, expected in CASES if chronic & set(expected)) >= 3


def test_unknown_medicine_is_flagged_and_not_named():
    lines = parser.rule_parse("Azithromycin 20 strip aaye, paracetamol 5 diye", CATALOG)
    unknown = [x for x in lines if x.medicine_name is None]
    assert len(unknown) == 1
    assert unknown[0].note == "not in catalogue: azithromycin"
    assert (unknown[0].received, unknown[0].confidence < 0.5) == (20, True)
    assert _quantities(lines) == {PARA: (0, 5, 0)}


def test_missing_verb_writes_no_quantity_and_says_why():
    (line,) = parser.rule_parse("Paracetamol 40 strip", CATALOG)
    assert line.medicine_name == PARA
    assert not line.has_quantity
    assert "no action word heard for 40" in line.note


def test_same_medicine_twice_is_merged():
    (line,) = parser.rule_parse("ORS 10 received, ORS 5 received", CATALOG)
    assert line.received == 15


def test_chit_chat_produces_no_lines():
    assert parser.rule_parse("namaste, aaj ka din kaisa hai", CATALOG) == []


def test_spoken_numbers_reads_words_and_digits():
    assert parser.spoken_numbers("do sau vial, 30 diye, paanch kharab") == {200, 30, 5}


class FakeRouter:
    configured = True
    last_label = "Fake model"

    def __init__(self, reply):
        self.reply = reply

    async def chat_completion(self, **kw):
        if isinstance(self.reply, Exception):
            raise self.reply
        return ChatResult(content=self.reply, tool_calls=None, finish_reason="stop")


def _reply(name=MET, received=50, issued=20):
    return "```json\n" + json.dumps(
        {"lines": [{"medicine_name": name, "received": received, "issued": issued, "wasted": 0}]}
    ) + "\n```"


@pytest.mark.anyio
async def test_model_output_is_used_when_it_is_valid():
    lines, used = await parser.parse(FakeRouter(_reply()), "Metformin 50 aaye 20 diye", CATALOG)
    assert used == "llm:Fake model"
    assert _quantities(lines) == {MET: (50, 20, 0)}


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reply",
    [
        "not json at all",
        _reply(name="Aspirin"),  # outside the catalogue
        _reply(received=999),  # a quantity nobody said
        RuntimeError("provider down"),
    ],
)
async def test_bad_model_output_falls_back_to_the_rules(reply):
    lines, used = await parser.parse(FakeRouter(reply), "Metformin 50 aaye 20 diye", CATALOG)
    assert used == "rules"
    assert _quantities(lines) == {MET: (50, 20, 0)}
