"use client";

import React from "react";

export type BadgeVariant =
  | "default"
  | "teal"
  | "success"
  | "warning"
  | "danger"
  | "purple";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  size?: "sm" | "md";
  dot?: boolean;
}

const variantStyles: Record<BadgeVariant, { container: string; dot: string }> = {
  default: {
    container: "bg-white/5 border-white/10 text-slate-300",
    dot: "bg-slate-400",
  },
  teal: {
    container: "bg-teal-950/60 border-teal-500/30 text-teal-300",
    dot: "bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.8)]",
  },
  success: {
    container: "bg-emerald-950/60 border-emerald-500/30 text-emerald-300",
    dot: "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]",
  },
  warning: {
    container: "bg-amber-950/60 border-amber-500/30 text-amber-300",
    dot: "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.8)]",
  },
  danger: {
    container: "bg-rose-950/60 border-rose-500/30 text-rose-300",
    dot: "bg-rose-400 shadow-[0_0_8px_rgba(244,63,94,0.8)]",
  },
  purple: {
    container: "bg-purple-950/60 border-purple-500/30 text-purple-300",
    dot: "bg-purple-400 shadow-[0_0_8px_rgba(168,85,247,0.8)]",
  },
};

export function Badge({
  variant = "default",
  size = "sm",
  dot = false,
  className = "",
  children,
  ...props
}: BadgeProps) {
  const cfg = variantStyles[variant];
  const sizeClass =
    size === "sm"
      ? "text-[10px] px-2 py-0.5 font-mono"
      : "text-xs px-2.5 py-1 font-sans";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border ${cfg.container} ${sizeClass} font-medium select-none ${className}`}
      {...props}
    >
      {dot && <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot} shrink-0`} />}
      <span>{children}</span>
    </span>
  );
}

export default Badge;
