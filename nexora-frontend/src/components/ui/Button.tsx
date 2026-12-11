"use client";

import React, { forwardRef } from "react";
import { RefreshCw } from "lucide-react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "outline";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    "bg-gradient-to-r from-cyan-500 to-teal-400 hover:from-cyan-400 hover:to-teal-300 text-slate-950 font-bold shadow-[0_0_15px_rgba(34,211,238,0.3)] hover:shadow-[0_0_20px_rgba(45,212,191,0.4)] active:scale-[0.98]",
  secondary:
    "bg-[#0E1520] hover:bg-white/10 border border-white/10 hover:border-white/20 text-slate-200 active:scale-[0.99]",
  ghost:
    "hover:bg-white/5 text-slate-400 hover:text-white border border-transparent",
  danger:
    "bg-rose-950/40 hover:bg-rose-900/60 border border-rose-500/40 text-rose-300 shadow-[0_0_12px_rgba(244,63,94,0.15)] active:scale-[0.98]",
  outline:
    "bg-transparent hover:bg-cyan-500/10 border border-cyan-500/40 text-cyan-300 hover:border-cyan-500/60 shadow-[0_0_10px_rgba(34,211,238,0.1)] active:scale-[0.98]",
};

const sizeStyles: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs gap-1.5 rounded-lg",
  md: "h-10 px-4 text-xs font-semibold gap-2 rounded-xl",
  lg: "h-11 px-5 text-sm font-semibold gap-2.5 rounded-xl",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = "secondary",
      size = "md",
      loading = false,
      leftIcon,
      rightIcon,
      className = "",
      disabled,
      children,
      ...props
    },
    ref
  ) => {
    return (
      <button
        ref={ref}
        disabled={disabled || loading}
        className={`inline-flex items-center justify-center transition-all select-none whitespace-nowrap disabled:opacity-45 disabled:cursor-not-allowed disabled:pointer-events-none ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
        {...props}
      >
        {loading ? (
          <RefreshCw className="w-3.5 h-3.5 animate-spin text-current shrink-0" />
        ) : (
          leftIcon && <span className="shrink-0">{leftIcon}</span>
        )}
        <span>{children}</span>
        {!loading && rightIcon && <span className="shrink-0">{rightIcon}</span>}
      </button>
    );
  }
);

Button.displayName = "Button";
export default Button;
