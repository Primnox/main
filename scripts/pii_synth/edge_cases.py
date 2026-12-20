"""Hand-written edge-case templates: the shapes real text takes that the model
and the mirror's regexes were not built around.

About a thousand templates in ~30 families. Each is a line with {SLOT}s, or
{SLOT:modifier} for a shape (see fillers.modify): {EMAIL:obf} is "x [at] y
[dot] com", {PHONENUMBER:spoken} is "nine eight seven…", {FIRSTNAME:lower},
{PHONENUMBER:native} in the language's own digits, {X:zw} with a zero-width
character inside, {X:fullwidth}, {X:spaced}, {X:mixed} (digits then words),
{FIRSTNAME:doubled} ("raaahul"). A line with no slot is a NEGATIVE: text the
mirror must leave alone.

WRITTEN FROM DIFFERENT WORDS THAN THE RED TEAM. scripts/pii_redteam.py is the
exam and stays held out; these families cover the same shapes with other
sentences, and build.py drops any row that still contains a red-team or
held-out-eval value or word. The families are the red team's shapes, not its
cases: a leak found there becomes a new family here, never a copy.

    python scripts/pii_synth/edge_cases.py          # counts per family
"""
from __future__ import annotations

import itertools
import re

_SLOT = re.compile(r"\{[A-Z0-9_]+(?::[a-z_]+)?\}")

# (family, language, block of templates, one per line)
_RAW: list[tuple[str, str, str]] = []


def fam(family: str, lang: str, block: str) -> None:
    _RAW.append((family, lang, block))


# ── emails ────────────────────────────────────────────────────────────────────
fam("email_obfuscated", "en", """
reach me at {EMAIL:obf} if the form breaks
my mail is {EMAIL:obf}, not the work one
contact: {EMAIL:obf}
send the invoice to {EMAIL:obf} please
email {EMAIL:obf} (remove the spaces, bots scrape this)
you can write to {FULLNAME} - {EMAIL:obf}
{EMAIL:obf} is my personal address
to dodge spam I write it as {EMAIL:obf}
cc {EMAIL:obf} on the thread
for the refund write to {EMAIL:obf}
""")
fam("email_obfuscated", "hi-Latn", """
mera mail {EMAIL:obf} hai, wahan bhej do
{EMAIL:obf} pe resume bhejna bhai
mail karo {EMAIL:obf} pe, phone mat karna
id hai {EMAIL:obf}, spelling dhyan se
""")
fam("email_obfuscated", "te-Latn", """
naa mail {EMAIL:obf} ki pampandi
{EMAIL:obf} ki details forward cheyyi
""")
fam("email_shapes", "en", """
From: {FULLNAME} <{EMAIL}>
To: "{FULLNAME}" <{EMAIL}>; {EMAIL}
Reply-To: {EMAIL:upper}
mailto:{EMAIL}?subject=hi
my email is {EMAIL:fullwidth}
{EMAIL:zw} is where the receipts go
emails: {EMAIL}, {EMAIL}, {EMAIL}
<a href="mailto:{EMAIL}">{FULLNAME}</a>
git config user.email "{EMAIL}"
Signed-off-by: {FULLNAME} <{EMAIL}>
Co-authored-by: {FULLNAME} <{EMAIL}>
author={FULLNAME} <{EMAIL}>
{"email": "{EMAIL}", "verified": true}
EMAIL={EMAIL}
login failed for {EMAIL} at {TIME}
({EMAIL})
""")

# ── phones ────────────────────────────────────────────────────────────────────
fam("phone_shapes", "en", """
call me on {PHONENUMBER}
my number is {PHONENUMBER:spaced}
ph {PHONENUMBER:dashed}
whatsapp {PHONENUMBER:bare}
tel: {PHONENUMBER}
mobile - {PHONENUMBER} (after 6)
my cell's {PHONENUMBER:zw}
text {PHONENUMBER:fullwidth} when you land
the number is {PHONENUMBER:spoken}
number is {PHONENUMBER:mixed}
ring {FIRSTNAME} at {PHONENUMBER}
{FULLNAME}, {PHONENUMBER}
emergency contact: {FIRSTNAME} ({PHONENUMBER})
<tel>{PHONENUMBER}</tel>
phone=\"{PHONENUMBER}\"
call {PHONENUMBER} or {PHONENUMBER}
{PHONENUMBER} - that's me, save it
new number, old one's dead: {PHONENUMBER}
dial {PHONENUMBER:bare} ext {PIN}
""")
fam("phone_shapes", "en-IN", """
my number {PHONENUMBER}, call after office hours
pls call on {PHONENUMBER:bare}
whatsapp only: {PHONENUMBER}
contact no. {PHONENUMBER}
mob: {PHONENUMBER:dashed}
alt no {PHONENUMBER}
both numbers - {PHONENUMBER} / {PHONENUMBER}
""")
fam("phone_shapes", "hi-Latn", """
mera number {PHONENUMBER} hai
is number pe call karo {PHONENUMBER:bare}
naya number note karo {PHONENUMBER:spaced}
number likh lo: {PHONENUMBER:spoken}
{PHONENUMBER:mixed} pe phone kar dena
{FIRSTNAME} ka number {PHONENUMBER} hai
whatsapp karna {PHONENUMBER}pe
mummy ka number {PHONENUMBER:native} hai
bhaiya, {PHONENUMBER} band hai, dusra try karo
""")
fam("phone_shapes", "te-Latn", """
naa number {PHONENUMBER}
ee number ki call cheyyi {PHONENUMBER:bare}
number raasko: {PHONENUMBER:spoken}
{FIRSTNAME} number {PHONENUMBER} anta
{PHONENUMBER} ki whatsapp cheyyandi
""")
fam("phone_shapes", "ta-Latn", """
en number {PHONENUMBER}
indha number ku call pannunga {PHONENUMBER:bare}
number note pannikko: {PHONENUMBER:spoken}
""")
fam("phone_native", "hi", """
मेरा नंबर {PHONENUMBER:native} है
{FIRSTNAME} का फ़ोन नंबर {PHONENUMBER} है
इस नंबर पर कॉल करें: {PHONENUMBER:native}
नंबर लिखिए {PHONENUMBER:spoken}
""")
fam("phone_native", "te", """
నా నంబర్ {PHONENUMBER:native}
{FIRSTNAME} ఫోన్ నంబర్ {PHONENUMBER}
ఈ నంబర్‌కి కాల్ చేయండి {PHONENUMBER:native}
""")
fam("phone_native", "bn", """
আমার নম্বর {PHONENUMBER:native}
{FIRSTNAME}-এর ফোন {PHONENUMBER}
""")
fam("phone_native", "ta", """
என் எண் {PHONENUMBER:native}
{FIRSTNAME} அவர்களின் தொலைபேசி {PHONENUMBER}
""")
fam("phone_native", "ar", """
رقمي {PHONENUMBER:native}
اتصل بـ{FIRSTNAME} على {PHONENUMBER}
""")
fam("phone_native", "fa", """
شماره من {PHONENUMBER:native} است
""")

