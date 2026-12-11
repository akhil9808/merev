"use client";

import { useState } from "react";
import CoreLayout from "@/components/layout/CoreLayout";
import AdaptiveControlCenter from "@/components/control/AdaptiveControlCenter";

export default function Page() {
  const [view, setView] = useState<"control" | "neural">("control");

  return (
    <div
      style={{
        width: "100vw",
        height: "100vh",
        overflow: "hidden",
        position: "relative",
      }}
    >
      {view === "control" ? (
        <AdaptiveControlCenter onNavigateToNeural={() => setView("neural")} />
      ) : (
        <div className="relative w-full h-full">
          {/* Floating Switcher to return to Control Center */}
          <div className="absolute top-4 right-4 z-50">
            <button
              onClick={() => setView("control")}
              className="px-3.5 py-1.5 rounded-lg bg-black/60 hover:bg-black/80 border border-purple-500/50 text-purple-200 text-xs font-medium backdrop-blur-md shadow-xl flex items-center gap-1.5 transition-all"
            >
              ← MEREV Control Center
            </button>
          </div>
          <CoreLayout />
        </div>
      )}
    </div>
  );
}
