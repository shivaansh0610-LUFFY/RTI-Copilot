"""Apply fix: one failed PIO-review check fixed on its own, changing the letter only there.

Three kinds (pio_review.fix_kind says which):
- instant: a line the Act itself supplies (the Section 6(1) opening, the Section 6(3) transfer
  line) goes in, or lines that hold only a blank ("Name: [Your name]") come out.
- detail: the one thing only the citizen knows: the period, picked from a fixed list so no
  date is ever made up, or the place, typed in.
- ai: anything else. The AI rewords just the points the check failed on (or, when the problem
  is not in a point, the letter), and its wording is kept only if it passes the same guards as
  the review's improved version, the check now passes, and no check that passed now fails.
  The citizen sees it before applying it.

Every fix comes back with the review of the fixed letter, from the fixed rules alone, so the
new score shows at once without another AI call.
"""

import difflib
import logging
import re

from app.schemas.review import AppliedFix, FixChange, FixKind
from app.services import llm
from app.services import pio_review as review
from app.services.pio_review import CHECKS, POINT_CHECK, is_hindi, points_of, rule_point_issues

logger = logging.getLogger(__name__)

AI_TRIES = 2


class FixRefused(Exception):
    """The fix cannot be made; the message says why, for the citizen."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


RTI_ACT_LINE = {
    "en": "I hereby request information under Section 6(1) of the Right to Information Act, 2005.",
    "hi": "मैं सूचना का अधिकार अधिनियम, 2005 की धारा 6(1) के अंतर्गत निम्नलिखित सूचना का अनुरोध करता/करती हूँ।",
}
TRANSFER_LINE = {
    "en": "If any of the requested information is held by another public authority, please transfer "
    "this application to it under Section 6(3) of the Act.",
    "hi": "यदि मांगी गई कोई सूचना किसी अन्य लोक प्राधिकरण के पास है, तो कृपया इस आवेदन को अधिनियम की "
    "धारा 6(3) के अंतर्गत उसे अंतरित करें।",
}
# The periods offered. A fixed list: the fix never writes a date the citizen did not choose.
PERIODS = {
    "LAST_6_MONTHS": ("the last 6 months", "पिछले 6 महीने"),
    "LAST_1_YEAR": ("the last 1 year", "पिछला 1 वर्ष"),
    "LAST_2_YEARS": ("the last 2 years", "पिछले 2 वर्ष"),
    "SINCE_WORK_BEGAN": ("since the work began", "कार्य शुरू होने से अब तक"),
}
PERIOD_LABEL = {"en": "Period of information", "hi": "सूचना की अवधि"}
PLACE_LABEL = {"en": "Location", "hi": "स्थान"}

# Lines the fixes look for when placing a new line.
_DETAIL_LINE = re.compile(r"^\s*(?:(?:location|period|address|place)\b|स्थान|सूचना की अवधि|अवधि)", re.IGNORECASE)
_SUBJECT_LINE = re.compile(r"^\s*(?:(?:subject|sub)\b|विषय)", re.IGNORECASE)
_SALUTATION = re.compile(r"^\s*(?:(?:sir|madam|respected|dear)\b|महोदय|आदरणीय)", re.IGNORECASE)
_SIGN_OFF = re.compile(
    r"^\s*(?:(?:yours|thank|thanking|regards|sincerely|signature|applicant)\b|name\s*:|भवदीय|धन्यवाद|प्रार्थी|आवेदक|नाम\s*:)",
    re.IGNORECASE,
)
_CONTINUATION = re.compile(r"^(?:\s+\S|[a-z])")  # an indented or lower-case line carries on the one above
_POINT_PREFIX = re.compile(r"^\s*\d{1,2}\s*[.)]\s+")


def apply_fix(text: str, check_id: str, *, detail: str | None, avoid: list[str], use_ai: bool) -> AppliedFix:
    text = text.strip()
    check = next(check for check in CHECKS if check.id == check_id)
    _, passed = review.rule_score(text)
    if passed[check_id]:
        raise FixRefused("This check already passes. Check again to see the latest review.", 409)

    kind = review.fix_kind(check_id, text, ai=use_ai)
    if kind is None:
        raise FixRefused(f"This one needs the AI, which is off on this server. Fix it by hand: {check.fix}", 409)
    language = "hi" if is_hindi(text) else "en"
    if kind == "ai":
        return _ai_fix(text, check_id, passed, avoid)
    if kind == "instant":
        fixed, summary = _instant(text, check_id, language)
    else:
        fixed, summary = _with_detail(text, check_id, detail, language)
    if not _fixes_it(fixed, check_id, passed):
        logger.warning("The %s fix did not pass the checks", check_id)
        raise FixRefused(f"We couldn't fix this one safely. Fix it by hand: {check.fix}")
    return _applied(text, fixed, kind, summary, use_ai=use_ai)


def _ai_fix(text: str, check_id: str, passed: dict[str, bool], avoid: list[str]) -> AppliedFix:
    """The AI's fix, asked for again once if its wording is unsafe or one already turned down."""
    turned_down = {_plain(item) for item in avoid}
    refused = FixRefused(_UNSAFE)
    for _ in range(AI_TRIES):
        try:
            fixed, summary = _reworded(text, check_id, avoid)
        except FixRefused as error:
            if error.status != 422:  # the AI itself failed: asking again at once won't help
                raise
            refused = error
            continue
        if not _fixes_it(fixed, check_id, passed):
            logger.warning("The AI's %s fix did not pass the checks", check_id)
            refused = FixRefused(_UNSAFE)
            continue
        if _plain(wording(_changes(text, fixed))) in turned_down:
            refused = FixRefused("The AI has no other wording right now. Use the one you have, or fix it by hand.")
            continue
        return _applied(text, fixed, "ai", summary, use_ai=True)
    raise refused