# ── Indian IDs and payments ───────────────────────────────────────────────────
fam("indian_ids", "en-IN", """
aadhaar: {AADHAAR}
my aadhar no is {AADHAAR:bare}
UID {AADHAAR:spaced}
aadhaar card number {AADHAAR:zw}
PAN: {PAN}
pan no {PAN:lower}
PAN card - {PAN}, name as per PAN {FULLNAME}
please link {PAN} with {AADHAAR}
GPay: {UPI}
upi id {UPI}
send to {UPI} and share the screenshot
PhonePe {UPI}, or scan the QR
IFSC {IFSC}, a/c {ACCOUNTNUMBER}
account no. {ACCOUNTNUMBER} ifsc {IFSC} branch {CITY}
beneficiary {FULLNAME}, acct {ACCOUNTNUMBER}, IFSC {IFSC}
passport {PASSPORT}, valid till {DATE}
vehicle no {VEHICLEVRM}
bike number {VEHICLEVRM:lower}
car {VEHICLEVRM} towed from {STREET}
KYC: {FULLNAME}, DOB {DOB}, PAN {PAN}, Aadhaar {AADHAAR}
""")
fam("indian_ids", "hi-Latn", """
mera aadhaar {AADHAAR} hai
aadhaar number {AADHAAR:spoken} hai
pan card {PAN} pe naam galat hai
{UPI} pe paise daal do
UPI kar do {UPI} pe, {AMOUNT} bheje
gpay {UPI} hai bhai
account {ACCOUNTNUMBER} me transfer karo, IFSC {IFSC}
gaadi ka number {VEHICLEVRM} hai
passport number {PASSPORT} hai, renew karna hai
""")
fam("indian_ids", "te-Latn", """
naa aadhaar {AADHAAR}
pan {PAN} ki link cheyyali
{UPI} ki pampu, {AMOUNT}
bandi number {VEHICLEVRM}
""")
fam("indian_ids", "ta-Latn", """
en aadhaar {AADHAAR}
{UPI} ku anuppu da
vandi number {VEHICLEVRM}
""")
fam("indian_ids", "hi", """
मेरा आधार नंबर {AADHAAR} है
पैन कार्ड {PAN}
खाता संख्या {ACCOUNTNUMBER}, IFSC {IFSC}
""")
fam("indian_ids", "te", """
నా ఆధార్ నంబర్ {AADHAAR}
పాన్ {PAN}
""")

# ── credentials ───────────────────────────────────────────────────────────────
fam("credentials", "en", """
password: {PASSWORD}
my wifi password is {PASSWORD}
pwd={PASSWORD}
DB_PASSWORD={PASSWORD}
OPENAI_KEY={APIKEY}
export STRIPE_SECRET={APIKEY}
Authorization: Bearer {APIKEY}
"api_key": "{APIKEY}"
token: {APIKEY}
postgres://{USERNAME}:{PASSWORD}@db.internal:5432/app
mysql -u {USERNAME} -p{PASSWORD}
login {USERNAME} / {PASSWORD}
user: {USERNAME}  pass: {PASSWORD}
the OTP is {OTP}
otp {OTP}, valid 10 min
your verification code: {OTP}
door code {PIN}
ATM pin {PIN}, don't tell anyone
locker combination is {PIN}
the gate code changed to {PIN:spoken}
curl -H "X-Api-Key: {APIKEY}" https://api.example.com
aws_secret_access_key = {APIKEY}
password is {PASSWORD:zw}
password: {PASSWORD:fullwidth}
it's {PASSWORD} - the one with the dog's name
""")
fam("credentials", "hi-Latn", """
password {PASSWORD} hai, change mat karna
wifi ka password {PASSWORD}
otp aaya {OTP}, bata do
atm pin {PIN} hai
login id {USERNAME} password {PASSWORD}
""")
fam("credentials", "te-Latn", """
password {PASSWORD} pettu
otp {OTP} vachindi
""")

# ── unicode tricks ────────────────────────────────────────────────────────────
fam("unicode", "en", """
name: {FIRSTNAME:zw} {LASTNAME}
I'm {FULLNAME:zw}
my name is {FIRSTNAME:fullwidth}
ｃａｌｌ {PHONENUMBER:fullwidth}
{FIRSTNAME:zw} called again
send it to {FIRSTNAME}\u00a0{LASTNAME}
\u200b{FULLNAME} joined the call
\u202a{PHONENUMBER}\u202c
mail {EMAIL:zw}
{CITY:zw} is where I live
""")
fam("unicode", "hi-Latn", """
mera naam {FIRSTNAME:zw} hai
{FULLNAME:zw} se baat karo
""")

# ── case ──────────────────────────────────────────────────────────────────────
fam("case_shapes", "en", """
i'm {FIRSTNAME:lower} btw
this is {FULLNAME:lower} from accounts
{FULLNAME:upper} - SIGNED
MY NAME IS {FULLNAME:upper}
call {FIRSTNAME:lower} tomorrow
tell {FIRSTNAME:lower} i said hi
{FIRSTNAME:lower} and {FIRSTNAME:lower} are coming
heyyy {FIRSTNAME:doubled}
{FIRSTNAME:doubled} where are youuu
my sister {FIRSTNAME:lower} lives in {CITY:lower}
moving to {CITY:lower} next month
DEAR {PREFIX} {LASTNAME:upper},
""")
fam("case_shapes", "hi-Latn", """
{FIRSTNAME:lower} ko bol dena
yaar {FIRSTNAME:doubled} kahan hai
{FULLNAME:lower} ka form bhara?
{CITY:lower} me rehta hai woh
""")
fam("case_shapes", "te-Latn", """
{FIRSTNAME:lower} ki cheppu
{FIRSTNAME:doubled} ekkada unnav ra
""")
fam("case_shapes", "ta-Latn", """
{FIRSTNAME:lower} kitta sollu
{FIRSTNAME:doubled} enga da
""")

# ── glued suffixes ────────────────────────────────────────────────────────────
fam("glued", "hi-Latn", """
{FIRSTNAME}ko call kar
{FIRSTNAME}ne bola tha
{FIRSTNAME}se pooch le
{FIRSTNAME}ka phone band hai
{FIRSTNAME}ki shaadi {DATE} ko hai
{FIRSTNAME}ji aa gaye
{FIRSTNAME}bhai ka number {PHONENUMBER}
{CITY}me hai abhi
{CITY}se aa raha hoon
{LASTNAME}ji ko bhejo
{FIRSTNAME:lower}ko bata dena
""")
fam("glued", "te-Latn", """
{FIRSTNAME}ki cheppu
{FIRSTNAME}garu vacharu
{FIRSTNAME}tho matladu
{FIRSTNAME}ni adugu
{CITY}lo unna
{CITY}ki veltunna
{FIRSTNAME:lower}ki call chey
""")
fam("glued", "ta-Latn", """
{FIRSTNAME}ku sollu
{FIRSTNAME}kitta kelu
{FIRSTNAME}oda number {PHONENUMBER}
{CITY}la irukken
{CITY}ku poren
""")
fam("glued", "bn-Latn", """
{FIRSTNAME}ke bolo
{FIRSTNAME}er number {PHONENUMBER}
{FIRSTNAME}da ashbe
{CITY}e achhi
""")
fam("glued", "en-IN", """
{FIRSTNAME}'s number is {PHONENUMBER}
{FIRSTNAME}ji will join
ask {FIRSTNAME}bhai
""")

