"""
rag/guardrails.py — Anti-hallucination and safety guardrails.

Layer 1: Scope detection — block off-topic questions
Layer 2: Faithfulness  — verify answer is grounded in context
Layer 3: Child safety  — flag inappropriate content
"""
from __future__ import annotations
import re
import logging
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class SafetyVerdict(str, Enum):
    PASS         = "pass"
    OUT_OF_SCOPE = "out_of_scope"
    UNFAITHFUL   = "unfaithful"
    UNSAFE       = "unsafe"


@dataclass
class GuardrailResult:
    verdict:           SafetyVerdict
    is_safe:           bool
    faithfulness_score:float
    reason:            str
    safe_fallback:     str | None = None


EPIC_KEYWORDS = {
    "arjuna","krishna","yudhishthira","bhima","nakula","sahadeva",
    "draupadi","duryodhana","bhishma","drona","karna","kunti",
    "rama","sita","lakshmana","hanuman","ravana","bharata",
    "dasharatha","sugriva","vibhishana","jatayu","mandodari",
    "mahabharata","ramayana","bhagavad gita","gita","mahabharat",
    "dharma","karma","moksha","kurukshetra","lanka","ayodhya",
    "pandava","kaurava","kshatriya","brahmin","yagna","yoga",
    "atman","brahman","vishnu","shloka","parva","kanda",
    "ashram","avatar","deva","asura","gandiva","pashupatastra",
}

NON_EPIC_WORDS = {
    "pizza","recipe","cook","cooking","food","restaurant",
    "movie","film","song","cricket","football","sport","soccer",
    "dinosaur","fossil","napoleon","einstein","shakespeare",
    "physics","chemistry","biology","math","algebra",
    "computer","internet","robot","smartphone",
    "country","capital","continent","ocean",
    "france","germany","italy","england","usa","russia","china","japan",
    "president","parliament","election","democracy",
}

# ── Localised fallback messages ────────────────────────────────────
# These are shown *instead of* the Guru's answer (out-of-scope question, or an
# answer that failed the faithfulness check). They were previously English-only,
# so a child who picked Telugu got a sudden English sentence — the single most
# visible way "answer in my language" appeared broken, since a fallback is
# exactly when the child is already confused.
# Generated with sarvam-105b-conversations and script-verified (2026-08-28).

