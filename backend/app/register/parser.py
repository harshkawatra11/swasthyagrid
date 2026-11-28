# ruff: noqa: SIM905  (word tables read better as spaced strings)
"""Turn a spoken register entry into structured lines.

Two parsers share one output shape:

- `llm_parse` asks the LLM router for strict JSON, limited to catalogue names, and
  rejects any quantity that was not actually said.
- `rule_parse` is deterministic and needs no key: Hindi, Hinglish and English number
  words and digits, received / issued / wasted verbs, and fuzzy catalogue matching.

`parse` tries the model when one is configured and falls back to the rules.
"""

import json
import logging
import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from app.register.models import MAX_UNITS, RegisterLine
from app.tools.v2 import _MEDICINE_ALIASES

logger = logging.getLogger("swasthyagrid.register")

RECEIVED, ISSUED, WASTED = "received", "issued", "wasted"

# ---------------------------------------------------------------- vocabulary

_HINDI_1_TO_99 = (
    "ek do teen char paanch chhah saat aath nau das "
    "gyarah barah terah chaudah pandrah solah satrah atharah unnis bees "
    "ikkis bais teis chaubis pachis chhabbis sattais atthais untis tees "
    "ikattis battis taintis chauntis paintis chhattis saintis adtis untalis chalis "
    "iktalis bayalis taintalis chavalis paintalis chhiyalis saintalis adtalis unchas pachas "
    "ikyavan bavan tirpan chauvan pachpan chhappan sattavan atthavan unsath saath "
    "iksath basath tirsath chausath painsath chhiyasath sarsath adsath unhattar sattar "
    "ikhattar bahattar tihattar chauhattar pachhattar chhihattar satattar athattar unasi assi "
    "ikyasi bayasi tirasi chaurasi pachasi chhiyasi sattasi atthasi navasi nabbe "
    "ikyanve banve tiranve chauranve pachanve chhiyanve sattanve atthanve ninyanve"
).split()