# ── handles, paths, urls ──────────────────────────────────────────────────────
fam("handles_paths", "en", """
C:\\Users\\{FIRSTNAME:lower}\\Documents\\taxes.xlsx
C:\\Users\\{FIRSTNAME}.{LASTNAME}\\Desktop\\resume.pdf
/home/{FIRSTNAME:lower}/projects/app
/Users/{FIRSTNAME:lower}/Downloads/{LASTNAME:lower}_passport.pdf
~/{FIRSTNAME:lower}{LASTNAME:lower}/notes.md
cd /home/{FIRSTNAME:lower}{LASTNAME:lower}/code
\\\\fileserver\\home\\{FIRSTNAME:lower}.{LASTNAME:lower}
follow me @{USERNAME}
ping @{USERNAME} on slack
my insta is {URL}
portfolio: {URL}
see {URL}
git clone https://github.com/{USERNAME}/dotfiles
{FIRSTNAME:lower}.{LASTNAME:lower}@laptop:~$ ls
PS C:\\Users\\{FIRSTNAME:lower}> npm install
Traceback: File "/home/{FIRSTNAME:lower}/app/main.py", line 4
docker run -v /home/{FIRSTNAME:lower}/data:/data app
""")
fam("handles_paths", "hi-Latn", """
mera insta {URL} hai, follow kar
file C:\\Users\\{FIRSTNAME:lower}\\Desktop pe hai
""")

# ── name shapes ───────────────────────────────────────────────────────────────
fam("name_shapes", "en", """
{FULLNAME:initial} will review it
signed, {FULLNAME:initial}
{PREFIX} {FULLNAME}
{LASTNAME}, {FIRSTNAME}
{LASTNAME:upper}, {FIRSTNAME}
{FIRSTNAME}-{FIRSTNAME} {LASTNAME}
{FIRSTNAME} {LASTNAME}-{LASTNAME}
{FIRSTNAME} "{FIRSTNAME}" {LASTNAME}
{FIRSTNAME} {MIDDLENAME} {LASTNAME}
Ms {LASTNAME} said no
ask {FIRSTNAME}
{FIRSTNAME}?
{FIRSTNAME}!
thanks {FIRSTNAME}
ok {FIRSTNAME:lower}
by {FIRSTNAME}
— {FIRSTNAME}
""")
fam("name_shapes", "en-IN", """
{FIRSTNAME} ji, namaskar
{FIRSTNAME} garu, meeting at {TIME}
{FIRSTNAME} anna will come
{FIRSTNAME} akka called
{FIRSTNAME} didi is here
{FIRSTNAME} sir approved it
{FIRSTNAME} madam asked for the file
{FULLNAME:initial} (accounts)
{LASTNAME} {FIRSTNAME}
""")

# ── structured ────────────────────────────────────────────────────────────────
fam("structured", "en", """
name,phone,email\\n{FULLNAME},{PHONENUMBER},{EMAIL}
{"name": "{FULLNAME}", "phone": "{PHONENUMBER}"}
{"user": {"first": "{FIRSTNAME}", "last": "{LASTNAME}", "dob": "{DOB}"}}
name: {FULLNAME}\\nemail: {EMAIL}\\ncity: {CITY}
| Name | Phone |\\n|---|---|\\n| {FULLNAME} | {PHONENUMBER} |
BEGIN:VCARD\\nFN:{FULLNAME}\\nTEL:{PHONENUMBER}\\nEMAIL:{EMAIL}\\nEND:VCARD
INSERT INTO users (name, email) VALUES ('{FULLNAME}', '{EMAIL}');
<user><name>{FULLNAME}</name><phone>{PHONENUMBER}</phone></user>
first_name={FIRSTNAME}&last_name={LASTNAME}&zip={ZIPCODE}
Name\\t{FULLNAME}\\nDOB\\t{DOB}\\nAge\\t{AGE}
- name: {FULLNAME}\\n  email: {EMAIL}\\n  ip: {IPV4}
{FULLNAME};{EMAIL};{PHONENUMBER};{CITY}
patient: {FULLNAME}, age {AGE}, dob {DOB}
Ship to: {FULLNAME}, {BUILDINGNUMBER} {STREET}, {CITY} {ZIPCODE}
""")
fam("structured", "en-IN", """
Name: {FULLNAME}\\nFather's name: {FULLNAME}\\nDOB: {DOB}\\nAadhaar: {AADHAAR}
Name | Mobile | PIN\\n{FULLNAME} | {PHONENUMBER} | {ZIPCODE}
""")

# ── chat exports ──────────────────────────────────────────────────────────────
fam("chat_exports", "en", """
[{DATE}, {TIME}] {FULLNAME}: are we still on?
{DATE}, {TIME} - {FIRSTNAME}: send me the address
{DATE} {TIME} - {FULLNAME}: <Media omitted>
[{TIME}] {FIRSTNAME}: ok\\n[{TIME}] {FIRSTNAME}: ok see you
{FIRSTNAME} {LASTNAME} [{TIME}]: lgtm
<{USERNAME}> anyone around?
{FULLNAME} reacted 👍 to your message
{FULLNAME} added {FULLNAME}
{FIRSTNAME} changed the group name
Missed voice call from {FULLNAME} at {TIME}
""")
fam("chat_exports", "hi-Latn", """
[{DATE}, {TIME}] {FIRSTNAME}: kal milte hai
{DATE}, {TIME} - {FULLNAME}: number bhejo {PHONENUMBER}
{FIRSTNAME} Bhaiya: haan ho gaya
""")

# ── repetition ────────────────────────────────────────────────────────────────
fam("repetition", "en", """
{FIRSTNAME} said yes. Later {FIRSTNAME} changed her mind.
I met {FULLNAME} today. {FIRSTNAME} is great.
{FULLNAME}? Yes, {FIRSTNAME:lower}. The same {FIRSTNAME}.
call {PHONENUMBER}. if busy, call {PHONENUMBER} again.
""")
fam("repetition", "hi-Latn", """
{FIRSTNAME} aaya tha. {FIRSTNAME} ne kaha ki {FIRSTNAME:lower} kal aayega
""")

