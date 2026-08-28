import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { getStudentSummary, StudentSummary } from "../utils/api";
import Header from "../components/Header";
import ErrorState from "../components/ErrorState";
import ParticleBackground from "../components/ParticleBackground";
import { BookIcon, FlameIcon, SpeechIcon } from "../components/Icons";

const BOOK_LABELS: Record<string, string> = {
  mahabharata: "Mahabharata",
  ramayana: "Ramayana",
  bhagavad_gita: "Bhagavad Gita",
};

export default function ParentSummaryPage() {
  const nav = useNavigate();
  const [summary, setSummary] = useState<StudentSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getStudentSummary()
      .then(setSummary)
      .catch(() =>
        setError("We couldn't load the summary right now. Please check your connection.")
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="min-h-screen bg-cream relative overflow-hidden flex flex-col">
      <ParticleBackground />

      <Header title="Parent & Guardian Portal" onBack={() => nav("/dashboard")} />

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-8 z-10">
        <div className="mb-6">
          <h2 className="text-xl font-heading font-extrabold text-ink-900 mb-1">
            Child Learning Analytics & Progress
          </h2>
          <p className="text-xs text-ink-600">
            A comprehensive, read-only pedagogical overview of your child&apos;s journey, engagement metrics, and character milestones with GyanaDev.
          </p>
        </div>

        {loading && (
          <div className="card-glass text-center py-20 shadow-soft" role="status">
            <div className="text-4xl mb-3 animate-bounceDot">🕉️</div>
            <p className="text-ink-600 text-sm font-heading font-bold">Compiling Learning Report…</p>
          </div>
        )}

        {!loading && error && (
          <div className="card-glass p-8 shadow-soft">
            <ErrorState message={error} onRetry={load} />
          </div>
        )}

        {!loading && !error && summary && <SummaryReport summary={summary} />}
      </main>
    </div>
  );
}