_ENGLISH_ONES = (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_ENGLISH_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()

NUMBER_WORDS: dict[str, int] = {w: i for i, w in enumerate(_HINDI_1_TO_99, start=1)}
NUMBER_WORDS.update({w: i for i, w in enumerate(_ENGLISH_ONES, start=1)})
NUMBER_WORDS.update({w: (i + 2) * 10 for i, w in enumerate(_ENGLISH_TENS)})
NUMBER_WORDS.update(
    {
        # common alternative spellings
        "chaar": 4, "panch": 5, "chhe": 6, "che": 6, "chah": 6, "sath": 60, "dus": 10,
        "pandra": 15, "pachchis": 25, "pachees": 25, "chalees": 40, "pachaas": 50,
        # Devanagari, as an STT provider writes Hindi speech
        "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "सात": 7,
        "आठ": 8, "नौ": 9, "दस": 10, "पंद्रह": 15, "बीस": 20, "पच्चीस": 25, "तीस": 30,
        "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
    }
)  # fmt: skip

MULTIPLIERS = {"sau": 100, "hundred": 100, "सौ": 100, "hazar": 1000, "hazaar": 1000,
               "thousand": 1000, "हजार": 1000, "हज़ार": 1000}  # fmt: skip

VERBS: dict[str, str] = {
    **dict.fromkeys(
        "aaye aaya aayi aaee aae aye aya mile mila mili received receive recieved got came "
        "arrived added jama आए आये आया आई मिले मिला मिली प्राप्त".split(),
        RECEIVED,
    ),
    **dict.fromkeys(
        "diye diya diyen dediye gaye gaya gayi issued issue dispensed given distributed "
        "distribute used baante bante bate baante nikale दिए दिये दिया गए गये बांटे बाँटे".split(),
        ISSUED,
    ),
    **dict.fromkeys(
        "kharab kharaab expired expire expiry wasted waste damaged broken toote tute phoote "
        "खराब एक्सपायर टूटे बर्बाद".split(),
        WASTED,
    ),
}

UNIT_WORDS = frozenset(
    "strip strips sachet sachets vial vials ampoule ampoules ampule tablet tablets goli "
    "goliyan packet packets box boxes bottle bottles dose doses pack packs unit units "
    "carton cartons स्ट्रिप पाउच गोली डिब्बे वायल".split()
)

_FILLERS = frozenset(
    "ka ki ke ko se me mein par hai hain tha the thi ho hue hui bhi aur and also we i today "
    "aaj kal abhi subah shaam stock register entry medicine dawai dawa davai of the a an to "
    "from for by in on have has been was were is are it them our this that then phir fir "
    "patients patient mareez mareezon logon log kul total sirf only wale wala wali liye "
    "kiya kiye kiya gaya hamare yahan sir madam ji please karo kar do mg ml new naya baki "
    "baaki each some all more less about around approximately हैं है के का की को से में और "
    "भी आज स्टॉक मरीज़ मरीज मरीजों".split()
)

_SEPARATORS = re.compile(r"[,;।.\n]+| aur | and | phir | और ", re.IGNORECASE)

# Names heard for each catalogue medicine, beyond the aliases the voice agent uses.
_REGISTER_ALIASES = {
    "paracetamol": "Paracetamol", "pcm": "Paracetamol", "पेरासिटामोल": "Paracetamol",
    "पैरासिटामोल": "Paracetamol", "ओआरएस": "ORS", "o r s": "ORS", "a r v": "Anti-Rabies Vaccine (ARV)",
    "anti rabies vaccine": "Anti-Rabies Vaccine (ARV)", "anti rabies": "Anti-Rabies Vaccine (ARV)",
    "rabies vaccine": "Anti-Rabies Vaccine (ARV)", "रेबीज": "Anti-Rabies Vaccine (ARV)",
    "a s v": "Anti-Snake Venom (ASV)", "anti snake venom": "Anti-Snake Venom (ASV)",
    "snake venom": "Anti-Snake Venom (ASV)", "oxytocin": "Oxytocin", "ऑक्सीटोसिन": "Oxytocin",
    "adrenaline": "Adrenaline (Epinephrine)", "adrenalin": "Adrenaline (Epinephrine)",
    "tetanus toxoid": "Tetanus Toxoid (TT)", "tetanus": "Tetanus Toxoid (TT)", "टीटी": "Tetanus Toxoid (TT)",
    "एम्लोडिपिन": "Amlodipine 5 mg", "अम्लोडिपिन": "Amlodipine 5 mg",
    "टेल्मिसार्टन": "Telmisartan 40 mg", "मेटफॉर्मिन": "Metformin 500 mg",
    "मेटफार्मिन": "Metformin 500 mg", "ग्लिमेपिराइड": "Glimepiride 1 mg",
    "एटोरवास्टेटिन": "Atorvastatin 10 mg",
}  # fmt: skip

_STRENGTH = re.compile(r"\b(\d+)\s*(mg|एमजी)\b", re.IGNORECASE)


def aliases(catalog: list[str]) -> dict[str, str]:
    """Every phrase that names a catalogue medicine, longest phrases usable first."""
    table: dict[str, str] = {}
    for name in catalog:
        plain = re.sub(r"\(.*?\)", "", name).lower()
        plain = _STRENGTH.sub("", plain)
        table[" ".join(plain.replace("-", " ").split())] = name
    for source in (_MEDICINE_ALIASES, _REGISTER_ALIASES):
        for key, name in source.items():
            if name in catalog:
                table[unicodedata.normalize("NFC", key)] = name
    return table


# ---------------------------------------------------------------- tokenising


@dataclass
class _Token:
    kind: str  # medicine | unknown | number | verb | unit
    text: str
    value: int = 0
    name: str | None = None
    verb: str = ""
    score: float = 1.0
    clause: int = 0


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = "".join(str(unicodedata.digit(c)) if unicodedata.category(c) == "Nd" else c for c in text)
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)


def _words(clause: str) -> list[str]:
    # keep letters, combining marks (Devanagari vowel signs) and digits
    spaced = "".join(c if unicodedata.category(c)[0] in "LNM" else " " for c in clause)
    return re.sub(r"(?<=\d)(?=[^\d\s])|(?<=[^\d\s])(?=\d)", " ", spaced).split()


def _fuzzy(word: str, table: dict[str, str]) -> tuple[str, float] | None:
    if len(word) < 5 or word in VERBS or word in UNIT_WORDS or word in _FILLERS:
        return None
    singles = [k for k in table if " " not in k and len(k) >= 5]
    hit = process.extractOne(word, singles, scorer=fuzz.ratio, score_cutoff=78)
    return (table[hit[0]], hit[1] / 100) if hit else None


