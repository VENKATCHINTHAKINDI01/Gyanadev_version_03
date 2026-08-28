import React, { useRef, useState } from "react";
import { motion, useMotionValue, useSpring, useTransform, useReducedMotion } from "framer-motion";

interface Card3DProps {
  children: React.ReactNode;
  className?: string;
  depth?: number;
  glowColor?: string;
  onClick?: () => void;
  role?: string;
  tabIndex?: number;
}

export const Card3D: React.FC<Card3DProps> = ({
  children,
  className = "",
  depth = 12,
  glowColor = "rgba(255, 122, 26, 0.2)",
  onClick,
  role,
  tabIndex,
}) => {
  const cardRef = useRef<HTMLDivElement>(null);
  const [isHovered, setIsHovered] = useState(false);
  const prefersReduced = useReducedMotion();

  const x = useMotionValue(0);
  const y = useMotionValue(0);

  const springConfig = { damping: 20, stiffness: 180 };
  const rotateX = useSpring(useTransform(y, [-0.5, 0.5], [depth, -depth]), springConfig);
  const rotateY = useSpring(useTransform(x, [-0.5, 0.5], [-depth, depth]), springConfig);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (prefersReduced || !cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    const width = rect.width;
    const height = rect.height;
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    const xPct = mouseX / width - 0.5;
    const yPct = mouseY / height - 0.5;

    x.set(xPct);
    y.set(yPct);
  };

  const handleMouseLeave = () => {
    setIsHovered(false);
    x.set(0);
    y.set(0);
  };

  return (
    <motion.div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={handleMouseLeave}
      onClick={onClick}
      role={role}
      tabIndex={tabIndex}
      style={{
        perspective: 1000,
        transformStyle: "preserve-3d",
        rotateX: prefersReduced ? 0 : rotateX,
        rotateY: prefersReduced ? 0 : rotateY,
      }}
      className={`relative cursor-pointer transition-shadow duration-300 ${className}`}
    >
      <div
        className="w-full h-full rounded-2xl relative overflow-hidden"
        style={{
          transform: isHovered && !prefersReduced ? "translateZ(10px)" : "translateZ(0px)",
          transition: "transform 0.2s ease-out",
        }}
      >
        {/* Dynamic ambient glow sheen */}
        {isHovered && !prefersReduced && (
          <div
            className="absolute inset-0 pointer-events-none z-10 transition-opacity duration-300 rounded-2xl"
            style={{
              background: `radial-gradient(circle at center, ${glowColor} 0%, transparent 70%)`,
            }}
          />
        )}
        {children}
      </div>
    </motion.div>
  );
};

export default Card3D;
