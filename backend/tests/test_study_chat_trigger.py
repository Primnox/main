"""Study from a chat: when a turn opens a lesson, offers one, or leaves Study
out (cognition/teaching.py, study/chat_offers.py).

One test per edge case in docs/study-chat-trigger.md. The classifier tests
need no runtime; the last few run real turns with a scripted model."""
from __future__ import annotations

import pytest

from primnox2.cognition import teaching
from primnox2.cognition.teaching import OFFER, OPEN, decide_reply, decide_request, reply_teaches

# A reply that teaches: long, in numbered steps, written as an explanation.
TEACHING_REPLY = """Here is how TCP congestion control works, step by step.

1. **Slow start.** The sender begins with a small congestion window and doubles it every round trip. Think of it as feeling out how much the network can carry before anything breaks.
2. **Congestion avoidance.** Once the window reaches a threshold, it grows by one segment per round trip instead of doubling. This means growth becomes cautious just when the network is likely near its limit.
3. **Detecting loss.** A timeout or three duplicate acknowledgements tells the sender a packet was dropped, which is why the sender treats loss as the signal that the path is full.
4. **Backing off.** The sender halves its window (or drops back to one segment after a timeout) and raises its threshold accordingly, then climbs again.

For example, on a busy home connection you can watch the window rise, fall, and rise again in a sawtooth shape. In short, TCP keeps probing for spare capacity and retreats as soon as the network pushes back, so many senders can share one link fairly without anyone coordinating them directly.
"""

SHORT_REPLY = "A mutex is a lock that lets only one thread at a time use a shared resource."

PROCEDURE_REPLY = """Sure, here's how to install Node on Windows:

1. Go to nodejs.org and download the LTS installer.
2. Run the installer and accept the defaults.
3. Open a new terminal and run `node -v` to check it worked.
4. Run `npm -v` too, because npm comes with Node.

That's it, for example you can now run `npx create-vite`. """ + "Extra detail. " * 60

CODE_REPLY = "Here's the fix:\n\n```python\n" + "x = compute(a, b)\n" * 60 + "```\n\nThis works because the index starts at zero."


# ── Plain asks open Study ───────────────────────────────────────────────────

@pytest.mark.parametrize("text, topic", [
    ("teach me AVL rotations", "AVL rotations"),
    ("Can you teach me about photosynthesis?", "Photosynthesis"),
    ("help me understand recursion", "Recursion"),
    ("I want to learn how public key encryption works", "Public key encryption"),
    ("explain binary search step by step", "Binary search"),
    ("walk me through how DNS resolution works", "DNS resolution"),
    ("make me a lesson on the French Revolution", "The French Revolution"),
])
def test_a_plain_ask_to_be_taught_opens_a_lesson(text, topic):
    d = decide_request(text)
    assert d.mode == OPEN
    assert d.topic == topic


@pytest.mark.parametrize("text, topic", [
    ("explain like I'm five how rainbows form", "Rainbows form"),
    ("explain black holes like I'm 5", "Black holes"),
    ("ELI5: quantum entanglement", "Quantum entanglement"),
    ("quantum tunnelling eli5", "Quantum tunnelling"),
])
def test_explain_like_im_five_opens_a_beginner_lesson(text, topic):
    d = decide_request(text)
    assert d.mode == OPEN
    assert d.topic.lower().startswith(topic.lower().split()[0])


@pytest.mark.parametrize("text", [
    "enséñame sobre la fotosíntesis",
    "quiero aprender cómo funcionan los agujeros negros",
    "apprends-moi la relativité",
    "insegnami la fotosintesi",
    "mujhe recursion samjhao",
    "मुझे गुरुत्वाकर्षण समझाओ",
])
def test_a_plain_ask_in_another_language_opens_a_lesson(text):
    assert decide_request(text).mode == OPEN


def test_teach_me_with_no_topic_does_not_open():
    assert decide_request("teach me this").mode is None
    assert decide_request("can you teach me?").mode is None


# ── Never a lesson ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "explain this error",
    "explain this error: TypeError: cannot read properties of undefined",
    "help me understand this traceback",
    "why does my code crash when I click save?",
    "explain this function",
    "explain the output above",
    "explain this regex ^\\d+$",
    "can you explain what this snippet does\n```js\nconst a = b ?? c\n```",
])
def test_explain_this_error_in_a_coding_chat_is_not_a_lesson(text):
    assert decide_request(text).mode is None
    assert decide_reply(text, TEACHING_REPLY).mode is None


