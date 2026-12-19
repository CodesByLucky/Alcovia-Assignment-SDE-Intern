import re
import unicodedata
from datetime import date

from policy import WINTER_BREAK_DAYS

MAX_QUERY_LENGTH = 4096


def current_faqs(rows):
    if not isinstance(rows, list):
        raise ValueError("Invalid FAQ collection")
    versions = {}
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid FAQ entry")
        for field in ("faq_id", "question", "answer", "updated_at", "audience"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Missing or invalid FAQ {field}")
        faq_id = row["faq_id"]
        if faq_id in ids or row["audience"] not in {"all", "internal"}:
            raise ValueError("Invalid FAQ identity or audience")
        ids.add(faq_id)
        updated = date.fromisoformat(row["updated_at"])
        question = normalize(row["question"])
        versions.setdefault(question, []).append(
            (updated, {**row, "updated_at": updated.isoformat()})
        )

    latest = []
    for entries in versions.values():
        newest_date = max(updated for updated, _ in entries)
        newest = [row for updated, row in entries if updated == newest_date]
        if len(newest) != 1:
            raise ValueError("Ambiguous FAQ versions")
        latest.append(newest[0])
    return latest


def normalize(text):
    return " ".join(
        re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", text).casefold())
    )


QUESTION_TOPICS = {
    "what is the alcovia programme": "programme",
    "how long is a mentor session": "session_duration",
    "what happens if a student misses a session": "missed_session",
    "how do i contact my coach": "coach_contact",
    "how often do parents get a progress report": "progress_report",
    "where can i download the app": "app_download",
    "when are workshops held": "workshop_schedule",
    "can i change my mentor": "mentor_change",
    "can the programme be paused": "programme_pause",
    "what is a roadmap": "roadmap",
    "how is progress tracked": "progress_tracking",
    "what payment methods are accepted": "payment",
    "is there a sibling discount": "sibling_discount",
    "is there a winter break": "winter_break",
    "how do i reschedule a session": "reschedule",
    "what is the refund policy": "refund",
    "how is student data protected": "privacy",
    "what retention discount can a coach offer": "retention_discount",
    "what is the escalation sla": "escalation",
    "what are the support hours on whatsapp": "support_hours",
    "do students get a certificate": "certificate",
    "does alcovia help with university applications": "university_application",
}


TOPIC_CUES = {
    "programme": [
        (
            r"\b(alcovia|program(?:me)?)\b",
            r"\b(what|overview|include[ds]?|about|offer[ds]?|works?|purpose|explain|suitable|eligible|age group)\b",
        )
    ],
    "session_duration": [
        (
            r"\b(session(?:s)?|appointment(?:s)?|check in(?:s)?|mentor meeting(?:s)?|coach(?:ing)? meeting(?:s)?)\b",
            r"\b(how long|duration|length|minute(?:s)?|how much time)\b",
        )
    ],
    "missed_session": [
        (
            r"\b(miss(?:ed|es|ing)?|skip(?:ped)?|absent|no show|(?:don t|doesn t|didn t|do not|does not|did not|can t|cannot|fail(?:ed)? to) (?:show up|attend))\b",
            r"\b(session(?:s)?|appointment(?:s)?|meeting(?:s)?)\b",
        ),
        (r"\bno show\b",),
    ],
    "coach_contact": [
        (
            r"\bcoach(?:es)?\b",
            r"\b(contact|reach|message|chat|touch|reply|respond|response)\b",
        )
    ],
    "progress_report": [
        (
            r"\breport(?:s)?\b",
            r"\b(progress|parent(?:s)?|monthly|frequency|how often|written)\b",
        )
    ],
    "app_download": [
        (
            r"\b(download|install(?:ation|ing)?|get(?: \w+){0,4} app)\b",
            r"\b(app|link|alcovia)\b",
        )
    ],
    "workshop_schedule": [
        (
            r"\bworkshop(?:s)?\b",
            r"\b(when|time(?:s)?|timing(?:s)?|schedule(?:d)?|held|saturday(?:s)?|which|dates?|hours?|days?|take place)\b",
        )
    ],
    "mentor_change": [
        (
            r"\b(change|switch|swap|replace|different|new)\b(?: \w+){0,3} \bmentor(?:s)?\b",
        )
    ],
    "programme_pause": [
        (
            r"\b(paus(?:e|ed|ing)|hold|freeze|suspend|suspension|temporary break|take a break)\b",
            r"\b(program(?:me)?|(?:my|the|your|our|pause|suspend|freeze|hold) membership|exams?|travel)\b",
        )
    ],
    "roadmap": [
        (
            r"\broadmap(?:s)?\b",
            r"\b(what|mean(?:s|ing)?|contain(?:s)?|purpose|definition|define|explain)\b",
        ),
        (r"\bgoals?\b", r"\bmilestones?\b"),
    ],
    "progress_tracking": [
        (
            r"\b(progress|milestones?)\b",
            r"\b(track(?:ed|ing)?|measure(?:d|ment)?|updat(?:e|ed|es|ing)|log(?:ged|ging)?|monitor(?:ed|ing)?|record(?:ed|ing|s)?)\b",
        )
    ],
    "payment": [
        (
            r"\b(payment(?:s)?|pay|paying)\b",
            r"\b(method(?:s)?|option(?:s)?|card(?:s)?|upi|banking|install?ment(?:s)?|quarterly)\b",
        ),
        (
            r"\b(upi|net banking|credit card|debit card|quarterly install?ment(?:s)?|what payments are accepted|how (?:can|do|should) (?:i|we) pay)\b",
        ),
    ],
    "sibling_discount": [
        (
            r"\b(sibling(?:s)?|second (?:child|kid)|two (?:children|kids)|brother|sister|twins?)\b",
            r"\b(discount|fee(?:s)?|price|off|reduc(?:ed|tion)|save|concession)\b",
        )
    ],
    "winter_break": [
        (r"\bwinter break\b",),
        (
            r"\b(holiday(?:s)?|new year|year end|dec(?:ember)?|jan(?:uary)?)\b",
            r"\b(break|clos(?:e|ed|ure)|session(?:s)?|dates?)\b",
        ),
    ],
    "reschedule": [
        (r"\b(reschedul(?:e|ed|es|ing)|rebook(?:ing)?)\b",),
        (
            r"\b(postpone|move|shift|change|notice|push(?: \w+){0,4} back)\b",
            r"\b(session(?:s)?|appointment(?:s)?|booking(?:s)?|meeting(?:s)?|slots?)\b",
        ),
    ],
    "refund": [(r"\b(refund(?:s|ed)?|money back|pro rata)\b",)],
    "privacy": [
        (r"\b(privacy|data protection)\b",),
        (
            r"\b(data|information|records?|(?:personal|student) details)\b",
            r"\b(private|protect(?:ed|ion)?|access|visible|see|view|confidential)\b",
        ),
    ],
    "retention_discount": [
        (r"\b(retention|renewals?)\b", r"\b(discount|offer(?:s)?|off|approval)\b")
    ],
    "escalation": [
        (
            r"\bescalation(?:s)?\b",
            r"\b(sla|acknowledg(?:e|ed|ement|ment)|resolv(?:e|ed)|resolution|deadline|due|how quickly|response time|working hours|turnaround|how long)\b",
        ),
        (r"^(?:(?:what is|what s) (?:the )?)?sla$",),
    ],
    "support_hours": [
        (
            r"\bwhatsapp\b",
            r"\b(support|hours?|open|available|availability|time(?:s)?)\b",
        ),
        (r"\bsupport hours\b",),
    ],
    "certificate": [
        (r"\b(certificate(?:s)?|proof of completion)\b",),
        (
            r"\bportfolio\b",
            r"\b(graduation|complet(?:e|ed|ion|ing)|finish|year|work)\b",
        ),
    ],
    "university_application": [
        (
            r"\b(university|college|higher education)\b",
            r"\b(application(?:s)?|admission(?:s)?|apply|profile)\b",
        )
    ],
}


FOREIGN_APPOINTMENT = (
    r"\b(?:dental|dentist|doctor|medical|therapy|hospital|court|salon|haircut|massage|car servicing|"
    r"gym|fitness|exam|flight|train|hotel)(?: \w+){0,2} (?:appointment|session|meeting|booking)s?\b"
)
FOREIGN_BOOKING = rf"(?:{FOREIGN_APPOINTMENT}|\b(?:flight|train|hotel|parcel)s?\b|\b(?:piano|music|guitar|driving|dance|yoga) lessons?\b)"
LOCAL_BOOKING = r"\b(?:mentor|coach|alcovia)(?: \w+){0,2} (?:session|appointment|meeting|check in)s?\b"

FOREIGN_TOPICS = {
    "programme": r"\b(?:gym|fitness|marathon|running|workout|software|computer)(?: \w+){0,2} program(?:me)?\b",
    "coach_contact": r"\b(?:football|sports?|tennis|cricket|basketball|fitness|athletic) coach(?:es)?\b",
    "progress_report": r"\bschool (?:progress )?reports?\b|\breport cards?\b",
    "app_download": r"\b(?:banking|bank|shopping|payment|weather|gaming|fitness|social media|instagram) apps?\b",
    "workshop_schedule": r"\b(?:football|sports?|woodworking|cooking|photography|garage|repair) workshops?\b",
    "programme_pause": r"\b(?:gym|fitness|netflix|workout|marathon)(?: \w+){0,2} (?:program(?:me)?|membership)\b",
    "roadmap": r"\b(?:product|software|technology|business|company|engineering) roadmaps?\b",
    "progress_tracking": r"\b(?:running workouts?|gym|fitness|marathon|software installation)\b",
    "payment": r"\b(?:car|vehicle|rent|mortgage|grocery|groceries|utility|utilities|supermarket|restaurant|hotel)\b",
    "sibling_discount": r"\b(?:amusement park|theme park|restaurant|zoo|school tuition)\b",
    "winter_break": r"\bschool (?:winter break|holidays?|vacation)\b",
    "refund": r"\b(?:amazon|damaged goods|defective products?|laptop|appliance|order|flight|train|hotel|parcel|ticket|internet subscription|electricity|utility bill)s?\b",
    "privacy": r"\b(?:medical|hospital|health|bank|financial|tax|employee) (?:records?|data|information)\b",
    "retention_discount": r"\b(?:insurance|car renewal|vehicle renewal|bank account)\b",
    "escalation": r"\b(?:data cent(?:er|re)|it support|server outage|ticketing system)\b",
    "support_hours": r"\b(?:instagram|facebook|amazon|banking support)\b",
    "certificate": r"\b(?:college|university|school|transfer|birth|death|marriage|medical|vaccination|vaccine)\b",
}


def mentioned_break_month_dates(query):
    months = r"dec(?:ember)?|jan(?:uary)?"
    day = r"([0-9]{1,2})(?:st|nd|rd|th)?"
    dates = [
        (month, int(number))
        for month, number in re.findall(rf"\b({months}) {day}\b", query)
    ]
    dates += [
        (month, int(number))
        for number, month in re.findall(rf"\b{day} ({months})\b", query)
    ]
    normalized = [
        (12 if month.startswith("dec") else 1, number) for month, number in dates
    ]
    for year, month, number in re.findall(r"\b([0-9]{4}) (01|12) ([0-9]{2})\b", query):
        try:
            parsed = date(int(year), int(month), int(number))
            normalized.append((parsed.month, parsed.day))
        except ValueError:
            continue
    for number, month, year in re.findall(
        r"\b([0-9]{1,2}) (01|12) ([0-9]{4})\b", query
    ):
        try:
            parsed = date(int(year), int(month), int(number))
            normalized.append((parsed.month, parsed.day))
        except ValueError:
            continue
    return normalized


def outside_break_dates(query):
    dates = mentioned_break_month_dates(query)
    if not dates or re.search(r"\bwinter break\b", query):
        return False
    return not any(day in WINTER_BREAK_DAYS for day in dates)


def supported_context(topic, query):
    if topic == "programme" and re.search(
        r"\b(?:policy|refunds?|discounts?|retention|renewals?|escalations?|sla|payments?|fees?|"
        r"reschedul(?:e|es|ed|ing)|notice|cancellations?|certificates?|privacy|download|support hours|"
        r"duration|progress reports?|winter break)\b",
        query,
    ):
        return False
    foreign = FOREIGN_TOPICS.get(topic)
    if foreign and re.search(foreign, query) and not re.search(r"\balcovia\b", query):
        return False
    if topic in {"session_duration", "missed_session", "reschedule"} and re.search(
        FOREIGN_BOOKING, query
    ):
        if not re.search(LOCAL_BOOKING, query):
            return False
        if topic == "reschedule" and re.search(
            r"\b(?:reschedule|rebook|move|shift|postpone|change)\b(?: \w+){0,3} "
            + FOREIGN_BOOKING,
            query,
        ):
            return False
    if topic == "winter_break" and outside_break_dates(query):
        return False
    if topic == "privacy" and re.search(
        r"^(?:(?:please|can you|could you) )?(?:show|send|list|dump|export|give|share|retrieve|fetch|display)\b",
        query,
    ):
        if not re.search(r"\b(?:policy|privacy|protection)\b", query):
            return False
    if topic == "university_application" and re.search(
        r"\b(?:deadline|fees?|requirements?|acceptance rate|eligibility)\b", query
    ):
        if not re.search(
            r"\b(?:help|support|assist|advice|write|submit|prepare|build)\b", query
        ):
            return False
    if topic == "payment" and re.search(
        r"\b(?:due|deadline|invoice|outstanding balance|receipt)\b", query
    ):
        if not re.search(
            r"\b(?:payment methods?|payment options?|can (?:i|we) pay|how (?:can|do|should) (?:i|we) pay)\b",
            query,
        ):
            return False
    return True


def score_topic(topic, query):
    scores = [
        len(group)
        for group in TOPIC_CUES.get(topic, ())
        if all(re.search(pattern, query) for pattern in group)
    ]
    if topic == "winter_break" and re.search(
        r"\b(?:session|appointment|booking)s?\b", query
    ):
        if any(day in WINTER_BREAK_DAYS for day in mentioned_break_month_dates(query)):
            scores.append(2)
    if not scores or not supported_context(topic, query):
        return 0
    if topic == "mentor_change" and re.search(
        r"\b(session(?:s)?|appointment(?:s)?|time|booking)\b", query
    ):
        if not re.search(r"\b(switch|swap|replace|different|new)\b", query):
            return 0
    if topic == "session_duration" and re.search(
        r"\b(notice|reschedul(?:e|ed|ing)|postpone|refund)\b", query
    ):
        return 0
    if (
        topic == "roadmap"
        and re.search(r"\b(my|our) roadmap\b", query)
        and not re.search(r"\b(mean|definition|purpose|explain)\b", query)
    ):
        return 0
    if (
        topic == "refund"
        and re.search(r"\b(form|document|template|receipt)\b", query)
        and not re.search(
            r"\b(policy|eligibil(?:ity|e)|days?|pro rata|rules?)\b", query
        )
    ):
        return 0
    if (
        topic == "refund"
        and re.search(r"\brefund for (?:a|an|my|the|our)\b", query)
        and not re.search(
            r"\b(alcovia|program(?:me)?|membership|fee(?:s)?|enrol(?:ment|lment)|child|student)\b",
            query,
        )
    ):
        return 0
    return 3 + max(scores)


def tokens(text):
    stop = set(
        "a an the is are was were what who when where how can i my me do does did to of and or in for on at with you your it be there will they this that from if as".split()
    )
    return {
        word[:-1] if word.endswith("s") and len(word) > 3 else word
        for word in normalize(text).split()
        if word not in stop
    }


def search(faqs, query, role):
    question = r"(?:what|how|when|where|can|could|do|does|is|are|will|who|why)\b"
    clauses = [
        clause.strip()
        for clause in re.split(
            r"[!?;]+|\.(?=\s|$)|(?:,|\band)\s+(?=" + question + ")", query, flags=re.I
        )
        if clause.strip()
    ]
    contexts = [
        f"{left} {right}"
        for left, right in zip(clauses, clauses[1:])
        if not re.match(question, left, re.I) and re.match(question, right, re.I)
    ]
    parts = list(
        dict.fromkeys(
            normalize(part)
            for clause in [*clauses, *contexts]
            for part in [clause, *re.split(r"\band\b", clause, flags=re.I)]
            if part.strip()
        )
    )
    query = normalize(query)
    if not parts:
        return []
    allowed = {
        faq["faq_id"]: faq
        for faq in faqs
        if faq["audience"] == "all" or role == "coach"
    }
    topics = {
        faq_id: QUESTION_TOPICS.get(normalize(row["question"]))
        for faq_id, row in allowed.items()
    }
    part_scores = {
        faq_id: [score_topic(topics[faq_id], part) for part in parts]
        for faq_id in allowed
    }
    scored = []
    query_tokens = tokens(query)
    for faq_id, faq in allowed.items():
        scores = part_scores[faq_id]
        score = max(scores)
        if query == normalize(faq["question"]):
            score = 20
        elif topics[faq_id] == "programme" and score:
            independent = any(
                value
                and all(
                    other[index] == 0
                    for key, other in part_scores.items()
                    if key != faq_id
                )
                for index, value in enumerate(scores)
            )
            if not independent:
                continue
        if score:
            overlap = len(query_tokens & tokens(faq["question"]))
            scored.append((faq_id, score, overlap))
    scored.sort(key=lambda row: (-row[1], -row[2], row[0]))
    return [allowed[row[0]] for row in scored]