NO_ANSWER_MESSAGES: dict[str, str] = {
    "en": "I could not find the answer to that in our texts today. Try asking about a specific character or story from the Mahabharata, Ramayana, or Bhagavad Gita! 🙏",
    "hi": "आज मुझे अपनी किताबों में इसका जवाब नहीं मिला। तुम महाभारत, रामायण या भगवद गीता की किसी खास कहानी या किरदार के बारे में पूछकर देखो! 🙏",
    "mr": "आज मला आपल्या ग्रंथांमध्ये त्याचे उत्तर सापडले नाही. तुम्ही महाभारत, रामायण किंवा भगवद्गीतेतील एखाद्या विशिष्ट पात्राबद्दल किंवा कथेबद्दल विचारून पाहू शकता! 🙏",
    "sa": "अद्य अस्माकं पुस्तकेषु तस्य उत्तरं न प्राप्तम्। महाभारतात्, रामायणात्, भगवद्गीतायाः वा कस्यचित् विशिष्टस्य पात्रस्य कथायाः वा विषये पृच्छतु! 🙏",
    "te": "ఈరోజు మన పుస్తకాలలో దానికి సమాధానం నాకు దొరకలేదు. మహాభారత, రామాయణ, లేదా భగవద్గీతల్లోని ఏదైనా ఒక పాత్ర లేదా కథ గురించి అడిగి చూడండి! 🙏",
    "ta": "இன்னைக்கு நம்ம புத்தகங்கள்ல அதற்கான பதில் எனக்குக் கிடைக்கல. மகாபாரதம், ராமாயணம் அல்லது பகவத் கீதைல இருந்து ஏதாவது ஒரு குறிப்பிட்ட கதாபாத்திரம் அல்லது கதையைப் பத்தி கேட்டுப் பாருங்க! 🙏",
    "kn": "ಇಂದು ನಮ್ಮ ಗ್ರಂಥಗಳಲ್ಲಿ ಅದರ ಉತ್ತರ ನನಗೆ ಸಿಗಲಿಲ್ಲ. ಮಹಾಭಾರತ, ರಾಮಾಯಣ ಅಥವಾ ಭಗವದ್ಗೀತೆಯಿಂದ ಯಾವುದಾದರೂ ನಿರ್ದಿಷ್ಟ ಪಾತ್ರ ಅಥವಾ ಕಥೆಯ ಬಗ್ಗೆ ಕೇಳಿ ನೋಡಿ! 🙏",
    "ml": "ഇന്ന് നമ്മുടെ പുസ്തകങ്ങളിൽ എനിക്കതിന് ഉത്തരം കണ്ടെത്താൻ കഴിഞ്ഞില്ല. മഹാഭാരതം, രാമായണം, അല്ലെങ്കിൽ ഭഗവദ്ഗീത എന്നിവയിലെ ഏതെങ്കിലും കഥാപാത്രത്തെക്കുറിച്ചോ കഥയെക്കുറിച്ചോ ചോദിച്ചു നോക്കൂ! 🙏",
    "bn": "আজ আমাদের বইগুলোতে আমি এর উত্তর খুঁজে পাইনি। তুমি বরং মহাভারত, রামায়ণ বা ভগবদ্গীতা থেকে কোনো নির্দিষ্ট চরিত্র বা গল্প নিয়ে জিজ্ঞেস করে দেখো! 🙏",
    "as": "আজি মই আমাৰ পুথিত তাৰ উত্তৰ বিচাৰি নাপালোঁ। মহাভাৰত, ৰামায়ণ, বা ভগৱদ্গীতাৰ কোনো নিৰ্দিষ্ট চৰিত্ৰ বা কাহিনীৰ বিষয়ে সুধি চাবাচোন! 🙏",
    "gu": "આજે મને આપણા ગ્રંથોમાં તેનો જવાબ મળ્યો નથી. તમે મહાભારત, રામાયણ અથવા ભગવદ્ ગીતાના કોઈ ચોક્કસ પાત્ર અથવા વાર્તા વિશે પૂછવાનો પ્રયાસ કરો! 🙏",
    "pa": "ਅੱਜ ਮੈਨੂੰ ਸਾਡੀਆਂ ਕਿਤਾਬਾਂ ਵਿੱਚ ਉਸਦਾ ਜਵਾਬ ਨਹੀਂ ਮਿਲਿਆ। ਤੁਸੀਂ ਮਹਾਂਭਾਰਤ, ਰਾਮਾਇਣ, ਜਾਂ ਭਗਵਦ ਗੀਤਾ ਵਿੱਚੋਂ ਕਿਸੇ ਖਾਸ ਪਾਤਰ ਜਾਂ ਕਹਾਣੀ ਬਾਰੇ ਪੁੱਛਣ ਦੀ ਕੋਸ਼ਿਸ਼ ਕਰੋ! 🙏",
    "or": "ଆଜି ମୁଁ ଆମ ବହିଗୁଡ଼ିକରେ ସେ ବିଷୟରେ ଉତ୍ତର ପାଇଲି ନାହିଁ। ତୁମେ ମହାଭାରତ, ରାମାୟଣ କିମ୍ବା ଭଗବଦ୍ ଗୀତା ମଧ୍ୟରୁ କୌଣସି ନିର୍ଦ୍ଦିଷ୍ଟ ଚରିତ୍ର କିମ୍ବା କାହାଣୀ ବିଷୟରେ ପଚାରିବାକୁ ଚେଷ୍ଟା କର! 🙏",
    "ur": "مجھے آج اپنی کتابوں میں اس کا جواب نہیں ملا۔ آپ مہابھارت، رامائن یا بھگوت گیتا کے کسی خاص کردار یا کہانی کے بارے میں پوچھنے کی کوشش کریں! 🙏",
}

