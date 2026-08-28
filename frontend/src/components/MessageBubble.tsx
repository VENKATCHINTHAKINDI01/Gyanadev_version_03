import React, { memo, useState } from "react";
import { motion } from "framer-motion";
import SoundwaveVisualizer from "./SoundwaveVisualizer";

export interface ChatMessage {
  id: string;
  role: "user" | "guru";
  text: string;
  sources?: string[];
  pronunciationNote?: string | null;
  isStreaming?: boolean;
  language?: string;
}

interface MessageBubbleProps {
  message: ChatMessage;
  speaking: boolean;
  onSpeak: (message: ChatMessage) => void;
}

function MessageBubbleImpl({ message, speaking, onSpeak }: MessageBubbleProps) {
  const isUser = message.role === "user";
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (!message.text) return;
    navigator.clipboard.writeText(message.text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Helper to parse Sanskrit verse citations like [BG.2.47] or [RAM.1.4]
  const renderFormattedText = (text: string) => {
    const citationRegex = /(\[[A-Z0-9_]+\.[0-9]+(?:\.[0-9]+)?\])/g;
    const parts = text.split(citationRegex);

    return parts.map((part, index) => {
      if (citationRegex.test(part)) {
        return (
          <span
            key={index}
            className="inline-flex items-center gap-1 mx-1 px-2.5 py-0.5 rounded-pill bg-marigold-100/80 border border-marigold-300 text-marigold-900 font-semibold text-xs shadow-xs"
          >
            <span aria-hidden="true">📜</span> {part.replace(/[[\]]/g, "")}
          </span>
        );
      }
      return part;
    });
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
      className={`flex gap-3 mb-6 ${isUser ? "flex-row-reverse" : "flex-row"}`}
    >
      {/* 3D Avatar Avatar Ring */}
      <div className="flex flex-col items-center flex-shrink-0">
        <div
          aria-hidden="true"
          className={`w-11 h-11 rounded-2xl flex items-center justify-center text-xl shadow-soft transition-transform duration-300 hover:scale-105 ${
            isUser
              ? "bg-gradient-to-br from-saffron-500 to-saffron-600 text-white shadow-glowSaffron"
              : "bg-white/90 border-2 border-peacock-200 text-peacock-700 shadow-glowPeacock"
          }`}
        >
          {isUser ? "🧑" : "🕉️"}
        </div>
      </div>

      {/* Message Content Container */}
      <div className={`max-w-[85%] sm:max-w-[78%] flex flex-col gap-2 ${isUser ? "items-end" : "items-start"}`}>
        <div
          className={`px-5 py-4 text-[15px] leading-relaxed shadow-soft relative overflow-hidden transition-all duration-200 ${
            isUser
              ? "bg-gradient-to-r from-saffron-500 to-saffron-600 text-white font-medium rounded-[24px_6px_24px_24px] shadow-glowSaffron"
              : "bg-white/90 backdrop-blur-md border border-white/80 rounded-[6px_24px_24px_24px] text-ink-900 shadow-glass"
          }`}
        >
          {message.isStreaming && !message.text ? (
            <div className="flex items-center gap-2 py-1.5 px-2" role="status" aria-label="Guruji is typing">
              <span className="text-xs font-semibold text-peacock-600 mr-1">Guruji is thinking</span>
              {[0, 1, 2].map((i) => (
                <span
                  key={i}
                  className="w-2.5 h-2.5 rounded-full bg-gradient-to-r from-saffron-400 to-peacock-400 animate-bounceDot shadow-xs"
                  style={{ animationDelay: `${i * 0.15}s` }}
                />
              ))}
            </div>
          ) : (
            <div className="whitespace-pre-wrap font-normal">
              {renderFormattedText(message.text)}
            </div>
          )}
        </div>

        {/* Action Toolbar for Guruji message */}
        {message.role === "guru" && !message.isStreaming && message.text && (
          <div className="flex items-center gap-2 ml-1 flex-wrap">
            <button
              type="button"
              onClick={() => onSpeak(message)}
              aria-label={
                speaking ? "Stop listening to Guruji's answer" : "Listen to Guruji's answer"
              }
              className={`flex items-center gap-2 text-xs font-semibold px-3.5 py-1.5 rounded-pill border shadow-xs transition-all duration-200 active:scale-95 ${
                speaking
                  ? "bg-saffron-50 border-saffron-300 text-saffron-700 shadow-glowSaffron"
                  : "bg-white/90 border-ink-100 text-ink-700 hover:border-saffron-300 hover:text-saffron-700 hover:bg-saffron-50/50"
              }`}
            >
              {speaking ? (
                <>
                  <SoundwaveVisualizer active={true} barCount={4} size="sm" color="#F2600A" />
                  <span>Stop</span>
                </>
              ) : (
                <>
                  <span aria-hidden="true">🔊</span>
                  <span>Listen</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleCopy}
              aria-label="Copy answer to clipboard"
              className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-pill border border-ink-100 bg-white/90 text-ink-600 hover:text-ink-900 hover:border-ink-200 shadow-xs transition-all active:scale-95"
            >
              <span aria-hidden="true">{copied ? "✓" : "📋"}</span>
              <span>{copied ? "Copied!" : "Copy"}</span>
            </button>
          </div>
        )}

        {/* Sanskrit Pronunciation Correction Alert */}
        {message.pronunciationNote && (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="text-sm px-4 py-3 bg-gradient-to-r from-leaf-50 to-cream-50 border border-leaf-200 rounded-2xl text-leaf-800 shadow-xs flex items-center gap-2.5 max-w-sm"
          >
            <span className="text-lg flex-shrink-0" aria-hidden="true">✨</span>
            <div className="flex-1">
              <span className="font-semibold text-xs uppercase tracking-wider block text-leaf-700">Pronunciation Guide</span>
              <span className="text-[13px]">{message.pronunciationNote}</span>
            </div>
          </motion.div>
        )}
      </div>
    </motion.div>
  );
}

function areEqual(prev: MessageBubbleProps, next: MessageBubbleProps) {
  return prev.message === next.message && prev.speaking === next.speaking;
}

export const MessageBubble = memo(MessageBubbleImpl, areEqual);
export default MessageBubble;
