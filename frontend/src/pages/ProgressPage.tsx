import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import { getPronunciationHistory, getBadges, Badge } from "../utils/api";
import { useStudentData } from "../context/StudentDataContext";
import {
  SproutIcon,
  LeafIcon,
  TreeIcon,
  StarIcon,
  FlameIcon,
  SwordsIcon,
  BowIcon,
  CheckIcon,
  LockIcon,
  SunIcon,
  BookIcon,
  SpeechIcon,
} from "../components/Icons";
import Header from "../components/Header";
import ErrorState from "../components/ErrorState";
import ParticleBackground from "../components/ParticleBackground";
import Card3D from "../components/Card3D";

const LEVELS = [
  {
    key: "beginner",
    label: "Beginner (Shishya)",
    icon: <SproutIcon size={36} color="#3FAE5C" />,
    min: 0,
    max: 30,
    desc: "Starting the holy journey of epics",
  },
  {
    key: "intermediate",
    label: "Intermediate (Sadhaka)",
    icon: <LeafIcon size={36} color="#FFB800" />,
    min: 30,
    max: 70,
    desc: "Deepening understanding of dharma & stories",
  },
  {
    key: "advanced",
    label: "Advanced (Jnani)",
    icon: <TreeIcon size={36} color="#F0554B" />,
    min: 70,
    max: 100,
    desc: "Mastery of profound philosophical truths",
  },
];

const MILESTONES = [
  { score: 5, label: "First lesson", icon: <StarIcon size={28} color="#FFB800" /> },
  { score: 10, label: "10 questions asked", icon: <FlameIcon size={28} color="#F0554B" /> },
  { score: 25, label: "Beginner complete", icon: <SproutIcon size={28} color="#3FAE5C" /> },
  { score: 50, label: "Halfway hero", icon: <SwordsIcon size={28} color="#6C6074" /> },
  { score: 75, label: "Advanced student", icon: <BowIcon size={28} color="#0B8683" /> },
  { score: 100, label: "Guru's favourite", icon: <span className="text-2xl">🕉️</span> },
];