def _fixes_it(fixed: str, check_id: str, passed: dict[str, bool]) -> bool:
    """The check now passes, and no check that passed before fails."""
    _, now_passed = review.rule_score(fixed)
    return now_passed[check_id] and all(now_passed[other] for other in passed if passed[other])


def _plain(text: str) -> str:
    """For comparing wordings: case, spacing and a final full stop make no difference."""
    return " ".join(text.lower().split()).rstrip(".")


def _applied(text: str, fixed: str, kind: FixKind, summary: str, *, use_ai: bool) -> AppliedFix:
    return AppliedFix(
        text=fixed,
        kind=kind,
        summary=summary,
        changes=_changes(text, fixed),
        # The AI does not read it again, but what only the AI can fix stays on offer.
        review=review.review_draft(fixed, use_ai=False, offer_ai_fixes=use_ai),
    )


def wording(changes: list[FixChange]) -> str:
    """What a fix put in, as one text: what the page sends back in `avoid` for another wording."""
    return "\n".join(change.after for change in changes if change.after)


# --- instant and detail fixes ------------------------------------------------------------------


def _instant(text: str, check_id: str, language: str) -> tuple[str, str]:
    lines = text.split("\n")
    if check_id == "RTI_ACT":
        at = _before_requests(lines)
        return _insert(lines, at, RTI_ACT_LINE[language], paragraph=False), (
            "the Section 6(1) line was added before your requests."
        )
    if check_id == "TRANSFER":
        at = _after_requests(lines)
        return _insert(lines, at, TRANSFER_LINE[language], paragraph=True), (
            "the transfer line was added after your requests."
        )
    # NO_BLANKS, when every blank is on a line of its own.
    removed = sum(1 for line in lines if review._BLANK_LINE.match(line))
    return review.without_blank_lines(text), (
        f"{removed} {'line that was' if removed == 1 else 'lines that were'} only a blank "
        "came out. The portal asks for your name and address separately."
    )


def _with_detail(text: str, check_id: str, detail: str | None, language: str) -> tuple[str, str]:
    lines = text.split("\n")
    if check_id == "PERIOD":
        if detail not in PERIODS:
            raise FixRefused("Pick the period you mean, then apply the fix.")
        period = PERIODS[detail][0 if language == "en" else 1]
        line = f"{PERIOD_LABEL[language]}: {period}."
        return _insert(lines, _after_requests(lines), line, paragraph=False), f"the period was added: {period}."

    place = " ".join((detail or "").split()).rstrip(".")
    if len(place) < 3:
        raise FixRefused("Type the road, area or a landmark near it, then apply the fix.")
    if review._BLANK.search(place):
        raise FixRefused("Type the place itself, not a blank or placeholder.")
    line = f"{PLACE_LABEL[language]}: {place}"
    return _insert(lines, _after_requests(lines), line, paragraph=False), "the place was added after your requests."