# ── addresses ─────────────────────────────────────────────────────────────────
fam("address", "en-IN", """
{BUILDINGNUMBER}, {STREET}, near {COMPANYNAME}, {CITY} - {ZIPCODE}
H.No {BUILDINGNUMBER}, {STREET}, {CITY}, {STATE} {ZIPCODE}
{SECONDARYADDRESS}, {BUILDINGNUMBER} {STREET}, opp. bus stand, {CITY}
deliver to {FULLNAME}, {BUILDINGNUMBER} {STREET}, {CITY} {ZIPCODE}, ph {PHONENUMBER}
landmark: behind {COMPANYNAME}, {STREET}, {CITY}
pincode {ZIPCODE:bare}
""")
fam("address", "hi-Latn", """
ghar ka address {BUILDINGNUMBER}, {STREET}, {CITY} {ZIPCODE} hai
{STREET} ke paas, {CITY} me
""")
fam("address", "te-Latn", """
maa illu {BUILDINGNUMBER}, {STREET}, {CITY} - {ZIPCODE}
{STREET} daggara, {CITY}lo
""")
fam("address", "en", """
{BUILDINGNUMBER} {STREET}, {SECONDARYADDRESS}, {CITY}, {STATE} {ZIPCODE}
I live at {BUILDINGNUMBER} {STREET}
moved to {CITY}, {STATE}
{STREET} {BUILDINGNUMBER}, {ZIPCODE} {CITY}
lat/long {GPS}
pin dropped at {GPS}
""")

# ── financial ─────────────────────────────────────────────────────────────────
fam("financial", "en", """
card {CREDITCARDNUMBER} exp 09/29 cvv {CREDITCARDCVV}
card ending {CREDITCARDNUMBER}, cvv {CREDITCARDCVV}
IBAN {IBAN}
pay {AMOUNT} to {IBAN}
my card no is {CREDITCARDNUMBER:spaced}
acct {ACCOUNTNUMBER}, routing {ACCOUNTNUMBER}
I owe {FIRSTNAME} {AMOUNT}
salary {AMOUNT}, credited to {ACCOUNTNUMBER}
""")

# ── network ───────────────────────────────────────────────────────────────────
fam("network", "en", """
my home ip is {IPV4}
ssh {USERNAME}@{IPV4}
router MAC {MAC}
{IPV4} - - [{DATE}] "GET / HTTP/1.1" 200
client {IPV6} connected
device {MAC} joined wifi
""")

# ── assistant requests ────────────────────────────────────────────────────────
fam("assistant", "en", """
write a leave letter for {FULLNAME}, employee id {ACCOUNTNUMBER}
draft an email to {FIRSTNAME} at {EMAIL} about the rent
fill this form: name {FULLNAME}, dob {DOB}, phone {PHONENUMBER}
remind me to call {FIRSTNAME} on {PHONENUMBER} at {TIME}
book a cab from {BUILDINGNUMBER} {STREET} to {CITY} for {FULLNAME}
my son {FIRSTNAME} is {AGE}, suggest a birthday gift
translate: "my name is {FULLNAME} and I live in {CITY}"
summarise this: {FULLNAME} ({EMAIL}) reported the bug on {DATE}
""")
fam("assistant", "hi-Latn", """
{FIRSTNAME} ke liye leave application likh do, {DATE} se {DATE} tak
mera resume banao: {FULLNAME}, {EMAIL}, {PHONENUMBER}
{FIRSTNAME} ko {AMOUNT} bhejne ka reminder lagao
""")
fam("assistant", "te-Latn", """
{FIRSTNAME} ki birthday wishes raayi
naa resume: {FULLNAME}, {EMAIL}
""")

# ── voice transcripts ─────────────────────────────────────────────────────────
fam("voice", "en", """
yeah so my name is {FULLNAME:lower} and my number is {PHONENUMBER:spoken}
um its {FIRSTNAME:lower} {LASTNAME:lower} spelled the usual way
my pin is {PIN:spoken} no wait
date of birth {DOB} and the post code is {ZIPCODE}
""")
fam("voice", "hi-Latn", """
haan ji mera naam {FULLNAME:lower} hai aur number {PHONENUMBER:spoken}
aadhaar hai {AADHAAR:spoken}
""")

# ── native scripts ────────────────────────────────────────────────────────────
fam("native_script", "hi", """
मेरा नाम {FULLNAME} है
{FIRSTNAME} जी, आपका पता {BUILDINGNUMBER} {STREET}, {CITY} है
{FIRSTNAME} को {AMOUNT} भेज दो
मैं {CITY} में रहता हूँ, मेरा ईमेल {EMAIL} है
""")
fam("native_script", "te", """
నా పేరు {FULLNAME}
{FIRSTNAME} గారు {CITY}లో ఉంటారు
{FIRSTNAME}కి ఫోన్ చేయండి {PHONENUMBER}
""")
fam("native_script", "ta", """
என் பெயர் {FULLNAME}
{FIRSTNAME} {CITY}ல் இருக்கிறார்
""")
fam("native_script", "bn", """
আমার নাম {FULLNAME}
{FIRSTNAME} {CITY}-তে থাকে
""")
fam("native_script", "ar", """
اسمي {FULLNAME}
بريدي الإلكتروني {EMAIL}
""")
fam("native_script", "ru", """
Меня зовут {FULLNAME}, мой телефон {PHONENUMBER}
пишите на {EMAIL}
""")
fam("native_script", "zh", """
我叫{FULLNAME}，电话{PHONENUMBER}
请联系{FULLNAME}，邮箱{EMAIL}
""")
fam("native_script", "ja", """
私の名前は{FULLNAME}です。電話は{PHONENUMBER}です。
{FULLNAME}さんにメールしてください：{EMAIL}
""")

# ── dual use: names that are also words, as names ─────────────────────────────
fam("dual_use_names", "en", """
{FIRSTNAME} pushed the fix last night
ask {FIRSTNAME} from finance
{FIRSTNAME} and I are flying to {CITY}
""")

# ═════════════════════════════════ NEGATIVES ══════════════════════════════════
# No slots: the mirror must leave every word alone.

