import React, { useState, FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import { login, register } from "../utils/api";
import Header from "../components/Header";
import ParticleBackground from "../components/ParticleBackground";
import Card3D from "../components/Card3D";

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी (Hindi)" },
  { code: "te", label: "తెలుగు (Telugu)" },
  { code: "ta", label: "தமிழ் (Tamil)" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
  { code: "ml", label: "മലയാളം (Malayalam)" },
  { code: "mr", label: "मराठी (Marathi)" },
  { code: "bn", label: "বাংলা (Bengali)" },
  { code: "gu", label: "ગુજરાતી (Gujarati)" },
  { code: "pa", label: "ਪੰਜਾਬੀ (Punjabi)" },
];

export default function LoginPage() {
  const nav = useNavigate();
  const prefersReducedMotion = useReducedMotion();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    age: 12,
    preferred_language: "en",
  });

  const set = (k: string, v: string | number) => setForm((f) => ({ ...f, [k]: v }));

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      if (mode === "login") {
        await login(form.email, form.password);
      } else {
        await register(form);
      }
      nav("/dashboard");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (err?.code === "ERR_NETWORK" || !err?.response) {
        setError("Guruji's study seems unreachable — please check your internet connection.");
      } else {
        setError(detail || "Something went wrong. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-cream flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
      <ParticleBackground />

      <motion.div
        initial={prefersReducedMotion ? undefined : { opacity: 0, y: 20, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.35, ease: "easeOut" }}
        className="w-full max-w-md z-10"
      >
        <Card3D depth={6} glowColor="rgba(255, 122, 26, 0.25)">
          <div className="card-glass p-8 sm:p-10 shadow-card3d border border-white/90">
            <Header variant="minimal" subtitle="Your AI Guru for the Hindu Epics" />

            {/* Mode Tab Switcher */}
            <div
              className="flex bg-cream-100/90 rounded-2xl p-1.5 mb-6 border border-ink-100/60 shadow-inner"
              role="tablist"
              aria-label="Login or register"
            >
              {(["login", "register"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="tab"
                  aria-selected={mode === m}
                  onClick={() => {
                    setMode(m);
                    setError("");
                  }}
                  className={`flex-1 py-3 rounded-xl font-heading font-bold text-sm transition-all duration-200 ${
                    mode === m
                      ? "bg-gradient-to-r from-saffron-500 to-saffron-600 text-white shadow-glowSaffron scale-[1.02]"
                      : "text-ink-600 hover:text-ink-900"
                  }`}
                >
                  {m === "login" ? "Student Login" : "New Account"}
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "register" && (
                <>
                  <Field label="Your Full Name">
                    <input
                      type="text"
                      value={form.name}
                      placeholder="e.g. Arjuna Sharma"
                      required
                      onChange={(e) => set("name", e.target.value)}
                      className="input-field"
                    />
                  </Field>

                  <div className="grid grid-cols-2 gap-3">
                    <Field label="Age (Years)">
                      <input
                        type="number"
                        min={6}
                        max={18}
                        value={form.age}
                        required
                        onChange={(e) => set("age", parseInt(e.target.value) || 6)}
                        className="input-field"
                      />
                    </Field>

                    <Field label="Mother Tongue">
                      <select
                        value={form.preferred_language}
                        onChange={(e) => set("preferred_language", e.target.value)}
                        className="input-field"
                      >
                        {LANGUAGES.map((l) => (
                          <option key={l.code} value={l.code}>
                            {l.label}
                          </option>
                        ))}
                      </select>
                    </Field>
                  </div>
                </>
              )}

              <Field label="Email Address">
                <input
                  type="email"
                  value={form.email}
                  placeholder="student@gyanadev.com"
                  required
                  onChange={(e) => set("email", e.target.value)}
                  className="input-field"
                  autoComplete="email"
                />
              </Field>

              <Field label="Password">
                <input
                  type="password"
                  value={form.password}
                  placeholder="••••••••••••"
                  required
                  onChange={(e) => set("password", e.target.value)}
                  className="input-field"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                />
              </Field>

              {error && (
                <motion.div
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  role="alert"
                  className="bg-coral-50/90 border border-coral-200 text-coral-800 rounded-2xl px-4 py-3 text-xs font-semibold shadow-xs"
                >
                  ⚠️ {error}
                </motion.div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="btn-primary w-full py-4 text-base shadow-glowSaffron mt-2"
              >
                {loading
                  ? "Seeking Guruji's Blessing…"
                  : mode === "login"
                    ? "Enter Study Sanctuary 🙏"
                    : "Create Student Account 🙏"}
              </button>
            </form>

            <div className="text-center mt-6 pt-4 border-t border-ink-100/60">
              <p className="text-sm text-ink-600">
                {mode === "login" ? "New to the epics? " : "Already enrolled? "}
                <button
                  type="button"
                  onClick={() => {
                    setMode(mode === "login" ? "register" : "login");
                    setError("");
                  }}
                  className="text-saffron-600 font-heading font-bold hover:text-saffron-700 hover:underline"
                >
                  {mode === "login" ? "Register here" : "Login here"}
                </button>
              </p>
            </div>
          </div>
        </Card3D>
      </motion.div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block mb-1 text-xs font-heading font-bold text-ink-700">{label}</span>
      {children}
    </label>
  );
}