def _number(words: list[str], i: int) -> tuple[int, int] | None:
    """Read a number starting at `words[i]`: digits, or words such as "ek sau bees"
    and "one hundred twenty". Returns (value, words used)."""
    if words[i].isdigit():
        value, used = int(words[i]), 1
        if i + 1 < len(words) and words[i + 1] in MULTIPLIERS:
            value, used = value * MULTIPLIERS[words[i + 1]], 2
        return value, used
    total, current, used = 0, 0, 0
    while i + used < len(words):
        word = words[i + used]
        if word in MULTIPLIERS:
            scale = MULTIPLIERS[word]
            if scale >= 1000:
                total, current = total + max(current, 1) * scale, 0
            else:
                current = max(current, 1) * scale
        elif word in NUMBER_WORDS:
            n = NUMBER_WORDS[word]
            tens = current % 100
            if current and tens and not (tens % 10 == 0 and tens >= 20 and n < 10):
                break  # two separate numbers
            current += n
        else:
            break
        used += 1
    return (total + current, used) if used else None


def _tokenise(transcript: str, table: dict[str, str]) -> list[_Token]:
    tokens: list[_Token] = []
    phrases = sorted((k.split() for k in table), key=len, reverse=True)
    clauses = [c for c in _SEPARATORS.split(f" {_clean(transcript)} ") if c and c.strip()]
    for index, clause in enumerate(clauses):
        words = _words(clause)
        i = 0
        while i < len(words):
            match = next((p for p in phrases if words[i : i + len(p)] == p), None)
            if match is not None:
                name = table[" ".join(match)]
                i += len(match)
                # swallow a spoken strength ("metformin 500 mg") so it is not a quantity
                strength = _STRENGTH.search(name)
                if strength and i < len(words) and words[i] == strength.group(1):
                    i += 1
                    if i < len(words) and words[i] in ("mg", "एमजी"):
                        i += 1
                tokens.append(_Token("medicine", " ".join(match), name=name, clause=index))
                continue
            word = words[i]
            number = _number(words, i)
            if number is not None:
                value, used = number
                tokens.append(_Token("number", " ".join(words[i : i + used]), value=value, clause=index))
                i += used
                continue
            if word in VERBS:
                tokens.append(_Token("verb", word, verb=VERBS[word], clause=index))
            elif word in UNIT_WORDS:
                tokens.append(_Token("unit", word, clause=index))
            elif word not in _FILLERS:
                guess = _fuzzy(word, table)
                if guess:
                    tokens.append(_Token("medicine", word, name=guess[0], score=guess[1], clause=index))
                elif len(word) >= 3:
                    tokens.append(_Token("unknown", word, clause=index))
            i += 1
    return _drop_filler_verbs(tokens)


def _drop_filler_verbs(tokens: list[_Token]) -> list[_Token]:
    """"3 expire ho gaye" is one action: drop the trailing "gaye" after "expire"."""
    out: list[_Token] = []
    for token in tokens:
        if token.kind == "verb" and out and out[-1].kind == "verb" and out[-1].clause == token.clause:
            if out[-1].verb == WASTED or token.verb == ISSUED:
                continue
            if token.verb == WASTED:
                out[-1] = token
                continue
        out.append(token)
    return out


# ---------------------------------------------------------------- rules


def _split_mentions(tokens: list[_Token]) -> list[tuple[_Token | None, list[_Token]]]:
    """Group tokens under the medicine they belong to. An unfamiliar word opening a
    clause starts a new "not in catalogue" group."""
    groups: list[tuple[_Token | None, list[_Token]]] = [(None, [])]
    previous_clause = -1
    for token in tokens:
        opens_clause = token.clause != previous_clause
        previous_clause = token.clause
        head, body = groups[-1]
        if token.kind == "medicine":
            if head is None and body and not any(t.kind == "medicine" for t in body):
                groups[-1] = (token, body)  # "120 strip paracetamol aaye"
            else:
                groups.append((token, []))
        elif token.kind == "unknown":
            if opens_clause:
                groups.append((token, []))
            elif head is not None and head.kind == "unknown" and not body:
                head.text = f"{head.text} {token.text}"
        else:
            body.append(token)
    return [(h, b) for h, b in groups if h is not None or any(t.kind == "number" for t in b)]


def _pair(body: list[_Token]) -> tuple[dict[str, int], list[int]]:
    """Match numbers with verbs in either order ("120 aaye" or "received 120")."""
    totals = {RECEIVED: 0, ISSUED: 0, WASTED: 0}
    loose: list[int] = []
    pending: _Token | None = None
    for token in body:
        if token.kind not in ("number", "verb"):
            continue
        if pending is None:
            pending = token
        elif pending.kind != token.kind:
            number, verb = (pending, token) if pending.kind == "number" else (token, pending)
            totals[verb.verb] += number.value
            pending = None
        else:
            if pending.kind == "number":
                loose.append(pending.value)
            pending = token
    if pending is not None and pending.kind == "number":
        loose.append(pending.value)
    return totals, loose