def _before_requests(lines: list[str]) -> int:
    """Where the opening line goes: before the numbered points, and before a line that
    introduces them ("I request the following:"); with no points, after the subject line (and
    "Sir/Madam"), or else at the top."""
    points = _point_lines(lines)
    if points:
        at = points[0]
        if at > 0 and lines[at - 1].rstrip().endswith((":", "-")) and not _DETAIL_LINE.match(lines[at - 1]):
            at -= 1
        return at
    subject = next((index for index, line in enumerate(lines) if _SUBJECT_LINE.match(line)), None)
    if subject is None:
        return 0
    at = subject + 1
    while at < len(lines) and (not lines[at].strip() or _SALUTATION.match(lines[at])):
        at += 1
    return at


def _after_requests(lines: list[str]) -> int:
    """Where the period, the place and the transfer line go: after the last numbered point (and
    its wrapped lines, and any period or place lines after it); with no points, before the
    sign-off, or at the end."""
    points = _point_lines(lines)
    if points:
        at = points[-1] + 1
        while at < len(lines) and lines[at].strip() and (_CONTINUATION.match(lines[at]) or _DETAIL_LINE.match(lines[at])):
            at += 1
        return at
    for index, line in enumerate(lines):
        if _SIGN_OFF.match(line):
            while index > 0 and not lines[index - 1].strip():
                index -= 1
            return index
    return len(lines)


def _point_lines(lines: list[str]) -> list[int]:
    return [index for index, line in enumerate(lines) if review._POINT.match(line)]


def _insert(lines: list[str], at: int, new: str, *, paragraph: bool) -> str:
    """The text with `new` as a line at `at`. As its own paragraph (blank lines around it)
    only if the letter already sets its paragraphs apart that way."""
    before, after = lines[:at], lines[at:]
    block = [new]
    if paragraph and any(not line.strip() for line in lines):
        if before and before[-1].strip():
            block.insert(0, "")
        if after and after[0].strip():
            block.append("")
    return "\n".join(before + block + after).strip()


# --- AI fixes ----------------------------------------------------------------------------------

POINTS_PROMPT = """You help a citizen fix an RTI application to the Public Works Department, \
Government of NCT of Delhi, before they file it. The officer could refuse some of its numbered \
points: {problem}

Rewrite only the points listed below. Each one becomes one line that asks for specific records \
the office already holds (start like "Copy of", "Copies of" or "Details of"), so the officer \
has no such excuse. A question becomes the records that would hold its answer: for "why", the \
file notings and inspection reports; for "when", the work programme or the time fixed in the \
work order; for "who", the record naming the officer or contractor. Keep what each point is about: the same work, road, place and names. Never \
add a date, period, amount, number or name that is not already in the application, and never \
write a [placeholder] or a blank. Write in the same language as the application.

Respond with ONLY one JSON object, no prose, no markdown fences:
{{"points": [{{"number": <point number>, "text": "<the new point, without its number>"}}, ...]}}"""

LETTER_PROMPT = """You help a citizen fix an RTI application to the Public Works Department, \
Government of NCT of Delhi, before they file it. It has one problem: {problem}
How to fix it: {fix}

Write the whole application again with that problem fixed, changing as little as possible: \
leave every other line as it is. Keep every numbered point, in the same order, the location \
line, and every name, place and number. Never add a date, period, amount, number or name that \
is not already in the application, and never write a [placeholder] or a blank. Keep it under \
3,000 characters. Write in the same language as the application.

Respond with ONLY one JSON object, no prose, no markdown fences: {{"text": "<the whole application>"}}"""


def _reworded(text: str, check_id: str, avoid: list[str]) -> tuple[str, str]:
    check = next(check for check in CHECKS if check.id == check_id)
    problem = f"{check.label} fails. {check.why}"
    points = _points_failing(text, check_id)
    try:
        if points:
            return _reword_points(text, points, problem, avoid)
        return _reword_letter(text, check, problem, avoid)
    except FixRefused:
        raise
    except Exception:
        logger.warning("AI fix for %s failed", check_id, exc_info=True)
        raise FixRefused("The AI couldn't suggest a fix right now. Try again in a minute, or fix it by hand.", 503) from None


def _points_failing(text: str, check_id: str) -> dict[int, list[str]]:
    """The points this check failed on, with what the officer could say about each, when
    rewording them is enough to pass it; otherwise {} (the letter is reworded instead)."""
    if check_id not in set(POINT_CHECK.values()):
        return {}
    failing = {
        number: [review._officer_says(code) for code in codes if POINT_CHECK[code] == check_id]
        for number, codes in rule_point_issues(text).items()
    }
    failing = {number: says for number, says in failing.items() if says}
    if check_id == "ASKS_FOR_RECORDS":
        # An accusation outside the numbered points fails it too; rewording points won't do.
        outside = "\n".join(line for line in text.split("\n") if not review._POINT.match(line))
        if review._COMPLAINT.search(outside):
            return {}
    return failing


