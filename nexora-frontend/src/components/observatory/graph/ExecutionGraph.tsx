"use client";

// ─────────────────────────────────────────────────────────────────────────────
// EXECUTION GRAPH
// React Flow graph showing the cognitive pipeline as a live execution graph
// ─────────────────────────────────────────────────────────────────────────────

import { useMemo } from "react";
import ReactFlow, {
  type Node,
  type Edge,
  Background,
  Controls,
  MiniMap,
  BackgroundVariant,
  MarkerType,
} from "reactflow";
import "reactflow/dist/style.css";
import { useObservatoryStore } from "@/lib/stores/observatoryStore";

const STATUS_COLORS = {
  pending: { bg: "rgba(255,255,255,0.05)", border: "rgba(255,255,255,0.1)", text: "rgba(255,255,255,0.3)" },
  active: { bg: "rgba(245,158,11,0.1)", border: "#F59E0B", text: "#F59E0B" },
  completed: { bg: "rgba(52,211,153,0.1)", border: "#34D399", text: "#34D399" },
  failed: { bg: "rgba(248,113,113,0.1)", border: "#F87171", text: "#F87171" },
};

function buildFlowNodes(
  graphNodes: any[]
): Node[] {
  return graphNodes.map((n, i) => {
    const colors =
  STATUS_COLORS[
    (n.status as keyof typeof STATUS_COLORS) || "pending"
  ] ?? STATUS_COLORS.pending;
    const x = 80 + i * 160;
    const y = 120;

    return {
      id: n.id,
      position: { x, y },
      data: { label: n.label },
      style: {
        background: colors.bg,
        border: `1px solid ${colors.border}`,
        borderRadius: 8,
        padding: "10px 16px",
        fontSize: 11,
        fontFamily: "'DM Mono', monospace",
        color: colors.text,
        boxShadow:
          n.status === "active"
            ? `0 0 16px ${colors.border}40`
            : "none",
        minWidth: 100,
        textAlign: "center" as const,
      },
    };
  });
}

function buildFlowEdges(
  graphEdges: any[]
): Edge[] {
  return graphEdges.map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    animated: true,
    style: { stroke: "rgba(255,255,255,0.12)", strokeWidth: 1.5 },
    markerEnd: {
      type: MarkerType.ArrowClosed,
      color: "rgba(255,255,255,0.2)",
    },
    labelStyle: {
      fontSize: 9,
      fontFamily: "'DM Mono', monospace",
      fill: "rgba(255,255,255,0.3)",
    },
  }));
}

export function ExecutionGraph() {
  const { executionGraph } = useObservatoryStore();

  const nodes = useMemo(
    () => buildFlowNodes(executionGraph.nodes),
    [executionGraph.nodes]
  );

  const edges = useMemo(
    () => buildFlowEdges(executionGraph.edges),
    [executionGraph.edges]
  );

  return (
    <div
      className="w-full h-full"
      style={{
        background: "rgba(0,0,0,0.5)",
        border: "1px solid rgba(255,255,255,0.06)",
        borderRadius: 8,
        overflow: "hidden",
      }}
    >
      {/* Header */}
      <div
        className="flex items-center gap-2 px-3 py-2 border-b"
        style={{ borderColor: "rgba(255,255,255,0.06)" }}
      >
        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.3)",
            letterSpacing: "0.12em",
          }}
        >
          EXECUTION GRAPH
        </span>
        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.15)",
            marginLeft: "auto",
          }}
        >
          {nodes.length} nodes · {edges.length} edges
        </span>
      </div>

      <div style={{ height: "calc(100% - 36px)" }}>
        {nodes.length === 0 ? (
          <div
            className="flex items-center justify-center h-full"
            style={{
              fontSize: 11,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(255,255,255,0.15)",
            }}
          >
            awaiting pipeline execution…
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            fitViewOptions={{ padding: 0.3 }}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={false}
            panOnDrag
            zoomOnScroll
          >
            <Background
              variant={BackgroundVariant.Dots}
              gap={20}
              size={1}
              color="rgba(255,255,255,0.05)"
            />
            <Controls
              style={{
                background: "rgba(0,0,0,0.6)",
                border: "1px solid rgba(255,255,255,0.08)",
                borderRadius: 6,
              }}
            />
            <MiniMap
              style={{
                background: "rgba(0,0,0,0.5)",
                border: "1px solid rgba(255,255,255,0.06)",
                borderRadius: 4,
              }}
              nodeColor={(n) => {
                const status = n.style?.border as string;
                return status ?? "rgba(255,255,255,0.1)";
              }}
            />
          </ReactFlow>
        )}
      </div>
    </div>
  );
}