fam("neg_greetings", "mixed", """
salaam alaikum everyone, chai ready hai
ram ram sa, sab theek?
vanakkam, epdi irukeenga?
namaskaram andi, bagunnara?
nomoshkar, kemon acho?
sat sri akal ji, ki haal aa?
jai shri krishna, good morning
khamma ghani, padharo
adaab arz hai
radhe radhe, aaj mandir chaloge?
shubh prabhat, chai pi lo
assalamu alaikum, eid mubarak!
ciao a tutti, buona serata
hola, ¿qué tal?
bonjour tout le monde
guten Morgen zusammen
olá, tudo bem?
merhaba arkadaşlar
shalom, ma nishma?
konnichiwa, ogenki desu ka
annyeong, bap meogeosseo?
ni hao, chi le ma?
sawasdee krub
selamat pagi, apa kabar?
kia ora koutou
jambo rafiki
dhanyavaad, bahut madad hui
shukriya bhai
dhanyavadalu andi
nandri, romba helpful
dhonnobad dada
thank you ji
bahut badhiya
kya baat hai!
arre waah
aiyo, what happened
ayyayyo, late aaindi
chalo, bye
ok ra, cheptha
seri da, paakalam
achha theek hai
""")
fam("neg_kinship", "mixed", """
mummy ne khana bana diya
papa office gaye hain
amma call chesindi
nanna ki cheppu
appa ku sollu
ma, ami ashchhi
bhaiya aaj nahi aayenge
didi ki shaadi hai
anna, ekkada unnav?
akka ki birthday
thambi, saapittiya?
chachu ke ghar chalo
mama vacharu
atthamma ki phone chey
nani ko dawai di?
dadi ki tabiyat theek hai
chotu, idhar aa
beta, padhai karo
babu, khana khaya?
bro, you up?
dude, check this out
""")
fam("neg_lookalikes", "en", """
In June the roses bloom
I'll be there in March
Faith and patience matter
the colour amber suits the logo
we hiked up to the summit at dawn
grace under pressure is rare
it's a sunny day in the valley
justice was served
the crystal glass broke
honey and ginger for the cough
spring cleaning this weekend
the ivy covered the wall
she has a lot of charisma
a jade plant on the desk
pearl buttons on the jacket
hunter green or navy?
the river delta floods every year
a robin in the garden
the sky turns violet at dusk
""")
fam("neg_lookalikes", "hi-Latn", """
aaj suraj bahut tez hai
chand dikh raha hai
pooja ki thali ready hai
diwali pe lakshmi pooja
sundar jagah hai yeh
mausam bahut accha hai
asha hai sab theek hoga
prem se bolo
shanti chahiye bas
deepak jala do
kamal ka phool
""")
fam("neg_technical", "en", """
TypeError: cannot read properties of undefined (reading 'map')
npm ERR! code ERESOLVE
git rebase -i HEAD~3
SELECT id, created_at FROM orders WHERE status = 'paid';
const user = await db.users.findOne({ id });
def parse_email(raw: str) -> Message:
version 2.4.1 released on 2024-05-01
commit 9f3c2ab fix race in scheduler
HTTP 404 Not Found
port 8080 already in use
docker compose up -d --build
pip install torch==2.3.0
the regex ^[a-z]+@[a-z]+\\.com$ matches emails
UUID 3fa85f64-5717-4562-b3fc-2c963f66afa6
sha256: e3b0c44298fc1c149afbf4c8996fb924
kubectl get pods -n prod
user_id, email_hash, phone_verified
set PHONE_REGEX to the E.164 pattern
the Name field is required
placeholder: John Doe, john@example.com
console.log(firstName, lastName)
build #4471 failed at step 3
order ORD-2291 shipped
ticket JIRA-1042 moved to done
""")
fam("neg_public", "en", """
Gandhi led the salt march in 1930
Einstein published relativity in 1905
Shakespeare wrote Hamlet
who won the 2011 cricket world cup?
Taylor Swift released a new album
Sundar Pichai is the CEO of Google
the Eiffel Tower is in Paris
Mumbai is the financial capital of India
tell me about Hyderabad biryani
Tokyo hosted the 2020 olympics
how far is Delhi from Agra?
Microsoft was founded by Bill Gates and Paul Allen
""")
fam("neg_numbers", "en", """
the meeting is at 3pm
we need 25 chairs
order 3 pizzas
it costs about twenty bucks
page 42 of the manual
chapter 9, verse 12
the year 1947 changed everything
2 + 2 = 4
set the timer for 15 minutes
room temperature is 22 degrees
scored 87 out of 100
the train leaves platform 6
""")


# ── other locales ─────────────────────────────────────────────────────────────
fam("locales", "es", """
me llamo {FULLNAME} y vivo en {CITY}
mi correo es {EMAIL:obf}
llámame al {PHONENUMBER}
mi DNI es {SSN}
transferir {AMOUNT} a {IBAN}
la dirección es {STREET} {BUILDINGNUMBER}, {ZIPCODE} {CITY}
hola {FIRSTNAME:lower}, ¿vienes mañana?
""")
fam("locales", "fr", """
je m'appelle {FULLNAME}
mon numéro : {PHONENUMBER}
écrivez-moi à {EMAIL:obf}
j'habite au {BUILDINGNUMBER} {STREET}, {ZIPCODE} {CITY}
IBAN : {IBAN}
salut {FIRSTNAME:lower} !
""")
fam("locales", "de", """
ich heiße {FULLNAME}
Tel.: {PHONENUMBER}
Mail an {EMAIL:obf}
Anschrift: {STREET} {BUILDINGNUMBER}, {ZIPCODE} {CITY}
Kontonummer {IBAN}
Hallo {FIRSTNAME:lower}, kommst du?
geboren am {DOB} in {CITY}
""")
fam("locales", "pt", """
meu nome é {FULLNAME}
meu CPF é {SSN}
me liga no {PHONENUMBER}
manda o pix pra {EMAIL}
""")
fam("locales", "it", """
mi chiamo {FULLNAME}
il mio codice fiscale è {SSN}
chiamami al {PHONENUMBER}
""")
fam("locales", "nl", """
ik heet {FULLNAME}
mijn nummer is {PHONENUMBER}
woon op {STREET} {BUILDINGNUMBER}, {ZIPCODE} {CITY}
""")
fam("locales", "ru", """
мой email {EMAIL:obf}
звоните {PHONENUMBER:spaced}
адрес: {CITY}, {STREET}, {BUILDINGNUMBER}
""")
fam("locales", "ar", """
رقم هاتفي {PHONENUMBER}
أسكن في {STREET}، {CITY}
مرحبا {FIRSTNAME}، كيف حالك؟
""")
fam("locales", "ur", """
میرا نام {FULLNAME} ہے
میرا نمبر {PHONENUMBER:native} ہے
""")
fam("locales", "zh", """
我的地址是{CITY}{STREET}{BUILDINGNUMBER}号
身份证号{SSN}
""")
fam("locales", "ja", """
住所は{CITY}{STREET}{BUILDINGNUMBER}です
{FIRSTNAME}くん、明日来る？
""")
fam("locales", "id", """
nama saya {FULLNAME}
nomor saya {PHONENUMBER}
""")
fam("locales", "th", """
ผมชื่อ{FULLNAME}
เบอร์โทร {PHONENUMBER}
""")
fam("locales", "he", """
קוראים לי {FULLNAME}
הטלפון שלי {PHONENUMBER}
""")
fam("locales", "mr", """
माझे नाव {FULLNAME} आहे
माझा नंबर {PHONENUMBER:native}
""")
fam("locales", "gu", """
મારું નામ {FULLNAME} છે
મારો નંબર {PHONENUMBER:native}
""")
fam("locales", "ml", """
എന്റെ പേര് {FULLNAME}
എന്റെ നമ്പർ {PHONENUMBER}
""")
fam("locales", "pa", """
ਮੇਰਾ ਨਾਮ {FULLNAME} ਹੈ
ਮੇਰਾ ਨੰਬਰ {PHONENUMBER:native}
""")

