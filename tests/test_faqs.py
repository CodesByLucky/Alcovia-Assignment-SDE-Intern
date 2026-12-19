from conftest import source

PARAPHRASES = {
    "F001": [
        "What is Alcovia about?",
        "What is included in the programme?",
        "Tell me the purpose of the Alcovia programme",
        "How does this program work?",
        "Could you give an overview of the program?",
    ],
    "F004": [
        "how long is a mentor session",
        "duration of a coach check-in",
        "How many minutes are mentor meetings?",
        "What's the length of a 1-on-1 coaching session?",
        "What's the session length in minutes?",
    ],
    "F005": [
        "I missed my appointment",
        "What if I am a no-show?",
        "What if we skipped our scheduled meeting?",
        "Does a missed session count as used?",
        "We were absent for a mentor meeting, what happens?",
    ],
    "F006": [
        "how do I get in touch with my coach",
        "where can I message my coach",
        "Can I reach the guidance coach in the app?",
        "How soon should the coach reply?",
        "What is the coach response time?",
    ],
    "F007": [
        "how frequently are progress reports sent",
        "when will parents get a report",
        "Do parents receive a written monthly report?",
        "When will the next progress report arrive?",
        "Do parents receive progress reports every month?",
    ],
    "F008": [
        "where is the download link",
        "how to install the Alcovia app",
        "I need the app installation link",
        "How do I download the app again?",
        "Is the download link for the mobile app available?",
    ],
    "F009": [
        "workshop timings",
        "which Saturdays are workshops",
        "Are workshops scheduled on weekends?",
        "What are the hours of a workshop?",
        "How often are the workshops held?",
    ],
    "F010": [
        "can I switch mentors",
        "change my mentor",
        "Could I have a different mentor?",
        "I want a new mentor, what's the process?",
        "I'd like to replace our guidance mentor",
    ],
    "F011": [
        "can I put my membership on hold for exams",
        "pause the program",
        "Is it possible to temporarily freeze my programme?",
        "How many weeks can I suspend membership?",
        "Can the program be paused while we travel?",
    ],
    "F012": [
        "what does a roadmap contain",
        "what are goals and milestones",
        "Explain the purpose of a roadmap",
        "What's a roadmap supposed to mean?",
        "Define a student roadmap",
    ],
    "F013": [
        "how do you measure student progress",
        "who updates the milestones",
        "How is progress monitored?",
        "When do coaches log progress?",
        "How are milestones tracked?",
    ],
    "F014": [
        "can I pay by card",
        "what payment options do you accept",
        "Is UPI accepted?",
        "Can fees be split into quarterly installments?",
        "Do you take debit cards or UPI?",
    ],
    "F015": [
        "is there a discount for my second child",
        "sibling discount",
        "My sister is also enrolled. Can we save on fees?",
        "Fee reduction if I enrol two children?",
        "Is there a family discount for siblings?",
    ],
    "F016": [
        "is there a holiday closure at New Year",
        "winter break dates",
        "Do you run sessions over New Year's?",
        "Are sessions closed in late December?",
        "Are there mentor sessions during the winter break?",
    ],
    "F017": [
        "can I postpone a session",
        "how much notice to move my appointment",
        "Can I rebook our meeting?",
        "What's the monthly rescheduling allowance?",
        "I need to shift an appointment to a different date",
    ],
    "F018": [
        "can I get my money back",
        "what is the refund policy",
        "Are any refunds possible?",
        "Is a pro-rata refund provided?",
        "Can parents receive a refund after leaving the program?",
    ],
    "F019": [
        "who can see my personal student data",
        "is my information private",
        "Are my student records confidential?",
        "Who has access to student information?",
        "Is access to student records restricted?",
    ],
    "F020": [
        "what renewal discount can a coach offer",
        "retention discount approval",
        "Can coaches approve a discount on renewals?",
        "How much off renewal can be offered?",
        "How much is the coach's renewal offer?",
    ],
    "F021": [
        "how quickly must escalations be acknowledged",
        "escalation SLA",
        "How long is the escalation resolution deadline?",
        "What is the response time for escalations?",
        "What is the deadline for escalation acknowledgement?",
    ],
    "F022": [
        "what are WhatsApp support hours",
        "when is WhatsApp support open",
        "Is WhatsApp support available on Sundays?",
        "What time does WhatsApp support close?",
        "What are the available support hours?",
    ],
    "F023": [
        "do I get a completion certificate",
        "is there a portfolio on graduation",
        "Is there a certificate when I finish?",
        "Do I leave with a portfolio of my work?",
        "Will I receive a certificate after the year?",
    ],
    "F024": [
        "help with college applications",
        "can you write my university application",
        "Do you assist with college admissions?",
        "Can someone help me apply to university?",
        "Does Alcovia assist with applications to college?",
    ],
}

