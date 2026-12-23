"""The Privacy Mirror on code and config: what is a secret there, and what is only code.

The name-finding model is stood in for here. Measured with the real one, 2026-12-23: in 96
pieces of ordinary source 578 finds became 254, and of 3,680 finds in 1,320 texts that do
hold somebody's data none was lost but the Hindi word "do".
"""
import random
import string

import pytest

from primnox2.privacy import mirror, secret_text

KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPL" + "EKEY"


@pytest.fixture(autouse=True)
def _no_model(monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)


def hidden(text: str) -> list[str]:
    return [s["text"] for s in mirror._detect_spans(text)]


@pytest.mark.parametrize("text, secret", [
    ("DB_PASS=Tr0ub4dor&3", "Tr0ub4dor&3"),
    (f"export AWS_SECRET_ACCESS_KEY={KEY}", KEY),
    ('POSTGRES_PASSWORD="hunter2!"', "hunter2!"),
    ("SMTP_PASSWORD: s3cr3t-pa55", "s3cr3t-pa55"),
    ("DB_PASS=correcthorse", "correcthorse"),
    ('password: "Blue#Horse9"', "Blue#Horse9"),
    ("{'password': 'Blue#Horse9', 'port': 5432}", "Blue#Horse9"),
    ('cfg["db_password"] = "x9!kk"', "x9!kk"),
    ('clientSecret: "a81bc81b-dead"', "a81bc81b-dead"),
    ("TWILIO_AUTH_TOKEN=abc123def456", "abc123def456"),
    ("Authorization: Bearer abcDEF123456ghiJKL", "abcDEF123456ghiJKL"),
    ('sshpass -p "Winter2024!" ssh sam@host', "Winter2024!"),
    ("docker login --password Winter2024 -u me", "Winter2024"),
    ("curl -u maria:S3cretPw https://x.test", "maria:S3cretPw"),
    ("the wifi password is Mango-42", "Mango-42"),
    ("my password for the router is 48213377.", "48213377"),
    ("AKIA" + "IOSFODNN7EXAMPLE", "AKIA" + "IOSFODNN7EXAMPLE"),
    ('iban="GB82WEST12345698765432"', "GB82WEST12345698765432"),
    ("IBAN DE89 3704 0044 0532 0130 00 AND THEN", "DE89 3704 0044 0532 0130 00"),
])
def test_a_secret_is_hidden_whole(text, secret):
    assert secret in hidden(text)
    assert secret not in mirror._regex_redact(text), "nor is it sent while the model loads"


def test_the_login_in_an_address_goes_and_the_address_stays_one():
    assert "anita:Tr0ub4dor" in hidden("postgres://anita:Tr0ub4dor@db.internal:5432/app")


def test_a_private_key_goes_even_when_it_is_cut_off():
    body = "\nMIIEpAIBAAKCAQEA0Z3VS5JJcds3xfn\nabc\n"
    begins, ends = "-----BEGIN RSA PRIVATE" + " KEY-----", "-----END RSA PRIVATE" + " KEY-----"
    for text in (begins + body + ends, begins + body):
        assert "MIIEpAIB" not in mirror._regex_redact(text)
        assert begins in mirror._regex_redact(text)


@pytest.mark.parametrize("text", [
    "password: string;", "const password = getPassword();", "DB_PASS=${DB_PASS}", 'PASSWORD=os.environ["PASSWORD"]',
    "SECRET_KEY=your-secret-key-here", "token = next(tokens)", '<input type="password" name="password">',
    '<input autocomplete="new-password">', "PASSWORD_MIN_LENGTH = 12", "if (password === confirm) return;", "API_KEY=<your key>",
    "MAX_TOKENS=4096", '"token": null', "tokens: 4096", "secret: process.env.SECRET", "password: z.string().min(8),",
    "secretAccessKey: r2.secretAccessKey,", 'token: "colorBrandBackground2"', 'placeholder: "Enter your password"',
    "The password is required.", "the password is case-sensitive", "**Your passphrase is optional.**",
    "postgres://postgres:postgres@localhost/app", "docker run -u 1000:1000 app", "GB82WEST12345698765431 has the wrong check digits",
    "fetch('http://127.0.0.1')", "Basic authentication and Bearer tokens",
])
def test_what_only_speaks_of_one_is_left_alone(text):
    assert hidden(text) == []


def test_a_secret_found_once_is_hidden_wherever_it_stands():
    text = 'password = "Blue#Horse9"\n\nprint("logging in with Blue#Horse9")'
    assert hidden(text) == ["Blue#Horse9", "Blue#Horse9"]