@pytest.mark.parametrize("text", [
    "what is a mutex?",
    "what's an API",
    "define entropy",
    "what does ubiquitous mean?",
    "meaning of serendipity",
    "who was Ada Lovelace?",
])
def test_a_one_line_definition_question_is_not_a_lesson(text):
    assert decide_request(text).mode is None
    assert decide_reply(text, SHORT_REPLY).mode is None
    # Even when the model goes on at length, a definition stays a definition.
    assert decide_reply(text, TEACHING_REPLY).mode is None


@pytest.mark.parametrize("text", [
    "explain yourself",
    "explain what you did there",
    "why did you pick that option?",
    "explain your answer",
    "explain the joke",
])
def test_explaining_the_assistants_own_answer_is_not_a_lesson(text):
    assert decide_reply(text, TEACHING_REPLY).mode is None


@pytest.mark.parametrize("text", [
    "how do I install node on windows?",
    "how to reset my router",
    "what's the best way to cook rice",
])
def test_a_how_to_with_numbered_steps_is_not_a_lesson(text):
    assert decide_reply(text, PROCEDURE_REPLY).mode is None


@pytest.mark.parametrize("text", [
    "write an essay about photosynthesis",
    "summarize the French revolution in 3 bullets",
    "translate 'how does this work' into German",
])
def test_a_writing_task_whose_output_is_long_is_not_a_lesson(text):
    assert decide_reply(text, TEACHING_REPLY).mode is None


def test_a_mostly_code_reply_is_not_teaching():
    assert reply_teaches(CODE_REPLY) is False
    assert decide_reply("how does quicksort work?", CODE_REPLY, coding_chat=True).mode is None


# ── Context: incognito, Code sessions, declines ─────────────────────────────

def test_an_incognito_chat_never_opens_or_offers():
    assert decide_request("teach me recursion", incognito=True).mode is None
    assert decide_reply("how does TCP congestion control work?", TEACHING_REPLY,
                        incognito=True).mode is None


def test_a_code_session_never_opens_or_offers():
    assert decide_request("teach me recursion", code_session=True).mode is None
    assert decide_reply("how does TCP congestion control work?", TEACHING_REPLY,
                        code_session=True).mode is None


def test_a_chat_that_keeps_declining_stops_being_offered():
    q = "how does TCP congestion control work?"
    assert decide_reply(q, TEACHING_REPLY, declines=teaching.DECLINE_LIMIT - 1).mode == OFFER
    assert decide_reply(q, TEACHING_REPLY, declines=teaching.DECLINE_LIMIT).mode is None


def test_a_plain_ask_still_opens_after_declines():
    """Declines stop OFFERS. Someone typing "teach me X" is asking."""
    assert decide_request("teach me recursion").mode == OPEN


def test_a_turn_that_opened_study_is_not_offered_too():
    d = decide_reply("teach me TCP congestion control", TEACHING_REPLY, opened=True)
    assert d.mode is None


# ── Soft asks and the model teaching: an offer ──────────────────────────────

@pytest.mark.parametrize("text, topic", [
    ("how does TCP congestion control work?", "TCP congestion control"),
    ("explain how vaccines train the immune system", "Vaccines train the immune system"),
    ("why is the sky blue?", "The sky blue"),
    ("what's the difference between TCP and UDP?", "TCP and UDP"),
])
def test_a_soft_ask_answered_at_length_offers_a_lesson(text, topic):
    assert decide_request(text).mode is None          # not opened straight away
    d = decide_reply(text, TEACHING_REPLY)
    assert d.mode == OFFER
    assert d.topic.lower() == topic.lower()


def test_a_soft_ask_answered_in_a_line_offers_nothing():
    assert decide_reply("how does a mutex work?", SHORT_REPLY).mode is None


def test_the_model_teaching_unasked_offers_a_lesson():
    """No teaching words in the request; the reply's shape is the signal."""
    d = decide_reply("tcp congestion control", TEACHING_REPLY)
    assert d.mode == OFFER and d.topic == "Tcp congestion control"


def test_a_soft_ask_in_a_coding_chat_needs_a_teaching_reply():
    long_plain = "It works by keeping a pointer to the next node. " * 40
    assert decide_reply("how does a linked list work?", long_plain, coding_chat=True).mode is None
    assert decide_reply("how does a linked list work?", TEACHING_REPLY, coding_chat=True).mode == OFFER


