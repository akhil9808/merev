"use client";

import React from "react";
import ComponentShowcase from "@/components/ui/ComponentShowcase";
import Link from "next/link";

export default function ShowcasePage() {
  return (
    <div className="w-full min-h-screen bg-[#07090E] p-8 overflow-y-auto">
      <div className="max-w-5xl mx-auto mb-4 flex justify-between items-center">
        <Link
          href="/"
          className="text-xs text-cyan-400 hover:text-cyan-300 font-mono flex items-center gap-1.5 transition-colors"
        >
          ← Return to MEREV Daily Hub
        </Link>
      </div>
      <ComponentShowcase />
    </div>
  );
}
