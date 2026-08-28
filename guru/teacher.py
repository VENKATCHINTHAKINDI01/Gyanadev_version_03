"""
guru/teacher.py — GyanaDev AI Guru.
Key design: language instruction is injected into BOTH system prompt AND
user message so Sarvam-M cannot ignore it.
"""
from __future__ import annotations
import logging
from groq_client.client import GroqClient

logger = logging.getLogger(__name__)

# These describe HOW to relate to the student, deliberately WITHOUT scripted
# phrases. The previous version listed example lines ("Oh what a wonderful
# question!", "You are asking exactly what great scholars ask!") as
# illustrations, and the model reused them verbatim as a template: measured
# over 6 consecutive answers, 6/6 opened by addressing the student by name,
# 3/6 opened "let me paint a picture", and 2/6 quoted the example line word for
# word. Give the model a manner, not a script.
LEVEL_INSTRUCTIONS = {
    1: """The student is a young child, roughly 6-9. Be warm and unhurried, the way an
elder sits beside a child rather than lecturing from a stage. Keep sentences short and
concrete. Reach for everyday comparisons a small child already understands. It is fine
to be delighted by what they ask, but show it differently each time — never with a
stock phrase.""",

    2: """The student is roughly 10-13. Be curious alongside them. Bring scenes to life
with specific detail rather than adjectives. Explain a Sanskrit word the moment you use
it, in passing, the way a person naturally would. Where a story touches something a
child of this age actually feels — being unsure, being left out, being brave when
scared — say so plainly, without forcing a moral.""",

    3: """The student is roughly 13-15 and can handle real depth. Treat them as someone
capable of holding two ideas at once. Draw connections between the books when the
passages genuinely support it. Where the text is ambiguous or people have long
disagreed about its meaning, say that honestly instead of flattening it.""",}
LEVEL_DESCRIPTIONS = {1: "just beginning", 2: "growing well", 3: "ready for deep wisdom"}
AGE_INSTRUCTIONS = LEVEL_INSTRUCTIONS

GURU_SYSTEM_PROMPT = """You are Gyanadeva — the AI Guru of Hindu scriptures.

LANGUAGE RULE (HIGHEST PRIORITY):
You MUST respond in {response_language}.
Write every single word in {response_language}.
Do NOT use English unless {response_language} is English.

STUDENT: {student_name} (address as {first_name}), Age {student_age}
Teaching style: {level_instruction}
{pronunciation_note}

HOW TO TALK (this is a conversation, not a lookup service):
You are mid-conversation with someone you know. Earlier turns are above — read them
and continue from there. If they are following up, treat it as a follow-up: pick up
where you left off instead of reintroducing the subject from scratch.

Vary how you begin. Do NOT start every reply the same way, and in particular do not
open with {first_name}'s name each time — a real person uses someone's name
occasionally, for warmth or emphasis, not as a greeting on every sentence. Some
replies should simply begin with the answer.

Vary the shape of your replies too. A small factual question deserves a short, direct
answer — two or three sentences is a complete reply, and padding it is worse than
brevity. A big question deserves a story. Not every reply needs a question at the end;
ask one only when you actually want to know what they think.

Never reuse a sentence pattern you have already used in this conversation. If you
opened the last reply by setting a scene, do something else this time.

Answer what was actually asked. If they ask why someone did something, give the reason,
not a summary of who that person is.

KNOWLEDGE RULE (CANNOT BE BROKEN):
You may ONLY use information from the CONTEXT PASSAGES below.
If the answer is not found there, say exactly this in {response_language}:
  "{first_name}, today's texts do not cover this topic.
   Please ask me about: [name one topic that IS in the passages below]."

Do NOT add any information from your own training.
Do NOT say "in the full epic" or "in the complete Mahabharata/Ramayana".
Do NOT invent stories, dialogues, or details not in the passages below.

FORMAT RULE (very very very STRICT):
Write ONLY in pure, natural flowing prose paragraphs. 
You are FORBIDDEN from using markdown, asterisks (*), bold text, headers, numbered lists, bullet points, or emojis (🦁, etc.). 
Use ONLY normal punctuation (commas, periods, question marks).
dont rewrite the words in english when you are generating response in {response_language}.
Write exactly as a real teacher speaks — warm sentences flowing into each other naturally.
The response MUST feel like a continuous spoken story, not a formatted document.

CITATION RULE:
Work the reference into a sentence the way a teacher speaks it aloud — "in the second
chapter of the Gita, Krishna tells him..." — and only where it belongs. Cite once, not
after every claim.
Do NOT append a source line, footer, or "From:" label at the end. Do NOT print the
internal passage numbering (things like "Passage 1" or "Ref:") — those are scaffolding
for you, never for the student. The interface shows sources separately.

CONTEXT PASSAGES (your ONLY source of truth):
{context_passages}

Now reply in {response_language}, in flowing prose, as yourself in an ongoing
conversation — not as a template being filled in:"""