def test_a_teaching_reply_in_another_language_is_recognised():
    reply = """Así funciona la fotosíntesis, paso a paso.

1. **La luz.** La clorofila absorbe la luz del sol en las hojas de la planta y la convierte en energía química que la célula puede usar más adelante.
2. **El agua.** Las raíces llevan agua hasta las hojas, donde se separa en hidrógeno y oxígeno, y el oxígeno sale al aire.
3. **El dióxido de carbono.** Entra por los estomas y se combina con el hidrógeno para formar glucosa en el ciclo de Calvin.
4. **La glucosa.** La planta la usa para crecer o la guarda como almidón para la noche.

Por ejemplo, una hoja al sol produce más oxígeno que una hoja a la sombra, porque recibe más luz para empezar todo el proceso. En resumen, la planta convierte luz, agua y aire en su propio alimento y nos deja el oxígeno que respiramos cada día sin pedir nada a cambio."""
    assert reply_teaches(reply) is True
    assert decide_reply("¿cómo funciona la fotosíntesis?", reply).mode == OFFER


def test_long_pasted_material_is_not_a_teaching_ask():
    pasted = "teach me " + "lorem ipsum dolor sit amet " * 40
    assert decide_request(pasted).mode is None


def test_empty_and_missing_text():
    assert decide_request("").mode is None
    assert decide_request(None).mode is None
    assert decide_reply(None, None).mode is None


# ── Through a real turn (scripted model) ────────────────────────────────────

from conftest import run_turn, wait_for_turn  # noqa: E402
from primnox2.chat import turns  # noqa: E402
from primnox2.study import chat_offers  # noqa: E402


def _notices(events, turn_id):
    return [(e["payload"]["code"], e["payload"]["message"])
            for e in events.of_kind("turn.notice", turn_id)
            if e["payload"]["code"].startswith("study_")]


OPEN_CALL = '<tool name="open_study">\n{"topic": "TCP congestion control"}\n</tool>'


def test_study_opens_when_the_model_decides_to(scripted, events, conversation):
    scripted(OPEN_CALL, "I opened a lesson for you.")
    tid = run_turn(conversation, "I have a networks exam tomorrow")
    assert wait_for_turn(tid) == "completed"
    # Opened once, and no "open as a lesson" button on top of it.
    assert _notices(events, tid) == [("study_open", "TCP congestion control")]


def test_a_plain_ask_the_model_did_not_open_gets_the_button(scripted, events, conversation):
    scripted(TEACHING_REPLY)
    tid = run_turn(conversation, "teach me TCP congestion control")
    assert wait_for_turn(tid) == "completed"
    assert _notices(events, tid) == [("study_offer", "TCP congestion control")]


def test_a_soft_ask_turn_offers_and_three_ignored_offers_stop_it(scripted, events, conversation):
    scripted(TEACHING_REPLY)
    q = "how does TCP congestion control work?"
    offered = []
    for _ in range(teaching.DECLINE_LIMIT + 1):
        tid = run_turn(conversation, q)
        assert wait_for_turn(tid) == "completed"
        offered.append(bool(_notices(events, tid)))
    # Three offers ignored in a row, then the fourth turn is left alone.
    assert offered == [True, True, True, False]
    chat_offers.accepted(conversation)
    tid = run_turn(conversation, q)
    wait_for_turn(tid)
    assert _notices(events, tid) == [("study_offer", "TCP congestion control")]


def test_the_offer_is_stored_with_the_reply(scripted, events, conversation):
    scripted(TEACHING_REPLY)
    tid = run_turn(conversation, "how does TCP congestion control work?")
    wait_for_turn(tid)
    blocks = [b for t in turns.get_history(conversation) if t["turn_id"] == tid
              for b in (t.get("assistant_message") or {}).get("blocks") or []]
    assert {"type": "notice", "code": "study_offer", "message": "TCP congestion control"} in blocks


def test_a_code_session_turn_never_mentions_study(scripted, events):
    from primnox2.coding import sessions
    import tempfile
    conv = sessions.create(tempfile.mkdtemp())["id"]
    scripted(OPEN_CALL, TEACHING_REPLY)
    tid = run_turn(conv, "teach me TCP congestion control")
    wait_for_turn(tid)
    assert _notices(events, tid) == []


def test_an_incognito_turn_never_mentions_study(scripted, events):
    conv = turns.create_conversation("x", incognito=True)["id"]
    scripted(OPEN_CALL, TEACHING_REPLY)
    tid = run_turn(conv, "teach me TCP congestion control")
    wait_for_turn(tid)
    assert _notices(events, tid) == []
