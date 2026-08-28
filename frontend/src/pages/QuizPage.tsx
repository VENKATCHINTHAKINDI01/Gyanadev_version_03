import React, { useCallback, useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { motion, AnimatePresence, useReducedMotion } from "framer-motion";
import confetti from "canvas-confetti";
import {
  getQuiz,
  submitQuiz,
  Book,
  QuizResponse,
  QuizSubmitResponse,
} from "../utils/api";
import { useStudentData } from "../context/StudentDataContext";
import { BOOKS } from "../constants/books";
import { CheckIcon } from "../components/Icons";
import Header from "../components/Header";
import ErrorState from "../components/ErrorState";
import ParticleBackground from "../components/ParticleBackground";
import Card3D from "../components/Card3D";

type Stage = "picking" | "loading" | "active" | "submitting" | "results" | "error";

const QUESTION_COUNT = 5;

export default function QuizPage() {
  const nav = useNavigate();
  const prefersReducedMotion = useReducedMotion();
  const { student } = useStudentData();

  const [stage, setStage] = useState<Stage>("picking");
  const [selectedBook, setSelectedBook] = useState<Book>(
    (student?.last_book as Book) || "bhagavad_gita"
  );
  const [quiz, setQuiz] = useState<QuizResponse | null>(null);
  const [current, setCurrent] = useState(0);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<QuizSubmitResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const startQuiz = useCallback(async (book: Book) => {
    setSelectedBook(book);
    setStage("loading");
    setErrorMsg("");
    try {
      const q = await getQuiz(book, QUESTION_COUNT);
      setQuiz(q);
      setCurrent(0);
      setAnswers({});
      setStage("active");
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(
        detail || "We couldn't build a quiz right now. Please try again in a moment."
      );
      setStage("error");
    }
  }, []);

  const selectAnswer = (questionId: string, index: number) => {
    setAnswers((prev) => ({ ...prev, [questionId]: index }));
  };

  const goNext = () => {
    if (!quiz) return;
    if (current < quiz.questions.length - 1) {
      setCurrent((c) => c + 1);
    } else {
      finishQuiz();
    }
  };

  const goBack = () => {
    if (current > 0) setCurrent((c) => c - 1);
  };

  const finishQuiz = async () => {
    if (!quiz) return;
    setStage("submitting");
    setErrorMsg("");
    try {
      const payload = Object.entries(answers).map(([id, selected_index]) => ({
        id,
        selected_index,
      }));
      const res = await submitQuiz(quiz.quiz_id, payload);
      setResult(res);
      setStage("results");
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(
        detail || "We couldn't save your quiz results. Please start a new quiz."
      );
      setStage("error");
    }
  };

  const resetToStart = () => {
    setQuiz(null);
    setResult(null);
    setErrorMsg("");
    setStage("picking");
  };

  return (
    <div className="min-h-screen bg-cream relative overflow-hidden flex flex-col">
      <ParticleBackground />

      <Header title="Wisdom Arena" onBack={() => nav("/dashboard")} />

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-8 z-10">
        <AnimatePresence mode="wait">
          {stage === "picking" && (
            <motion.div
              key="picking"
              initial={prefersReducedMotion ? undefined : { opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -15 }}
              transition={{ duration: 0.3 }}
            >
              <BookPicker
                selectedBook={selectedBook}
                onSelect={setSelectedBook}
                onStart={() => startQuiz(selectedBook)}
              />
            </motion.div>
          )}

          {stage === "loading" && (
            <motion.div
              key="loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <Loader message="Consulting sacred texts to craft your quiz questions…" />
            </motion.div>
          )}

          {stage === "error" && (
            <motion.div
              key="error"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="card-glass p-8"
            >
              <ErrorState message={errorMsg} onRetry={resetToStart} />
            </motion.div>
          )}

          {stage === "active" && quiz && (
            <motion.div
              key={`active-${current}`}
              initial={prefersReducedMotion ? undefined : { opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -20 }}
              transition={{ duration: 0.25 }}
            >
              <QuestionCard
                quiz={quiz}
                current={current}
                answers={answers}
                onSelect={selectAnswer}
                onNext={goNext}
                onBack={goBack}
              />
            </motion.div>
          )}

          {stage === "submitting" && (
            <motion.div
              key="submitting"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <Loader message="Checking answers with Guruji & calculating mastery points…" />
            </motion.div>
          )}

          {stage === "results" && result && quiz && (
            <motion.div
              key="results"
              initial={prefersReducedMotion ? undefined : { opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.4 }}
            >
              <ResultsView
                result={result}
                quiz={quiz}
                answers={answers}
                prefersReducedMotion={!!prefersReducedMotion}
                onRetake={resetToStart}
                onDashboard={() => nav("/dashboard")}
              />
            </motion.div>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}

function BookPicker({
  selectedBook,
  onSelect,
  onStart,
}: {
  selectedBook: Book;
  onSelect: (b: Book) => void;
  onStart: () => void;
}) {
  return (
    <div className="card-glass p-8 shadow-card3d">
      <div className="text-center mb-8">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-pill bg-marigold-100 text-marigold-800 text-xs font-bold uppercase mb-2">
          <span>🎯</span> Test Your Knowledge
        </div>
        <h2 className="text-2xl font-heading font-extrabold text-ink-900 mb-2">Choose a book</h2>
        <p className="text-sm text-ink-600 max-w-md mx-auto">
          Guruji will ask you {QUESTION_COUNT} questions generated directly from verse passages you have learned.
        </p>
      </div>

      <div
        role="radiogroup"
        aria-label="Choose a book to be quizzed on"
        className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8"
      >
        {BOOKS.map((b) => {
          const active = selectedBook === b.id;
          return (
            <Card3D key={b.id} depth={10} glowColor={`${b.color}35`}>
              <button
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => onSelect(b.id)}
                className={`w-full p-6 rounded-3xl flex flex-col items-center justify-center transition-all duration-300 border-2 text-center h-full ${
                  active
                    ? "bg-white shadow-card3d border-saffron-500 scale-105"
                    : "bg-white/70 border-white/80 hover:bg-white hover:border-ink-200"
                }`}
                style={{
                  borderColor: active ? b.color : undefined,
                }}
              >
                <div
                  className="w-16 h-16 rounded-2xl flex items-center justify-center mb-3 shadow-soft"
                  style={{ backgroundColor: `${b.color}15` }}
                >
                  <b.Icon size={36} color={b.color} />
                </div>
                <span className="font-heading font-bold text-base mb-1" style={{ color: b.color }}>
                  {b.label}
                </span>
                <span className="text-xs text-ink-400">
                  {b.id === "bhagavad_gita" ? "Gita Wisdom" : b.id === "ramayana" ? "Ramakatha" : "Great Epic"}
                </span>
              </button>
            </Card3D>
          );
        })}
      </div>

      <button type="button" onClick={onStart} className="btn-primary w-full py-5 text-base shadow-glowSaffron flex items-center justify-center gap-2">
        <span>Start Quiz 📝</span>
      </button>
    </div>
  );
}

function QuestionCard({
  quiz,
  current,
  answers,
  onSelect,
  onNext,
  onBack,
}: {
  quiz: QuizResponse;
  current: number;
  answers: Record<string, number>;
  onSelect: (id: string, index: number) => void;
  onNext: () => void;
  onBack: () => void;
}) {
  const question = quiz.questions[current];
  const selected = answers[question.id];
  const isLast = current === quiz.questions.length - 1;

  return (
    <div className="card-glass p-6 sm:p-8 shadow-card3d">
      {/* Quiz Header with Step Tracker */}
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs uppercase font-bold tracking-wider text-saffron-700 bg-saffron-100 px-3 py-1 rounded-pill">
          Question {current + 1} of {quiz.questions.length}
        </span>
        <span className="text-xs font-semibold text-ink-500">
          Step {current + 1} / {quiz.questions.length}
        </span>
      </div>

      <div
        className="h-2.5 bg-cream-200 rounded-pill overflow-hidden mb-8 p-0.5 shadow-inner"
        role="progressbar"
        aria-label="Quiz progress"
        aria-valuenow={current + 1}
        aria-valuemin={1}
        aria-valuemax={quiz.questions.length}
      >
        <motion.div
          className="h-full bg-gradient-to-r from-saffron-500 to-marigold-500 rounded-pill shadow-xs"
          animate={{ width: `${((current + 1) / quiz.questions.length) * 100}%` }}
          transition={{ duration: 0.35, ease: "easeOut" }}
        />
      </div>

      {/* Question Prompt Card */}
      <div className="bg-gradient-to-br from-white to-cream-50 rounded-3xl p-6 sm:p-7 border border-white shadow-soft mb-6">
        <span className="text-xs font-bold text-peacock-600 uppercase tracking-wider block mb-2">
          Scripture Passage Insight
        </span>
        <p className="text-ink-900 text-lg sm:text-xl font-heading font-bold whitespace-pre-line leading-relaxed">
          {question.prompt}
        </p>
      </div>

      {/* Answer Option Buttons */}
      <div
        role="radiogroup"
        aria-label={`Answer options for question ${current + 1}`}
        className="flex flex-col gap-3.5 mb-8"
      >
        {question.options.map((opt, idx) => {
          const active = selected === idx;
          const letter = String.fromCharCode(65 + idx);

          return (
            <button
              key={idx}
              type="button"
              role="radio"
              aria-label={opt}
              aria-checked={active}
              onClick={() => onSelect(question.id, idx)}
              className={`text-left px-5 py-4 rounded-2xl border-2 text-[15px] font-semibold transition-all duration-200 flex items-center gap-4 shadow-sm active:scale-[0.99] ${
                active
                  ? "bg-gradient-to-r from-peacock-50 to-cream-50 border-peacock-500 text-peacock-900 shadow-glowPeacock translate-x-1"
                  : "bg-white/90 border-ink-100 text-ink-800 hover:border-peacock-300 hover:bg-white"
              }`}
            >
              <span
                className={`w-9 h-9 rounded-xl flex items-center justify-center font-heading font-bold text-sm flex-shrink-0 transition-colors ${
                  active
                    ? "bg-peacock-500 text-white"
                    : "bg-cream-100 text-ink-600 border border-ink-100"
                }`}
                aria-hidden="true"
              >
                {letter}
              </span>
              <span className="flex-1">{opt}</span>
              {active && <span className="text-peacock-600 text-lg">✓</span>}
            </button>
          );
        })}
      </div>

      {/* Navigation Buttons */}
      <div className="flex gap-3">
        {current > 0 && (
          <button type="button" onClick={onBack} className="btn-secondary px-6 py-4 text-sm font-heading font-bold">
            ← Back
          </button>
        )}
        <button
          type="button"
          onClick={onNext}
          disabled={selected === undefined}
          className="btn-primary flex-1 py-4 text-base shadow-glowSaffron font-heading font-bold"
        >
          {isLast ? "Finish Quiz 🎉" : "Next Question →"}
        </button>
      </div>
    </div>
  );
}

function ResultsView({
  result,
  quiz,
  answers,
  prefersReducedMotion,
  onRetake,
  onDashboard,
}: {
  result: QuizSubmitResponse;
  quiz: QuizResponse;
  answers: Record<string, number>;
  prefersReducedMotion: boolean;
  onRetake: () => void;
  onDashboard: () => void;
}) {
  const celebrate = result.score >= 70;

  useEffect(() => {
    if (celebrate && !prefersReducedMotion) {
      try {
        if (typeof window !== "undefined" && typeof document !== "undefined") {
          confetti({
            particleCount: 80,
            spread: 70,
            origin: { y: 0.6 },
            colors: ["#FF7A1A", "#FFB800", "#0FA6A2", "#F0554B"],
          });
        }
      } catch {
        // Safe fallback if canvas is not supported in environment
      }
    }
  }, [celebrate, prefersReducedMotion]);

  return (
    <div className="card-glass p-6 sm:p-8 shadow-card3d">
      {/* Victory Banner */}
      <motion.div
        initial={prefersReducedMotion ? undefined : { scale: 0.9, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="text-center p-8 rounded-3xl bg-gradient-to-br from-saffron-50 via-cream-50 to-marigold-50 border border-marigold-200 mb-8 shadow-soft"
      >
        <div className="text-6xl mb-3 animate-floatSlow" aria-hidden="true">
          {celebrate ? "🏆" : result.score >= 50 ? "🌟" : "🌱"}
        </div>
        <div className="font-heading font-extrabold text-4xl sm:text-5xl text-gradient-saffron mb-2">
          {result.score.toFixed(0)}%
        </div>
        <p className="text-ink-700 font-heading font-bold text-lg">
          You got {result.correct_count} of {result.total_questions} correct
          {celebrate ? " — Glorious mastery, young scholar!" : "!"}
        </p>
      </motion.div>

      <h3 className="font-heading font-bold text-xl text-ink-900 mb-4 flex items-center gap-2">
        <span>📜</span> Review Your Answers
      </h3>

      <div className="flex flex-col gap-4 mb-8">
        {result.results.map((r) => {
          const question = quiz.questions.find((q) => q.id === r.id);
          if (!question) return null;
          const yourAnswer =
            answers[r.id] !== undefined ? question.options[answers[r.id]] : "No answer";
          const correctAnswer = question.options[r.correct_index];

          return (
            <div
              key={r.id}
              className={`p-5 rounded-2xl border-2 transition-all shadow-xs ${
                r.correct ? "border-leaf-200 bg-leaf-50/70" : "border-coral-200 bg-coral-50/70"
              }`}
            >
              <div className="flex items-start gap-3.5">
                <span
                  className={`flex items-center justify-center w-8 h-8 rounded-xl flex-shrink-0 mt-0.5 text-white font-bold ${
                    r.correct ? "bg-leaf-500" : "bg-coral-500"
                  }`}
                  aria-hidden="true"
                >
                  {r.correct ? <CheckIcon size={18} color="white" /> : "✕"}
                </span>

                <div className="flex-1 text-sm">
                  <p className="text-ink-900 font-medium whitespace-pre-line mb-3">
                    {question.prompt}
                  </p>
                  <div className="space-y-1">
                    <p className="text-ink-700">
                      Your answer: <span className="font-bold">{yourAnswer}</span>
                    </p>
                    {!r.correct && (
                      <p className="text-leaf-800 font-medium">
                        Correct answer: <span className="font-bold">{correctAnswer}</span>
                      </p>
                    )}
                  </div>

                  {r.citation && (
                    <div className="mt-3 pt-2 border-t border-black/5 flex items-center gap-1.5 text-xs text-ink-500">
                      <span>📖 Verse Reference:</span>
                      <span className="font-bold text-saffron-700 bg-saffron-100/80 px-2 py-0.5 rounded-pill">
                        {r.citation}
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex flex-col sm:flex-row gap-3">
        <button type="button" onClick={onRetake} className="btn-secondary flex-1 py-4 text-sm font-heading font-bold">
          Try Another Quiz 🔄
        </button>
        <button type="button" onClick={onDashboard} className="btn-primary flex-1 py-4 text-sm font-heading font-bold shadow-glowSaffron">
          Back to Sanctuary 🏛️
        </button>
      </div>
    </div>
  );
}

function Loader({ message }: { message: string }) {
  return (
    <div className="card-glass p-12 text-center shadow-card3d my-12">
      <div className="text-6xl mb-4 animate-bounceDot" aria-hidden="true">
        🕉️
      </div>
      <h3 className="font-heading font-bold text-xl text-saffron-700 mb-2">Wisdom in Motion…</h3>
      <p className="text-ink-600 text-sm max-w-sm mx-auto">{message}</p>
    </div>
  );
}