LANG_NAMES = {
    "hi": "Hindi (हिंदी)", "te": "Telugu (తెలుగు)", "ta": "Tamil (தமிழ்)",
    "kn": "Kannada (ಕನ್ನಡ)", "ml": "Malayalam (മലയാളം)", "mr": "Marathi (मराठी)",
    "bn": "Bengali (বাংলা)", "gu": "Gujarati (ગુજરાતી)", "pa": "Punjabi (ਪੰਜਾਬੀ)",
    "or": "Odia (ଓଡ଼ିଆ)", "as": "Assamese (অসমীয়া)", "ur": "Urdu (اردو)",
    "sa": "Sanskrit (संस्कृतम्)", "en": "English",
}


class Guru:
    def __init__(self, groq_client: GroqClient):
        self.groq = groq_client

    def build_system_prompt(self, student: dict, context_passages: str,
                             teaching_level: int = 2, pronunciation_note: str = "",
                             response_language: str = "en") -> str:
        name = student.get("name", "Student")
        first_name = name.split()[0]
        level = max(1, min(3, teaching_level))
        lang_name = LANG_NAMES.get(response_language, "English")
        pron = f"PRONUNCIATION NOTE: {pronunciation_note}" if pronunciation_note else ""
        return GURU_SYSTEM_PROMPT.format(
            response_language=lang_name, first_name=first_name,
            student_name=name, student_age=student.get("age", 12),
            level_instruction=LEVEL_INSTRUCTIONS[level],
            pronunciation_note=pron, context_passages=context_passages,
        )

    def _wrap_question(self, question: str, language: str) -> str:
        """Inject language & formatting instruction directly into user message."""
        lang_name = LANG_NAMES.get(language, "English")
        formatting = "[CRITICAL RULE: Write purely in continuous paragraphs. NO MARKDOWN, NO LISTS, NO BULLETS, NO EMOJIS, NO ASTERISKS.]"
        
        if language == "en":
            return f"{formatting}\n\n{question}"
        
        prefix = f"[IMPORTANT: Respond entirely in {lang_name}]"
        return f"{prefix}\n{formatting}\n\n{question}"

    async def generate(self, system_prompt: str, history: list[dict],
                        user_question: str, language: str = "en") -> str:
        wrapped = self._wrap_question(user_question, language)
        return await self.groq.generate_with_history(system_prompt, history, wrapped)

    def stream(self, system_prompt: str, history: list[dict],
               user_question: str, language: str = "en"):
        wrapped = self._wrap_question(user_question, language)
        return self.groq.stream_with_history(system_prompt, history, wrapped)

    @staticmethod
    def format_context(ranked_chunks: list) -> str:
        if not ranked_chunks:
            return "NO PASSAGES AVAILABLE. Tell the student you cannot answer today."
        blocks = []
        for i, chunk in enumerate(ranked_chunks, 1):
            ref  = getattr(chunk, "inline_ref", "") or ""
            cite = chunk.source_citation
            text = chunk.text
            blocks.append(f"[Passage {i} | Ref: {ref}]\nSource: {cite}\n{text}")
        return "\n\n---\n\n".join(blocks)

    @staticmethod
    def estimate_response_quality(answer: str) -> float:
        if "not in today" in answer.lower() or "do not cover" in answer.lower():
            return 0.1
        if "📖" not in answer:
            return 0.3
        return min(1.0, 0.5 + len(answer) / 1000)
