import typing

import pytest

from app.schemas.review import CheckId
from app.services import pio_fix, pio_review

from tests.test_pio_review import BAD, GOOD, MID

TRANSFER = pio_fix.TRANSFER_LINE["en"]
OPENING = pio_fix.RTI_ACT_LINE["en"]

LETTER = """To the Public Information Officer, PWD Delhi
Subject: Application under the Right to Information Act, 2005
I hereby request information under Section 6(1) of the Right to Information Act, 2005:
1. Why has the road outside my house not been repaired?
2. Copy of the work order for the road repair on Ring Road near Lajpat Nagar.
3. Copies of the Measurement Book entries for that work.
Asha Verma
14 Ring Road, New Delhi"""


def fix(text, check_id, *, detail=None, avoid=(), use_ai=True):
    return pio_fix.apply_fix(text, check_id, detail=detail, avoid=list(avoid), use_ai=use_ai)


def failed(review) -> list[str]:
    return [check.id for check in review.checks if not check.passed]


def fake_model(monkeypatch, payload):
    calls = []

    def complete_json(system, user, **kwargs):
        calls.append(user)
        if isinstance(payload, Exception):
            raise payload
        return payload

    monkeypatch.setattr(pio_fix.llm, "complete_json", complete_json)
    return calls


def test_the_check_ids_the_api_takes_are_the_checks():
    assert list(typing.get_args(CheckId)) == pio_review.CHECK_IDS


def test_each_failed_check_says_how_it_can_be_fixed():
    kinds = {check.id: check.fix_kind for check in pio_review.review_draft(BAD, use_ai=True).checks}

    assert kinds["RTI_ACT"] == kinds["TRANSFER"] == "instant"
    assert kinds["PERIOD"] == kinds["PLACE"] == "detail"
    assert kinds["ASKS_FOR_RECORDS"] == kinds["SPECIFIC"] == kinds["NO_PERSONAL_INFO"] == "ai"
    assert kinds["NO_BLANKS"] == "instant"  # "Name: [Your name]" is a line of its own
    assert kinds["NUMBERED"] is kinds["PORTAL_LIMIT"] is None  # they passed


def test_without_the_ai_only_the_fixes_that_need_no_ai_are_offered():
    kinds = {check.id: check.fix_kind for check in pio_review.review_draft(BAD, use_ai=False).checks}

    assert kinds["ASKS_FOR_RECORDS"] is None
    assert kinds["TRANSFER"] == "instant"


# --- instant -------------------------------------------------------------------------------------


def test_the_transfer_line_goes_after_the_requests_and_before_the_name():
    applied = fix(LETTER, "TRANSFER")

    lines = applied.text.split("\n")
    assert lines[lines.index(TRANSFER) - 1].startswith("3. ")
    assert lines[lines.index(TRANSFER) + 1] == "Asha Verma"
    assert applied.kind == "instant"
    assert applied.changes == [pio_fix.FixChange(before=None, after=TRANSFER)]
    assert "TRANSFER" not in failed(applied.review)
    assert applied.review.score == pio_review.rule_score(LETTER)[0] + 1


def test_the_opening_line_goes_before_the_line_that_introduces_the_requests():
    text = LETTER.replace(
        "I hereby request information under Section 6(1) of the Right to Information Act, 2005:",
        "I request the following:",
    ).replace("Subject: Application under the Right to Information Act, 2005", "Subject: Road repair")

    applied = fix(text, "RTI_ACT")

    lines = applied.text.split("\n")
    assert lines[lines.index(OPENING) + 1] == "I request the following:"
    assert "RTI_ACT" not in failed(applied.review)


def test_a_letter_with_paragraphs_gets_the_transfer_line_as_a_paragraph():
    text = "I hereby request information under the RTI Act.\n\n1. Copy of the work order for Ring Road.\n\nYours faithfully,\nAsha"

    applied = fix(text, "TRANSFER")

    assert f"Ring Road.\n\n{TRANSFER}\n\nYours faithfully" in applied.text


