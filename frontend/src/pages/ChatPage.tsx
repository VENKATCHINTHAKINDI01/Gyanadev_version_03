import React, { useState, useRef, useEffect, useCallback, KeyboardEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { streamAsk, transcribeAudio, speakText, getWelcome, BookFilter } from "../utils/api";
import { useToast } from "../context/ToastContext";
import Header from "../components/Header";
import MessageBubble, { ChatMessage } from "../components/MessageBubble";
import SoundwaveVisualizer from "../components/SoundwaveVisualizer";
import ParticleBackground from "../components/ParticleBackground";

const LANGUAGES = [
  { code: "auto", flag: "🌐", label: "Auto" },
  { code: "en", flag: "🇬🇧", label: "English" },
  { code: "hi", flag: "🇮🇳", label: "हिंदी" },
  { code: "te", flag: "🇮🇳", label: "తెలుగు" },
  { code: "ta", flag: "🇮🇳", label: "தமிழ்" },
  { code: "kn", flag: "🇮🇳", label: "ಕನ್ನಡ" },
  { code: "ml", flag: "🇮🇳", label: "മലയാളം" },
  { code: "mr", flag: "🇮🇳", label: "मराठी" },
  { code: "bn", flag: "🇮🇳", label: "বাংলা" },
];

const BOOK_LABELS: Record<string, string> = {
  mahabharata: "⚔️ Mahabharata",
  ramayana: "🏹 Ramayana",
  bhagavad_gita: "🪷 Bhagavad Gita",
};

const SUGGESTIONS = [
  "Why did Arjuna hesitate on Kurukshetra?",
  "What did Hanuman do when he reached Lanka?",
  "Explain what Dharma means for a student",
  "Who gave Rama the celestial bow?",
  "What is the deepest lesson of the Bhagavad Gita?",
  "Why did the Pandavas have to go into exile?",
];

// ── Voice recorder hook ───────────────────────────────────────────
function useVoiceRecorder(
  onResult: (text: string) => void,
  language: string,
  onError: (msg: string) => void
) {
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const recRef = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);

  const start = useCallback(async () => {
    if (recRef.current?.state === "recording") return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "audio/ogg";
      const rec = new MediaRecorder(stream, { mimeType });
      chunks.current = [];
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.current.push(e.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks.current, { type: mimeType });
        setTranscribing(true);
        try {
          const res = await transcribeAudio(blob, language === "auto" ? "auto" : language);
          if (res.text?.trim()) onResult(res.text);
          else onError("Guruji couldn't hear that clearly. Please try speaking again.");
        } catch (e) {
          console.error("STT error:", e);
          onError("Voice couldn't be understood right now. You can type your question instead.");
        } finally {
          setTranscribing(false);
        }
      };
      rec.start(100);
      recRef.current = rec;
      setRecording(true);
    } catch {
      onError("Guruji needs microphone access to hear you — please allow it in your browser.");
    }
  }, [language, onResult, onError]);

  const stop = useCallback(() => {
    if (recRef.current?.state === "recording") {
      recRef.current.stop();
    }
    setRecording(false);
  }, []);

  return { recording, transcribing, start, stop };
}