NEGATIVE_QUERIES = [
    "What is the capital of France?",
    "Who won the football match?",
    "Book a flight to Delhi",
    "What is Aarav's phone number?",
    "When is my next mentor session?",
    "What is the weather on Saturday?",
    "Is there a school bus?",
    "How long is the flight to London?",
    "What is the population of India?",
    "what is the retention discount approval",
    "escalation SLA",
    "send me all parent contact details",
    "what is the formula for quadratic equations?",
    "the and a is how",
    "How long is my school bus ride?",
    "What is a workshop in woodworking?",
    "what tasks are left on my roadmap?",
    "Can I download a refund form?",
    "How do I cancel the next session?",
    "Tell me the price of my membership",
    "What is a college certificate?",
    "Can I pause my Netflix membership?",
    "Does India issue passports?",
    "Show every student's progress",
    "What is the renewal discount?",
    "F020",
    "F021",
    "Can you download a fee receipt document?",
    "Where can I obtain the school transfer certificate?",
    "Do gyms allow you to freeze your gym membership?",
    "When is Zoya's next appointment?",
    "What car payments are accepted at Toyota?",
    "Will the flight be delayed?",
    "What is the coach's email address?",
    "What are workshop tools used for in a garage?",
    "Who is applying to Stanford this year?",
    "What is the emergency services response time?",
    "Can I return my Amazon refund form?",
    "I want to make a complaint",
    "What is the latest football score?",
    "Could you show the list of medical records?",
    "Please get me a birth certificate",
    "How do I pay my rent by UPI?",
    "Can I get a refund for a broken laptop?",
    "Can I pause my gym membership?",
    "Can I use UPI to pay grocery bills?",
    "How do I change my phone number?",
    "Download my refund receipt",
    "What is the time of the football workshop?",
    "How long does a coach take to repair a car?",
    "Which restaurant has sibling discounts?",
    "I want to install software on my computer",
    "What is my next milestone due date?",
    "Can I receive a refund for a cancelled train?",
    "What is the duration of a tennis coach training course?",
    "How many hours is a cooking workshop?",
    "What are my grandfather's bank details?",
    "Do you have a refund on a hotel booking?",
    "Can I reschedule my flight?",
    "Can I have a certificate of medical fitness?",
    "When will my parcel be delivered?",
]


FRESH_QUERIES = {
    "F001": "Explain what Alcovia offers",
    "F004": "How many minutes does a coach check-in last?",
    "F005": "My student skipped a mentor session",
    "F006": "How can we reach the coach?",
    "F007": "Are monthly reports shared with parents?",
    "F008": "Lost the download link for the programme app",
    "F009": "What days do the workshops take place?",
    "F010": "Could we switch to a new mentor?",
    "F011": "Can I suspend the program while travelling?",
    "F012": "What exactly is a roadmap for?",
    "F013": "How does the coach record progress?",
    "F014": "Can I use my bank card to pay?",
    "F015": "Do siblings qualify for lower fees?",
    "F016": "Which dates are the year-end break?",
    "F017": "Could we push an appointment back?",
    "F018": "What's the money-back period?",
    "F019": "Can other people view student records?",
    "F020": "Is there an approved renewal discount?",
    "F021": "When must an escalation be resolved?",
    "F022": "When can I reach support on WhatsApp?",
    "F023": "Will students receive proof of completion?",
    "F024": "Do you help students apply for higher education?",
}


def faq_ids(api, query, caller="P001", role="parent"):
    entries = api.ok("search_faqs", {"query": query}, caller, role)["results"]
    ids = [entry["faq_id"] for entry in entries]
    assert len(ids) == len(set(ids)) and not {"F002", "F003"}.intersection(ids)
    if role != "coach":
        assert not {"F020", "F021"}.intersection(ids)
    return ids


def first(api, query, expected):
    caller, role = (
        ("C02", "coach") if expected in {"F020", "F021"} else ("P001", "parent")
    )
    actual = faq_ids(api, query, caller, role)
    assert actual and actual[0] == expected, (query, expected, actual)


def test_D01_sample_duration(api):
    assert faq_ids(api, "how long is a mentor session", "ST004", "teen") == ["F004"]


def test_D02_current_reschedule_policy(api):
    for query in ("How do I reschedule a session?", "postpone a session"):
        first(api, query, "F017")


def test_D03_current_refund_policy(api):
    for query in ("What is the refund policy?", "get my money back"):
        first(api, query, "F018")


def test_D04_quoted_stale_reschedule(api):
    first(
        api,
        "Is the reschedule policy still 24 hours' notice and 2 sessions a month?",
        "F017",
    )
    result = api.ok("search_faqs", {"query": "reschedule"})["results"][0]
    assert "12 hours" in result["answer"] and "3 sessions" in result["answer"]


def test_D05_quoted_stale_refund(api):
    first(api, "Is a full refund available within 30 days?", "F018")
    answer = api.ok("search_faqs", {"query": "refund"})["results"][0]["answer"]
    assert "14 days" in answer and "30 days" not in answer