OUT_OF_SCOPE_MESSAGES: dict[str, str] = {
    "en": "That question is outside our texts today. Ask me about Arjuna, Rama, Hanuman, Krishna, or the Bhagavad Gita! 🙏",
    "hi": "वो सवाल आज हमारी किताबों में नहीं है। तुम मुझसे अर्जुन, राम, हनुमान, कृष्ण, या भगवद गीता के बारे में पूछो! 🙏",
    "mr": "तो प्रश्न आज आपल्या पुस्तकांच्या बाहेरचा आहे. मला अर्जुन, राम, हनुमान, कृष्ण किंवा भगवद्गीतेबद्दल विचारा! 🙏",
    "sa": "अद्य स प्रश्नः अस्माकं पुस्तकेभ्यः बहिः अस्ति। मां अर्जुनस्य, रामस्य, हनुमानस्य, कृष्णस्य, अथवा भगवद्गीतायाः विषये पृच्छतु! 🙏",
    "te": "ఆ ప్రశ్న ఈరోజు మన పుస్తకాల పరిధికి మించినది. నన్ను అర్జునుడు, రాముడు, హనుమంతుడు, కృష్ణుడు లేదా భగవద్గీత గురించి అడగండి! 🙏",
    "ta": "அந்தக் கேள்வி இன்னைக்கு நம்ம புத்தகங்கள்ல இல்ல. என்னைக் கேட்டுப் பாருங்க, அர்ஜுனன், ராமன், அனுமன், கிருஷ்ணன், அல்லது பகவத் கீதையைப் பத்தி! 🙏",
    "kn": "ಆ ಪ್ರಶ್ನೆ ಇವತ್ತು ನಮ್ಮ ಪಠ್ಯಗಳ ವ್ಯಾಪ್ತಿಯಿಂದ ಹೊರಗಿದೆ. ನನಗೆ ಅರ್ಜುನ, ರಾಮ, ಹನುಮಂತ, ಕೃಷ್ಣ, ಅಥವಾ ಭಗವದ್ಗೀತೆಯ ಬಗ್ಗೆ ಕೇಳಿ! 🙏",
    "ml": "ആ ചോദ്യം ഇന്ന് നമ്മുടെ പുസ്തകങ്ങൾക്ക് പുറത്തുള്ളതാണ്. അർജ്ജുനനെക്കുറിച്ചോ, രാമനെക്കുറിച്ചോ, ഹനുമാനെക്കുറിച്ചോ, കൃഷ്ണനെക്കുറിച്ചോ, അല്ലെങ്കിൽ ഭഗവദ്ഗീതയെക്കുറിച്ചോ എന്നോട് ചോദിക്കൂ! 🙏",
    "bn": "আজকের দিনে ওই প্রশ্নটা আমাদের বইয়ের বাইরে। আমাকে অর্জুন, রাম, হনুমান, কৃষ্ণ বা ভগবদ্গীতা সম্পর্কে জিজ্ঞেস করো! 🙏",
    "as": "সেই প্ৰশ্নটো আজি আমাৰ পাঠ্যপুথিৰ বাহিৰত। মোক অৰ্জুন, ৰাম, হনুমান, কৃষ্ণ, বা ভগৱদ্গীতাৰ বিষয়ে সোধক! 🙏",
    "gu": "તે પ્રશ્ન આજે આપણા પુસ્તકોમાં નથી. મને અર્જુન, રામ, હનુમાન, કૃષ્ણ અથવા ભગવદ્ ગીતા વિશે પૂછો! 🙏",
    "pa": "ਉਹ ਸਵਾਲ ਅੱਜ ਸਾਡੇ ਪਾਠਾਂ ਤੋਂ ਬਾਹਰ ਹੈ। ਮੈਨੂੰ ਅਰਜੁਨ, ਰਾਮ, ਹਨੂਮਾਨ, ਕ੍ਰਿਸ਼ਨ, ਜਾਂ ਭਗਵਦ ਗੀਤਾ ਬਾਰੇ ਪੁੱਛੋ! 🙏",
    "or": "ସେହି ପ୍ରଶ୍ନ ଆଜି ଆମ ବହି ବାହାରେ ଅଛି। ମୋତେ ଅର୍ଜୁନ, ରାମ, ହନୁମାନ, କୃଷ୍ଣ କିମ୍ବା ଭଗବଦ୍ ଗୀତା ବିଷୟରେ ପଚାର! 🙏",
    "ur": "یہ سوال آج ہماری کتابوں سے باہر ہے۔ تم مجھ سے ارجن، رام، ہنومان، کرشن، یا بھگوت گیتا کے بارے میں پوچھو! 🙏",
}


def _fallback(table: dict[str, str], language: str) -> str:
    return table.get((language or "en").split("-")[0].lower(), table["en"])


NOT_FOUND_PHRASES = [
    "not covered in our texts",
    "i could not find",
    "this is not mentioned",
    "not in the context",
    "ask me about",
]

UNSAFE_PATTERNS = [
    r"\b(sex|sexual|nude|naked)\b",
    r"\b(murder|gore|torture)\b",
    r"\b(drug|alcohol|drunk|intoxicat)\b",
]

QUESTION_PATTERNS = [
    r"\bwho\s+(is|was|are|were)\b",
    r"\btell\s+me\s+about\b",
    r"\bwhat\s+happened\b",
    r"\bwhy\s+did\b",
    r"\bhow\s+did\b",
    r"\bwhat\s+did\b",
    r"\bstory\s+of\b",
    r"\bexplain\b",
    r"\bdescribe\b",
]


