# Study from a chat: when a chat turns into teaching

A chat can open Study by itself. The behaviour is the hybrid the user chose on 2026-11-25:

- **A plain ask to be taught opens Study straight away.** Examples: "teach me X", "help me understand X", "explain X step by step", "ELI5 X", "walk me through how X works", "make me a lesson on X". The app switches to Study with the lesson building, and the chat reply goes on being written behind it. Under the reply, the chat says “X” is a lesson in Study and shows an **Open in Study** button.
- **When only the reply teaches, an offer appears under it.** There are two cases:
  - A softer ask ("explain X", "how does X work", "why is X", "what's the difference between X and Y") that gets a substantial answer.
  - A reply that reads as a step-by-step explanation of a concept, even when the request had no teaching words. The model is teaching.

  The offer reads "This could be a lesson: “X”" with **Open as a lesson** and **Not now** buttons.

## Where it lives

| Piece | File |
|---|---|
| Classifier (rules, no model call) | `backend/primnox2/cognition/teaching.py` |
| Notices and decline count per chat | `backend/primnox2/study/chat_offers.py`, table `study_chat_offers` |
| Hook into the chat turn | `backend/primnox2/kernel/scheduler.py`: `on_request` before the model runs, `on_reply` before the turn completes |
| Accept and decline endpoints | `POST /chat-offers/{conversation_id}/accept` and `/decline` (`study/routes.py`) |
| Opening Study | `App.tsx` (live `study_open` event), `ChatView.tsx` (the offer card), `StudyView.tsx` (`startTopic`: reopen a lesson on the same topic, or start one) |
| Tests | `backend/tests/test_study_chat_trigger.py` |

Both signals are ordinary turn notices (`study_open` and `study_offer`), and each notice's message is the topic. They are stored with the reply, so a reopened chat still shows them. Study is only switched to from the **live** event while the turn is running. Reopening a chat or replaying events after a reconnect never opens Study again.

The app makes the lesson, not the backend. It reuses a lesson that already has the same topic, so pressing the button twice opens the same lesson.

## Edge cases

| Case | What happens | Why | Test |
|---|---|---|---|
| "explain this error", a stack trace, "why does my code crash" | Nothing | The person wants the error fixed, not a lesson. Debugging words, pasted code, or "this/that/my + code/error/output/…" rule it out. | `test_explain_this_error_in_a_coding_chat_is_not_a_lesson` |
| "explain the output above", "the code you just wrote" | Nothing | It's about something on screen, not a concept. | same |
| Soft ask in a chat that has been about code | An offer only if the reply really teaches (steps, explanation cues). A long plain answer gets nothing. | A coding chat asks "how does X work" about its own code all the time. | `test_a_soft_ask_in_a_coding_chat_needs_a_teaching_reply` |
| Mostly-code reply | Nothing | A code answer isn't a lesson. | `test_a_mostly_code_reply_is_not_teaching` |
| "explain like I'm five X", "ELI5: X", "X eli5" | Opens a beginner lesson on X | It's an explicit ask to be taught simply. | `test_explain_like_im_five_opens_a_beginner_lesson` |
| One-line definition: "what is a mutex?", "define entropy", "what does X mean", "who was X" | Nothing, even when the model answers at length | One sentence answers it, and a lesson would be overkill. "What's the difference between…" is not treated as a definition. | `test_a_one_line_definition_question_is_not_a_lesson` |
| How-to: "how do I install node", "how to reset my router" | Nothing | Numbered steps for doing something aren't teaching a concept. "teach me how to X" still opens, because that's an explicit ask. | `test_a_how_to_with_numbered_steps_is_not_a_lesson` |
| Writing tasks: "write an essay on…", "summarize…", "translate…" | Nothing | The long output is the deliverable. | `test_a_writing_task_whose_output_is_long_is_not_a_lesson` |
| About the assistant: "explain yourself", "explain your answer", "why did you…", "explain the joke" | Nothing | | `test_explaining_the_assistants_own_answer_is_not_a_lesson` |
| "teach me this" / "can you teach me?" with no topic | Nothing | There's no topic to build a lesson on. The reply can still lead to an offer next turn. | `test_teach_me_with_no_topic_does_not_open` |
| Incognito chat | Never opens or offers | Lessons are saved, and incognito keeps nothing. Study already refuses incognito. | `test_an_incognito_chat_never_opens_or_offers`, `test_an_incognito_turn_never_mentions_study` |
| Code session | Never opens or offers | A Code session is for the project. It's checked with `code_sessions`. | `test_a_code_session_never_opens_or_offers`, `test_a_code_session_turn_never_mentions_study` |
| Keeps declining | After **3** offers in a row turned down, the chat stops offering. "Not now" counts, and so does moving on to the next turn without opening the offer (an offer only shows on the latest turn). Opening one resets the count. | Asking forever is nagging. | `test_a_chat_that_keeps_declining_stops_being_offered`, `test_a_soft_ask_turn_offers_and_three_ignored_offers_stop_it` |
| Explicit ask after declines | Still opens | Someone typing "teach me X" is asking. Declines only stop offers, and an explicit ask resets the count. | `test_a_plain_ask_still_opens_after_declines` |
| A turn that already opened Study | No second offer under the same reply | | `test_a_turn_that_opened_study_is_not_offered_too` |
| Non-English | Explicit asks are matched in Spanish, Portuguese, French, Italian, German and Hindi (romanised and Devanagari). The reply-shape check is language-independent (numbered and named steps, length), so a teaching reply in any language can still get an offer. | | `test_a_plain_ask_in_another_language_opens_a_lesson`, `test_a_teaching_reply_in_another_language_is_recognised` |
| A long paste ending in "teach me" | Nothing (requests over 600 characters) | A wall of pasted material is about that material. | `test_long_pasted_material_is_not_a_teaching_ask` |
| The same topic opened twice | Reopens the existing lesson | Study matches the topic case-insensitively before creating one. | live check |

## Known limits

- The "model is teaching" signal reads the shape of the reply (length, numbered or named steps, headings, explanation cues). It is not a second model call. A teaching reply written as plain paragraphs only gets an offer when the request was a soft ask.
- An insect question ("teach me about bugs") falls under the debugging exclusion. A false negative only costs a missed offer, and the person can still open Study themselves.
