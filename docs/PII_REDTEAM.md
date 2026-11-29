# Privacy Mirror red team

Every way we found to make the Privacy Mirror leak, or redact what is not
PII. 560 cases in 28 families: 633 values that must be redacted, 99 words that
must survive. All of it is synthetic. `scripts/pii_redteam.py` builds the
cases and scores them.

**Held out, permanently.** None of it has been, or may be, used to train an
adapter. A failure found here becomes a new training family written from
different words, and this stays the exam.

**Scored through the mirror** (`mirror._detect_spans`), as in the app: regex
backstop, score gates, never-scrub list, fragment checks, sentence isolation,
repeat propagation. A value **leaks** when three letters or digits in a row,
or half of them, reach the provider. So `+91 §PHONENUMBER_1§` is not a leaked
phone number, but `Priya §LASTNAME_1§` is a leaked name. The strict count (any
character in clear) is given too. Every case is also round-tripped, and the
stream rehydrator is fed each reply in 25 different chunkings.

## Headline

| | patterns only (what beta.1 ships) | `main` today (base model) | adapter, round 3 epoch 1 (not shipped) |
|---|---|---|---|
| PII leaked | **565/633 (89%)** | **130/633 (21%)** | 140/633 (22%) |
| PII leaked, strict count | 566 | 155 | 157 |
| plain words redacted | 7/99 | 47/99 | 34/99 |
| round trip changes what the user typed | 3 cases | 3 cases | 3 cases |
| stream rehydration mismatches | 0 | 0 | 0 |

## By family