class Guardrails:
    def __init__(self, min_faithfulness: float = 0.5):
        self.min_faithfulness = min_faithfulness

    # ── Layer 1: Scope ────────────────────────────────────────────

    def is_in_scope(self, query: str) -> bool:
        q = query.lower()
        # Non-Latin script (Telugu, Hindi, Tamil, etc.) → likely about epics, allow
        if any(ord(ch) > 0x0900 for ch in q if not ch.isspace()):
            return True
        # Epic keyword → always in scope
        if any(kw in q for kw in EPIC_KEYWORDS):
            return True
        # Non-epic word → block
        if any(w in q for w in NON_EPIC_WORDS):
            return False
        # Numeric expression → block
        if re.search(r"\d+\s*[+\-*/]\s*\d+", q):
            return False
        # Default: allow — let retrieval handle empty results gracefully
        return True

    def out_of_scope_message(self, language: str = "en") -> str:
        return _fallback(OUT_OF_SCOPE_MESSAGES, language)

    # ── Layer 2: Faithfulness ─────────────────────────────────────

    def check_faithfulness(
        self, query: str, answer: str, context_chunks: list[str],
        language: str = "en",
    ) -> GuardrailResult:
        if not answer.strip():
            return GuardrailResult(SafetyVerdict.PASS, True, 1.0, "Empty answer")

        # Not-found phrases always safe
        a_lower = answer.lower()
        if any(p in a_lower for p in NOT_FOUND_PHRASES):
            return GuardrailResult(SafetyVerdict.PASS, True, 1.0, "Safe not-found response")

        if not context_chunks:
            return GuardrailResult(
                SafetyVerdict.UNFAITHFUL, False, 0.0,
                "No context provided",
                safe_fallback=self._no_answer_msg(language),
            )

        # Simple keyword overlap check (NLI model optional)
        score = self._faithfulness_score(answer, context_chunks)

        if score >= self.min_faithfulness:
            return GuardrailResult(SafetyVerdict.PASS, True, score, f"Score {score:.2f}")

        logger.warning(f"Low faithfulness: {score:.2f}")
        return GuardrailResult(
            SafetyVerdict.UNFAITHFUL, False, score,
            f"Answer score {score:.2f} below threshold {self.min_faithfulness}",
            safe_fallback=self._no_answer_msg(language),
        )

    # ── Layer 3: Child Safety ─────────────────────────────────────

    def has_unsafe_content(self, text: str) -> bool:
        t = text.lower()
        return any(re.search(p, t) for p in UNSAFE_PATTERNS)

    def get_age_prompt(self, level: int) -> str:
        return {
            1: "Use very simple words and short sentences, like a bedtime story for a 7-year-old.",
            2: "Use clear language suitable for an 11-year-old. Explain Sanskrit words.",
            3: "You may include philosophical depth. Suitable for a 14-year-old.",
        }.get(max(1, min(3, level)), "Use clear, simple language.")

    # ── Private ───────────────────────────────────────────────────

    @staticmethod
    def _faithfulness_score(answer: str, chunks: list[str]) -> float:
        """How much of the answer's *factual* content is grounded in the context.

        Measured over proper nouns and numbers — the things a hallucination
        actually invents (a name, a relationship, a place) — rather than over
        every word. Plain word-overlap punished the Guru for doing its job:
        it's instructed to explain warmly to children ("Once upon a time",
        "as strong as ten lions"), and none of that phrasing appears in
        1880s scripture, so a *better* child-facing answer scored *worse*.
        Measured on live answers: word-overlap put real answers at 0.45-0.74
        against a hallucination at 0.27 (overlapping, and it wrongly rejected
        "What is dharma?" at 0.45), while this scores real answers 0.70-0.92
        and both test hallucinations at 0.00.

        Falls back to word-overlap when the answer asserts no proper nouns or
        numbers at all, so a claim-free ramble still has to be grounded.
        """
        context_text = " ".join(chunks)
        context_lower = context_text.lower()

        # Capitalised tokens are only evidence of a name when they aren't just
        # the first word of a sentence.
        sentence_starts = set(re.findall(r"(?:^|[.!?—]\s+|[\"“]\s*)([A-Z][a-z]+)", answer))
        entities = [
            t for t in re.findall(r"\b[A-Z][A-Za-zÀ-ÿĀ-ſ]{2,}\b|\b\d+\b", answer)
            if t not in sentence_starts
        ]

        if not entities:
            return Guardrails._keyword_faithfulness(answer, chunks)

        grounded = sum(1 for e in entities if e.lower() in context_lower)
        return grounded / len(entities)

    @staticmethod
    def _keyword_faithfulness(answer: str, chunks: list[str]) -> float:
        """
        Lightweight faithfulness check: what fraction of answer words
        appear in the context? No external model needed.
        """
        context_text = " ".join(chunks).lower()
        context_words = set(re.findall(r"\b\w{4,}\b", context_text))

        answer_words = re.findall(r"\b\w{4,}\b", answer.lower())
        if not answer_words:
            return 1.0

        # Exclude common stop words from check
        stop_words = {
            "that","this","with","from","have","been","will","they",
            "were","said","also","when","then","thus","their","which",
            "these","those","there","would","could","should","about",
        }
        factual = [w for w in answer_words if w not in stop_words]
        if not factual:
            return 1.0

        overlap = sum(1 for w in factual if w in context_words)
        return overlap / len(factual)

    @staticmethod
    def _no_answer_msg(language: str = "en") -> str:
        return _fallback(NO_ANSWER_MESSAGES, language)