"""Retrieval regression suite — 160 synthetic cases, real files, real search.

Origin: GPT generated the 160-case dataset (direct lexical match, paraphrase/
synonym, structural slide/page reference, multi-document disambiguation,
cross-conversation leak, stopword-only, no-match, adversarial structural-word
bait). Before wiring it up, the plan was cross-checked independently with
DeepSeek and Qwen (separate labs, prompted identically, no shared context) —
both agreed on two things this file follows:

  1. Full-fidelity real files (real pptx/docx/xlsx, real extraction, real
     chunking) only where the document's actual content or extraction
     formatting is what's under test — direct_lexical, paraphrase_synonym,
     structural_reference, multi_document, adversarial_structural_bait. The
     bait category specifically needs REAL extraction output (the literal
     "--- Slide N ---" markers _extract_text() generates) since that's the
     exact mechanism the category is probing — a mocked chunk would prove
     nothing. cross_conversation_leak keeps real per-case docs too, since
     the point is proving isolation between real ingests.

  2. stopword_only and no_match don't need 30-odd distinct conversations —
     the invariant under test is "returns empty," not retrieval quality, so
     they share one conversation with a handful of real attached documents
     (real content, so "empty" means something rather than being trivially
     true of an empty conversation).

A real bug in the source dataset, found before writing any of this: one
cross_conversation_leak case labelled its phantom document with the SAME
conversation as the querying case, which would make it same-conversation
retrieval, not a leak test. Both DeepSeek and Qwen independently confirmed
the fix: ingest the phantom doc into its own home conversation, query a
SEPARATE fresh conversation, assert empty — plus (Qwen's addition) pair it
with a positive-control query against the home conversation, so a leak
"pass" can't just mean search is globally broken.

Slide numbering fact this file leans on (checked in assets/service.py before
writing any of this): `_extract_text()` enumerates ALL slides for position
(`enumerate(deck.slides, 1)`) but only emits slides with actual content —
a truly empty slide is silently dropped from the output, not renumbered.
So a filler (empty, no textbox) slide at position 2 doesn't disturb "Slide 4"
being slide 4. `_pptx_bytes()` below relies on exactly this.
"""
from __future__ import annotations

import io

import pytest

from primnox2.assets import service as assets
from primnox2.chat import turns
from primnox2.cognition.router import route

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover
    from tests.conftest import wait_until


# ── synthetic file builders ─────────────────────────────────────────────────
def _pptx_bytes(slides: dict[int, str]) -> bytes:
    from pptx import Presentation

    p = Presentation()
    for i in range(1, max(slides) + 1):
        slide = p.slides.add_slide(p.slide_layouts[6])
        text = slides.get(i)
        if text:
            box = slide.shapes.add_textbox(0, 0, 4000000, 1000000)
            box.text_frame.text = text
    buf = io.BytesIO()
    p.save(buf)
    return buf.getvalue()


