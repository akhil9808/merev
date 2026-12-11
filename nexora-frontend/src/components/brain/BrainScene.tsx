"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls, Stars, Html } from "@react-three/drei";
import { EffectComposer, Bloom, ChromaticAberration, Vignette } from "@react-three/postprocessing";
import { BlendFunction } from "postprocessing";
import { Suspense, useRef, useEffect, useMemo } from "react";
import * as THREE from "three";
import React from "react";

import NeuralBrain       from "./NeuralBrain";
import BrainParticles    from "./BrainParticles";
import NeuralConnections from "./NeuralConnections";
import ThoughtPathways   from "./ThoughtPathways"; 

export const UI_LABELS = [
  { id: "prefrontal", label: "PREFRONTAL CORTEX", sub: "Executive Function", color: "#22d3ee", labelPos: [-3.2, 1.8, 0.5], targetPos: [-1.4, 0.7, 0.4] },
  { id: "parietal", label: "PARIETAL LOBE", sub: "Sensory Integration", color: "#a855f7", labelPos: [-3.4, -0.4, 0.2], targetPos: [-1.3, -0.1, -0.5] },
  { id: "temporal", label: "TEMPORAL LOBE", sub: "Language · Memory", color: "#3b82f6", labelPos: [3.2, 1.2, 0.5], targetPos: [1.4, -0.2, 0.7] },
  { id: "occipital", label: "OCCIPITAL LOBE", sub: "Visual Processing", color: "#d946ef", labelPos: [3.4, -0.8, -0.5], targetPos: [1.3, 0.5, -0.9] },
  // FIX: Shifted Cerebellum Y-axis up to -2.05 to cleanly clear the bottom status pill
  { id: "cerebellum", label: "CEREBELLUM", sub: "Motor Coordination", color: "#0ea5e9", labelPos: [0.0, -2.05, 0.2], targetPos: [0.0, -1.4, -0.4] }
];

function CinematicRings() {
  return (
    <group position={[0, 0.15, -2]}>
      <mesh>
        <ringGeometry args={[3.8, 3.81, 128]} />
        <meshBasicMaterial color="#3b82f6" transparent opacity={0.003} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} />
      </mesh>
      <mesh>
        <ringGeometry args={[5.2, 5.21, 128]} />
        <meshBasicMaterial color="#a855f7" transparent opacity={0.002} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} />
      </mesh>
    </group>
  );
}

function SceneLights() {
  return (
    <>
      <ambientLight intensity={0.01} color="#010003" />
      <pointLight position={[0, 0.2, 0.5]} intensity={1.0} color="#8b5cf6" distance={10} decay={2.0} />
    </>
  );
}

function ViewportShifter({ panelOpen }: { panelOpen: boolean }) {
  const { camera, gl } = useThree();
  useEffect(() => {
    const w = gl.domElement.clientWidth;
    const h = gl.domElement.clientHeight;
    if (panelOpen) (camera as THREE.PerspectiveCamera).setViewOffset(w, h, 200, 0, w, h);
    else (camera as THREE.PerspectiveCamera).clearViewOffset();
    camera.updateProjectionMatrix();
  }, [panelOpen, camera, gl]);
  return null;
}

function RegionLine({ item }: { item: any }) {
  const geo = useMemo(() => new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...item.labelPos), new THREE.Vector3(...item.targetPos)]), [item]);
  return (
    // @ts-ignore
    <line geometry={geo}>
      <lineBasicMaterial color={item.color} transparent opacity={0.02} linewidth={1} />
    </line>
  );
}

function RegionLabel({ item }: { item: any }) {
  return (
    <Html position={item.labelPos as [number, number, number]} center style={{ pointerEvents: "none", userSelect: "none", width: "160px" }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
        <div style={{ fontFamily: "'Syne', sans-serif", fontSize: "10px", fontWeight: 700, letterSpacing: "0.2em", color: "rgba(255,255,255,0.85)", textShadow: "0 0 10px rgba(0,0,0,1)", textAlign: "center" }}>{item.label}</div>
        <div style={{ fontFamily: "'DM Sans', sans-serif", fontSize: "8px", color: item.color, opacity: 0.8, textShadow: "0 0 8px rgba(0,0,0,1)", marginTop: "4px", letterSpacing: "0.1em", textTransform: "uppercase" }}>{item.sub}</div>
        <div style={{ width: "3px", height: "3px", borderRadius: "50%", background: item.color, boxShadow: `0 0 10px 1px ${item.color}`, marginTop: "6px" }} />
      </div>
    </Html>
  );
}

export default function BrainScene({ panelOpen }: { panelOpen: boolean }) {
  const orbitRef = useRef<any>(null);
  
  return (
    <Canvas
      style={{ width: "100%", height: "100%", display: "block" }}
      gl={{ antialias: true, alpha: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 0.95 }}
      camera={{ position: [0, 0.1, 9.8], fov: 32, near: 0.1, far: 200 }} 
      dpr={[1, 1.5]}
    >
      <color attach="background" args={["#010003"]} />
      <fog attach="fog" args={["#010003", 8, 20]} />
      
      <SceneLights />
      <Suspense fallback={null}>
        <Stars radius={70} depth={50} count={1200} factor={2} saturation={0.8} fade speed={0.1} />
        <CinematicRings />
        <group>
          <BrainParticles />
          <NeuralConnections />
          <NeuralBrain />
          <ThoughtPathways /> 
          {UI_LABELS.map((r) => (
            <React.Fragment key={r.id}>
              <RegionLine item={r} />
              <RegionLabel item={r} />
            </React.Fragment>
          ))}
        </group>
      </Suspense>
      
      <ViewportShifter panelOpen={panelOpen} />
      <OrbitControls ref={orbitRef} target={[0, 0, 0]} enablePan={false} enableZoom={false} enableRotate={true} minPolarAngle={Math.PI / 3.5} maxPolarAngle={Math.PI / 1.5} />
      
      <EffectComposer>
        {/* BLOOM FIX: 0.8 Threshold. The dark fibrous brain stays sharp and dark. Only the multiplied sparks and nucleus bloom. */}
        <Bloom intensity={1.8} luminanceThreshold={0.8} luminanceSmoothing={0.9} mipmapBlur={true} />
        <ChromaticAberration offset={new THREE.Vector2(0.0003, 0.0003)} blendFunction={BlendFunction.NORMAL} radialModulation={false} modulationOffset={0} />
        <Vignette darkness={0.7} offset={0.2} />
      </EffectComposer>
    </Canvas>
  );
}