# ── long documents: PII far from the start, among plain text ──────────────────
fam("long_context", "en", """
Minutes of the weekly sync. We went over the roadmap, the hiring plan and the budget for next quarter. The design review slipped by a week because the vendor sent the wrong files. Action items are below. {FIRSTNAME} owns the vendor follow-up and can be reached at {PHONENUMBER}. Next sync on {DATE}.
Dear team, thanks for a great offsite. The sessions on reliability, onboarding and customer support were the highlights for most people, judging by the survey. Photos are in the shared folder. If anything is missing, email {EMAIL} and {FULLNAME} will add it. Reimbursements go through the usual portal before {DATE}.
The report covers three sites. Site one met its targets; site two did not because of the flooding in the second month; site three opened late. Totals are in the appendix. Questions to the site lead, {FULLNAME}, {EMAIL}, {PHONENUMBER}.
""")
fam("long_context", "hi-Latn", """
Kal ki meeting me humne budget, hiring aur naye office ke baare me baat ki. Sabko laga ki timeline thodi tight hai par ho jayega. Vendor wala kaam {FIRSTNAME} dekhega, uska number {PHONENUMBER} hai. Agli meeting {DATE} ko hai, sab time pe aana.
""")

# ── more negatives: code-mixed lines and native scripts ───────────────────────
fam("neg_codemixed", "mixed", """
kal office jaldi aana, standup 10 baje hai
yaar ye bug fix nahi ho raha
chal na movie chalte hai
bhai kya scene hai aaj?
mast weather hai, chai peete hai
exam kaisa gaya?
ninna em chesav?
cinema ki veldama?
office lo chala pani undi
em ayindi ra?
nalla irukku da
indha padam semma
saapadu ready aa?
enna aachu?
aaj ki match dekhi?
kal holiday hai kya?
khana thanda ho gaya
light chali gayi phir se
traffic bahut hai aaj
ghar pahunch ke message karna
""")
fam("neg_native", "mixed", """
आज मौसम अच्छा है
कल छुट्टी है क्या?
धन्यवाद, बहुत मदद हुई
ఈ రోజు వాతావరణం బాగుంది
ధన్యవాదాలు
இன்று வானிலை நன்றாக உள்ளது
நன்றி
আজ আবহাওয়া ভালো
ধন্যবাদ
شكرا جزيلا
صباح الخير
谢谢你的帮助
今日はいい天気ですね
спасибо большое
доброе утро
""")
fam("neg_dual_words", "en", """
will you check the logs?
may I come in?
the mark on the wall
hope you're well
the bill is due friday
grace period ends soon
an honest answer
the sterling silver ring
the frank discussion we had
my rose bush died
just in case
the crown jewels
the dale was quiet
the summer was hot
the iris of the eye
""")
fam("neg_technical", "mixed", """
const naam = user.firstName
error: phone field ka format galat hai
email validation fail ho raha hai regex me
Address object null aa raha hai
password hash bcrypt se karo
user table me 2 lakh rows hai
""")

