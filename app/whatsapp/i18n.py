import re

URDU_RE = re.compile(r"[\u0600-\u06FF]")
ROMAN_WORDS = {
    "aap", "ap", "mujhe", "mujhay", "mjhe", "hai", "hain", "kya", "kia", "nahi", "nahin", "nai", "mein",
    "main", "ko", "ka", "ki", "ke", "kaise", "kese", "karna", "karni", "karein", "chahiye", "chahye",
    "batao", "batain", "bataiye", "kitna", "kitni", "kitne", "kab", "kahan", "salam", "assalam", "walaikum",
    "naukri", "hamara", "mera", "meri", "mere", "tha", "thi", "ho", "hoga", "hogi", "kar", "sakta", "sakte",
    "shukriya", "jaldi", "bhai", "sahab", "sir", "janab", "kaun", "kon", "kyun", "lagega", "lagta",
}


def detect_lang(text: str):
    """Returns 'ur', 'rur', 'en' or None when there is no text."""
    if not text or not text.strip():
        return None
    if URDU_RE.search(text):
        return "ur"
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return None
    hits = sum(1 for w in words if w in ROMAN_WORDS)
    if hits and hits / len(words) >= 0.2:
        return "rur"
    return "en"


TEXTS = {
"greet": {
 "en": "Assalam o Alaikum! 👋 Welcome to {agency}.\nI'm the automated assistant and will help you apply quickly. You can ask me questions any time. Type *agent* to talk to our staff.",
 "rur": "Assalam o Alaikum! 👋 {agency} mein khush amdeed.\nMain automated assistant hoon aur apply karne mein aap ki madad karunga. Aap kisi bhi waqt sawal pooch sakte hain. Staff se baat ke liye *agent* likhein.",
 "ur": "السلام علیکم! 👋 {agency} میں خوش آمدید۔\nمیں خودکار اسسٹنٹ ہوں اور اپلائی کرنے میں آپ کی مدد کروں گا۔ آپ کسی بھی وقت سوال پوچھ سکتے ہیں۔ اسٹاف سے بات کے لیے *agent* لکھیں۔"},
"ask_job": {
 "en": "Which position are you applying for? Reply with the *number* or the job name:\n\n{jobs}",
 "rur": "Aap kis position ke liye apply kar rahe hain? *Number* ya job ka naam likhein:\n\n{jobs}",
 "ur": "آپ کس پوزیشن کے لیے اپلائی کر رہے ہیں؟ *نمبر* یا جاب کا نام لکھیں:\n\n{jobs}"},
"ask_job_free": {
 "en": "Which position are you applying for? Please type the job title.",
 "rur": "Aap kis position ke liye apply kar rahe hain? Job ka naam likhein.",
 "ur": "آپ کس پوزیشن کے لیے اپلائی کر رہے ہیں؟ براہ کرم جاب کا نام لکھیں۔"},
"job_invalid": {
 "en": "Sorry, I couldn't match that job. Please reply with a number from the list.",
 "rur": "Maazrat, ye job match nahi hui. Barah-e-karam list mein se number likhein.",
 "ur": "معذرت، یہ جاب نہیں ملی۔ براہ کرم فہرست میں سے نمبر لکھیں۔"},
"ask_name": {
 "en": "Please send your *full name* (as on your ID card/passport).",
 "rur": "Apna *poora naam* likhein (jaisa ID card/passport par hai).",
 "ur": "اپنا *پورا نام* لکھیں (جیسا شناختی کارڈ/پاسپورٹ پر ہے)۔"},
"name_invalid": {
 "en": "Please send a valid name using letters only.",
 "rur": "Barah-e-karam sahi naam likhein (sirf huroof).",
 "ur": "براہ کرم درست نام لکھیں (صرف حروف)۔"},
"ask_father": {
 "en": "What is your *father's name*?",
 "rur": "Aap ke *walid ka naam* kya hai?",
 "ur": "آپ کے *والد کا نام* کیا ہے؟"},
"ask_dob": {
 "en": "Your *date of birth*? (DD-MM-YYYY, e.g. 25-03-1995)",
 "rur": "Aap ki *tareekh-e-paidaish*? (DD-MM-YYYY, jaise 25-03-1995)",
 "ur": "آپ کی *تاریخ پیدائش*؟ (DD-MM-YYYY، مثلاً 25-03-1995)"},
"dob_invalid": {
 "en": "That date doesn't look right. Please send it like 25-03-1995.",
 "rur": "Ye tareekh theek nahi lag rahi. Is tarah likhein: 25-03-1995.",
 "ur": "یہ تاریخ درست نہیں لگ رہی۔ اس طرح لکھیں: 25-03-1995"},
"ask_cnic": {
 "en": "Your *ID card (CNIC) number*? (13 digits, e.g. 35202-1234567-1)",
 "rur": "Aap ka *shanakhti card (CNIC) number*? (13 digits, jaise 35202-1234567-1)",
 "ur": "آپ کا *شناختی کارڈ نمبر*؟ (13 ہندسے، مثلاً 35202-1234567-1)"},
"cnic_invalid": {
 "en": "CNIC must be exactly 13 digits. Please send it again.",
 "rur": "CNIC 13 digits ka hona chahiye. Dobara likhein.",
 "ur": "شناختی کارڈ نمبر 13 ہندسوں کا ہونا چاہیے۔ دوبارہ لکھیں۔"},
"ask_passport": {
 "en": "Your *passport number*? (type *skip* if you don't have one)",
 "rur": "Aap ka *passport number*? (agar nahi hai to *skip* likhein)",
 "ur": "آپ کا *پاسپورٹ نمبر*؟ (اگر نہیں ہے تو *skip* لکھیں)"},
"passport_invalid": {
 "en": "That passport number doesn't look right (6-9 letters/digits). Please check it, or type *skip*.",
 "rur": "Passport number theek nahi lag raha (6-9 huroof/digits). Check karein ya *skip* likhein.",
 "ur": "پاسپورٹ نمبر درست نہیں لگ رہا (6 سے 9 حروف/ہندسے)۔ چیک کریں یا *skip* لکھیں۔"},
"ask_gulf": {
 "en": "Do you have *Gulf / foreign experience*? Write country, job and years (e.g. Saudi Arabia, Welder, 3 years) or type *none*.",
 "rur": "Kya aap ke paas *Gulf / bahar ke mulk ka tajurba* hai? Country, job aur saal likhein (jaise Saudi Arabia, Welder, 3 saal) ya *none* likhein.",
 "ur": "کیا آپ کے پاس *خلیجی / بیرون ملک تجربہ* ہے؟ ملک، کام اور سال لکھیں (مثلاً سعودی عرب، ویلڈر، 3 سال) یا *none* لکھیں۔"},
"ask_pk": {
 "en": "Your *Pakistan experience*? Write job and years, or type *none*.",
 "rur": "Aap ka *Pakistan ka tajurba*? Job aur saal likhein ya *none* likhein.",
 "ur": "آپ کا *پاکستان کا تجربہ*؟ کام اور سال لکھیں یا *none* لکھیں۔"},
"ask_degree": {
 "en": "Your highest *education / degree*? (e.g. Matric, FSc, BSc, Diploma)",
 "rur": "Aap ki sab se oonchi *taleem / degree*? (jaise Matric, FSc, BSc, Diploma)",
 "ur": "آپ کی اعلیٰ ترین *تعلیم / ڈگری*؟ (مثلاً میٹرک، ایف ایس سی، بی ایس سی، ڈپلومہ)"},
"ask_email": {
 "en": "Your *email address*? (type *skip* if none)",
 "rur": "Aap ka *email address*? (agar nahi hai to *skip* likhein)",
 "ur": "آپ کا *ای میل ایڈریس*؟ (اگر نہیں ہے تو *skip* لکھیں)"},
"email_invalid": {
 "en": "That email doesn't look right. Please check it, or type *skip*.",
 "rur": "Email theek nahi lag raha. Check karein ya *skip* likhein.",
 "ur": "ای میل درست نہیں لگ رہی۔ چیک کریں یا *skip* لکھیں۔"},
"ask_docs": {
 "en": "Thank you! 📎 Now please send your documents here as photos or PDF:\n• CV / Resume\n• ID card (front & back)\n• Passport copy\n• Degree / experience certificates\n\nYou can send many files together. Type *done* when finished.",
 "rur": "Shukriya! 📎 Ab apne documents yahan photo ya PDF ki shakal mein bhejein:\n• CV / Resume\n• ID card (aagay aur peechay)\n• Passport copy\n• Degree / experience certificates\n\nAap kai files ek saath bhej sakte hain. Khatam ho jaye to *done* likhein.",
 "ur": "شکریہ! 📎 اب اپنے دستاویزات یہاں تصویر یا PDF کی شکل میں بھیجیں:\n• سی وی / ریزیومے\n• شناختی کارڈ (آگے اور پیچھے)\n• پاسپورٹ کاپی\n• ڈگری / تجربے کے سرٹیفکیٹ\n\nآپ کئی فائلیں ایک ساتھ بھیج سکتے ہیں۔ مکمل ہونے پر *done* لکھیں۔"},
"docs_hint": {
 "en": "Please attach your documents as a photo or PDF. Type *done* when you have sent everything.",
 "rur": "Barah-e-karam documents photo ya PDF mein bhejein. Sab bhej dein to *done* likhein.",
 "ur": "براہ کرم دستاویزات تصویر یا PDF میں بھیجیں۔ سب بھیج دیں تو *done* لکھیں۔"},
"docs_nag": {
 "en": "We haven't received any documents yet. Please attach your CV, ID card and passport copy here as photo or PDF.",
 "rur": "Abhi tak koi document nahi mila. Apni CV, ID card aur passport copy yahan photo ya PDF mein bhejein.",
 "ur": "ابھی تک کوئی دستاویز موصول نہیں ہوئی۔ اپنا سی وی، شناختی کارڈ اور پاسپورٹ کاپی یہاں تصویر یا PDF میں بھیجیں۔"},
"docs_reminder": {
 "en": "Reminder 🙏 we still need your documents (CV, ID card, passport copy, certificates) to process your application. Please send them here.",
 "rur": "Yaad-dehani 🙏 aap ki application process karne ke liye hamein abhi aap ke documents (CV, ID card, passport copy, certificates) chahiye. Yahan bhej dein.",
 "ur": "یاد دہانی 🙏 آپ کی درخواست پر کارروائی کے لیے ہمیں ابھی آپ کے دستاویزات (سی وی، شناختی کارڈ، پاسپورٹ کاپی، سرٹیفکیٹ) درکار ہیں۔ یہاں بھیج دیں۔"},
"form_reminder": {
 "en": "You haven't finished your application yet. Let's continue 👇\n\n{prompt}",
 "rur": "Aap ki application abhi mukammal nahi hui. Chalein jari rakhte hain 👇\n\n{prompt}",
 "ur": "آپ کی درخواست ابھی مکمل نہیں ہوئی۔ آگے بڑھتے ہیں 👇\n\n{prompt}"},
"done": {
 "en": "✅ Thank you {name}! Your application is received.\n\nReference No: *{ref}*\nPosition: {position}\nFiles on record: {n}\n\nOur team will contact you soon. You can still send more documents here anytime.",
 "rur": "✅ Shukriya {name}! Aap ki application mil gayi hai.\n\nReference No: *{ref}*\nPosition: {position}\nFiles record par: {n}\n\nHamari team jald aap se rabta karegi. Aap kisi bhi waqt mazeed documents yahan bhej sakte hain.",
 "ur": "✅ شکریہ {name}! آپ کی درخواست موصول ہو گئی ہے۔\n\nریفرنس نمبر: *{ref}*\nپوزیشن: {position}\nریکارڈ پر فائلیں: {n}\n\nہماری ٹیم جلد آپ سے رابطہ کرے گی۔ آپ کسی بھی وقت مزید دستاویزات یہاں بھیج سکتے ہیں۔"},
"done_pending": {
 "en": "✅ Your details are saved (Ref No: *{ref}*), but your documents are still pending. Please send your CV, ID card and passport copy as soon as possible.",
 "rur": "✅ Aap ki details save ho gayi hain (Ref No: *{ref}*), lekin documents abhi baqi hain. Jald az jald CV, ID card aur passport copy bhej dein.",
 "ur": "✅ آپ کی تفصیلات محفوظ ہو گئی ہیں (ریفرنس نمبر: *{ref}*)، لیکن دستاویزات ابھی باقی ہیں۔ جلد از جلد سی وی، شناختی کارڈ اور پاسپورٹ کاپی بھیج دیں۔"},
"files_added": {
 "en": "✅ Additional files saved ({n} files on record). Thank you!",
 "rur": "✅ Mazeed files save ho gayin ({n} files record par). Shukriya!",
 "ur": "✅ مزید فائلیں محفوظ ہو گئیں (ریکارڈ پر {n} فائلیں)۔ شکریہ!"},
"media_early": {
 "en": "Got your file 👍 I've saved it. Let's finish your details first.",
 "rur": "Aap ki file mil gayi 👍 save kar li hai. Pehle details mukammal kar lete hain.",
 "ur": "آپ کی فائل مل گئی 👍 محفوظ کر لی ہے۔ پہلے تفصیلات مکمل کرتے ہیں۔"},
"voice_note": {
 "en": "Sorry, I can't listen to voice notes. Please type your message.",
 "rur": "Maazrat, main voice note nahi sun sakta. Barah-e-karam likh kar bhejein.",
 "ur": "معذرت، میں وائس نوٹ نہیں سن سکتا۔ براہ کرم لکھ کر بھیجیں۔"},
"unsupported_media": {
 "en": "Please send documents as a photo or PDF file.",
 "rur": "Barah-e-karam documents photo ya PDF file mein bhejein.",
 "ur": "براہ کرم دستاویزات تصویر یا PDF فائل میں بھیجیں۔"},
"handoff": {
 "en": "Okay, a staff member will reply to you shortly 🙏 (Type *bot* to return to the automated assistant.)",
 "rur": "Theek hai, hamara staff member jald aap ko jawab dega 🙏 (Automated assistant par wapas aane ke liye *bot* likhein.)",
 "ur": "ٹھیک ہے، ہمارا اسٹاف جلد آپ کو جواب دے گا 🙏 (خودکار اسسٹنٹ پر واپس آنے کے لیے *bot* لکھیں۔)"},
"bot_back": {
 "en": "The automated assistant is back. Type *apply* to start an application or ask me a question.",
 "rur": "Automated assistant wapas aa gaya hai. Application shuru karne ke liye *apply* likhein ya sawal poochein.",
 "ur": "خودکار اسسٹنٹ واپس آ گیا ہے۔ درخواست شروع کرنے کے لیے *apply* لکھیں یا سوال پوچھیں۔"},
"faq_fallback": {
 "en": "I'm not sure about that, so I've passed your question to our team. They will reply soon 🙏",
 "rur": "Mujhe is ka pakka jawab nahi pata, isliye aap ka sawal hamari team ko bhej diya hai. Wo jald jawab denge 🙏",
 "ur": "مجھے اس کا پکا جواب معلوم نہیں، اس لیے آپ کا سوال ہماری ٹیم کو بھیج دیا ہے۔ وہ جلد جواب دیں گے 🙏"},
"restart": {
 "en": "Sure, let's start a new application.",
 "rur": "Theek hai, naye sire se application shuru karte hain.",
 "ur": "ٹھیک ہے، نئے سرے سے درخواست شروع کرتے ہیں۔"},
"done_idle": {
 "en": "Your application is already submitted (Ref: *{ref}*). Send more documents here, type *apply* to update your details, or ask me a question.",
 "rur": "Aap ki application pehle hi jama ho chuki hai (Ref: *{ref}*). Mazeed documents yahan bhejein, details update karne ke liye *apply* likhein ya sawal poochein.",
 "ur": "آپ کی درخواست پہلے ہی جمع ہو چکی ہے (ریفرنس: *{ref}*)۔ مزید دستاویزات یہاں بھیجیں، تفصیلات اپڈیٹ کرنے کے لیے *apply* لکھیں یا سوال پوچھیں۔"},
}


def t(key: str, lang: str = "en", **kw) -> str:
    d = TEXTS[key]
    return (d.get(lang) or d["en"]).format(**kw)
