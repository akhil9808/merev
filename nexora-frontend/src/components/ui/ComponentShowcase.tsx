"use client";

import React, { useState } from "react";
import {
  Button,
  Input,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
  Badge,
  Modal,
} from "./index";
import {
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Play,
  Layers,
  Search,
  ExternalLink,
} from "lucide-react";

export function ComponentShowcase({ onClose }: { onClose?: () => void }) {
  const [modalOpen, setModalOpen] = useState(false);
  const [loadingBtn, setLoadingBtn] = useState(false);
  const [textInputVal, setTextInputVal] = useState("Local-only sovereign AI");

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8 bg-[#080B12] text-slate-100 min-h-full font-['DM_Sans']">
      {/* Showcase Header */}
      <div className="flex items-center justify-between border-b border-white/5 pb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold font-['Syne'] text-white">
              MEREV UI Design System Showcase
            </h1>
            <Badge variant="teal" dot>
              v1.0 Tokens Verified
            </Badge>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Deterministic token verification for buttons, inputs, cards, badges, and modals.
          </p>
        </div>
        {onClose && (
          <Button variant="secondary" size="sm" onClick={onClose}>
            Back to Application
          </Button>
        )}
      </div>

      {/* 1. BUTTONS SECTION */}
      <Card variant="default" className="space-y-4">
        <CardHeader>
          <CardTitle>
            <Sparkles className="w-4 h-4 text-cyan-400" />
            <span>1. Button Primitives & States</span>
          </CardTitle>
          <CardDescription>
            Variants: Primary, Secondary, Outline, Danger, Ghost across sizes and interactive states.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          {/* Variants Row */}
          <div>
            <p className="text-[11px] font-mono uppercase text-slate-400 mb-2">Variants (Size: md)</p>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" leftIcon={<Sparkles className="w-3.5 h-3.5" />}>
                Primary Action
              </Button>
              <Button variant="secondary" leftIcon={<Layers className="w-3.5 h-3.5" />}>
                Secondary Button
              </Button>
              <Button variant="outline" leftIcon={<CheckCircle2 className="w-3.5 h-3.5" />}>
                Outline Accent
              </Button>
              <Button variant="danger" leftIcon={<AlertTriangle className="w-3.5 h-3.5" />}>
                Danger / Action
              </Button>
              <Button variant="ghost">Ghost Button</Button>
            </div>
          </div>

          {/* Sizes Row */}
          <div>
            <p className="text-[11px] font-mono uppercase text-slate-400 mb-2">Sizes (Small 32px, Medium 40px, Large 44px)</p>
            <div className="flex items-center gap-3">
              <Button variant="primary" size="sm">
                Small (32px)
              </Button>
              <Button variant="primary" size="md">
                Medium (40px)
              </Button>
              <Button variant="primary" size="lg">
                Large Primary (44px)
              </Button>
            </div>
          </div>

          {/* Dynamic Interactive States */}
          <div>
            <p className="text-[11px] font-mono uppercase text-slate-400 mb-2">State Feedback (Loading & Disabled)</p>
            <div className="flex items-center gap-3">
              <Button
                variant="secondary"
                loading={loadingBtn}
                onClick={() => {
                  setLoadingBtn(true);
                  setTimeout(() => setLoadingBtn(false), 2000);
                }}
              >
                {loadingBtn ? "Verifying..." : "Click to Test Loading State"}
              </Button>
              <Button variant="primary" disabled>
                Disabled Primary
              </Button>
              <Button variant="secondary" disabled>
                Disabled Secondary
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 2. INPUTS SECTION */}
      <Card variant="default" className="space-y-4">
        <CardHeader>
          <CardTitle>
            <Search className="w-4 h-4 text-teal-400" />
            <span>2. Input Primitives & Validation States</span>
          </CardTitle>
          <CardDescription>
            Dark obsidian backgrounds, accessible focus rings, and validation feedback.
          </CardDescription>
        </CardHeader>

        <CardContent className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Input
            label="Standard Input"
            placeholder="Type a message or instruction..."
            value={textInputVal}
            onChange={(e) => setTextInputVal(e.target.value)}
          />
          <Input
            variant="search"
            label="Search Variant"
            placeholder="Search memory, tools..."
          />
          <Input
            label="Validation Error State"
            value="invalid:cloud:api"
            error="Cloud routing prohibited: local execution only."
            readOnly
          />
        </CardContent>
      </Card>

      {/* 3. BADGES & STATUS PILLS */}
      <Card variant="default" className="space-y-4">
        <CardHeader>
          <CardTitle>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            <span>3. Badges & Semantic Status Indicators</span>
          </CardTitle>
          <CardDescription>
            Pills for model runtime, offline verification, and operational verdicts.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <Badge variant="teal" dot>
              MEREV OS Active
            </Badge>
            <Badge variant="success" dot>
              100% Offline Verified
            </Badge>
            <Badge variant="warning" dot>
              GPU Device Lost (CPU 16T Active)
            </Badge>
            <Badge variant="danger" dot>
              Cloud Routing Blocked
            </Badge>
            <Badge variant="purple" dot>
              qwen2.5:3b (Ollama)
            </Badge>
            <Badge variant="default">Default Neutral</Badge>
          </div>
        </CardContent>
      </Card>

      {/* 4. CARDS & ELEVATION */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card variant="default">
          <CardHeader>
            <CardTitle>Default Surface</CardTitle>
          </CardHeader>
          <CardDescription>
            Base `#0E1522` panel with subtle `border-white/5` structural border.
          </CardDescription>
          <CardFooter>
            <span className="text-[10px] font-mono text-slate-500">Elevation Layer 2</span>
          </CardFooter>
        </Card>

        <Card variant="elevated">
          <CardHeader>
            <CardTitle className="text-cyan-300">Elevated Card</CardTitle>
          </CardHeader>
          <CardDescription>
            `#121B2B` with diffuse teal box glow for active workflows.
          </CardDescription>
          <CardFooter>
            <Badge variant="teal">Highlighted</Badge>
          </CardFooter>
        </Card>

        <Card variant="interactive" onClick={() => setModalOpen(true)}>
          <CardHeader>
            <CardTitle className="group-hover:text-teal-300 transition-colors">
              Interactive Card
            </CardTitle>
            <ExternalLink className="w-3.5 h-3.5 text-slate-500 group-hover:text-teal-400" />
          </CardHeader>
          <CardDescription>
            Click anywhere to launch the accessible modal primitive dialog.
          </CardDescription>
          <CardFooter>
            <span className="text-xs text-teal-400 font-semibold">Test Modal Dialog →</span>
          </CardFooter>
        </Card>
      </div>

      {/* 5. LIVE MODAL DIALOG */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-cyan-400" />
            <span>Modal Primitive Verification</span>
          </div>
        }
        description="Accessible dialog featuring backdrop blur, Escape key listener, and click-outside dismissal."
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={() => setModalOpen(false)}>
              Confirm & Dismiss
            </Button>
          </>
        }
      >
        <div className="space-y-3 text-xs text-slate-300">
          <p>
            This modal primitive encapsulates container geometry, dark obsidian elevation, and standard action buttons without duplicating inline markup across pages.
          </p>
          <div className="p-3 rounded-xl bg-black/40 border border-white/5 space-y-1">
            <span className="text-[10px] font-mono text-cyan-400 uppercase">Accessibility Checklist</span>
            <ul className="list-disc list-inside text-[11px] text-slate-400 space-y-0.5">
              <li>Press <kbd className="px-1 py-0.5 rounded bg-white/10 text-white font-mono">Esc</kbd> to close</li>
              <li>Click the dark backdrop to dismiss</li>
              <li>Focus trapped within viewport bounds</li>
            </ul>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default ComponentShowcase;