export default function ProgressPage() {
  const nav = useNavigate();
  const prefersReducedMotion = useReducedMotion();
  const { student, progress, loading, error, refresh } = useStudentData();
  const [pronHistory, setPronHistory] = useState<
    { word: string; correct: string; count: number }[]
  >([]);
  const [badges, setBadges] = useState<Badge[]>([]);

  useEffect(() => {
    getPronunciationHistory()
      .then((ph) => setPronHistory(ph.common_errors))
      .catch(() => {});
    getBadges()
      .then((b) => setBadges(b.badges))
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
  if (!progress || !student) return null;

  const firstName = student.name.split(" ")[0];
  const knowledge = progress.knowledge_score;
  const currentLevel = LEVELS.find((l) => knowledge >= l.min && knowledge < l.max) || LEVELS[2];

  return (
    <div className="min-h-screen bg-cream relative overflow-hidden flex flex-col">
      <ParticleBackground />

      <Header title={`${firstName}-ji's Dharma Path`} onBack={() => nav("/dashboard")} />

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-8 z-10">
        {/* 3D Mastery Hero Card */}
        <motion.div
          initial={prefersReducedMotion ? undefined : { opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.35 }}
          className="card-glass p-8 mb-8 text-center shadow-card3d relative overflow-hidden"
        >
          <div className="absolute -right-10 -top-10 text-9xl opacity-10 pointer-events-none select-none">
            🪷
          </div>

          <div className="relative z-10 flex flex-col items-center">
            <div className="w-20 h-20 rounded-3xl bg-gradient-to-tr from-saffron-100 via-gold-100 to-white flex items-center justify-center mb-3 shadow-glowGold">
              {currentLevel.icon}
            </div>

            <div className="inline-block px-3 py-1 rounded-pill bg-saffron-100 text-saffron-800 font-bold text-xs uppercase tracking-wider mb-2">
              Dharma Rank
            </div>

            <h2 className="font-heading font-extrabold text-3xl text-gradient-saffron mb-1">
              {currentLevel.label}
            </h2>
            <p className="text-ink-600 text-sm max-w-sm mb-4">{currentLevel.desc}</p>

            <div className="flex items-center gap-2 text-sm font-semibold text-ink-700 bg-white/80 px-4 py-1.5 rounded-pill border border-ink-100 shadow-xs">
              <span>Knowledge Mastery:</span>
              <span className="text-saffron-700 font-extrabold text-base">
                {knowledge.toFixed(0)}/100
              </span>
            </div>

            {progress.streak_days > 0 && (
              <div className="mt-4 inline-flex items-center gap-2 px-4 py-1.5 bg-marigold-50 border border-marigold-200 rounded-pill text-sm font-bold text-marigold-800 shadow-xs">
                <span>🔥</span>
                <span>{progress.streak_days} Day{progress.streak_days > 1 ? "s" : ""} Continuous Study Streak</span>
              </div>
            )}
          </div>
        </motion.div>

        {/* Attribute Mastery Gauges */}
        <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
          <h3 className="font-heading font-bold text-xl text-ink-900 mb-6 flex items-center gap-2">
            <span>⚡</span> Core Spiritual Attributes
          </h3>

          <div className="space-y-6">
            <ProgressBar
              label="Knowledge (Jnana)"
              value={progress.knowledge_score}
              color="#F2600A"
              icon={<BookIcon size={18} color="#F2600A" />}
              desc="Understanding of epics, shlokas & philosophy"
            />
            <ProgressBar
              label="Enthusiasm (Bhakti)"
              value={progress.enthusiasm_score}
              color="#3FAE5C"
              icon={<FlameIcon size={18} color="#3FAE5C" />}
              desc="Frequency of inquiry & question curiosity"
            />
            <ProgressBar
              label="Pronunciation (Uchcharana)"
              value={progress.pronunciation_score}
              color="#0B8683"
              icon={<SpeechIcon size={18} color="#0B8683" />}
              desc="Accuracy of Sanskrit chants & mantras"
            />
          </div>

          <div className="grid grid-cols-3 gap-2 mt-8 pt-6 border-t border-ink-100/80">
            <StatPill label="Lessons" value={progress.total_interactions} />
            <StatPill label="Streak" value={`${progress.streak_days}d`} />
            <StatPill label="Current Tier" value={progress.teaching_level} />
          </div>
        </div>

        {/* Path of Wisdom Interactive Steps */}
        <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
          <h3 className="font-heading font-bold text-xl text-ink-900 mb-6 flex items-center gap-2">
            <span>🌿</span> Path of Wisdom (Marga)
          </h3>

          <div className="flex flex-col gap-4">
            {LEVELS.map((l) => {
              const active = l.key === currentLevel.key;
              const done = knowledge >= l.max;

              return (
                <div
                  key={l.key}
                  className={`flex items-center gap-4 px-5 py-4 rounded-3xl border-2 transition-all duration-300 shadow-xs ${
                    active
                      ? "bg-gradient-to-r from-saffron-50 to-cream-50 border-saffron-400 shadow-glowSaffron scale-[1.01]"
                      : done
                        ? "bg-leaf-50/80 border-leaf-200"
                        : "bg-cream-50/70 border-ink-100/80 opacity-70"
                  }`}
                >
                  <div className="w-12 h-12 rounded-2xl bg-white flex items-center justify-center shadow-xs flex-shrink-0">
                    {l.icon}
                  </div>

                  <div className="flex-1">
                    <div
                      className={`font-heading font-bold text-base ${
                        active ? "text-saffron-800" : done ? "text-leaf-800" : "text-ink-500"
                      }`}
                    >
                      {l.label}
                    </div>
                    <div className="text-xs text-ink-500 mt-0.5">
                      Target Mastery: {l.min}–{l.max} Points
                    </div>
                  </div>

                  <div className="flex-shrink-0">
                    {done ? (
                      <div className="w-8 h-8 rounded-full bg-leaf-500 text-white flex items-center justify-center shadow-xs">
                        <CheckIcon size={18} color="white" />
                      </div>
                    ) : active ? (
                      <div className="w-8 h-8 rounded-full bg-saffron-500 text-white flex items-center justify-center animate-pulse shadow-glowSaffron">
                        <SunIcon size={18} color="white" />
                      </div>
                    ) : (
                      <div className="w-8 h-8 rounded-full bg-ink-200 text-ink-400 flex items-center justify-center">
                        <LockIcon size={16} color="#877C8E" />
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* 3D Badges Gallery */}
        {badges.length > 0 && (
          <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-heading font-bold text-xl text-ink-900 flex items-center gap-2">
                <span>🏅</span> Sacred Badges & Honors
              </h3>
              <span className="text-xs font-bold text-saffron-700 bg-saffron-100 px-3 py-1 rounded-pill">
                {badges.filter((b) => b.unlocked).length} / {badges.length} Unlocked
              </span>
            </div>
            <p className="text-xs text-ink-500 mb-6">
              Earned by mastering quizzes, building study streaks, and exploring sacred scriptures.
            </p>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
              {badges.map((b, i) => (
                <Card3D key={b.id} depth={8} glowColor={b.unlocked ? "rgba(255, 184, 0, 0.3)" : "transparent"}>
                  <BadgeTile badge={b} index={i} prefersReducedMotion={!!prefersReducedMotion} />
                </Card3D>
              ))}
            </div>
          </div>
        )}

        {/* Divine Milestones */}
        <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
          <h3 className="font-heading font-bold text-xl text-ink-900 mb-5 flex items-center gap-2">
            <span>✨</span> Divine Milestones
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {MILESTONES.map((m) => {
              const achieved = knowledge >= m.score || progress.total_interactions >= m.score;
              return (
                <div
                  key={m.label}
                  className={`text-center p-4 rounded-3xl border-2 transition-all ${
                    achieved
                      ? "bg-gradient-to-br from-marigold-50 to-white border-marigold-300 shadow-soft"
                      : "bg-cream-100/50 border-ink-100 opacity-40"
                  }`}
                >
                  <div className="flex justify-center mb-2">{m.icon}</div>
                  <div
                    className={`text-xs font-heading font-bold ${
                      achieved ? "text-marigold-900" : "text-ink-400"
                    }`}
                  >
                    {m.label}
                  </div>
                  <div className="text-[10px] text-ink-400 mt-1">
                    {achieved ? "✓ Achieved" : `Target: ${m.score}`}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Speech Refinement Sanskrit Card */}
        {pronHistory.length > 0 && (
          <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
            <h3 className="font-heading font-bold text-xl text-ink-900 mb-2 flex items-center gap-2">
              <span>🗣️</span> Sanskrit Pronunciation Refinement
            </h3>
            <p className="text-xs text-ink-500 mb-5">
              Guruji&apos;s gentle pronunciation guide from your chanting and voice sessions:
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {pronHistory.slice(0, 6).map((e) => (
                <div
                  key={e.word}
                  className="flex items-center gap-3 p-4 bg-gradient-to-r from-leaf-50 to-white border border-leaf-200 rounded-2xl shadow-xs"
                >
                  <span className="text-xl" aria-hidden="true">✨</span>
                  <div className="flex-1 text-sm">
                    <span className="text-coral-600 font-medium line-through">{e.word}</span>
                    <span className="text-ink-400 mx-2">⟶</span>
                    <span className="text-leaf-800 font-bold">{e.correct}</span>
                  </div>
                  <span className="text-xs font-bold text-leaf-800 bg-leaf-100 px-2.5 py-1 rounded-pill">
                    {e.count}×
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <button
          type="button"
          onClick={() => nav("/chat")}
          className="btn-primary w-full py-5 text-base shadow-glowSaffron flex items-center justify-center gap-2"
        >
          <span>Continue Journey with Guruji 🙏</span>
        </button>
      </main>
    </div>
  );
}

function ProgressBar({
  label,
  value,
  color,
  icon,
  desc,
}: {
  label: string;
  value: number;
  color: string;
  icon: React.ReactNode;
  desc: string;
}) {
  return (
    <div>
      <div className="flex justify-between items-center mb-1.5">
        <span className="text-sm font-heading font-bold text-ink-800 flex items-center gap-2">
          {icon} {label}
        </span>
        <span className="text-sm font-extrabold" style={{ color }}>
          {value.toFixed(0)}%
        </span>
      </div>
      <p className="text-xs text-ink-400 mb-2">{desc}</p>
      <div
        className="h-2.5 bg-cream-200 rounded-pill overflow-hidden shadow-inner p-0.5"
        role="progressbar"
        aria-label={`${label} score`}
        aria-valuenow={Math.round(value)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(100, Math.max(0, value))}%` }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          className="h-full rounded-pill shadow-xs"
          style={{ background: color }}
        />
      </div>
    </div>
  );
}

function BadgeTile({
  badge,
  index: _index,
  prefersReducedMotion: _prefersReducedMotion,
}: {
  badge: Badge;
  index: number;
  prefersReducedMotion: boolean;
}) {
  return (
    <div
      className={`p-5 rounded-3xl border-2 text-center h-full flex flex-col items-center justify-between transition-all duration-300 ${
        badge.unlocked
          ? "bg-gradient-to-br from-marigold-50 via-white to-gold-50 border-marigold-300 shadow-soft"
          : "bg-cream-100/60 border-ink-100/80 grayscale opacity-45"
      }`}
      title={badge.description}
    >
      <div className="w-14 h-14 rounded-2xl bg-white flex items-center justify-center text-3xl mb-3 shadow-xs">
        {badge.icon}
      </div>
      <div>
        <div
          className={`font-heading font-bold text-sm mb-1 ${
            badge.unlocked ? "text-marigold-900" : "text-ink-600"
          }`}
        >
          {badge.name}
        </div>
        <div className="text-[11px] text-ink-500 leading-snug">{badge.description}</div>
      </div>
      <div className="mt-3">
        {badge.unlocked ? (
          <span className="text-[10px] uppercase font-bold text-leaf-700 bg-leaf-100 px-2 py-0.5 rounded-pill">
            Unlocked
          </span>
        ) : (
          <span className="text-[10px] uppercase font-bold text-ink-400 bg-ink-100 px-2 py-0.5 rounded-pill">
            Locked
          </span>
        )}
      </div>
    </div>
  );
}

function StatPill({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="text-center">
      <div className="font-heading font-extrabold text-2xl text-saffron-600">{value}</div>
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
        <h3 className="font-heading font-bold text-xl text-saffron-700 mb-2">Unfolding Dharma Path…</h3>
        <p className="text-ink-600 text-sm">Gathering achievements and wisdom milestones.</p>
      </div>
    </div>
  );
}