def test_a_hindi_letter_gets_the_hindi_line():
    text = "सेवा में, लोक सूचना अधिकारी\n1. विकास मार्ग की मरम्मत के कार्य आदेश की प्रति।\n2. माप पुस्तिका की प्रविष्टियों की प्रति।"

    applied = fix(text, "TRANSFER")

    assert pio_fix.TRANSFER_LINE["hi"] in applied.text
    assert "TRANSFER" not in failed(applied.review)


def test_lines_that_are_only_blanks_come_out():
    applied = fix(GOOD + "\nName: [Your name]\nAddress: ______", "NO_BLANKS")

    assert applied.text == GOOD
    assert applied.review.score == 10
    assert applied.summary.startswith("2 lines that were only a blank")


def test_a_blank_inside_a_request_needs_the_ai():
    text = GOOD.replace("the last six months", "[period]")

    assert pio_review.fix_kind("NO_BLANKS", text, ai=True) == "ai"
    assert pio_review.fix_kind("NO_BLANKS", text, ai=False) is None


def test_after_a_fix_the_ai_fixes_are_still_on_offer():
    kinds = {check.id: check.fix_kind for check in fix(LETTER, "TRANSFER").review.checks if not check.passed}
    assert kinds == {"PERIOD": "detail", "ASKS_FOR_RECORDS": "ai", "SPECIFIC": "ai"}  # point 1 names no record

    without_ai = fix(LETTER, "TRANSFER", use_ai=False).review
    assert {check.id: check.fix_kind for check in without_ai.checks if not check.passed}["ASKS_FOR_RECORDS"] is None


def test_every_problem_of_a_letter_can_be_fixed_one_after_the_other(monkeypatch):
    fake_model(monkeypatch, {"points": [{"number": 1, "text": REWORDED}]})
    text = LETTER
    for check_id, detail in [("TRANSFER", None), ("ASKS_FOR_RECORDS", None), ("PERIOD", "LAST_1_YEAR")]:
        applied = fix(text, check_id, detail=detail)
        text = applied.text

    assert applied.review.score == 10
    for kept in ("Subject: Application under", "2. Copy of the work order", "3. Copies of the Measurement", "Asha Verma", "14 Ring Road"):
        assert kept in text


# --- one detail ----------------------------------------------------------------------------------


def test_the_period_comes_from_the_fixed_list():
    applied = fix(LETTER, "PERIOD", detail="LAST_1_YEAR")

    assert "Period of information: the last 1 year." in applied.text.split("\n")
    assert "PERIOD" not in failed(applied.review)
    assert applied.kind == "detail"


@pytest.mark.parametrize("detail", [None, "", "the last 3 years", "2019 to 2024"])
def test_a_period_not_on_the_list_is_refused(detail):
    with pytest.raises(pio_fix.FixRefused, match="Pick the period"):
        fix(LETTER, "PERIOD", detail=detail)


def test_the_place_the_citizen_types_goes_in_as_a_location_line():
    text = "I hereby request information under Section 6(1) of the RTI Act.\n1. Copy of the work order for the road repair for the last 1 year."

    applied = fix(text, "PLACE", detail="  Ring Road,   near Lajpat Nagar. ")

    assert applied.text.split("\n")[-1] == "Location: Ring Road, near Lajpat Nagar"
    assert "PLACE" not in failed(applied.review)


@pytest.mark.parametrize("detail", [None, " a ", "[your road]"])
def test_an_empty_place_or_a_blank_is_refused(detail):
    text = "I hereby request information under the RTI Act.\n1. Copy of the work order for the road repair."
    with pytest.raises(pio_fix.FixRefused):
        fix(text, "PLACE", detail=detail)


def test_a_check_that_already_passes_is_not_fixed():
    with pytest.raises(pio_fix.FixRefused) as refused:
        fix(GOOD, "TRANSFER")
    assert refused.value.status == 409


# --- the AI --------------------------------------------------------------------------------------

REWORDED = "Copies of the inspection reports and file notings on the repair of the road outside 14 Ring Road."