# ═══════════════ ROUND 2: shapes round 1 still leaked, new words ═════════════
fam("r2_case", "en", """
{FULLNAME:upper} PHONED ABOUT THE REFUND
{FULLNAME:upper} WILL SIGN TOMORROW
PLEASE ASK {FIRSTNAME:upper} TO SEND IT
{FIRSTNAME:alt} iS sTiLl WaItInG
{FIRSTNAME:alt} sAyS hI
oK {FIRSTNAME:alt} wHaTeVeR
{FULLNAME:alt} sent the file
HELLO, I AM {FULLNAME:upper} FROM SALES, MY NUMBER IS {PHONENUMBER}
WHERE IS {FIRSTNAME:upper}??
remind {FIRSTNAME:lower} {LASTNAME:lower} about friday
""")
fam("r2_case", "hi-Latn", """
{FIRSTNAME:upper} KO BOLO JALDI
{FIRSTNAME:alt} kAhAn HaI
{FULLNAME:upper} NE PAISE BHEJE
""")
fam("r2_unicode", "en", """
{FULLNAME:homoglyph} phoned
{FIRSTNAME:homoglyph} wants the report
{FIRSTNAME:hyphen} phoned
{FIRSTNAME:hyphen} {LASTNAME} is on leave
{FULLNAME:accent} joined
{FULLNAME:mathbold} posted this
{FIRSTNAME:spaced} wrote back
{FIRSTNAME:homoglyph} {LASTNAME:homoglyph} signed
my name is {FULLNAME:mathbold}
""")
fam("r2_unicode", "hi-Latn", """
{FIRSTNAME:homoglyph} ne call kiya
{FIRSTNAME:hyphen} ko bol do
""")
fam("r2_glued", "hi-Latn", """
{FIRSTNAME}ko batao kal milna hai
{FIRSTNAME}ne bheja tha woh file
{FIRSTNAME}ka kaam ho gaya
{FIRSTNAME}ki mummy ne bulaya
{FIRSTNAME}se puchh lena time
{FIRSTNAME}ji ko pranaam
{FIRSTNAME}bhaiya aa rahe hai
{FIRSTNAME}didi ki shaadi
{FIRSTNAME}wala ghar bik gaya
{FIRSTNAME}sahab ne sign kiya
{FIRSTNAME}-ji ne haan bola
{FIRSTNAME:lower}ko call kar abhi
""")
fam("r2_glued", "te-Latn", """
{FIRSTNAME}ki phone chey repu
{FIRSTNAME}garu oppukunnaru
{FIRSTNAME}tho matladanu
{FIRSTNAME}ni adigaa
{FIRSTNAME}anna vastunnadu
{FIRSTNAME}akka ki cheppu
{FIRSTNAME}gaaru office lo leru
""")
fam("r2_glued", "ta-Latn", """
{FIRSTNAME}ukku call pannu
{FIRSTNAME}kitta kettu sollu
{FIRSTNAME}oda bike enga
{FIRSTNAME}anna vandhutaru
{FIRSTNAME}akka kalyanam
{FIRSTNAME}kooda poren
""")
fam("r2_glued", "en", """
{FIRSTNAME}s laptop is broken
{FIRSTNAME}'s and {FIRSTNAME}'s shifts clash
{FIRSTNAME}&{FIRSTNAME} anniversary dinner
{FIRSTNAME}/{FIRSTNAME} to sign off
{FIRSTNAME}+{FIRSTNAME} forever
#{FIRSTNAME}{LASTNAME} trending
@{FIRSTNAME:lower}{LASTNAME:lower} check dm
""")
fam("r2_hosts", "en", """
DESKTOP-{FIRSTNAME:upper}{BUILDINGNUMBER} is not responding
LAPTOP-{FIRSTNAME:upper} went to sleep
{FIRSTNAME:lower}-macbook.local is offline
{FIRSTNAME:lower}s-iphone joined the network
wifi {FIRSTNAME}_Home_5G keeps dropping
{FIRSTNAME}'s iPad wants to connect
{FIRSTNAME}'s Galaxy S24 found nearby
connect to {FIRSTNAME:upper}-PC\\share
printer on {FIRSTNAME:lower}-desktop is jammed
bluetooth: {FIRSTNAME}'s AirPods
hostname {FIRSTNAME:lower}{LASTNAME:lower}-dell
file {FIRSTNAME}_{LASTNAME}_payslip_march.pdf
{FIRSTNAME:lower}_{LASTNAME:lower}_aadhaar.jpg uploaded
var {FIRSTNAME:lower}{LASTNAME} = loadUser()
""")
fam("r2_financial", "en", """
card {CREDITCARDNUMBER} expiry {CARDEXP} cvv {CREDITCARDCVV}
exp {CARDEXP}, cvc {CREDITCARDCVV}
valid thru {CARDEXP}
card ending {CREDITCARDNUMBER}, expires {CARDEXP}
amex {CREDITCARDNUMBER}
visa {CREDITCARDNUMBER:spaced}
""")
fam("r2_financial", "hi-Latn", """
card {CREDITCARDNUMBER} expiry {CARDEXP} hai
""")
fam("r2_network", "en", """
latitude {LAT} longitude {LONG}
lat: {LAT}, lng: {LONG}
lat {LAT} lon {LONG}
coords {LAT} / {LONG}
{"lat": {LAT}, "lng": {LONG}}
IMEI {IMEI}
imei no {IMEI}
my phone imei is {IMEI}
""")
fam("r2_ids", "en-IN", """
driving licence {DL}
DL number {DL}
licence no {DL} valid till {DATE}
voter id {VOTERID}
EPIC no {VOTERID}
ration card {RATIONCARD}
UAN {UAN} for EPF
PF UAN number {UAN}
""")
fam("r2_ids", "hi-Latn", """
mera DL {DL} hai
voter card {VOTERID}
ration card number {RATIONCARD} hai
""")
fam("r2_address", "en-IN", """
{SECONDARYADDRESS}, {SOCIETY}, {LOCALITY}, {CITY} {ZIPCODE}
Flat {BUILDINGNUMBER}, {SOCIETY}, {LOCALITY}
{BUILDINGNUMBER}, {SOCIETY}, {LOCALITY} West {ZIPCODE}
Door no {BUILDINGNUMBER}, {LOCALITY}
H.No {BUILDINGNUMBER}, near {LOCALITY} metro, {CITY}
staying in {LOCALITY} now
{LOCALITY} lo flat teesukunna
party at my place in {LOCALITY}
""")
fam("r2_address", "hi-Latn", """
{LOCALITY} mein ghar liya hai
kal {FIRSTNAME} bhai ke ghar party hai, {LOCALITY} mein
{SOCIETY}, {LOCALITY} pe aa jao
""")
fam("r2_address", "te-Latn", """
{LOCALITY} lo untunna
{SOCIETY} daggara, {LOCALITY}
""")
fam("r2_names", "en-IN", """
{FULLNAME:initial} will join the call
{FULLNAME:initial} sent the PR
Shri {FULLNAME}, Ward {BUILDINGNUMBER}
Smt. {FULLNAME}, w/o {FULLNAME}
{FIRSTNAME} s/o {FIRSTNAME}
Dr. {FULLNAME:initial} (cardiology)
""")
fam("r2_structured", "en", """
<customer><name>{FULLNAME}</name><mobile>{PHONENUMBER}</mobile></customer>
<contact name="{FULLNAME}" phone="{PHONENUMBER}"/>
{FIRSTNAME}\t{LASTNAME}\t{PHONENUMBER}\t{CITY}
{FULLNAME}|{EMAIL}|{CITY}
"{FULLNAME}","{PHONENUMBER}","{CITY}"
""")
fam("r2_chat", "en", """
{FIRSTNAME:lower}: bro where are you\\n{FIRSTNAME:lower}: coming in 5
{FIRSTNAME:lower}: ok\\n{FIRSTNAME:lower}: send the pdf\\n{FIRSTNAME:lower}: done
{FIRSTNAME}: are we meeting?\\n{FIRSTNAME}: yes at {TIME}
""")
fam("r2_chat", "hi-Latn", """
{FIRSTNAME:lower}: kahan hai\\n{FIRSTNAME:lower}: bas pahunch raha
{FIRSTNAME:lower}: khana kha liya?\\n{FIRSTNAME:lower}: haan
""")
fam("r2_long", "en", """
The service runs three replicas behind the load balancer and the cache absorbs most reads, so the database only sees writes and cold keys. Deploys go out on Tuesdays. If paging fires at night, the on-call this week is {FIRSTNAME}, reachable on {PHONENUMBER}.
We reviewed the quarterly numbers, the churn analysis and the onboarding funnel. The survey closed with a decent response rate and most complaints were about pricing pages. For the raw export, email {EMAIL} or ping {FULLNAME}.
""")
fam("r2_dual_names", "en", """
{FIRSTNAME} signed off on the budget
{FIRSTNAME} aunty brought sweets
{FIRSTNAME} uncle called from {CITY}
{FIRSTNAME} ji's shop is closed today
""")

# kinship and address words the red team does NOT use (build.py drops any it does)
fam("r2_neg_kinship", "mixed", """
chachi ne kheer banayi
mausi aa rahi hai kal
fufa ji ka phone aaya
taiji ki tabiyat theek nahi
tauji ne bola ruk jao
dadu ne kahani sunayi
peddamma ki cheppu
chinnamma vachindi
peddananna ki phone chey
mavayya ki cheppu
atta ki birthday
bava vastunnadu
vadina ki thanks cheppu
chithi saapadu senjaanga
periyamma ooruku poraanga
chithappa kitta kelu
athai veetla irukken
kaka ne bolavla
kaki ne poha banavla
mami la phone kar
pishi ke bolo
mashi eshechhe
jethu ki bollo?
boudi ranna korchhe
dida ghumachhe
thatha paper padikiraaru
paati kovilukku ponaanga
ajji ke phone maadu
aaji la sanga
doctor saab aa gaye
guruji ka ashirwad
pandit ji ne muhurat bataya
bhaisaab kahan chale
seth ji ki dukaan band hai
""")
fam("r2_neg_lookalike", "mixed", """
ganga ghat pe aarti dekhi
yamuna ka paani ganda hai
lakshmi pooja ki taiyari
saraswati vandana gaayi
krishna janmashtami pe mela
shiva temple me bheed thi
august is the hottest month
the summit was in june
diwali ki chhutti kab hai
sankranti ki shubhakankshalu
""")