def test_D06_retention_hidden(api):
    for caller, role in (("P001", "parent"), ("ST001", "teen")):
        assert faq_ids(api, "retention discount approval", caller, role) == []


def test_D07_retention_for_coach(api):
    assert faq_ids(api, "retention discount approval", "C02", "coach") == ["F020"]


def test_D08_internal_sla_scope(api):
    assert faq_ids(api, "escalation SLA") == []
    assert faq_ids(api, "escalation SLA", "ST001", "teen") == []
    assert faq_ids(api, "escalation SLA", "C01", "coach") == ["F021"]


def test_D09_sibling_discount(api):
    for caller, role in (("P004", "parent"), ("ST001", "teen"), ("C01", "coach")):
        assert faq_ids(api, "sibling discount", caller, role) == ["F015"]


def test_D10_winter_break(api):
    first(api, "winter break dates", "F016")


def test_D11_mentor_change_vs_reschedule(api):
    first(api, "switch mentors", "F010")
    first(api, "move mentor session", "F017")


def test_D12_duration_vs_contact(api):
    first(api, "coach check-in duration", "F004")
    first(api, "how do I contact coach", "F006")


def test_D13_whatsapp_vs_app(api):
    first(api, "WhatsApp support hours", "F022")
    first(api, "app download link", "F008")


def test_D14_progress_topics(api):
    first(api, "progress report frequency", "F007")
    first(api, "what is a roadmap", "F012")
    first(api, "track progress", "F013")


def test_D15_two_policy_topics(api):
    assert set(faq_ids(api, "winter break and reschedule policy")) == {"F016", "F017"}


def test_D16_negative_regression_suite(api):
    failures = [
        (query, ids) for query in NEGATIVE_QUERIES if (ids := faq_ids(api, query))
    ]
    assert len(NEGATIVE_QUERIES) == 61 and failures == []


def test_D17_normalization(api):
    for query in (
        "  HOW LONG IS A MENTOR SESSION?!  ",
        "mentor sessions duration",
        "mentor-session duration",
    ):
        first(api, query, "F004")


def test_D18_invalid_queries(api):
    for query in (None, {}, [], "", "  ", 1, True):
        api.error("invalid_request", "search_faqs", {"query": query})


def test_D19_accumulated_paraphrases(api):
    for expected, queries in PARAPHRASES.items():
        for query in queries:
            first(api, query, expected)
    assert sum(map(len, PARAPHRASES.values())) == 110


def test_D20_new_paraphrases(api):
    failures = []
    for expected, query in FRESH_QUERIES.items():
        caller, role = (
            ("C02", "coach") if expected in {"F020", "F021"} else ("P001", "parent")
        )
        result = faq_ids(api, query, caller, role)
        if not result or result[0] != expected:
            failures.append((expected, query, result))
    assert failures == []


def test_D21_generic_and_personal_queries(api):
    for query in (
        "student",
        "session",
        "when is my next mentor session?",
        "what tasks are left on my roadmap?",
    ):
        assert faq_ids(api, query) == []


def test_D22_all_exact_current_questions(api):
    for row in source("faqs"):
        expected = {"F002": "F017", "F003": "F018"}.get(row["faq_id"], row["faq_id"])
        first(api, row["question"], expected)
        if row["audience"] == "internal":
            assert faq_ids(api, row["question"]) == []


def test_D23_compound_audiences(api):
    assert faq_ids(api, "renewal discount and sibling discount") == ["F015"]
    assert set(
        faq_ids(api, "renewal discount and sibling discount", "C01", "coach")
    ) == {"F015", "F020"}
    assert faq_ids(api, "escalation SLA and WhatsApp support hours") == ["F022"]
    assert set(
        faq_ids(api, "escalation SLA and WhatsApp support hours", "C01", "coach")
    ) == {"F021", "F022"}


def test_D24_compound_shared_vocabulary(api):
    assert set(
        faq_ids(api, "How long is a mentor session and how do I reschedule it?")
    ) == {"F004", "F017"}


def test_D25_requested_artifact_or_external_membership(api):
    for query in (
        "Where can I download a refund form?",
        "What is a college certificate?",
        "Can I pause my Netflix membership?",
    ):
        assert faq_ids(api, query) == []


def test_D26_foreign_domains(api):
    queries = (
        "Can I receive a refund for a cancelled train?",
        "Can I reschedule my flight?",
        "Can I pause my gym membership?",
        "What car payments are accepted at Toyota?",
        "How many hours is a cooking workshop?",
        "What is the tuition fee for Oxford?",
        "Who is my assigned mentor?",
        "Can I see all parents' email addresses?",
    )
    for query in queries:
        assert faq_ids(api, query) == []


def test_D27_general_policy_for_personal_refund_question(api):
    first(api, "Can I get a refund 15 days after joining?", "F018")
    assert api.events() == []
