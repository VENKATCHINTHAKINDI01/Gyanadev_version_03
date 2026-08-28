import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import { getWelcome, logout, WelcomeResponse } from "../utils/api";
import { useStudentData } from "../context/StudentDataContext";
import {
  BookIcon,
  FlameIcon,
  SpeechIcon,
  QuizIcon,
  UsersIcon,
  LotusIcon,
} from "../components/Icons";
import { BOOKS } from "../constants/books";
import Header from "../components/Header";
import ErrorState from "../components/ErrorState";
import ParticleBackground from "../components/ParticleBackground";
import Card3D from "../components/Card3D";
import VoicePicker from "../components/VoicePicker";

export default function DashboardPage() {
  const nav = useNavigate();
  const prefersReducedMotion = useReducedMotion();
  const { student, progress, loading, error, refresh } = useStudentData();
  const [welcome, setWelcome] = useState<WelcomeResponse | null>(null);

  useEffect(() => {
    getWelcome()
      .then(setWelcome)
      .catch(() => {});
  }, []);

  if (loading) return <Loader />;
  if (error) {
    return (
      <div className="min-h-screen bg-cream flex items-center justify-center p-5">
        <ErrorState message={error} onRetry={refresh} />
      </div>
    );
  }
  if (!student || !progress) return null;

  const firstName = student.name.split(" ")[0];

  // Culturally authentic Indian greeting based on local hour
  const getGreeting = () => {
    const hr = new Date().getHours();
    if (hr < 12) return "Suprabhatam";
    if (hr < 17) return "Shubh Madhyahan";
    return "Shubh Sandhya";
  };

  return (
    <div className="min-h-screen bg-cream relative overflow-hidden flex flex-col">
      <ParticleBackground />

      <Header
        title="GyanaDev Sanctuary"
        rightSlot={
          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-pill bg-white/80 border border-white shadow-xs">
              <span className="text-xs font-semibold text-ink-700">
                Namaste, {firstName}-ji 🙏
              </span>
            </div>
            <button
              type="button"
              onClick={logout}
              className="px-4 py-1.5 rounded-pill border border-ink-100 bg-white/90 text-ink-700 text-xs font-heading font-bold hover:bg-coral-50 hover:border-coral-200 hover:text-coral-700 shadow-xs transition-all active:scale-95"
            >
              Logout
            </button>
          </div>
        }
      />

      <main className="flex-1 max-w-4xl w-full mx-auto px-4 py-6 z-10">
        {/* Dynamic Guru Greeting Sanctuary Banner */}
        <motion.div
          initial={prefersReducedMotion ? undefined : { opacity: 0, y: -12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className="relative overflow-hidden rounded-3xl p-6 sm:p-8 mb-8 bg-gradient-to-r from-saffron-500 via-marigold-500 to-saffron-600 text-white shadow-glowSaffron"
        >
          {/* Decorative background sacred pattern */}
          <div className="absolute right-0 top-0 bottom-0 w-1/3 opacity-15 pointer-events-none flex items-center justify-center text-9xl">
            🕉️
          </div>

          <div className="relative z-10 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-pill bg-white/20 backdrop-blur-sm text-xs font-bold uppercase tracking-wider mb-3">
                <span className="animate-spinSlow text-sm">✨</span>
                <span>{getGreeting()}</span>
              </div>
              <h2 className="font-heading font-extrabold text-2xl sm:text-3xl text-white tracking-wide">
                Welcome back, {firstName}!
              </h2>
              <p className="text-white/90 text-sm mt-1 max-w-lg">
                {welcome?.message || "Guruji is waiting in the study to share timeless wisdom with you."}
              </p>
            </div>

            <div className="flex items-center gap-3">
              {progress.streak_days > 0 && (
                <div className="flex items-center gap-2 bg-white/20 backdrop-blur-md border border-white/30 rounded-2xl px-4 py-2 text-white shadow-xs">
                  <FlameIcon size={22} color="#FFE4C2" />
                  <div>
                    <span className="block font-heading font-bold text-lg leading-tight">
                      {progress.streak_days} Day{progress.streak_days > 1 ? "s" : ""}
                    </span>
                    <span className="text-[10px] text-white/80 uppercase font-semibold">Streak</span>
                  </div>
                </div>
              )}

              <button
                type="button"
                onClick={() => nav("/chat")}
                className="bg-white text-saffron-700 hover:bg-cream-100 font-heading font-bold px-5 py-3 rounded-2xl shadow-soft text-sm transition-all hover:scale-105 active:scale-95 flex items-center gap-2 whitespace-nowrap"
              >
                <span>Enter Study</span>
                <span aria-hidden="true">→</span>
              </button>
            </div>
          </div>
        </motion.div>

        {/* 3D Progress & Attributes Grid */}
        <div className="mb-8">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-heading font-bold text-ink-900 flex items-center gap-2">
              <span>🌟</span> Your Divine Attributes
            </h3>
            <button
              type="button"
              onClick={() => nav("/progress")}
              className="text-xs font-heading font-bold text-saffron-600 hover:text-saffron-700 flex items-center gap-1 hover:underline"
            >
              View Full Dharma Path →
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card3D depth={10} glowColor="rgba(242, 96, 10, 0.2)">
              <ScoreCard
                label="Knowledge"
                score={progress.knowledge_score}
                color="#F2600A"
                icon={<BookIcon size={30} color="#F2600A" />}
                desc={`Level: ${progress.teaching_level}`}
                tag="Epics Mastered"
              />
            </Card3D>

            <Card3D depth={10} glowColor="rgba(63, 174, 92, 0.2)">
              <ScoreCard
                label="Enthusiasm"
                score={progress.enthusiasm_score}
                color="#3FAE5C"
                icon={<FlameIcon size={30} color="#3FAE5C" />}
                desc={`${progress.total_interactions} lessons completed`}
                tag="Active Spirit"
              />
            </Card3D>

            <Card3D depth={10} glowColor="rgba(15, 166, 162, 0.2)">
              <ScoreCard
                label="Pronunciation"
                score={progress.pronunciation_score}
                color="#0B8683"
                icon={<SpeechIcon size={30} color="#0B8683" />}
                desc="Sanskrit clarity & chanting"
                tag="Sacred Voice"
              />
            </Card3D>
          </div>
        </div>

        {/* 3D Scripture Portals */}
        <div className="mb-8">
          <h3 className="text-lg font-heading font-bold text-ink-900 mb-4 flex items-center gap-2">
            <span>📖</span> Sacred Scriptures to Explore
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {BOOKS.map((b) => (
              <Card3D key={b.id} depth={14} glowColor={`${b.color}35`}>
                <button
                  type="button"
                  onClick={() => nav(`/chat?book=${b.id}`)}
                  className="w-full h-full card-glass p-6 text-center flex flex-col items-center justify-between border-2 transition-all group"
                  style={{ borderColor: `${b.color}25` }}
                >
                  <div className="relative mb-3">
                    <div
                      className="w-16 h-16 rounded-3xl flex items-center justify-center transition-transform duration-300 group-hover:scale-110 shadow-soft"
                      style={{ backgroundColor: `${b.color}15` }}
                    >
                      <b.Icon size={36} color={b.color} />
                    </div>
                  </div>

                  <div>
                    <h4 className="font-heading font-extrabold text-base mb-1" style={{ color: b.color }}>
                      {b.label}
                    </h4>
                    <p className="text-xs text-ink-500 line-clamp-2">
                      {b.id === "bhagavad_gita"
                        ? "700 verses of supreme wisdom spoken on Kurukshetra."
                        : b.id === "ramayana"
                          ? "The noble journey and adventures of Sri Rama."
                          : "The epic saga of dharma, duty, and the Kurukshetra war."}
                    </p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-ink-100/60 w-full flex items-center justify-between text-xs font-semibold">
                    {student.last_book === b.id ? (
                      <span className="text-xs text-saffron-700 bg-saffron-100 px-2.5 py-1 rounded-pill font-bold">
                        ✦ Last studied
                      </span>
                    ) : (
                      <span className="text-ink-400">Open scripture</span>
                    )}
                    <span className="text-sm transition-transform group-hover:translate-x-1" style={{ color: b.color }}>
                      →
                    </span>
                  </div>
                </button>
              </Card3D>
            ))}
          </div>
        </div>

        {/* Quick Action Interactive Buttons */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
          <button
            type="button"
            onClick={() => nav("/chat")}
            className="btn-primary py-5 px-6 flex items-center justify-center gap-3 text-lg"
          >
            <LotusIcon size={28} color="currentColor" />
            <span>Ask Guruji a Question 🙏</span>
          </button>

          <button
            type="button"
            onClick={() => nav("/quiz")}
            className="card-glass-interactive p-5 flex items-center gap-4 text-left border-2 border-marigold-200"
          >
            <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-marigold-100 to-gold-200 flex items-center justify-center flex-shrink-0 shadow-soft">
              <QuizIcon size={30} color="#B37D00" />
            </div>
            <div className="flex-1">
              <span className="font-heading font-extrabold text-ink-900 text-base block">
                Take a Wisdom Quiz 📝
              </span>
              <span className="text-xs text-ink-600 block mt-0.5">
                Challenge your memory and unlock divine badges!
              </span>
            </div>
            <span aria-hidden="true" className="text-marigold-600 text-2xl font-bold">
              →
            </span>
          </button>
        </div>

        {/* Quick Summary Pill Row */}
        <div className="card-glass p-5 flex justify-around items-center mb-8">
          <Stat label="Total Lessons" value={progress.total_interactions} icon="📚" />
          <div className="w-px h-8 bg-ink-100" />
          <Stat label="Study Streak" value={`${progress.streak_days}d`} icon="🔥" />
          <div className="w-px h-8 bg-ink-100" />
          <Stat label="Teaching Tier" value={progress.teaching_level} icon="🎖️" />
        </div>

        <VoicePicker />

        {/* For Parents Portal Link */}
        <div className="flex justify-center mb-6">
          <button
            type="button"
            onClick={() => nav("/parent-summary")}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-pill bg-white/90 border border-ink-100 text-ink-700 text-sm font-heading font-semibold hover:border-peacock-400 hover:text-peacock-700 shadow-soft transition-all active:scale-95"
          >
            <UsersIcon size={18} color="currentColor" />
            <span>Parent Dashboard & Reports</span>
          </button>
        </div>
      </main>
    </div>
  );
}

function ScoreCard({
  label,
  score,
  color,
  icon,
  desc,
  tag,
}: {
  label: string;
  score: number;
  color: string;
  icon: React.ReactNode;
  desc: string;
  tag: string;
}) {
  const pct = Math.min(100, Math.max(0, score));

  return (
    <div className="card-glass p-6 text-center h-full flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-3">
          <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-pill bg-cream-100 text-ink-500">
            {tag}
          </span>
          <div className="font-heading font-extrabold text-2xl" style={{ color }}>
            {score.toFixed(0)}%
          </div>
        </div>

        <div className="mb-3 flex justify-center">{icon}</div>
        <div className="font-heading font-bold text-base text-ink-900 mb-1">{label}</div>
        <div className="text-xs text-ink-500 mb-4">{desc}</div>
      </div>

      <div>
        <div
          className="h-2.5 bg-cream-200/80 rounded-pill overflow-hidden shadow-inner p-0.5"
          role="progressbar"
          aria-label={`${label} score`}
          aria-valuenow={Math.round(score)}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${pct}%` }}
            transition={{ duration: 0.9, ease: "easeOut" }}
            className="h-full rounded-pill shadow-xs"
            style={{ background: color }}
          />
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value, icon }: { label: string; value: string | number; icon: string }) {
  return (
    <div className="text-center">
      <div className="text-xl mb-0.5" aria-hidden="true">{icon}</div>
      <div className="font-heading font-extrabold text-xl text-saffron-600">{value}</div>
      <div className="text-xs text-ink-500 font-medium mt-0.5">{label}</div>
    </div>
  );
}

function Loader() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-cream relative">
      <ParticleBackground />
      <div className="text-center z-10 card-glass p-10 max-w-sm">
        <div className="text-6xl mb-4 animate-bounceDot" aria-hidden="true">
          🕉️
        </div>
        <h3 className="font-heading font-bold text-xl text-saffron-700 mb-2">Opening the Sanctuary…</h3>
        <p className="text-ink-600 text-sm">Preparing your sacred studies with Guruji.</p>
      </div>
    </div>
  );
}
