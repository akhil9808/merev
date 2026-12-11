"use client";

import React, { forwardRef } from "react";
import { Search } from "lucide-react";

export type InputVariant = "default" | "search";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  variant?: InputVariant;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  error?: string;
  label?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      variant = "default",
      leftIcon,
      rightIcon,
      error,
      label,
      className = "",
      disabled,
      ...props
    },
    ref
  ) => {
    const isSearch = variant === "search";
    const EffectiveIcon = isSearch ? <Search className="w-3.5 h-3.5 text-slate-400" /> : leftIcon;

    return (
      <div className="w-full space-y-1">
        {label && (
          <label className="block text-[11px] font-medium text-slate-300">
            {label}
          </label>
        )}
        <div className="relative flex items-center w-full">
          {EffectiveIcon && (
            <div className="absolute left-3 flex items-center pointer-events-none shrink-0">
              {EffectiveIcon}
            </div>
          )}
          <input
            ref={ref}
            disabled={disabled}
            className={`w-full rounded-xl bg-[#090E17]/80 border text-xs text-slate-100 placeholder-slate-500 transition-all focus:outline-none focus:ring-1 disabled:opacity-45 disabled:cursor-not-allowed ${
              EffectiveIcon ? "pl-9" : "pl-3.5"
            } ${rightIcon ? "pr-9" : "pr-3.5"} ${
              error
                ? "border-rose-500/60 focus:border-rose-500 focus:ring-rose-500/30"
                : "border-white/10 hover:border-white/20 focus:border-teal-500/50 focus:ring-teal-500/30"
            } py-2 ${className}`}
            {...props}
          />
          {rightIcon && (
            <div className="absolute right-3 flex items-center pointer-events-none shrink-0">
              {rightIcon}
            </div>
          )}
        </div>
        {error && <p className="text-[10px] text-rose-400 font-mono mt-0.5">{error}</p>}
      </div>
    );
  }
);

Input.displayName = "Input";
export default Input;