def test_the_ai_rewords_only_the_point_the_check_failed_on(monkeypatch):
    calls = fake_model(monkeypatch, {"points": [{"number": 1, "text": REWORDED}]})

    applied = fix(LETTER, "ASKS_FOR_RECORDS")

    assert applied.text == LETTER.replace("Why has the road outside my house not been repaired?", REWORDED)
    assert applied.changes == [
        pio_fix.FixChange(before="1. Why has the road outside my house not been repaired?", after=f"1. {REWORDED}")
    ]
    assert applied.summary == "Point 1 was reworded to ask for records."
    assert applied.kind == "ai"
    assert "ASKS_FOR_RECORDS" not in failed(applied.review)
    assert applied.review.ai_used is False  # checked again on the fixed rules only
    assert "point 1: Why has the road" in calls[0]


def test_a_point_that_names_no_record_is_reworded_to_ask_for_one(monkeypatch):
    demand = "The road outside my house is dangerous and must be repaired at once."
    text = LETTER.replace("Why has the road outside my house not been repaired?", demand)
    calls = fake_model(monkeypatch, {"points": [{"number": 1, "text": REWORDED}]})

    applied = fix(text, "SPECIFIC")

    assert applied.text == text.replace(demand, REWORDED)
    assert "SPECIFIC" not in failed(applied.review)
    assert "does not make clear which records" in calls[0]


def test_a_point_given_back_with_its_number_is_not_numbered_twice(monkeypatch):
    fake_model(monkeypatch, {"points": [{"number": 1, "text": f"1. {REWORDED}"}]})

    assert f"\n1. {REWORDED}\n" in fix(LETTER, "ASKS_FOR_RECORDS").text


@pytest.mark.parametrize(
    "text",
    [
        "Copies of the inspection reports for the road outside 14 Ring Road for the last 2 years.",  # a period
        "Copies of the inspection reports for the 3 roads outside 14 Ring Road, work order 4471.",  # a new number
        "Copy of the inspection report for [road name].",  # a blank
        "Why has the road outside my house not been repaired?",  # the same point
        "Copy of it.",  # too short
    ],
)
def test_an_unsafe_wording_is_never_applied(monkeypatch, text):
    fake_model(monkeypatch, {"points": [{"number": 1, "text": text}]})

    with pytest.raises(pio_fix.FixRefused, match="safety checks"):
        fix(LETTER, "ASKS_FOR_RECORDS")


def test_a_wording_that_still_fails_the_check_is_not_applied(monkeypatch):
    fake_model(monkeypatch, {"points": [{"number": 1, "text": "Please explain the delay in repairing the road outside 14 Ring Road."}]})

    with pytest.raises(pio_fix.FixRefused, match="safety checks"):
        fix(LETTER, "ASKS_FOR_RECORDS")


def test_another_wording_tells_the_ai_which_one_was_turned_down(monkeypatch):
    calls = fake_model(monkeypatch, {"points": [{"number": 1, "text": REWORDED}]})

    with pytest.raises(pio_fix.FixRefused, match="no other wording"):
        fix(LETTER, "ASKS_FOR_RECORDS", avoid=[f"1. {REWORDED.lower()}"])  # the case makes no difference
    assert len(calls) == pio_fix.AI_TRIES
    assert f"did not want these wordings; write a different one:\n- 1. {REWORDED.lower()}" in calls[0]


OTHER = "Copies of the complaint register entries for the road outside 14 Ring Road."


@pytest.mark.parametrize("first", [REWORDED, "Copy of it."], ids=["turned down", "unsafe"])
def test_a_wording_that_cannot_be_used_is_asked_for_once_more(monkeypatch, first):
    answers = iter([first, OTHER])
    monkeypatch.setattr(
        pio_fix.llm, "complete_json", lambda system, user, **kwargs: {"points": [{"number": 1, "text": next(answers)}]}
    )

    assert f"1. {OTHER}" in fix(LETTER, "ASKS_FOR_RECORDS", avoid=[f"1. {REWORDED}"]).text