def _code(text: str, find: str, label: str) -> bool:
    at = text.index(find)
    return mirror._is_false_positive_by_shape(text, at, at + len(find), label)


@pytest.mark.parametrize("text, find, label", [
    ("session: str | None = None", "str", "GENDER"), ("let x: string | null", "null", "GENDER"),
    ("return this.rows", "this", "USERNAME"), ("current_dir(cwd)", "cwd", "FIRSTNAME"),
    ("id INTEGER NOT NULL", "INTEGER", "FIRSTNAME"), ('f"{name} is here"', "f", "PASSWORD"),
    ("filter: drop-shadow(0 0 4px)", "drop", "BIC"), ("const m = re.exec(s)", "m", "VEHICLEVIN"),
    (r'm = re.search(r"\b(\d{4}) (\w+)", s)', r'r"\b(\d{4}) (\w+)"', "PASSWORD"),
    ("rows = a[0] + a[1]", "a[0", "DOB"), ("http://localhost:5480/ is up", "http://localhost:5480/", "URL"),
])
def test_a_word_of_code_is_nobodys_data(text, find, label):
    assert _code(text, find, label)


@pytest.mark.parametrize("text, find, label", [
    # A name has a capital, and some words are both.
    ("Dear Key, thank you", "Key", "FIRSTNAME"), ("amber wrote back", "amber", "FIRSTNAME"),
    # The first version of these rules let the next six out: the model calls any made-up run a bank's code.
    ("My PAN is RTTZX7075V", "RTTZX7075V", "BIC"), ("My ATJWW2213J is attached", "ATJ", "BIC"),
    ("and IFSC UTIB0546577.", "UTIB0546577", "BIC"), ("take 7f3kq9x2m1", "7f3kq9x2m1", "VEHICLEVIN"),
    ("it was sold to 1HGCM82633A004352", "1HGCM82633A004352", "VEHICLEVIN"), ("plate KA01AB1234", "KA01AB1234", "VEHICLEVRM"),
    ("password:\nqz", "qz", "PASSWORD"), ("log in with a=>b && c</x>", "a=>b && c</x>", "PASSWORD"),
    ('dob="1990-05-12"', '="1990-05-12', "DOB"), ("ssh 203.0.113.9", "203.0.113.9", "IPV4"),
    ("http://localhost:8888/?token=ab12", "http://localhost:8888/?token=ab12", "URL"),
    ("http://127.0.0.1/users/priya", "http://127.0.0.1/users/priya", "URL"),
])
def test_what_could_be_somebodys_stays_hidden(text, find, label):
    assert not _code(text, find, label)


def test_hardly_a_random_password_looks_like_code():
    # And none at all where the words around it say what it is, but for the shape `name[...]`.
    rng, signs, out = random.Random(5), string.ascii_letters + string.digits + string.punctuation, 0
    for _ in range(20_000):
        word = "".join(rng.choice(signs) for _ in range(rng.randint(8, 24)))
        out += _code(f"use this one: {word} ok", word, "PASSWORD")
    assert out <= 20


def test_nothing_a_country_doesnt_use_is_an_iban():
    assert [t for t in ("XX82WEST12345698765432", "GB82WEST1234569876543", "AB12CDEF34567890123456") if list(secret_text._ibans(t))] == []


SHA = "9e2e8c662248b483b7ffc050fec94dbca3a0aac3"
ID = "3f2504e0-4f89-41d3-9a0c-0305e82c3301"


@pytest.mark.parametrize("text", [
    f"git checkout {SHA}", f"what broke in commit {SHA}?", f"sha256: {SHA[:32] * 2}", f"request id {ID} failed", f'"trace_id": "{ID}"',
    "upgrade to version 4.2.1.0", "cache_key = build_cache_key_for_user(user_id)", "sort_key: created_at_newest_first",
    "password = read_password_from_vault(name)", "postgres on port 5432"])
def test_a_commit_a_version_and_a_calls_name_are_no_secret(text):
    """A model asked what broke in a commit needs the commit."""
    assert hidden(text) == []


@pytest.mark.parametrize("text, secret", [
    (f"password sha256 {SHA[:32] * 2}", SHA[:32] * 2), (f"my token is {SHA}", SHA), (f"session token {ID.replace('-', '')}", ID.replace("-", "")),
    ("password: correct_horse_battery_staple", "correct_horse_battery_staple"), ("api_key: correct_horse_battery_staple", "correct_horse_battery_staple"),
    ("signing_key = correct_horse_battery_staple", "correct_horse_battery_staple"), ("server at 104.21.16.9", "104.21.16.9")])
def test_but_a_secret_that_looks_like_one_is(text, secret):
    assert any(secret in h for h in hidden(text)), hidden(text)
