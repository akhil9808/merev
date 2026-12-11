"use client";

import { Points, PointMaterial } from "@react-three/drei";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";

const BRAIN_RADIUS = 2.4; 

const HAZE_VERT = `
  varying float vAlpha;
  attribute float aSize;
  void main() {
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mvPos;
    gl_PointSize = aSize / -mvPos.z; 
    vAlpha = 1.0;
  }
`;

const HAZE_FRAG = `
  varying float vAlpha;
  uniform vec3 uColor;
  void main() {
    vec2 uv = gl_PointCoord - vec2(0.5);
    float dist = length(uv);
    float alpha = exp(-dist * dist * 15.0) * 0.02; 
    gl_FragColor = vec4(uColor, alpha);
  }
`;

export default function BrainParticles() {
  const groupRef = useRef<THREE.Group>(null);
  const starRef  = useRef<THREE.Points>(null);
  const microSparkRef = useRef<THREE.Points>(null);

  const hazeGeo = useMemo(() => {
    const geo = new THREE.BufferGeometry();
    const p: number[] = [];
    const sizes: number[] = [];
    for (let i = 0; i < 30; i++) {
      const r = (Math.random() * BRAIN_RADIUS) * 0.8; 
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      p.push(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi));
      sizes.push(10 + Math.random() * 20); 
    }
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(p), 3));
    geo.setAttribute("aSize", new THREE.BufferAttribute(new Float32Array(sizes), 1));
    return geo;
  }, []);

  const hazeMat = useMemo(() => new THREE.ShaderMaterial({
    vertexShader: HAZE_VERT, fragmentShader: HAZE_FRAG,
    uniforms: { uColor: { value: new THREE.Color("#1e1b4b") } }, 
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending
  }), []);

  const starPositions = useMemo(() => {
    const p: number[] = [];
    for (let i = 0; i < 150; i++) {
      const r = 18 + Math.random() * 30;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      p.push(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi));
    }
    return new Float32Array(p);
  }, []);

  const sparkPositions = useMemo(() => {
    const p: number[] = [];
    for (let i = 0; i < 200; i++) {
      const r = BRAIN_RADIUS * (0.9 + Math.random() * 0.15); 
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      p.push(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi));
    }
    return new Float32Array(p);
  }, []);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (starRef.current) {
      starRef.current.rotation.y = t * 0.0002;
      starRef.current.rotation.x = Math.sin(t * 0.0001) * 0.05;
    }
    if (groupRef.current) {
      groupRef.current.position.y = Math.sin(t * 0.3) * 0.04; 
    }
    if (microSparkRef.current) {
      const flicker = 0.5 + Math.sin(t * 15.0) * 0.5;
      (microSparkRef.current.material as THREE.PointsMaterial).opacity = 0.1 + flicker * 0.4;
    }
  });

  return (
    <>
      <Points ref={starRef} positions={starPositions} stride={3}>
        <PointMaterial transparent color="#93c5fd" size={0.025} sizeAttenuation depthWrite={false} opacity={0.3} />
      </Points>
      <group ref={groupRef}>
        <points geometry={hazeGeo} material={hazeMat} />
        <Points ref={microSparkRef} positions={sparkPositions} stride={3}>
          <PointMaterial transparent color="#22d3ee" size={0.012} sizeAttenuation depthWrite={false} blending={THREE.AdditiveBlending} />
        </Points>
      </group>
    </>
  );
}