import React, { ReactNode } from "react";
import { ArrowLeftIcon } from "./Icons";

interface HeaderProps {
  /** "minimal" = centered brand mark only (login screen). "full" = sticky app nav bar. */
  variant?: "minimal" | "full";
  title?: string;
  subtitle?: string;
  onBack?: () => void;
  /** Extra controls rendered on the right of the nav bar (logout, toggles, etc.) */
  rightSlot?: ReactNode;
  /** Optional second row under the main bar (e.g. chat's book/language toolbar) */
  toolbar?: ReactNode;
}

export default function Header({
  variant = "full",
  title,
  subtitle,
  onBack,
  rightSlot,
  toolbar,
}: HeaderProps) {
  if (variant === "minimal") {
    return (
      <div className="text-center mb-8 relative">
        <div className="relative inline-block mb-3">
          <div className="absolute inset-0 bg-gradient-to-r from-saffron-400 to-marigold-400 rounded-full blur-xl opacity-40 animate-softPulse" />
          <div className="relative text-6xl transform hover:scale-110 transition-transform duration-300 select-none" aria-hidden="true">
            🕉️
          </div>
        </div>
        <h1 className="font-heading text-4xl font-extrabold text-gradient-saffron tracking-wide drop-shadow-sm">
          GyanaDev
        </h1>
        {subtitle && (
          <p className="mt-2 text-ink-600 text-sm font-medium max-w-xs mx-auto leading-relaxed">
            {subtitle}
          </p>
        )}
      </div>
    );
  }

  return (
    <header className="sticky top-0 z-40 bg-white/80 backdrop-blur-xl border-b border-white/60 shadow-sm transition-all">
      <div className="flex items-center gap-3 px-4 py-3.5 max-w-5xl mx-auto">
        {onBack && (
          <button
            type="button"
            onClick={onBack}
            aria-label="Go back"
            className="flex items-center justify-center w-10 h-10 flex-shrink-0 rounded-2xl border border-ink-100 bg-cream/90 text-ink-700 hover:bg-saffron-50 hover:border-saffron-300 hover:text-saffron-700 shadow-sm transition-all duration-200 active:scale-95"
          >
            <ArrowLeftIcon size={18} color="currentColor" />
          </button>
        )}
        
        <div className="flex items-center gap-2.5 flex-1 min-w-0">
          <span className="text-2xl flex-shrink-0 select-none animate-floatSlow" aria-hidden="true">
            🕉️
          </span>
          <span className="font-heading font-extrabold text-gradient-saffron text-xl min-w-0 tracking-wide truncate">
            {title || "GyanaDev"}
          </span>
        </div>

        {rightSlot && <div className="flex-shrink-0 flex items-center gap-2">{rightSlot}</div>}
      </div>
      {toolbar && (
        <div className="px-4 pb-3 max-w-5xl mx-auto border-t border-ink-50/60 pt-2">
          {toolbar}
        </div>
      )}
    </header>
  );
}
