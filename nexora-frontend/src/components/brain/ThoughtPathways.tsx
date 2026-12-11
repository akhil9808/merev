"use client";

import React, { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { COGNITIVE_REGIONS } from "@/store/useCognitiveZoom";

const PATHWAY_VERT = `
  attribute float aProgress;
  uniform float uTime;
  uniform float uSpeed;
  uniform float uOffset;
  varying float vAlpha;
  
  void main() {
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    float pulseTime = mod(uTime * uSpeed + uOffset, 1.0);
    float dist = abs(aProgress - pulseTime);
    dist = min(dist, 1.0 - dist); 
    
    float head = exp(-dist * 180.0); 
    float tail = exp(-dist * 12.0);  
    vAlpha = 0.05 + (head * 2.5) + (tail * 0.4); 
  }
`;

const PATHWAY_FRAG = `
  uniform vec3 uColor;
  varying float vAlpha;
  void main() {
    gl_FragColor = vec4(uColor, vAlpha);
  }
`;

function Pathway({ start, end, color, offset, speed }: { start: number[]; end: number[]; color: string; offset: number; speed: number }) {
  const matRef = useRef<THREE.ShaderMaterial>(null);
  
  const geometry = useMemo(() => {
    const startVec = new THREE.Vector3(...(start || [0,0,0]));
    const endVec = new THREE.Vector3(...(end || [0,0,0]));
    const midVec = startVec.clone().lerp(endVec, 0.5).normalize().multiplyScalar(1.6); 
    const curve = new THREE.QuadraticBezierCurve3(startVec, midVec, endVec);
    
    const points = curve.getPoints(60);
    const geo = new THREE.BufferGeometry().setFromPoints(points);
    const progress = new Float32Array(points.length);
    points.forEach((_, i) => progress[i] = i / (points.length - 1));
    geo.setAttribute("aProgress", new THREE.BufferAttribute(progress, 1));
    
    return geo;
  }, [start, end]);

  useFrame((state) => {
    if (matRef.current) matRef.current.uniforms.uTime.value = state.clock.elapsedTime;
  });

  return (
    // @ts-ignore
    <line geometry={geometry}>
      <shaderMaterial
        ref={matRef} vertexShader={PATHWAY_VERT} fragmentShader={PATHWAY_FRAG}
        // FIX: Multiplied color by 4.0 to detonate over the bloom threshold
        uniforms={{ uTime: { value: 0 }, uSpeed: { value: speed }, uOffset: { value: offset }, uColor: { value: new THREE.Color(color).multiplyScalar(4.0) } }}
        transparent depthWrite={false} blending={THREE.AdditiveBlending}
      />
    </line>
  );
}

export default function ThoughtPathways() {
  const groupRef = useRef<THREE.Group>(null);

  const paths = useMemo(() => [
    { from: 0, to: 2, offset: 0.1, speed: 0.8 }, 
    { from: 3, to: 1, offset: 0.4, speed: 0.6 }, 
    { from: 1, to: 0, offset: 0.7, speed: 0.9 }, 
    { from: 4, to: 2, offset: 0.9, speed: 0.5 }, 
    { from: 2, to: 0, offset: 0.2, speed: 0.7 }, 
    { from: 0, to: 4, offset: 0.5, speed: 1.1 }, 
  ], []);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (groupRef.current) {
      groupRef.current.position.y = Math.sin(t * 0.4) * 0.05; 
    }
  });

  return (
    <group ref={groupRef}>
      {paths.map((p, i) => {
        const fromRegion = COGNITIVE_REGIONS[p.from];
        const toRegion = COGNITIVE_REGIONS[p.to];
        if (!fromRegion || !toRegion) return null;
        return <Pathway key={i} start={fromRegion.targetPos ?? fromRegion.position} end={toRegion.targetPos ?? toRegion.position} color={fromRegion.color} offset={p.offset} speed={p.speed} />;
      })}
    </group>
  );
}