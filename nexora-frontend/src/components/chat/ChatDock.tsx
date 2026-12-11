"use client";

export default function ChatDock() {
  return (
    <div
      className="
      absolute
      left-0
      top-0
      h-full
      w-[420px]
      border-r
      border-white/10
      bg-black/40
      backdrop-blur-xl
      z-20
      p-6
    "
    >
      <div className="text-white text-xl">
        MEREV Assistant
      </div>

      <div className="mt-8 text-white/50">
        Cognitive interaction layer...
      </div>
    </div>
  );
}