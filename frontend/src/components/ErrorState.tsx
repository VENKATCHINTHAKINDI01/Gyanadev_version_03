import React from "react";
import { logout } from "../utils/api";

interface ErrorStateProps {
  message?: string;
  onRetry?: () => void;
  showLogout?: boolean;
}

export default function ErrorState({
  message = "We couldn't load this right now. It might just be a hiccup in the connection.",
  onRetry,
  showLogout = true,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="card-glass mx-auto max-w-md p-8 text-center flex flex-col items-center gap-4 shadow-card3d border border-white"
    >
      <span className="text-5xl animate-bounceDot" aria-hidden="true">
        🌧️
      </span>
      <h2 className="font-heading text-2xl font-extrabold text-ink-900">Oops, something slipped!</h2>
      <p className="text-ink-600 text-sm max-w-xs">{message}</p>
      
      <div className="flex flex-col sm:flex-row items-center gap-3 w-full justify-center mt-2">
        {onRetry && (
          <button type="button" onClick={onRetry} className="btn-primary w-full sm:w-auto px-6 py-3 text-sm font-heading font-bold shadow-glowSaffron">
            Try again
          </button>
        )}
        {showLogout && (
          <button
            type="button"
            onClick={logout}
            className="btn-secondary w-full sm:w-auto px-5 py-3 text-sm font-heading font-semibold"
          >
            Go to Login
          </button>
        )}
      </div>
    </div>
  );
}