def rule_parse(transcript: str, catalog: list[str], units: dict[str, str] | None = None) -> list[RegisterLine]:
    units = units or {}
    lines: list[RegisterLine] = []
    by_name: dict[str, RegisterLine] = {}
    for head, body in _split_mentions(_tokenise(transcript, aliases(catalog))):
        totals, loose = _pair(body)
        if not any(totals.values()) and not loose:
            continue
        name = head.name if head is not None and head.kind == "medicine" else None
        heard = head.text if head is not None else ""
        span = " ".join([heard, *(t.text for t in body)]).strip()
        unit = units.get(name or "", "") or next((t.text for t in body if t.kind == "unit"), "")
        line = RegisterLine(
            medicine_name=name,
            unit=unit,
            raw_span=span,
            confidence=0.9 if head is not None and head.score >= 0.99 else 0.75,
            **{k: min(v, MAX_UNITS) for k, v in totals.items()},
        )
        if name is None:
            line.note, line.confidence = f"not in catalogue: {heard or span}", 0.2
        elif loose:
            said = ", ".join(str(n) for n in loose)
            line.note, line.confidence = f"no action word heard for {said}: say aaye, diye or kharab", 0.3
        if name and name in by_name:
            merged = by_name[name]
            merged.received += line.received
            merged.issued += line.issued
            merged.wasted += line.wasted
            merged.raw_span = f"{merged.raw_span}; {line.raw_span}"
            merged.note = merged.note or line.note
            continue
        if name:
            by_name[name] = line
        lines.append(line)
    return lines


def spoken_numbers(transcript: str) -> set[int]:
    words = [w for c in _SEPARATORS.split(f" {_clean(transcript)} ") if c for w in _words(c)]
    found: set[int] = {int(w) for w in words if w.isdigit()}
    i = 0
    while i < len(words):
        number = _number(words, i)
        if number is None:
            i += 1
            continue
        found.add(number[0])
        i += number[1]
    return found


# ---------------------------------------------------------------- model

_SYSTEM = (
    "You extract a government health centre (PHC or CHC) staff member's spoken stock register entry (Hindi, "
    "Hinglish or English). Reply with JSON only, no prose, in this exact shape: "
    '{"lines": [{"medicine_name": string or null, "received": integer, "issued": integer, '
    '"wasted": integer, "raw_span": string}]}. medicine_name must be copied exactly from the '
    "allowed list, or null when the spoken medicine is not on it. Use only quantities that "
    "were said; never add, subtract or guess. aaye/mile/received mean received; "
    "diye/gaye/issued mean issued; kharab/expired/wasted mean wasted."
)


async def llm_parse(
    router, transcript: str, catalog: list[str], units: dict[str, str] | None = None
) -> list[RegisterLine]:
    """Strict model extraction. Raises ValueError on anything off-schema."""
    result = await router.chat_completion(
        messages=[
            {"role": "system", "content": f"{_SYSTEM}\nAllowed medicine names: {json.dumps(catalog)}"},
            {"role": "user", "content": transcript},
        ],
        tools=[],
        max_tokens=700,
        temperature=0.0,
    )
    text = (result.content or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("model reply was not JSON")
    rows = json.loads(text[start : end + 1]).get("lines")
    if not isinstance(rows, list) or not rows:
        raise ValueError("model reply had no lines")
    said = spoken_numbers(transcript)
    lines = []
    for row in rows:
        name = row.get("medicine_name")
        if name is not None and name not in catalog:
            raise ValueError(f"model named a medicine outside the catalogue: {name}")
        quantities = {k: int(row.get(k) or 0) for k in (RECEIVED, ISSUED, WASTED)}
        if any(v and v not in said for v in quantities.values()):
            raise ValueError("model returned a quantity that was not said")
        span = str(row.get("raw_span") or transcript)
        lines.append(
            RegisterLine(
                medicine_name=name,
                unit=(units or {}).get(name or "", ""),
                raw_span=span,
                confidence=0.9 if name else 0.2,
                note=None if name else f"not in catalogue: {span}",
                **quantities,
            )
        )
    return lines


async def parse(
    router, transcript: str, catalog: list[str], units: dict[str, str] | None = None
) -> tuple[list[RegisterLine], str]:
    """(lines, parser name). The model first when configured, else the rules."""
    if router is not None and router.configured:
        try:
            lines = await llm_parse(router, transcript, catalog, units)
            return lines, f"llm:{router.last_label}"
        except Exception as exc:
            logger.warning("model parse failed (%s); using the rule parser", exc)
    return rule_parse(transcript, catalog, units), "rules"
