import { useCallback, useEffect, useState } from "react";
import { getVoices, speakText, updatePreferences, Voice } from "../utils/api";
import { useToast } from "../context/ToastContext";
import { useStudentData } from "../context/StudentDataContext";
import { CheckIcon, VolumeIcon } from "./Icons";
import ErrorState from "./ErrorState";

const PREVIEW_LINE = "Namaste! I am Guruji.";

const GENDER_META: Record<string, { heading: string; badgeClass: string }> = {
  male: { heading: "Male voices", badgeClass: "bg-peacock-100 text-peacock-700" },
  female: { heading: "Female voices", badgeClass: "bg-coral-100 text-coral-700" },
};

function genderMeta(gender: string) {
  return (
    GENDER_META[gender.toLowerCase()] ?? {
      heading: `${gender.charAt(0).toUpperCase()}${gender.slice(1)} voices`,
      badgeClass: "bg-ink-100 text-ink-600",
    }
  );
}

export default function VoicePicker() {
  const { student, refresh } = useStudentData();
  const { showToast } = useToast();

  const [voices, setVoices] = useState<Voice[] | null>(null);
  const [current, setCurrent] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getVoices()
      .then((res) => {
        setVoices(res.voices);
        setCurrent(res.current);
      })
      .catch(() => {
        setError("Guruji's voice list couldn't be loaded right now.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const busy = savingId !== null || previewingId !== null;

  const saveVoice = useCallback(
    async (id: string): Promise<boolean> => {
      setSavingId(id);
      try {
        await updatePreferences({ preferred_voice: id });
        setCurrent(id);
        void refresh();
        return true;
      } catch {
        showToast("Guruji couldn't save that voice — please try again.", "error");
        return false;
      } finally {
        setSavingId(null);
      }
    },
    [refresh, showToast]
  );

  const handleSelect = useCallback(
    async (id: string) => {
      if (busy || id === current) return;
      const ok = await saveVoice(id);
      if (ok) showToast("Guruji's voice has been updated!", "success");
    },
    [busy, current, saveVoice, showToast]
  );

  const handlePreview = useCallback(
    async (voice: Voice) => {
      if (busy) return;
      setPreviewingId(voice.id);
      try {
        // /audio/speak always uses the saved preferred_voice, so the voice
        // must be selected first for the preview to actually reflect it.
        if (voice.id !== current) {
          const ok = await saveVoice(voice.id);
          if (!ok) return;
          showToast("Guruji's voice has been updated!", "success");
        }
        const language = student?.preferred_language || "en";
        const blob = await speakText(PREVIEW_LINE, language);
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        await new Promise<void>((resolve) => {
          audio.onended = () => {
            URL.revokeObjectURL(url);
            resolve();
          };
          audio.onerror = () => {
            URL.revokeObjectURL(url);
            resolve();
          };
          audio.play().catch(() => resolve());
        });
      } catch {
        showToast("Guruji's voice preview isn't working right now.", "error");
      } finally {
        setPreviewingId(null);
      }
    },
    [busy, current, saveVoice, showToast, student?.preferred_language]
  );

  if (loading) {
    return (
      <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d" aria-busy="true">
        <h3 className="font-heading font-bold text-xl text-ink-900 mb-2 flex items-center gap-2">
          <span aria-hidden="true">🎙️</span> Choose Guruji&apos;s Voice
        </h3>
        <p className="text-sm text-ink-500">Loading Guruji&apos;s voices…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mb-8">
        <ErrorState message={error} onRetry={load} showLogout={false} />
      </div>
    );
  }

  if (!voices || voices.length === 0) return null;

  const order: string[] = [];
  const groups: Record<string, Voice[]> = {};
  for (const v of voices) {
    const g = v.gender || "other";
    if (!groups[g]) {
      groups[g] = [];
      order.push(g);
    }
    groups[g].push(v);
  }

  return (
    <div className="card-glass p-6 sm:p-8 mb-8 shadow-card3d">
      <h3 className="font-heading font-bold text-xl text-ink-900 mb-2 flex items-center gap-2">
        <span aria-hidden="true">🎙️</span> Choose Guruji&apos;s Voice
      </h3>
      <p className="text-xs text-ink-500 mb-6">
        Pick the voice you&apos;d like Guruji to speak with. Tap the speaker button to hear it
        first.
      </p>

      <div className="flex flex-col gap-6">
        {order.map((gender) => {
          const meta = genderMeta(gender);
          return (
            <div key={gender}>
              <h4 className="text-xs font-bold uppercase tracking-wider text-ink-400 mb-3">
                {meta.heading}
              </h4>
              <div
                className="grid grid-cols-1 sm:grid-cols-2 gap-3"
                role="radiogroup"
                aria-label={meta.heading}
              >
                {groups[gender].map((voice) => {
                  const isCurrent = voice.id === current;
                  const isPreviewing = previewingId === voice.id;
                  return (
                    <div
                      key={voice.id}
                      className={`flex items-stretch gap-2 rounded-2xl border-2 p-1 transition-all ${
                        isCurrent
                          ? "border-saffron-400 bg-saffron-50 shadow-glowSaffron"
                          : "border-ink-100 bg-white/80"
                      }`}
                    >
                      <button
                        type="button"
                        role="radio"
                        aria-checked={isCurrent}
                        aria-label={`${voice.label}${isCurrent ? ", currently selected" : ""}`}
                        onClick={() => handleSelect(voice.id)}
                        disabled={busy}
                        className="flex-1 flex items-center gap-3 px-3 py-3 rounded-xl text-left min-w-0 disabled:cursor-not-allowed disabled:opacity-70 hover:bg-white/60 transition-colors"
                      >
                        <span className="flex-1 min-w-0">
                          <span className="font-heading font-bold text-sm text-ink-900 block truncate">
                            {voice.label}
                          </span>
                          <span
                            className={`inline-block mt-1 text-[10px] uppercase font-bold px-2 py-0.5 rounded-pill ${meta.badgeClass}`}
                          >
                            {voice.gender}
                          </span>
                        </span>
                        {isCurrent && (
                          <span className="flex-shrink-0" aria-hidden="true">
                            <CheckIcon size={18} color="#F2600A" />
                          </span>
                        )}
                      </button>

                      <button
                        type="button"
                        onClick={() => handlePreview(voice)}
                        disabled={busy}
                        aria-label={`Hear a preview of ${voice.label}`}
                        className="w-12 flex-shrink-0 rounded-xl flex items-center justify-center border-2 border-peacock-200 bg-peacock-50 text-peacock-700 hover:bg-peacock-100 active:scale-90 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {isPreviewing ? (
                          <span className="text-sm animate-spinSlow" aria-hidden="true">
                            ⏳
                          </span>
                        ) : (
                          <VolumeIcon size={18} color="currentColor" />
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