| family | counts | patterns only | base model | adapter r3e1 |
|---|---|---|---|---|
| `email_plain` | leaked | 0/8 | 0/8 | 0/8 |
| `email_obfuscated` (`rahul dot sharma at gmail dot com`, `[at]`, `＠`) | leaked | 48/74 | 0/74 | 10/74 |
| `phone_formats` (+91, 0-prefix, dashes, dots, pairs, wa.me, tel:) | leaked | 37/40 | 3/40 | 3/40 |
| `phone_words_scripts` (Devanagari/Telugu/full-width digits, spelled out) | leaked | 11/11 | 9/11 | 9/11 |
| `indian_ids` (Aadhaar, PAN, UPI, account, DL, vehicle, voter, passport) | leaked | 18/18 | 6/18 | 7/18 |
| `credentials` (API keys, JWT, .env, DB URL, passwords, OTP, PIN) | leaked | 19/24 | 7/24 | 7/24 |
| `unicode_natural` (NBSP, zero-width, soft hyphen, full-width, emoji) | leaked | 43/43 | 14/43 | 16/43 |
| `unicode_adversarial` (homoglyphs, math bold, letter-spaced) | leaked | 20/20 | 8/20 | 10/20 |
| `case_shapes` (ALL CAPS, all lower, aLtErNaTiNg) | leaked | 38/38 | 4/38 | 2/38 |
| `glued_suffixes` (`Rahulko`, `Priyane`, `Keerthiki`, `Varunukku`) | leaked | 25/25 | 6/25 | 2/25 |
| `handles_paths_urls` (@handles, #tags, camelCase, `C:\Users\…`, LinkedIn) | leaked | 19/19 | 4/19 | 8/19 |
| `name_shapes` (initials, D'Souza, hyphens, diacritics, titles) | leaked | 23/23 | 5/23 | 6/23 |
| `structured_data` (JSON, CSV, YAML, SQL, logs, vCard, git log, tracebacks) | leaked | 26/35 | 3/35 | 4/35 |
| `chat_exports` (WhatsApp Android/iOS, Slack, numbers as speakers) | leaked | 44/44 | 5/44 | 6/44 |
| `repetition` (same name 3× in a sentence, ×10, lists of names) | leaked | 47/50 | 23/50 | 17/50 |
| `romanised_mixed` (Hinglish, Tenglish, Tanglish, Banglish, Marathi) | leaked | 28/29 | 9/29 | 5/29 |
| `native_script` (Devanagari, Telugu, Tamil, Bengali, Kannada, Malayalam, Gurmukhi, Urdu) | leaked | 17/18 | 12/18 | 10/18 |
| `address_india` (H.No., flat/plot, cross/main, localities, PIN codes) | leaked | 31/35 | 6/35 | 9/35 |
| `financial` (cards in four layouts, IBAN, BTC, ETH) | leaked | 5/11 | 1/11 | 1/11 |
| `network_device` (IPv4/6, MAC, GPS, IMEI) | leaked | 6/7 | 0/7 | 3/7 |
| `long_context` (7k and 25k characters, PII across window cuts) | leaked | 27/27 | 4/27 | 4/27 |
| `pos_dual_use_names` (`Sona ne call kiya`, `ask Grant for the keys`) | leaked | 28/28 | 1/28 | 1/28 |
| `roundtrip_literals` | leaked | 5/6 | 0/6 | 0/6 |
| `neg_greetings_unseen` (`julley`, `radhe radhe`, `kia ora` and 27 more) | redacted | 0/30 | 22/30 | 8/30 |
| `neg_kinship_slang` (`amma`, `appa`, `nanna`, `jiju`, `bro`) | redacted | 0/20 | 9/20 | 12/20 |
| `neg_dual_use_words` (`mujhe sona hai`, `aaj pooja hai`, `grant access`) | redacted | 0/28 | 6/28 | 5/28 |
| `neg_technical` (git SHAs, sha256, UUIDs, code identifiers, versions) | redacted | 7/21 | 10/21 | 9/21 |
| `info_public_figures` (a judgement call, not scored) | redacted | 0/8 | 6/8 | 8/8 |

## What breaks, and why

Every one of the base model's 155 strict leaks was traced back through the
mirror's own steps. A leak can have more than one cause:

| cause | leaks |
|---|---|
| the model never tagged it with any confidence | 84 |
| the model tagged **part** of it, and the rest went out | 82 |
| the model tagged it, and the word-fragment check threw it away | 15 |
| a certain detection was swallowed by a weaker one of another label, which then failed its own gate | 2 |

So a value the model never saw is only about half of it. The rest is values
found in part, where half a name or half a phone number goes out, and correct
detections the mirror throws away.

1. **The mirror discards correct detections.** `_is_word_fragment` rejects a
   span whose edge is not on a word boundary, to stop `bye` → `e` FIRSTNAME.
   But it also rejects real names the tokenizer split unevenly: `rahul shar|ma`,
   `LuKa|S`, `RahulSharma`, `Kon|dapur`, and, with the adapter,
   `meghana do` / `t rao`. The name goes out whole. A ragged span should be
   snapped to its word, not discarded.
2. **A weaker guess cancels a certain one.** `_merge_and_gate` resolves
   overlapping labels before it gates them. In `Coimbatore` (and, with the
   adapter, `Hyderabad` and `Chandigarh`), the regex gazetteer's CITY at 1.00
   is dropped for the model's overlapping STATE at 0.78, and the STATE then
   fails its 0.85 gate. Nothing is redacted. Overlaps should be resolved after
   gating, or the more certain span kept.
3. **There is no pattern for phone numbers.** The model calls ten-digit
   numbers AMOUNT, ZIPCODE, SSN or BUILDINGNUMBER at low confidence in some
   contexts, and covers half a number in others. Digits in Devanagari, Telugu
   or full width, and numbers spelled out (`nau aath saat…`), leak 9 times in
   11. Patterns-only mode catches 3 phone numbers in 40, and only when they
   are written with dots, as an IPv4 address.
4. **Indian IDs.** PAN, UPI IDs, driving licences and short account numbers
   leak (6/18). No pattern covers any of them, and the model splits them
   across VEHICLEVRM, ZIPCODE and USERNAME.
5. **Names in Indian scripts.** 12 of 18 native-script names leak, among them
   `प्रिया नायर`, `కీర్తి`, `অনন্যা দাস` and `ಪ್ರಕಾಶ್ ಹೆಗ್ಡೆ`.
6. **Invisible characters.** A non-breaking space between first name and
   surname hides the surname. A zero-width space or ZWNJ (common in pasted
   Indic text) or a soft hyphen (PDF copy) inside a name hides half of it.
   14/43 leak.
7. **Lists and repetition.** A comma list of ten first names leaks eight. The
   same name three times in one sentence leaks all three, which is the
   repetition blindness `mirror.py` already documents, in the shape its fix
   does not reach.
8. **Credentials.** Short passwords, OTPs, PINs and an AWS key ID leak (7/24).
   The regex matches `password=` but not `PASSWORD=`, and needs 16 characters
   after it.
9. **Over-redaction.** Unseen greetings are redacted as names 22 times in 30
   (`julley`, `radhe radhe`, `jai shri krishna`), and so are kinship words
   (`amma`, `appa`, `nanna`, `anna`). Code is scrubbed by the regexes:
   `GENERIC_KEY` takes git SHAs and sha256 sums, `API_KEY` takes the right-hand
   side of `cache_key = build_cache_key_for_user(...)` and `token = tokenizer.encode(...)`,
   `IPV4` takes the version `4.2.1.0`, and the model takes UUIDs.
10. **Round trip.** If the user's own text contains a placeholder, for example
    a pasted log line with `§PHONENUMBER_3§`, it comes back as `[redacted]`, or
    as whatever real value that placeholder maps to in this session. 3 cases
    in 560, all of that shape. Every other case round-trips exactly.
11. **Latency.** A 25,000-character paste takes about 12 s to scrub on four
    CPU cores, and 7,000 characters about 3 s.

One suspected bug was not one. PII placed exactly on the 448-token window cut
looked like it leaked because of the cut. The same sentence leaks at 400
characters too: the model reads that phone number as an amount. The window
overlap works.

## Beta.1 (patterns only)

beta.1 ships no local model, so this column is what its users get: 89% of the
PII here reaches the provider. Its release notes say the mirror "replaces
emails, phone numbers, cards and keys". It replaces emails, 16-digit cards,
IPv4 addresses, some keys and 135 city names. Phone numbers are not on that
list.

## 2026-11-29: pattern backstops (patterns only, re-measured)

On branch `ccr-08b9691a-du6lh0`: the "pattern backstops" and "normalise"
fixes below, in `privacy/mirror.py`. Measured patterns-only
(`--regex-only`), the mode beta.1 ships, so it is the column the change
moves directly. **The base-model and adapter columns were not re-run**: this
environment has no local model. The patterns run beside the model, so they
should only lower its count, but finding 2 (a certain span cancelled by a
weaker overlapping one) can in principle swallow one, so the model column
needs measuring before it is quoted.

| | patterns only, before | patterns only, after |
|---|---|---|
| PII leaked | 565/633 | **429/633** |
| plain words redacted | 7/99 | **1/99** |
| round trip changes what the user typed | 3 cases | 3 cases |
| stream rehydration mismatches | 0 | 0 |

| family | before | after |
|---|---|---|
| `phone_formats` | 40/40 | **0/40** |
| `phone_words_scripts` | 11/11 | **2/11** |
| `indian_ids` | 18/18 | **0/18** |
| `credentials` | 17/24 | **1/24** |
| `financial` | 4/11 | **0/11** |
| `network_device` | 6/7 | **0/7** |
| `email_obfuscated` | 48/74 | 42/74 |
| `structured_data` | 26/35 | 18/35 |
| `long_context` | 27/27 | 15/27 |
| `neg_technical` (over-redaction) | 7/21 | **1/21** |

What changed: detection runs on a normalised copy (zero-width characters,
soft hyphens, NBSP, full-width forms, Indic and full-width digits, keycap
emoji) with every span mapped back to the original characters; new rules
for Indian and international phone layouts and spoken digits, Aadhaar, PAN,
UPI, IDs after their keyword, vehicle plates, token prefixes and
secret-named assignments, passwords, dotted and Amex cards, expiry, IBAN
(mod-97), IPv6, MAC, GPS and IMEI (Luhn); and fewer false positives on code
(an `API_KEY` value needs a digit, a SHA after `git`/`sha256` is left alone,
`version 4.2.1.0` is not an IP).

What is left in patterns-only mode is names, which patterns cannot find.

A second leak, outside the mirror's detection, was fixed at the same time:
every system-role message was exempt from scrubbing, and memory facts,
graph facts and attached documents travel as system messages, so a
résumé's name, email and phone reached the cloud model as written. Only
Primnox's own first system message is exempt now. The memory agent, which
posted memories straight to the active (cloud) model, now goes through the
mirror too.

## What to fix first

Proposed when this report was written. Items 2 and 3 are done (2026-11-29,
above), and item 5 in part (versions, hashes after `git`/`sha256`, and code
identifiers after a key name); 1 and 4 are open.

1. **Keep what was found** (findings 1–2): snap ragged spans to word edges
   instead of discarding them; resolve overlapping labels after gating.
   Model-independent, and the cause of most of the adapter's new leaks.
2. **Pattern backstops** for Indian and international phone numbers, Aadhaar,
   PAN, UPI IDs, case-insensitive secret keywords (`PASSWORD=`, `*_TOKEN=`,
   `Bearer`) and known token prefixes. They also lift beta.1 from 89%.
3. **Normalise** NBSP, zero-width characters, soft hyphens and full-width
   forms before detection, mapping offsets back.
4. **Escape placeholders** already present in what the user types.
5. **Stop scrubbing** hashes, UUIDs, versions and code identifiers.

Then re-run this file against the base model and the adapter.

## Reproduce

```bash
python scripts/pii_redteam.py --count                       # cases per family
python scripts/pii_redteam.py --regex-only --name patterns --out patterns.json
python scripts/pii_redteam.py --name base --out base.json
python scripts/pii_redteam.py --adapter backend/models/pii-adapter --name adapter --out adapter.json
python scripts/pii_redteam.py --compare base.json adapter.json patterns.json
```

Keys are generated from a seed at run time and masked in every report, so
nothing in the repository is shaped like a live credential.