def test_when_the_ai_itself_fails_it_is_not_asked_again_at_once(monkeypatch):
    calls = fake_model(monkeypatch, RuntimeError("429 rate limit"))

    with pytest.raises(pio_fix.FixRefused):
        fix(LETTER, "ASKS_FOR_RECORDS")
    assert len(calls) == 1


def test_an_accusation_outside_the_points_has_the_letter_reworded(monkeypatch):
    rewritten = "\n".join(line for line in BAD.split("\n") if not line.startswith("Why have you"))
    rewritten = rewritten.replace("1. Why was the road not repaired?", "1. Copy of the inspection report on the road near my house.")
    rewritten = rewritten.replace("2. When will PWD repair it?", "2. Copy of the repair schedule for the road near my house.")
    fake_model(monkeypatch, {"text": rewritten})

    applied = fix(BAD, "ASKS_FOR_RECORDS")

    assert "negligence" not in applied.text
    assert "ASKS_FOR_RECORDS" not in failed(applied.review)
    assert any("pure negligence" in (change.before or "") for change in applied.changes)


def test_a_letter_that_drops_a_point_is_not_applied(monkeypatch):
    fake_model(monkeypatch, {"text": "\n".join(BAD.split("\n")[:3])})

    with pytest.raises(pio_fix.FixRefused, match="safety checks"):
        fix(BAD, "ASKS_FOR_RECORDS")


@pytest.mark.parametrize("payload", [RuntimeError("429 rate limit"), ["not", "an", "object"], {"points": "nope"}])
def test_when_the_ai_fails_the_citizen_is_told_to_try_again(monkeypatch, payload):
    fake_model(monkeypatch, payload)

    with pytest.raises(pio_fix.FixRefused, match="Try again in a minute") as refused:
        fix(MID, "NO_PERSONAL_INFO")
    assert refused.value.status == 503


def test_without_the_ai_a_rewording_fix_is_refused(monkeypatch):
    calls = fake_model(monkeypatch, {"points": []})

    with pytest.raises(pio_fix.FixRefused, match="Fix it by hand") as refused:
        fix(MID, "NO_PERSONAL_INFO", use_ai=False)
    assert refused.value.status == 409
    assert calls == []


# --- the endpoint --------------------------------------------------------------------------------


def test_the_endpoint_fixes_one_check_and_reviews_the_result(client):
    response = client.post("/review-draft/fix", json={"draftText": LETTER, "checkId": "TRANSFER"})

    assert response.status_code == 200
    body = response.json()
    assert TRANSFER in body["text"]
    assert body["kind"] == "instant"
    assert body["changes"] == [{"after": TRANSFER}]
    assert body["review"]["aiUsed"] is False
    assert next(check for check in body["review"]["checks"] if check["id"] == "TRANSFER")["passed"] is True


def test_the_endpoint_says_why_a_fix_was_refused(client):
    response = client.post("/review-draft/fix", json={"draftText": LETTER, "checkId": "PERIOD", "detail": "1990"})

    assert response.status_code == 422
    assert response.json()["detail"].startswith("Pick the period")


@pytest.mark.parametrize(
    "body",
    [
        {"draftText": LETTER, "checkId": "NOT_A_CHECK"},
        {"draftText": "", "checkId": "TRANSFER"},
        {"draftText": LETTER, "checkId": "PLACE", "detail": "x" * 151},
        {"draftText": LETTER, "checkId": "TRANSFER", "avoid": ["a"] * 6},
    ],
)
def test_the_endpoint_refuses_bad_input(client, body):
    assert client.post("/review-draft/fix", json=body).status_code == 422


def test_the_review_endpoint_sends_each_failed_checks_fix_kind(client):
    checks = client.post("/review-draft", json={"draftText": BAD}).json()["checks"]

    transfer = next(check for check in checks if check["id"] == "TRANSFER")
    passed = next(check for check in checks if check["passed"])
    assert transfer["fixKind"] == "instant"
    assert "fixKind" not in passed