def _reword_points(text: str, failing: dict[int, list[str]], problem: str, avoid: list[str]) -> tuple[str, str]:
    current = dict(points_of(text))
    listed = "\n".join(
        f"- point {number}: {current[number]}\n  The officer could reply: {' / '.join(says)}"
        for number, says in sorted(failing.items())
    )
    user = f"Application:\n<<<\n{text}\n>>>\n\nPoints to rewrite:\n{listed}" + _avoid_note(avoid)
    payload = llm.complete_json(POINTS_PROMPT.format(problem=problem), user, max_tokens=3000)
    entries = payload.get("points") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        raise ValueError(f"Expected {{'points': [...]}}, got: {payload!r}")

    new: dict[int, str] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            continue
        try:
            number = int(entry.get("number"))
        except (TypeError, ValueError):
            continue
        if number in failing:
            new[number] = " ".join(_POINT_PREFIX.sub("", entry["text"]).split())
    if set(new) != set(failing) or not all(_point_ok(text, current[n], point) for n, point in new.items()):
        raise FixRefused(_UNSAFE)

    lines = text.split("\n")
    for index, line in enumerate(lines):
        match = review._POINT.match(line)
        if match and int(match.group(1)) in new:
            lines[index] = line[: match.start(2)] + new[int(match.group(1))]
    numbers = sorted(new)
    named = f"Point {numbers[0]} was" if len(numbers) == 1 else f"Points {', '.join(map(str, numbers[:-1]))} and {numbers[-1]} were"
    return "\n".join(lines), f"{named} reworded to ask for records."


def _point_ok(letter: str, old: str, point: str) -> bool:
    """A new point keeps to the letter: no number, period or blank of its own, and the same
    language."""
    if not 15 <= len(point) <= 1000 or point == old:
        return False
    if review._BLANK.search(point) or is_hindi(point) != is_hindi(letter):
        return False
    allowed = set(review._NUMBER.findall(letter)) | {"1", "3", "6", "2005"}
    if not set(review._NUMBER.findall(point)) <= allowed:
        return False
    return not (review._DURATION.search(point) and not review._DURATION.search(letter))


def _reword_letter(text: str, check: review.Check, problem: str, avoid: list[str]) -> tuple[str, str]:
    user = f"Application:\n<<<\n{text}\n>>>" + _avoid_note(avoid)
    payload = llm.complete_json(LETTER_PROMPT.format(problem=problem, fix=check.fix), user, max_tokens=6000)
    rewrite = payload.get("text") if isinstance(payload, dict) else None
    if not review.usable_rewrite(text, rewrite):
        raise FixRefused(_UNSAFE)
    return review._tidy(rewrite), LETTER_SUMMARY.get(check.id, "the AI reworded it.")


LETTER_SUMMARY = {
    "NUMBERED": "each request was put on its own numbered line.",
    "PORTAL_LIMIT": "it was shortened to fit the portal.",
    "NO_BLANKS": "the blanks were taken out.",
    "ASKS_FOR_RECORDS": "the accusations came out, and the questions now ask for records.",
}
_UNSAFE = (
    "The AI's wording didn't pass our safety checks (it has to keep every request, number and "
    "place, and add nothing of its own). Try again, or fix it by hand."
)


def _avoid_note(avoid: list[str]) -> str:
    if not avoid:
        return ""
    shown = "\n".join(f"- {wording}" for wording in avoid)
    return (
        f"\n\nThe citizen did not want these wordings; write a different one:\n{shown}\n"
        "Do not write any of them again, even with a word changed: ask for another kind of record "
        "that would hold the answer (for example file notings, inspection reports, complaint "
        "register entries, estimates, correspondence with the contractor)."
    )


def _changes(old: str, new: str) -> list[FixChange]:
    """The stretches of lines that differ, for showing the fix before and after it is applied."""
    before, after = old.split("\n"), new.split("\n")
    changes = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        taken = "\n".join(line for line in before[i1:i2] if line.strip())
        put = "\n".join(line for line in after[j1:j2] if line.strip())
        if taken or put:
            changes.append(FixChange(before=taken or None, after=put or None))
    return changes