function SummaryReport({ summary }: { summary: StudentSummary }) {
  const { profile, progress, badges } = summary;
  const unlockedBadges = badges.filter((b) => b.unlocked);

  return (
    <div className="flex flex-col gap-6">
      {/* Student Profile Overview Card */}
      <section className="card-glass p-6 sm:p-8 shadow-card3d border border-white">
        <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
          <div>
            <h2 className="font-heading font-extrabold text-2xl text-gradient-saffron">
              {profile.name}
            </h2>
            <p className="text-xs text-ink-600 mt-0.5">
              Age {profile.age} · Medium of Instruction: <span className="font-bold text-ink-800">{profile.preferred_language.toUpperCase()}</span>
            </p>
          </div>
          <span className="text-xs uppercase tracking-wider font-bold text-peacock-700 bg-peacock-100 px-3 py-1 rounded-pill">
            Active Student
          </span>
        </div>

        <div className="grid grid-cols-3 gap-4 pt-6 border-t border-ink-100/70 text-center">
          <StatBlock label="Study Streak" value={`${progress.streak_days} Day(s)`} icon="🔥" />
          <StatBlock label="Interactive Sessions" value={progress.total_interactions} icon="📚" />
          <StatBlock label="Pedagogical Level" value={progress.teaching_level} icon="🎓" />
        </div>
      </section>

      {/* Holistic Mastery Scores */}
      <section className="card-glass p-6 sm:p-8 shadow-card3d border border-white">
        <h3 className="font-heading font-bold text-lg text-ink-900 mb-5 flex items-center gap-2">
          <span>📊</span> Competency & Skill Scores
        </h3>
        
        <ScoreRow
          label="Knowledge"
          value={progress.knowledge_score}
          color="#F2600A"
          icon={<BookIcon size={16} color="#F2600A" />}
          explanation="Comprehension of narrative arcs, moral dilemmas, and core scriptural verses."
        />
        <ScoreRow
          label="Enthusiasm"
          value={progress.enthusiasm_score}
          color="#3FAE5C"
          icon={<FlameIcon size={16} color="#3FAE5C" />}
          explanation="Inquisitiveness, prompt questioning, and active daily participation in the study."
        />
        <ScoreRow
          label="Pronunciation"
          value={progress.pronunciation_score}
          color="#0B8683"
          icon={<SpeechIcon size={16} color="#0B8683" />}
          explanation="Accuracy when speaking, chanting, and reciting sacred Sanskrit terms."
        />
      </section>

      {/* Recent Scripture Activity */}
      <section className="card-glass p-6 sm:p-8 shadow-card3d border border-white">
        <h3 className="font-heading font-bold text-lg text-ink-900 mb-4 flex items-center gap-2">
          <span>📜</span> Recent Curricular Activity
        </h3>
        <dl className="text-sm text-ink-700 flex flex-col gap-3">
          <Row
            label="Most Recent Scripture"
            value={profile.last_book ? BOOK_LABELS[profile.last_book] || profile.last_book : "None recorded yet"}
          />
          <Row label="Recent Moral/Dharma Topic" value={profile.last_topic || "None recorded yet"} />
          <Row label="Character Explored" value={profile.last_character || "None recorded yet"} />
        </dl>
      </section>

      {/* Badges & Accomplishments */}
      <section className="card-glass p-6 sm:p-8 shadow-card3d border border-white">
        <div className="flex items-center justify-between mb-2">
          <h3 className="font-heading font-bold text-lg text-ink-900 flex items-center gap-2">
            <span>🎖️</span> Honors & Badges Achieved ({unlockedBadges.length}/{badges.length})
          </h3>
        </div>
        <p className="text-xs text-ink-500 mb-5">
          Milestones unlocked through verified quiz performances and continuous daily practice.
        </p>

        {unlockedBadges.length === 0 ? (
          <p className="text-xs text-ink-500 italic p-4 bg-cream-50 rounded-2xl">
            No badges unlocked yet. Badges will appear here as your child completes quizzes and maintains study streaks.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {unlockedBadges.map((b) => (
              <div
                key={b.id}
                className="flex items-center gap-3.5 p-3.5 rounded-2xl bg-gradient-to-br from-marigold-50/60 to-white border border-marigold-200 shadow-xs"
              >
                <span className="text-2xl flex-shrink-0" aria-hidden="true">
                  {b.icon}
                </span>
                <div className="flex-1 min-w-0">
                  <span className="font-heading font-bold text-sm text-ink-900 block truncate">
                    {b.name}
                  </span>
                  <span className="text-xs text-ink-500 line-clamp-1">{b.description}</span>
                  {b.unlocked_at && (
                    <span className="text-[10px] text-ink-400 block mt-0.5">
                      Achieved: {new Date(b.unlocked_at).toLocaleDateString()}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function StatBlock({ label, value, icon }: { label: string; value: string | number; icon: string }) {
  return (
    <div>
      <div className="text-lg mb-0.5" aria-hidden="true">{icon}</div>
      <div className="font-heading font-extrabold text-xl text-saffron-700">{value}</div>
      <div className="text-[11px] text-ink-500 font-medium mt-0.5">{label}</div>
    </div>
  );
}

function ScoreRow({
  label,
  value,
  color,
  icon,
  explanation,
}: {
  label: string;
  value: number;
  color: string;
  icon: React.ReactNode;
  explanation: string;
}) {
  return (
    <div className="mb-5 last:mb-0">
      <div className="flex justify-between items-center mb-1">
        <span className="text-sm font-heading font-bold text-ink-800 flex items-center gap-1.5">
          {icon} {label}
        </span>
        <span className="text-sm font-extrabold" style={{ color }}>
          {value.toFixed(0)}/100
        </span>
      </div>
      <div className="h-2.5 bg-cream-200 rounded-pill overflow-hidden mb-1.5 p-0.5 shadow-inner">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(100, Math.max(0, value))}%` }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          className="h-full rounded-pill shadow-xs"
          style={{ background: color }}
        />
      </div>
      <p className="text-xs text-ink-500">{explanation}</p>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between items-center py-2 border-b border-ink-100/50 last:border-0">
      <dt className="text-ink-500 text-xs font-semibold">{label}</dt>
      <dd className="text-ink-900 font-bold text-sm">{value}</dd>
    </div>
  );
}