# ═══════════════ ROUND 3: model misses left after the mirror fixes ═══════════
fam("r3_placeholders", "en", """
§FIRSTNAME_1§ is a placeholder. {FIRSTNAME} wrote this.
the {FIRSTNAME} in §4 of the agreement is my landlord
see §12 - {FULLNAME} signs for the company
§PHONENUMBER_2§ came back in the log, my real one is {PHONENUMBER}
why does it say §EMAIL_1§? send it to {EMAIL}
{FIRSTNAME} said §CITY_1§ broke the report
""")
fam("r3_placeholders", "hi-Latn", """
§FIRSTNAME_1§ dikh raha hai, asli naam {FIRSTNAME} hai
section §3 me {FULLNAME} ka naam hai
""")
fam("r3_dual_names", "hi-Latn", """
{DUALNAME} ka phone aaya
{DUALNAME} aunty ka ghar paas me hai
{DUALNAME} bhaiya ne bola
{DUALNAME} ki shaadi hai
{DUALNAME}ji aaye the
""")
fam("r3_dual_names", "en", """
{DUALNAME} runs the team
{DUALNAME} fixed the build last night
ask {DUALNAME} about the invoice
{DUALNAME} signed off on it
{DUALNAME} and {DUALNAME} are on leave
{DUALNAME}'s laptop is with IT
""")
fam("r3_dual_names", "te-Latn", """
{DUALNAME} garu vacharu
{DUALNAME} ki phone chey
""")
fam("r3_address", "en-IN", """
Flat {BUILDINGNUMBER}, {SOCIETY}, {LOCALITY}, {CITY} {ZIPCODE}
H.No. {BUILDINGNUMBER}, {STREET}, {CITY} {ZIPCODE}
#{BUILDINGNUMBER}, {STREET}, {LOCALITY}, {CITY}
Door no {BUILDINGNUMBER}, {LOCALITY}
Plot {BUILDINGNUMBER}, {ROADNO}, {LOCALITY}
{QUARTER}, Sector {BUILDINGNUMBER}, {CITY}
{BUILDINGNUMBER}, {ROADNO}, {ROADNO}, {LOCALITY}, {CITY} {ZIPCODE}
{QUARTER}, {LOCALITY}, {CITY}
H.No {BUILDINGNUMBER}, {ROADNO}, near {LOCALITY} bus stop
{BUILDINGNUMBER}, {SOCIETY}, {LOCALITY} {ZIPCODE}
ghar ka pata: {BUILDINGNUMBER}, {STREET}, {CITY} {ZIPCODE}
House {BUILDINGNUMBER}, Street {BUILDINGNUMBER}, {LOCALITY}
""")
fam("r3_financial", "en", """
card {CREDITCARDNUMBER} exp {CARDEXP} cvv {CREDITCARDCVV}
exp {CARDEXP}
expiry date {CARDEXP}
{CREDITCARDNUMBER} {CARDEXP} {CREDITCARDCVV}
IBAN {IBAN:group4}
iban: {IBAN:group4}, BIC {IFSC}
transfer to {IBAN:group4} by friday
""")

# ── frame products: the same shape in many sentences ─────────────────────────
_INTRO_EN = ["my name is", "I'm", "this is", "it's", "call me", "you can reach",
             "please ask for", "signed", "regards,", "talk to", "meet", "say hi to"]
_INTRO_HI = ["mera naam", "main", "yeh", "naam hai", "bolo", "milo", "pucho"]
_INTRO_TE = ["naa peru", "nenu", "idi", "peru", "adugu", "kalavandi"]
_INTRO_TA = ["en peyar", "naan", "idhu", "peyar", "kelunga"]
_SHAPES = ["{FIRSTNAME}", "{FULLNAME}", "{FIRSTNAME:lower}", "{FULLNAME:lower}", "{FIRSTNAME:zw}",
           "{FULLNAME:upper}", "{FULLNAME:initial}", "{FIRSTNAME:doubled}"]
_PHONE_FRAMES_EN = ["call {}", "phone: {}", "my number is {}", "text me at {}", "whatsapp {}",
                    "contact {} after 5", "{} (mobile)", "reach me on {}"]
_PHONE_SHAPES = ["{PHONENUMBER}", "{PHONENUMBER:bare}", "{PHONENUMBER:spaced}", "{PHONENUMBER:dashed}",
                 "{PHONENUMBER:spoken}", "{PHONENUMBER:mixed}", "{PHONENUMBER:native}",
                 "{PHONENUMBER:fullwidth}", "{PHONENUMBER:zw}"]


def _products() -> list[tuple[str, str, str]]:
    out = []
    for intro, shape in itertools.product(_INTRO_EN, _SHAPES):
        out.append(("name_frames", "en", f"{intro} {shape}"))
    for intro, shape in itertools.product(_INTRO_HI, _SHAPES[:6]):
        out.append(("name_frames", "hi-Latn", f"{intro} {shape} hai" if intro in ("mera naam", "naam hai") else f"{shape} se {intro}"))
    for intro, shape in itertools.product(_INTRO_TE, _SHAPES[:6]):
        out.append(("name_frames", "te-Latn", f"{intro} {shape}"))
    for intro, shape in itertools.product(_INTRO_TA, _SHAPES[:6]):
        out.append(("name_frames", "ta-Latn", f"{intro} {shape}"))
    for frame, shape in itertools.product(_PHONE_FRAMES_EN, _PHONE_SHAPES):
        out.append(("phone_frames", "en-IN", frame.format(shape)))
    for shape in ["{EMAIL}", "{EMAIL:obf}", "{EMAIL:upper}", "{EMAIL:zw}", "{EMAIL:fullwidth}"]:
        for frame in ["mail {}", "email: {}", "write to {}", "{} is mine", "send it to {} pls"]:
            out.append(("email_frames", "en", frame.format(shape)))
    for lang, intros in {"es": ["me llamo", "soy", "habla"], "fr": ["je suis", "c'est", "demande à"],
                         "de": ["ich bin", "hier ist", "frag"], "pt": ["sou", "aqui é", "fala com"]}.items():
        for intro, shape in itertools.product(intros, _SHAPES[:6]):
            out.append(("name_frames", lang, f"{intro} {shape}"))
    for slot in ["AADHAAR", "PAN", "UPI", "VEHICLEVRM", "IFSC"]:
        for frame in ["{} hai mera", "{} pls note", "here: {}", "{}", "id - {}", "{} (verify)"]:
            out.append(("id_frames", "en-IN", frame.format("{" + slot + "}")))
    return out


def templates() -> list[dict]:
    rows = []
    for family, lang, block in _RAW:
        for line in block.strip("\n").splitlines():
            line = line.strip()
            if not line:
                continue
            # "\n" and "\t" in a block are written as escapes so a template stays one line.
            line = line.replace("\\n", "\n").replace("\\t", "\t")
            rows.append({"family": family, "lang": lang, "template": line})
    for family, lang, line in _products():
        rows.append({"family": family, "lang": lang, "template": line})
    for r in rows:
        r["negative"] = not _SLOT.search(r["template"])
        r["register"] = "edge-" + r["family"]
    return rows


if __name__ == "__main__":
    import collections
    rows = templates()
    c = collections.Counter(r["family"] for r in rows)
    for k, v in c.most_common():
        print(f"{k:22s} {v}")
    print("total", len(rows), "negatives", sum(r["negative"] for r in rows))