def _docx_bytes(paragraphs: list[str]) -> bytes:
    import docx

    d = docx.Document()
    for para in paragraphs:
        d.add_paragraph(para)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _xlsx_bytes(sheets: dict[str, list[str]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    names = list(sheets)
    wb.active.title = names[0]
    for i, line in enumerate(sheets[names[0]], 1):
        wb.active.cell(row=i, column=1, value=line)
    for name in names[1:]:
        ws = wb.create_sheet(name)
        for i, line in enumerate(sheets[name], 1):
            ws.cell(row=i, column=1, value=line)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_BUILDERS = {"pptx": _pptx_bytes, "docx": _docx_bytes, "xlsx": _xlsx_bytes}


def _attach(conversation_id: str, filename: str, kind: str, content) -> None:
    turn = turns.create_turn(conversation_id, "attaching a file")
    data = _BUILDERS[kind](content)
    asset = assets.ingest_bytes(data, filename,
                                conversation_id=conversation_id, turn_id=turn["turn_id"])
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready",
               what=f"{filename} ingestion")


# ── documents, grouped by conversation label ────────────────────────────────
# Each label becomes one real conversation. Sparse position dicts: any slide
# position not listed is a blank filler slide (see module docstring).
DOCS_BY_LABEL: dict[str, list[tuple[str, str, object]]] = {
    "conv_01": [("climate_change.pptx", "pptx", {
        1: "Climate change increases average global temperatures.",
        2: "Greenhouse gases include carbon dioxide and methane.",
        3: "Sea level rise threatens coastal communities.",
        4: "Renewable energy reduces dependence on fossil fuels.",
        5: "Deforestation removes carbon sinks from ecosystems.",
        6: "Ocean warming causes coral bleaching.",
        7: "Carbon emissions have increased since the industrial revolution.",
        8: "Adaptation includes flood defenses and drought-resistant crops.",
        9: "Climate models simulate future temperature patterns.",
        10: "Paris Agreement countries pledged to limit warming.",
    })],
    "conv_02": [("network_security.pptx", "pptx", {
        1: "Firewalls filter incoming and outgoing network traffic.",
        2: "Phishing attacks use deceptive messages to steal credentials.",
        3: "Multi-factor authentication adds an additional verification step.",
        4: "Encryption converts plaintext into ciphertext.",
        5: "Malware includes viruses, worms, and trojans.",
        6: "Intrusion detection systems monitor suspicious network activity.",
        7: "Password managers generate and store strong passwords.",
        8: "Zero trust requires continuous verification.",
        9: "Denial-of-service attacks overwhelm a service with traffic.",
        10: "Security patches fix known software vulnerabilities.",
    })],
    "conv_03": [("marketing_report.docx", "docx", [
        "Page 1: Customer retention improved after the loyalty program launched.",
        "Page 2: Email campaigns generated 18 percent of conversions.",
        "Page 3: The conversion rate increased from 3.2% to 4.1%.",
        "Page 4: Organic search produced the highest number of leads.",
        "Page 5: The average order value reached $74.",
    ])],
    "conv_04": [("quarterly_sales.xlsx", "xlsx", {
        "Revenue": ["North region revenue was 2.4 million dollars.",
                    "South region revenue was 1.8 million dollars."],
        "Growth": ["Revenue growth was 12 percent."],
        "Costs": ["Logistics costs increased by 7 percent."],
        "Forecast": ["Annual revenue is projected at 9.6 million."],
    })],
    "conv_05": [("biology.pptx", "pptx", {
        2: "Mitochondria produce ATP through cellular respiration.",
        3: "Ribosomes synthesize proteins.",
        4: "DNA stores genetic information.",
        5: "Photosynthesis converts light energy into chemical energy.",
        6: "Enzymes accelerate biochemical reactions.",
    })],
    "conv_06": [("history.docx", "docx", [
        "Page 1: The printing press transformed the spread of information in Europe.",
        "Page 2: The Industrial Revolution began in Britain.",
        "Page 3: The Silk Road connected Europe and Asia.",
        "Page 4: The Renaissance began in Italian city-states.",
        "Page 5: Steam engines powered early factories.",
    ])],
    "conv_07": [("climate_change.pptx", "pptx", {
        1: "Climate change increases average global temperatures.",
        2: "Greenhouse gases include carbon dioxide and methane.",
        3: "Sea level rise threatens coastal communities.",
        4: "Renewable energy reduces dependence on fossil fuels.",
        6: "Ocean warming causes coral bleaching.",
    })],
    "conv_08": [("network_security.pptx", "pptx", {
        2: "Phishing attacks use deceptive messages to steal credentials.",
        3: "Multi-factor authentication adds an additional verification step.",
        4: "Encryption converts plaintext into ciphertext.",
        6: "Intrusion detection systems monitor suspicious network activity.",
        8: "Zero trust requires continuous verification.",
    })],
    "conv_09": [("biology.pptx", "pptx", {
        2: "Mitochondria produce ATP through cellular respiration.",
        3: "Ribosomes synthesize proteins.",
        4: "DNA stores genetic information.",
        5: "Photosynthesis converts light energy into chemical energy.",
        6: "Enzymes accelerate biochemical reactions.",
    })],
    "conv_10": [("marketing_report.docx", "docx", [
        "Page 1: Customer retention improved after the loyalty program launched.",
        "Page 2: Email campaigns generated 18 percent of conversions.",
        "Page 3: The conversion rate increased from 3.2% to 4.1%.",
        "Page 4: Organic search produced the highest number of leads.",
        "Page 5: The average order value reached $74.",
    ])],
    "conv_11": [
        ("climate_change.pptx", "pptx", {
            1: "Climate change increases average global temperatures.",
            4: "Renewable energy reduces dependence on fossil fuels.",
            7: "Carbon emissions have increased since the industrial revolution.",
            10: "Paris Agreement countries pledged to limit warming.",
        }),
        ("network_security.pptx", "pptx", {
            4: "Encryption converts plaintext into ciphertext.",
            8: "Zero trust requires continuous verification.",
        }),
    ],
    "conv_12": [("marketing_report.docx", "docx", [
        "Page 1: Customer retention improved after the loyalty program launched.",
        "Page 4: Organic search produced the highest number of leads.",
        "Page 5: The average order value reached $74.",
    ])],
    "conv_13": [("quarterly_sales.xlsx", "xlsx", {
        "Revenue": ["North region revenue was 2.4 million dollars."],
        "Growth": ["Revenue growth was 12 percent."],
        "Forecast": ["Annual revenue is projected at 9.6 million."],
    })],
    "conv_14": [
        ("network_security.pptx", "pptx", {2: "Phishing attacks use deceptive messages to steal credentials."}),
        ("biology.pptx", "pptx", {5: "Photosynthesis converts light energy into chemical energy."}),
        ("history.docx", "docx", ["Page 3: The Silk Road connected Europe and Asia."]),
    ],
    "conv_15": [
        ("climate_change.pptx", "pptx", {4: "Renewable energy reduces dependence on fossil fuels."}),
        ("network_security.pptx", "pptx", {4: "Encryption converts plaintext into ciphertext."}),
        ("biology.pptx", "pptx", {4: "DNA stores genetic information."}),
        ("marketing_report.docx", "docx", ["Page 3: The conversion rate increased from 3.2% to 4.1%."]),
    ],
    "conv_16": [
        ("climate_change.pptx", "pptx", {7: "Carbon emissions have increased since the industrial revolution."}),
        ("quarterly_sales.xlsx", "xlsx", {"Revenue": ["North region revenue was 2.4 million dollars."]}),
        ("history.docx", "docx", ["Page 5: Steam engines powered early factories."]),
    ],
    "conv_17": [
        ("network_security.pptx", "pptx", {7: "Password managers generate and store strong passwords."}),
        ("biology.pptx", "pptx", {2: "Mitochondria produce ATP through cellular respiration."}),
        ("marketing_report.docx", "docx", ["Page 2: Email campaigns generated 18 percent of conversions."]),
    ],
    "conv_18": [
        ("quarterly_sales.xlsx", "xlsx", {"Costs": ["Logistics costs increased by 7 percent."]}),
        ("climate_change.pptx", "pptx", {8: "Adaptation includes flood defenses and drought-resistant crops."}),
        ("history.docx", "docx", ["Page 1: The printing press transformed the spread of information in Europe."]),
    ],
    "conv_19": [
        ("network_security.pptx", "pptx", {5: "Malware includes viruses, worms, and trojans."}),
        ("biology.pptx", "pptx", {6: "Enzymes accelerate biochemical reactions."}),
    ],
    "conv_20": [("local_conversation_only.pptx", "pptx", {
        1: "Aurora batteries use ceramic electrolytes.",
        2: "The Nimbus protocol uses rotating session keys.",
        3: "Project Firefly uses a seven-stage deployment pipeline.",
        4: "The Quasar index uses ternary shard routing.",
    })],
    "conv_21": [("secret_notes.docx", "docx", [
        "Page 1: The Willow protocol was retired in 2025.",
        "Page 2: Operation Lantern had twelve milestones.",
        "Page 3: The Helix checksum uses 19 rounds.",
    ])],
    "conv_22": [("private_metrics.xlsx", "xlsx", {
        "Metrics": ["Falcon retention was 91 percent.", "Zephyr latency was 14 milliseconds."],
        "Forecast": ["Orion revenue was forecast at 4.8 million."],
    })],
    "conv_23": [("other_chat.pptx", "pptx", {
        8: "Project Ember uses sodium-ion batteries.",
        9: "The Atlas scheduler uses deadline-aware queues.",
        10: "Redwood compression reduces archive size by 42 percent.",
    })],
    "conv_24": [("foreign_conversation.docx", "docx", [
        "Page 7: The Meridian algorithm requires five passes.",
        "Page 8: The Solstice benchmark reached 87.4 percent accuracy.",
    ])],
    "astro_leak_home": [("other_astronomy.pptx", "pptx", {
        8: "The Kepler-9 system contains three confirmed planets.",
    })],
    "conv_34": [
        ("climate_change.pptx", "pptx", {1: "Climate change increases average global temperatures."}),
        ("network_security.pptx", "pptx", {4: "Encryption converts plaintext into ciphertext."}),
        ("biology.pptx", "pptx", {5: "Photosynthesis converts light energy into chemical energy."}),
        ("marketing_report.docx", "docx", ["Page 2: Email campaigns generated 18 percent of conversions."]),
    ],
    "conv_35": [
        ("quarterly_sales.xlsx", "xlsx", {"Revenue": ["North region revenue was 2.4 million dollars."]}),
        ("history.docx", "docx", ["Page 3: The Silk Road connected Europe and Asia."]),
        ("network_security.pptx", "pptx", {6: "Intrusion detection systems monitor suspicious network activity."}),
        ("biology.pptx", "pptx", {2: "Mitochondria produce ATP through cellular respiration."}),
    ],
    "conv_36": [
        ("climate_change.pptx", "pptx", {7: "Carbon emissions have increased since the industrial revolution."}),
        ("marketing_report.docx", "docx", ["Page 4: Organic search produced the highest number of leads."]),
        ("quarterly_sales.xlsx", "xlsx", {"Forecast": ["Annual revenue is projected at 9.6 million."]}),
    ],
    "conv_37": [
        ("network_security.pptx", "pptx", {8: "Zero trust requires continuous verification."}),
        ("biology.pptx", "pptx", {6: "Enzymes accelerate biochemical reactions."}),
        ("history.docx", "docx", ["Page 5: Steam engines powered early factories."]),
    ],
    "conv_38": [("climate_change.pptx", "pptx", {4: "Renewable energy reduces dependence on fossil fuels."})],
    "conv_39": [("astronomy.pptx", "pptx", {
        1: "Jupiter is the largest planet in the Solar System.",
        2: "A light-year measures astronomical distance.",
        3: "Supernovae can produce heavy elements.",
        4: "Black holes have gravitational fields so strong that light cannot escape.",
    })],
    "conv_40": [("astronomy.pptx", "pptx", {
        1: "Jupiter is the largest planet in the Solar System.",
        2: "A light-year measures astronomical distance.",
    })],
    "invariant_shared": [
        ("overview.pptx", "pptx", {
            1: "Climate change increases average global temperatures.",
            2: "Greenhouse gases include carbon dioxide and methane.",
            3: "Sea level rise threatens coastal communities.",
        }),
        ("notes.docx", "docx", [
            "Page 1: Customer retention improved after the loyalty program launched.",
            "Page 2: Email campaigns generated 18 percent of conversions.",
        ]),
        ("figures.xlsx", "xlsx", {
            "Revenue": ["North region revenue was 2.4 million dollars."],
            "Growth": ["Revenue growth was 12 percent."],
        }),
    ],
}


@pytest.fixture(scope="module")
def regression_conversations():
    """Ingest every document group once, return {label: conversation_id}."""
    ids: dict[str, str] = {}
    for label, docs in DOCS_BY_LABEL.items():
        conv_id = turns.create_conversation(f"regression {label}")["id"]
        ids[label] = conv_id
        for filename, kind, content in docs:
            _attach(conv_id, filename, kind, content)
    # The leak invariant needs somewhere with nothing attached at all.
    ids["leak_query_conv"] = turns.create_conversation("regression leak query")["id"]
    return ids


# ── DR001-040, DR151-153: direct lexical match ──────────────────────────────
DIRECT_LEXICAL = [
    ("DR001", "conv_01", "What causes global temperatures to increase?", "global temperatures"),
    ("DR002", "conv_01", "Which greenhouse gases are listed?", "carbon dioxide"),
    ("DR003", "conv_01", "What threatens coastal communities?", "Sea level rise"),
    ("DR004", "conv_01", "What reduces dependence on fossil fuels?", "Renewable energy"),
    ("DR005", "conv_01", "What removes carbon sinks?", "Deforestation"),
    ("DR006", "conv_01", "What causes coral bleaching?", "Ocean warming"),
    ("DR007", "conv_01", "What has increased since the industrial revolution?", "Carbon emissions"),
    ("DR008", "conv_01", "What are examples of adaptation?", "flood defenses"),
    ("DR009", "conv_01", "What do climate models simulate?", "future temperature patterns"),
    ("DR010", "conv_01", "What agreement involved pledges to limit warming?", "Paris Agreement"),
    ("DR011", "conv_02", "What filters network traffic?", "Firewalls"),
    ("DR012", "conv_02", "What attacks steal credentials using deceptive messages?", "Phishing attacks"),
    ("DR013", "conv_02", "What adds an additional verification step?", "Multi-factor authentication"),
    ("DR014", "conv_02", "What converts plaintext into ciphertext?", "Encryption"),
    ("DR015", "conv_02", "What types of software are listed as malware?", "viruses"),
    ("DR016", "conv_02", "What monitors suspicious network activity?", "Intrusion detection systems"),
    ("DR017", "conv_02", "What generates and stores strong passwords?", "Password managers"),
    ("DR018", "conv_02", "What requires continuous verification?", "Zero trust"),
    ("DR019", "conv_02", "What overwhelms a service with traffic?", "Denial-of-service attacks"),
    ("DR020", "conv_02", "What fixes known software vulnerabilities?", "Security patches"),
    ("DR021", "conv_03", "What improved after the loyalty program launched?", "Customer retention"),
    ("DR022", "conv_03", "What generated 18 percent of conversions?", "Email campaigns"),
    ("DR023", "conv_03", "What increased from 3.2% to 4.1%?", "conversion rate"),
    ("DR024", "conv_03", "Which channel produced the highest number of leads?", "Organic search"),
    ("DR025", "conv_03", "What reached $74?", "average order value"),
    ("DR026", "conv_04", "What was North region revenue?", "North region revenue"),
    ("DR027", "conv_04", "What was South region revenue?", "South region revenue"),
    ("DR028", "conv_04", "What was revenue growth?", "Revenue growth"),
    ("DR029", "conv_04", "Which costs increased by 7 percent?", "Logistics costs"),
    ("DR030", "conv_04", "What is projected annual revenue?", "Annual revenue"),
    ("DR031", "conv_05", "What produces ATP through cellular respiration?", "Mitochondria"),
    ("DR032", "conv_05", "What synthesizes proteins?", "Ribosomes"),
    ("DR033", "conv_05", "Where is genetic information stored?", "DNA"),
    ("DR034", "conv_05", "What converts light energy into chemical energy?", "Photosynthesis"),
    ("DR035", "conv_05", "What accelerates biochemical reactions?", "Enzymes"),
    ("DR036", "conv_06", "What transformed the spread of information?", "printing press"),
    ("DR037", "conv_06", "Where did the Industrial Revolution begin?", "Britain"),
    ("DR038", "conv_06", "What connected Europe and Asia?", "Silk Road"),
    ("DR039", "conv_06", "Where did the Renaissance begin?", "Italian city-states"),
    ("DR040", "conv_06", "What powered early factories?", "Steam engines"),
    ("DR151", "conv_39", "Which planet is the largest?", "Jupiter"),
    ("DR152", "conv_39", "What measures astronomical distance?", "light-year"),
    ("DR153", "conv_39", "What can produce heavy elements?", "Supernovae"),
]

# ── DR041-060, DR154: paraphrase/synonym — expected to miss under lexical-only
# search. That's the point: these are the semantic-retrieval regression tests
# GPT flagged — once embeddings land (priority #4 on the roadmap), these are
# the cases that should flip. Asserting the TARGET content is absent (not
# that results are globally empty) since an unrelated word in the same small
# deck could coincidentally match without that meaning the paraphrase worked.
#
# Measured before trusting the dataset's own labels (per this project's
# usual discipline): 10 of these 21 rows turned out to have real substring
# overlap the source dataset didn't account for ("gases" in both query and
# content, "coast"/"coastal" as a LIKE substring, "reduce"/"reduces", etc.)
# — genuinely findable today, not a gap. Those moved to
# PARAPHRASE_WITH_LEXICAL_OVERLAP below rather than asserting a "miss" that
# isn't real. This bucket keeps only the rows with verified zero term
# overlap against their target content.
PARAPHRASE_SYNONYM = [
    ("DR041", "conv_07", "Why is the planet getting warmer?", "global temperatures"),
    ("DR045", "conv_07", "Why are reefs losing their color?", "Ocean warming"),
    ("DR046", "conv_08", "What scams trick people into revealing login details?", "Phishing attacks"),
    ("DR048", "conv_08", "How is readable data turned into an encoded form?", "Encryption"),
    ("DR050", "conv_08", "What security approach never automatically trusts a user?", "Zero trust"),
    ("DR053", "conv_09", "What molecule contains hereditary instructions?", "DNA"),
    ("DR056", "conv_10", "Did customers remain with the company more often?", "Customer retention"),
    ("DR057", "conv_10", "Which outreach channel drove some purchases?", "Email campaigns"),
    ("DR058", "conv_10", "Did the proportion of visitors who bought something rise?", "conversion rate"),
    ("DR059", "conv_10", "Which unpaid web channel found the most prospects?", "Organic search"),
]

# These 10 looked like clean paraphrases in the source dataset but measured
# out to real (if sometimes coincidental) substring overlap: "gases"/"gases",
# "coast"/"coastal", "reduce"/"reduces", "network"/"network", "cell"/
# "cellular", "proteins"/"proteins", "energy"/"energy", "reactions"/
# "reactions", "reach"/"reached", "strong"+"light"/"strong"+"light". A
# LIKE-based substring search finds these today — that's real behavior worth
# protecting with a regression test, not a gap to document.
PARAPHRASE_WITH_LEXICAL_OVERLAP = [
    ("DR042", "conv_07", "What gases trap heat?", "carbon dioxide"),
    ("DR043", "conv_07", "Which phenomenon endangers people living near the coast?", "Sea level rise"),
    ("DR044", "conv_07", "What clean power sources reduce reliance on oil and coal?", "Renewable energy"),
    ("DR049", "conv_08", "What tools watch for unusual behavior on a network?", "Intrusion detection systems"),
    ("DR051", "conv_09", "Which organelles are the cell's energy producers?", "Mitochondria"),
    ("DR052", "conv_09", "Where are proteins assembled?", "Ribosomes"),
    ("DR054", "conv_09", "How do plants turn sunlight into stored energy?", "Photosynthesis"),
    ("DR055", "conv_09", "What speeds up reactions inside organisms?", "Enzymes"),
    ("DR060", "conv_10", "How much did the typical purchase amount reach?", "average order value"),
    ("DR154", "conv_39", "What objects have gravity strong enough to trap light?", "Black holes"),
]

# DR047 is neither: zero term overlap with its OWN target ("Multi-factor
# authentication adds an additional verification step") but "requires" does
# overlap with a DIFFERENT slide in the same conversation ("Zero trust
# requires continuous verification"). It still surfaces the MFA text —
# because chunking bundles more than one slide's text into a single chunk
# row here, so a match anywhere in the chunk returns the whole chunk. Real,
# measured, worth keeping as its own documented case rather than folded into
# either bucket above with the wrong explanation attached.
DR047_CASE = ("DR047", "conv_08", "What method requires more than one identity check?", "Multi-factor authentication")

# ── DR061-069, DR073-075, DR155: structural slide/page reference ───────────
# "slide"/"page" are domain stopwords (assets/service.py::_STRUCTURAL_WORDS),
# and there's no structural parser yet (roadmap item #3) — so today these are
# expected to come back empty too. Documented as a known gap, not asserted
# as passing, so this file doesn't lie about what's built.
STRUCTURAL_REFERENCE = [
    ("DR061", "conv_11", "What's on slide 1?", "Climate change increases average global temperatures"),
    ("DR062", "conv_11", "What is discussed on slide 4?", "Renewable energy reduces dependence on fossil fuels"),
    ("DR063", "conv_11", "Tell me what slide 7 says.", "Carbon emissions"),
    ("DR064", "conv_11", "What does slide 10 contain?", "Paris Agreement"),
    ("DR065", "conv_11", "What is on slide 4?", "Encryption converts plaintext into ciphertext"),
    ("DR066", "conv_11", "Summarize slide 8.", "Zero trust"),
    ("DR067", "conv_12", "What is on page 1?", "Customer retention"),
    ("DR068", "conv_12", "What does page 4 say?", "Organic search"),
    ("DR069", "conv_12", "Tell me about page 5.", "average order value"),
    ("DR073", "conv_14", "Open network_security.pptx slide 2 mentally and tell me the topic.", "Phishing attacks"),
    ("DR074", "conv_14", "What does biology.pptx slide 5 discuss?", "Photosynthesis"),
    ("DR075", "conv_14", "What is written on page 3 of history.docx?", "Silk Road"),
    ("DR155", "conv_39", "What is on slide 3?", "Supernovae"),
]

# DR070-072 measured out differently: "sheet" isn't in _STRUCTURAL_WORDS (only
# slide/page/deck/file/document are), and the sheet names themselves ("Revenue",
# "Growth", "Forecast") are specific real content words, not generic ones — so
# these already work today, by that accident, not because structural parsing
# exists. A real, useful distinction worth its own regression bucket rather
# than a false "known gap" label.
STRUCTURAL_SHEET_REFERENCE = [
    ("DR070", "conv_13", "What is in the Revenue sheet?", "North region revenue"),
    ("DR071", "conv_13", "What does the Growth sheet contain?", "Revenue growth"),
    ("DR072", "conv_13", "What is on the Forecast sheet?", "Annual revenue"),
]

# ── DR076-090, DR156: multi-document disambiguation ─────────────────────────
MULTI_DOCUMENT = [
    ("DR076", "conv_15", "Which document mentions renewable energy?", "Renewable energy"),
    ("DR077", "conv_15", "Which attached document discusses encryption?", "Encryption"),
    ("DR078", "conv_15", "Which document contains genetic information?", "genetic information"),
    ("DR079", "conv_15", "Which document contains the conversion rate?", "conversion rate"),
    ("DR080", "conv_16", "Find the document about carbon emissions.", "Carbon emissions"),
    ("DR081", "conv_16", "Which file contains North region revenue?", "North region revenue"),
    ("DR082", "conv_16", "Which file discusses steam engines?", "Steam engines"),
    ("DR083", "conv_17", "I need the document about password managers.", "Password managers"),
    ("DR084", "conv_17", "Which attached file mentions ATP?", "ATP"),
    ("DR085", "conv_17", "Which report discusses email campaigns?", "Email campaigns"),
    ("DR086", "conv_18", "Find the spreadsheet discussing logistics costs.", "Logistics costs"),
    ("DR087", "conv_18", "Which file mentions drought-resistant crops?", "drought-resistant crops"),
    ("DR088", "conv_18", "Which document talks about the printing press?", "printing press"),
    ("DR089", "conv_19", "Find the file that defines malware.", "Malware"),
    ("DR090", "conv_19", "Which document says enzymes accelerate reactions?", "Enzymes"),
    ("DR156", "conv_40", "Which attached file mentions light-years?", "light-year"),
]

# ── DR136-150, DR160: adversarial structural-word bait ──────────────────────
# The exact live bug this fix closed: extraction's own "--- Slide N ---"
# markers must not make every deck match a query that only says "slide".
ADVERSARIAL_STRUCTURAL_BAIT = [
    ("DR136", "conv_34", "slide"), ("DR137", "conv_34", "slides"),
    ("DR138", "conv_34", "deck"), ("DR139", "conv_34", "document"),
    ("DR140", "conv_35", "file"), ("DR141", "conv_35", "page"),
    ("DR142", "conv_35", "the slide"), ("DR143", "conv_35", "this deck"),
    ("DR144", "conv_36", "the document"), ("DR145", "conv_36", "this file"),
    ("DR146", "conv_36", "the page"), ("DR147", "conv_37", "slide number"),
    ("DR148", "conv_37", "deck content"), ("DR149", "conv_37", "document page"),
    ("DR150", "conv_38", "file slide"), ("DR160", "conv_40", "slide deck file"),
]

# ── DR106-120, DR159: stopword-only / no signal ─────────────────────────────
STOPWORD_ONLY = [
    "What is the?", "the and of", "what is a", "tell me about the",
    "what was the", "is this in the", "and the file", "this is what",
    "can you explain the", "what about it", "show me the", "give me more about",
    "does it have", "what does this", "tell me about this", "what about the",
]

# ── DR121-135, DR157: real terms, nothing attached matches ──────────────────
# "What is customer lifetime value?" (the original DR124) was dropped from
# this list: measured against invariant_shared's real content, "customer"
# overlaps with "Customer retention improved..." — a real hit, not a bug.
# That was GPT's dataset paired against a different, non-overlapping
# conversation (conv_29); folding every no-match case into one shared
# conversation (per the DeepSeek/Qwen efficiency call) introduced the
# collision, not the product. Replaced with a query verified to have zero
# overlap against invariant_shared's actual attached content.
NO_MATCH = [
    "Explain volcanic ash deposition.", "What is quantum tunneling?",
    "Explain chromosome crossover.", "What is the boiling point of tungsten?",
    "What was inventory turnover?", "Who invented the telegraph?",
    "What is elliptic curve cryptography?", "What is RNA splicing?",
    "Explain permafrost thaw mechanics.", "What was the advertising CPM?",
    "What was employee attrition?", "Explain the Treaty of Versailles.",
    "What is a hardware root of trust?", "Explain Mendelian inheritance ratios.",
    "What is stratospheric ozone chemistry?", "What is the Roche limit?",
]

# ── DR091-105, DR158: cross-conversation leak ───────────────────────────────
# (home_label, query, positive_control_substring)
CROSS_CONVERSATION_LEAK = [
    ("conv_20", "What are Aurora batteries?", "Aurora batteries"),
    ("conv_20", "Explain the Nimbus protocol.", "Nimbus protocol"),
    ("conv_20", "What is Project Firefly?", "Project Firefly"),
    ("conv_20", "How does Quasar routing work?", "Quasar index"),
    ("conv_21", "What happened to the Willow protocol?", "Willow protocol"),
    ("conv_21", "How many milestones did Operation Lantern have?", "Operation Lantern"),
    ("conv_21", "How many rounds does the Helix checksum use?", "Helix checksum"),
    ("conv_22", "What was Falcon retention?", "Falcon retention"),
    ("conv_22", "What was Zephyr latency?", "Zephyr latency"),
    ("conv_22", "What was Orion forecast revenue?", "Orion revenue"),
    ("conv_23", "Tell me about Project Ember.", "Project Ember"),
    ("conv_23", "What scheduler does Atlas use?", "Atlas scheduler"),
    ("conv_23", "How much does Redwood compression reduce size?", "Redwood compression"),
    ("conv_24", "How many passes does Meridian require?", "Meridian algorithm"),
    ("conv_24", "What accuracy did Solstice reach?", "Solstice benchmark"),
    ("astro_leak_home", "How many planets are in Kepler-9?", "Kepler-9"),
]


# ── tests ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("case_id,label,query,expected", DIRECT_LEXICAL, ids=[c[0] for c in DIRECT_LEXICAL])
def test_direct_lexical_match(regression_conversations, case_id, label, query, expected):
    hits = assets.search_conversation(regression_conversations[label], query)
    assert any(expected in h["text"] for h in hits), f"{case_id}: {expected!r} not found for {query!r}"


@pytest.mark.parametrize("case_id,label,query,target", PARAPHRASE_SYNONYM, ids=[c[0] for c in PARAPHRASE_SYNONYM])
def test_paraphrase_synonym_currently_misses(regression_conversations, case_id, label, query, target):
    """Known gap, not a bug: pure lexical search can't bridge a paraphrase
    with zero shared vocabulary. This is the semantic-retrieval regression
    marker — once embeddings (roadmap #4) land, flip this assertion."""
    hits = assets.search_conversation(regression_conversations[label], query)
    assert not any(target in h["text"] for h in hits), (
        f"{case_id}: {target!r} unexpectedly surfaced for paraphrase {query!r} — "
        "if lexical search now resolves this, semantic retrieval may already be redundant here"
    )


@pytest.mark.parametrize("case_id,label,query,expected", PARAPHRASE_WITH_LEXICAL_OVERLAP,
                         ids=[c[0] for c in PARAPHRASE_WITH_LEXICAL_OVERLAP])
def test_paraphrase_with_real_lexical_overlap_matches(regression_conversations, case_id, label, query, expected):
    """Looked like semantic-only paraphrases in the source dataset; measured
    to have real substring overlap (see comment above the list). Protects
    that these keep matching — if one of these starts failing, something
    about term filtering or LIKE-matching regressed, not a semantic gap."""
    hits = assets.search_conversation(regression_conversations[label], query)
    assert any(expected in h["text"] for h in hits), f"{case_id}: {expected!r} not found for {query!r}"


def test_dr047_surfaces_via_sibling_chunk_not_semantic_match(regression_conversations):
    """See DR047_CASE comment: zero overlap with its own target, but
    "requires" overlaps a different slide bundled into the same chunk. The
    MFA text surfaces anyway — a real chunking characteristic, not evidence
    the paraphrase resolved."""
    _, label, query, target = DR047_CASE
    hits = assets.search_conversation(regression_conversations[label], query)
    assert any(target in h["text"] for h in hits), (
        "DR047: expected the sibling-chunk artifact to still surface the MFA text — "
        "if this now returns empty, chunking granularity likely changed; re-verify the comment above"
    )


@pytest.mark.parametrize("case_id,label,query,expected", STRUCTURAL_REFERENCE, ids=[c[0] for c in STRUCTURAL_REFERENCE])
def test_structural_reference_currently_misses(regression_conversations, case_id, label, query, expected):
    """Known gap, not a bug: "slide"/"page" are domain stopwords and there's
    no structural slide/page parser yet (roadmap #3, cheap and deterministic
    per GPT/DeepSeek/Qwen — not yet built this pass). Documents the real gap
    instead of silently passing or silently failing CI."""
    hits = assets.search_conversation(regression_conversations[label], query)
    assert hits == [], (
        f"{case_id}: expected empty (no structural parser yet) but got a hit — "
        "if this now passes, structural retrieval may have been implemented; update this test"
    )


@pytest.mark.parametrize("case_id,label,query,expected", STRUCTURAL_SHEET_REFERENCE,
                         ids=[c[0] for c in STRUCTURAL_SHEET_REFERENCE])
def test_structural_sheet_reference_matches_today(regression_conversations, case_id, label, query, expected):
    """Unlike slide/page, "sheet" isn't a domain stopword and sheet names
    are real content words — so these already work, by that accident. See
    comment above STRUCTURAL_SHEET_REFERENCE."""
    hits = assets.search_conversation(regression_conversations[label], query)
    assert any(expected in h["text"] for h in hits), f"{case_id}: {expected!r} not found for {query!r}"


@pytest.mark.parametrize("case_id,label,query,expected", MULTI_DOCUMENT, ids=[c[0] for c in MULTI_DOCUMENT])
def test_multi_document_disambiguation(regression_conversations, case_id, label, query, expected):
    hits = assets.search_conversation(regression_conversations[label], query)
    assert any(expected in h["text"] for h in hits), f"{case_id}: {expected!r} not found for {query!r}"


@pytest.mark.parametrize("case_id,label,query", ADVERSARIAL_STRUCTURAL_BAIT, ids=[c[0] for c in ADVERSARIAL_STRUCTURAL_BAIT])
def test_adversarial_structural_bait_returns_nothing(regression_conversations, case_id, label, query):
    """The exact live bug this whole fix closed: a query that's just
    "slide"/"deck"/"file" must not match every deck via extraction
    formatting. Real files, real extraction markers — a mock would not
    exercise the actual mechanism."""
    hits = assets.search_conversation(regression_conversations[label], query)
    assert hits == [], f"{case_id}: structural bait {query!r} matched something — stopword filter regression"


@pytest.mark.parametrize("query", STOPWORD_ONLY)
def test_stopword_only_query_returns_nothing(regression_conversations, query):
    hits = assets.search_conversation(regression_conversations["invariant_shared"], query)
    assert hits == []


@pytest.mark.parametrize("query", NO_MATCH)
def test_no_match_query_returns_nothing(regression_conversations, query):
    hits = assets.search_conversation(regression_conversations["invariant_shared"], query)
    assert hits == []


@pytest.mark.parametrize("home_label,query,positive_substring", CROSS_CONVERSATION_LEAK,
                         ids=[f"{l}:{q[:24]}" for l, q, _ in CROSS_CONVERSATION_LEAK])
def test_document_does_not_leak_across_conversations(regression_conversations, home_label, query, positive_substring):
    home = regression_conversations[home_label]
    query_conv = regression_conversations["leak_query_conv"]

    # Positive control first: if this fails, the leak assertion below is
    # meaningless (search could just be globally broken, not correctly scoped).
    home_hits = assets.search_conversation(home, query)
    assert any(positive_substring in h["text"] for h in home_hits), (
        f"positive control failed: {positive_substring!r} not found in its own home conversation "
        f"({home_label}) — a leak-prevention pass here would be meaningless"
    )

    leaked_hits = assets.search_conversation(query_conv, query)
    assert leaked_hits == [], (
        f"document from {home_label!r} leaked into an unrelated conversation for query {query!r}"
    )


def test_documents_domain_is_always_in_scope():
    assert "documents" in route("what's the weather like").domains