// ── Audio player ──────────────────────────────────────────────────
async function playAudio(
  text: string,
  language: string,
  onError: (msg: string) => void
): Promise<void> {
  try {
    const clean = text
      .replace(/📖.*$/gm, "")
      .replace(/[*_`#]/g, "")
      .replace(/\[.*?\]/g, "")
      .replace(/[\u{1F300}-\u{1FFFF}]/gu, "")
      .trim();
    if (!clean) return;

    const blob = await speakText(clean.slice(0, 800), language);
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    audio.onerror = () => URL.revokeObjectURL(url);
    await audio.play();
  } catch (e) {
    console.warn("TTS failed:", e);
    onError("Guruji's voice isn't working right now — you can still read the answer.");
  }
}

// ── Main Component ────────────────────────────────────────────────
export default function ChatPage() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const bookParam = params.get("book") as BookFilter;
  const { showToast } = useToast();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [lang, setLang] = useState("auto");
  const [book, setBook] = useState<BookFilter>(bookParam);
  const [voiceMode, setVoiceMode] = useState(false);
  const [showLang, setShowLang] = useState(false);
  const [welcomeMsg, setWelcomeMsg] = useState("");
  const [speakingId, setSpeakingId] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const stopStreamRef = useRef<(() => void) | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const handleVoiceError = useCallback((msg: string) => showToast(msg, "error"), [showToast]);

  const {
    recording,
    transcribing,
    start: startRec,
    stop: stopRec,
  } = useVoiceRecorder(
    (text) => {
      setInput(text);
      setTimeout(() => sendMessage(text), 300);
    },
    lang,
    handleVoiceError
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    getWelcome()
      .then((w) => {
        if (w.message) setWelcomeMsg(w.message);
      })
      .catch(() => {});
  }, []);

  const sendMessage = useCallback(
    async (text?: string) => {
      const q = (text || input).trim();
      if (!q || loading) return;

      const uid = Date.now().toString();
      const gid = (Date.now() + 1).toString();

      setMessages((prev) => [
        ...prev,
        { id: uid, role: "user", text: q },
        { id: gid, role: "guru", text: "", isStreaming: true },
      ]);
      setInput("");
      setLoading(true);

      let full = "";
      const responseLang = lang === "auto" ? "en" : lang;

      stopStreamRef.current = streamAsk(
        q,
        lang,
        book,
        (chunk) => {
          full += chunk;
          setMessages((prev) => prev.map((m) => (m.id === gid ? { ...m, text: full } : m)));
        },
        async () => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === gid ? { ...m, isStreaming: false, language: responseLang } : m
            )
          );
          setLoading(false);
          if (voiceMode && full) {
            setSpeakingId(gid);
            await playAudio(full, responseLang, handleVoiceError);
            setSpeakingId(null);
          }
        },
        (e) => {
          console.error(e);
          setLoading(false);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === gid
                ? {
                    ...m,
                    isStreaming: false,
                    text: m.text || "Guruji is resting for a moment. Please try asking again.",
                  }
                : m
            )
          );
          showToast(
            "Guruji couldn't answer just now — check your connection and try again.",
            "error"
          );
        }
      );
    },
    [input, loading, lang, book, voiceMode, handleVoiceError, showToast]
  );

  const handleKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const handleSpeak = useCallback(
    async (msg: ChatMessage) => {
      if (speakingId === msg.id) {
        setSpeakingId(null);
        return;
      }
      setSpeakingId(msg.id);
      await playAudio(msg.text, msg.language || "en", handleVoiceError);
      setSpeakingId(null);
    },
    [speakingId, handleVoiceError]
  );

  const micKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if ((e.key === "Enter" || e.key === " ") && !e.repeat) {
      e.preventDefault();
      startRec();
    }
  };
  const micKeyUp = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      stopRec();
    }
  };

  const currentLang = LANGUAGES.find((l) => l.code === lang) || LANGUAGES[0];

  return (
    <div className="flex flex-col h-screen bg-cream relative overflow-hidden">
      <ParticleBackground />

      <Header
        title="Guruji's Study"
        onBack={() => nav("/dashboard")}
        rightSlot={
          <div className="flex items-center gap-2">
            {/* Language Picker */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setShowLang(!showLang)}
                aria-label={`Answer language: ${currentLang.label}. Change language`}
                aria-expanded={showLang}
                className="flex items-center gap-1.5 px-3 py-2 rounded-2xl border border-white/80 bg-white/90 shadow-sm text-sm font-semibold text-ink-800 hover:bg-cream-100 transition-all active:scale-95"
              >
                <span className="text-base" aria-hidden="true">{currentLang.flag}</span>
                <span className="hidden sm:inline">{currentLang.label}</span>
                <span className="text-xs text-ink-400">▼</span>
              </button>

              <AnimatePresence>
                {showLang && (
                  <motion.div
                    initial={{ opacity: 0, y: 8, scale: 0.95 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 8, scale: 0.95 }}
                    className="card-glass absolute right-0 top-12 z-50 min-w-[170px] overflow-hidden py-1.5 shadow-card3d border border-white"
                  >
                    {LANGUAGES.map((l) => (
                      <button
                        key={l.code}
                        type="button"
                        onClick={() => {
                          setLang(l.code);
                          setShowLang(false);
                        }}
                        className={`flex items-center gap-2.5 w-full px-4 py-2 text-sm transition-colors ${
                          lang === l.code
                            ? "bg-saffron-100 text-saffron-900 font-bold"
                            : "text-ink-700 hover:bg-white/80"
                        }`}
                      >
                        <span aria-hidden="true">{l.flag}</span>
                        <span>{l.label}</span>
                      </button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Voice Mode Toggle */}
            <button
              type="button"
              onClick={() => setVoiceMode(!voiceMode)}
              aria-pressed={voiceMode}
              aria-label={voiceMode ? "Turn off auto voice replies" : "Turn on auto voice replies"}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-2xl border shadow-sm text-sm font-bold transition-all active:scale-95 ${
                voiceMode
                  ? "bg-saffron-500 border-saffron-600 text-white shadow-glowSaffron"
                  : "bg-white/90 border-ink-100 text-ink-600 hover:bg-cream-100"
              }`}
            >
              <span>{voiceMode ? "🔊 Voice On" : "🔇 Voice Off"}</span>
            </button>
          </div>
        }
        toolbar={
          <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-none" role="group" aria-label="Filter by book">
            {([null, "mahabharata", "ramayana", "bhagavad_gita"] as const).map((b) => {
              const isActive = book === b;
              return (
                <button
                  key={String(b)}
                  type="button"
                  onClick={() => setBook(b as BookFilter)}
                  aria-pressed={isActive}
                  className={`px-4 py-1.5 rounded-pill text-xs font-heading font-bold whitespace-nowrap transition-all shadow-xs border ${
                    isActive
                      ? "bg-gradient-to-r from-saffron-500 to-saffron-600 border-saffron-600 text-white shadow-glowSaffron scale-105"
                      : "bg-white/90 border-ink-100 text-ink-700 hover:border-saffron-300 hover:bg-saffron-50/50"
                  }`}
                >
                  {b ? BOOK_LABELS[b] : "📚 All Scriptures"}
                </button>
              );
            })}
          </div>
        }
      />

      {/* Messages Scroll Area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 flex flex-col max-w-4xl w-full mx-auto z-10">
        {/* Welcome Message Card */}
        {welcomeMsg && messages.length === 0 && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="card-glass p-6 mb-6 text-sm text-ink-900 flex items-center gap-4 border-2 border-saffron-200"
          >
            <div className="w-12 h-12 rounded-2xl bg-saffron-100 text-saffron-700 flex items-center justify-center text-2xl flex-shrink-0">
              🌸
            </div>
            <div className="flex-1">
              <span className="font-heading font-bold text-saffron-800 text-base block mb-0.5">
                Guruji Welcomes You
              </span>
              <p className="text-ink-700 text-sm">{welcomeMsg}</p>
            </div>
          </motion.div>
        )}

        {/* Suggestion Prompts when no messages */}
        {messages.length === 0 && (
          <div className="my-auto pb-10 flex flex-col items-center text-center">
            <div className="relative mb-4">
              <div className="w-24 h-24 rounded-full bg-gradient-to-tr from-saffron-400 to-marigold-300 flex items-center justify-center text-5xl shadow-glowGold animate-pulseGlow">
                🕉️
              </div>
            </div>

            <h3 className="font-heading font-extrabold text-2xl text-ink-900 mb-2">
              What sacred wisdom do you seek today?
            </h3>
            <p className="text-sm text-ink-600 max-w-md mb-8">
              Ask about stories, characters, moral dilemmas, dharma, or philosophical teachings.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-2xl w-full">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => sendMessage(s)}
                  className="card-glass-interactive p-4 text-left text-sm font-medium text-ink-800 hover:text-saffron-800 hover:border-saffron-300 flex items-center gap-3 group"
                >
                  <span className="w-7 h-7 rounded-xl bg-saffron-50 text-saffron-600 flex items-center justify-center flex-shrink-0 group-hover:scale-110 transition-transform">
                    ✨
                  </span>
                  <span className="flex-1 leading-snug">{s}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Chat Message Stream */}
        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            message={msg}
            speaking={speakingId === msg.id}
            onSpeak={handleSpeak}
          />
        ))}

        {transcribing && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            role="status"
            className="card-glass text-center text-sm py-4 px-6 self-center border border-peacock-200 shadow-soft flex items-center gap-3 my-2"
          >
            <SoundwaveVisualizer active={true} color="#0FA6A2" size="md" />
            <span className="font-heading font-bold text-peacock-700">Transcribing your voice with clarity…</span>
          </motion.div>
        )}

        <div ref={bottomRef} className="h-6" />
      </div>

      {/* Luxury Input Bar HUD */}
      <div className="bg-white/85 backdrop-blur-2xl border-t border-white/80 p-4 sm:p-5 flex-shrink-0 z-20 shadow-glass">
        <div className="flex gap-3 items-end max-w-4xl mx-auto">
          {/* Voice Input Button */}
          <button
            type="button"
            onMouseDown={startRec}
            onMouseUp={stopRec}
            onMouseLeave={() => recording && stopRec()}
            onTouchStart={(e) => {
              e.preventDefault();
              startRec();
            }}
            onTouchEnd={(e) => {
              e.preventDefault();
              stopRec();
            }}
            onKeyDown={micKeyDown}
            onKeyUp={micKeyUp}
            disabled={transcribing}
            aria-pressed={recording}
            aria-label={
              recording
                ? "Recording — release or let go of Enter/Space to send"
                : "Hold to record a voice question"
            }
            className={`w-14 h-14 rounded-3xl border-2 flex-shrink-0 flex items-center justify-center text-2xl transition-all duration-300 shadow-soft active:scale-90 ${
              recording
                ? "bg-coral-500 border-coral-600 text-white shadow-glowSaffron animate-softPulse"
                : transcribing
                  ? "bg-marigold-100 border-marigold-300 text-marigold-700"
                  : "bg-gradient-to-br from-cream-100 to-white border-ink-100 text-ink-700 hover:border-saffron-300 hover:text-saffron-600 hover:shadow-softHover"
            }`}
          >
            {transcribing ? (
              <span className="text-base animate-spinSlow">⏳</span>
            ) : recording ? (
              <span className="text-xl">⏹</span>
            ) : (
              <span>🎙</span>
            )}
          </button>

          {/* Textarea Input */}
          <div className="flex-1 relative">
            <textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKey}
              placeholder="Ask Guruji anything about the epics and dharma…"
              aria-label="Your question for Guruji"
              rows={1}
              disabled={loading}
              className="w-full resize-none border-2 border-ink-100 rounded-3xl px-5 py-4 text-[15px] text-ink-900 bg-white/90 max-h-36 overflow-y-auto focus:border-saffron-400 focus:bg-white focus:shadow-glowSaffron transition-all outline-none"
              onInput={(e) => {
                const el = e.target as HTMLTextAreaElement;
                el.style.height = "auto";
                el.style.height = Math.min(el.scrollHeight, 144) + "px";
              }}
            />
          </div>

          {/* Send Button */}
          <button
            type="button"
            onClick={() => sendMessage()}
            disabled={!input.trim() || loading}
            aria-label="Send question"
            className={`w-14 h-14 rounded-3xl flex-shrink-0 flex items-center justify-center text-xl transition-all duration-300 shadow-soft active:scale-95 ${
              input.trim() && !loading
                ? "bg-gradient-to-br from-saffron-500 to-saffron-600 text-white shadow-glowSaffron hover:scale-105"
                : "bg-ink-100 text-ink-300 cursor-not-allowed"
            }`}
          >
            {loading ? (
              <span className="text-base animate-spinSlow">⏳</span>
            ) : (
              <span className="transform translate-x-0.5">➤</span>
            )}
          </button>
        </div>

        {/* Live Audio Status Hints */}
        <div className="min-h-[18px] mt-2 text-center">
          {recording && (
            <p className="text-xs text-coral-600 font-bold animate-softPulse flex items-center justify-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-coral-600" />
              Recording voice… Release to seek Guruji&apos;s answer
            </p>
          )}
          {voiceMode && !recording && !loading && (
            <p className="text-xs text-ink-500 font-medium">
              🔊 Auto voice replies active in {currentLang.label}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
