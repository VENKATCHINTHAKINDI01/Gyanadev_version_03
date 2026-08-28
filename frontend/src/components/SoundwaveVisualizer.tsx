import React from "react";
import { motion } from "framer-motion";

interface SoundwaveVisualizerProps {
  active: boolean;
  barCount?: number;
  color?: string;
  size?: "sm" | "md" | "lg";
}

export const SoundwaveVisualizer: React.FC<SoundwaveVisualizerProps> = ({
  active,
  barCount = 5,
  color = "#FF7A1A",
  size = "md",
}) => {
  const heights = {
    sm: "h-4",
    md: "h-6",
    lg: "h-9",
  }[size];

  const barWidths = {
    sm: "w-0.5",
    md: "w-1",
    lg: "w-1.5",
  }[size];

  return (
    <div className={`flex items-center gap-1 ${heights} justify-center`} aria-hidden="true">
      {Array.from({ length: barCount }).map((_, i) => (
        <motion.span
          key={i}
          className={`${barWidths} rounded-full`}
          style={{ backgroundColor: color }}
          animate={
            active
              ? {
                  height: ["20%", "100%", "40%", "85%", "25%"],
                  opacity: [0.7, 1, 0.8, 1, 0.7],
                }
              : {
                  height: "25%",
                  opacity: 0.4,
                }
          }
          transition={{
            duration: 0.8 + (i % 3) * 0.2,
            repeat: Infinity,
            repeatType: "reverse",
            ease: "easeInOut",
            delay: i * 0.12,
          }}
        />
      ))}
    </div>
  );
};

export default SoundwaveVisualizer;
