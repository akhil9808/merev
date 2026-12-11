"use client";

import * as THREE from "three";
import React, { useEffect, useRef, useState } from "react";
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";

const TARGET_DIAMETER = 3.15;

const BRAIN_VERT = `
  varying vec3 vNormal; 
  varying vec3 vViewDir; 
  varying vec3 vLocalPos;
  void main() {
    vec4 worldPos = modelMatrix * vec4(position, 1.0);
    vec4 viewPos  = viewMatrix * worldPos;
    gl_Position   = projectionMatrix * viewPos;
    vNormal       = normalize(normalMatrix * normal);
    vViewDir      = normalize(-viewPos.xyz);
    vLocalPos     = position;
  }
`;

// ULTIMATE CINEMATIC SHADER: Fibrous energy, cognitive nucleus, and dual-tone gradient
const BRAIN_FRAG = `
  uniform float uTime;
  varying vec3 vNormal; 
  varying vec3 vViewDir; 
  varying vec3 vLocalPos;

  float snoise(vec3 uv) {
    const vec3 s = vec3(1e0, 1e2, 1e3);
    vec3 uv0 = floor(mod(uv, 100.0))*s;
    vec3 uv1 = floor(mod(uv+vec3(1.), 100.0))*s;
    vec3 f = fract(uv); 
    f = f*f*(3.0-2.0*f);
    vec4 v = vec4(uv0.x+uv0.y+uv0.z, uv1.x+uv0.y+uv0.z,
                  uv0.x+uv1.y+uv0.z, uv1.x+uv1.y+uv0.z);
    vec4 r = fract(sin(v*1e-1)*1e3);
    float r0 = mix(mix(r.x, r.y, f.x), mix(r.z, r.w, f.x), f.y);
    r = fract(sin((v + uv1.z - uv0.z)*1e-1)*1e3);
    float r1 = mix(mix(r.x, r.y, f.x), mix(r.z, r.w, f.x), f.y);
    return mix(r0, r1, f.z)*2.-1.;
  }

  void main() {
    float NdotV = max(dot(vNormal, vViewDir), 0.0);
    
    // 1. DUAL-TONE COLOR GRADING (Top: Violet/Magenta, Bottom: Electric Cyan)
    float verticalGradient = smoothstep(-1.2, 1.2, vLocalPos.y);
    vec3 colorBottom = vec3(0.0, 0.6, 1.0); // Deep Cyan
    vec3 colorTop = vec3(0.7, 0.1, 1.0);    // Ultraviolet Magenta
    vec3 basePalette = mix(colorBottom, colorTop, verticalGradient);

    // 2. FIBROUS CORTEX STRUCTURE (Kills the smooth plastic look)
    // Absolute value noise creates sharp, lightning-like ridges instead of soft clouds
    float highFreqNoise = snoise(vLocalPos * 8.0 - vec3(0.0, uTime * 0.1, 0.0));
    float fibers = pow(1.0 - abs(highFreqNoise), 4.0); 
    
    // 3. FRESNEL RIM
    float rim = pow(1.0 - NdotV, 3.0);

    // 4. COGNITIVE NUCLEUS (The Supernova Core)
    // Centered deep inside the brain, pulsing intelligently
    float distToCenter = length(vLocalPos - vec3(0.0, 0.2, 0.0));
    float coreGlow = exp(-distToCenter * 3.5);
    float corePulse = 0.8 + 0.2 * sin(uTime * 3.0);
    vec3 nucleusColor = vec3(1.0, 0.8, 1.0) * coreGlow * corePulse * 4.0; // Multiplied to pierce bloom

    // COMPOSITING
    // Fibers trace the folds (NdotV), Rim lights the edge, Nucleus burns from inside
    vec3 finalColor = (basePalette * fibers * NdotV * 1.5) + (basePalette * rim * 1.2) + nucleusColor;
    
    // NEGATIVE SPACE: If it's not a fiber, rim, or core, it is completely transparent (black)
    float alpha = (fibers * NdotV) + rim + coreGlow;
    
    gl_FragColor = vec4(finalColor, clamp(alpha, 0.0, 1.0));
  }
`;

function createBrainShader() {
  return new THREE.ShaderMaterial({
    vertexShader: BRAIN_VERT, fragmentShader: BRAIN_FRAG,
    uniforms: { uTime: { value: 0 } },
    transparent: true, depthWrite: false, 
    // Additive blending is critical for holographic light layering
    blending: THREE.AdditiveBlending, side: THREE.DoubleSide
  });
}

export default function NeuralBrain() {
  const pivotRef = useRef<THREE.Group>(null);
  const brainMatRef = useRef<THREE.ShaderMaterial | null>(null);
  const [cloneRef] = useState(() => new THREE.Group());
  const { scene: rawScene } = useGLTF("/models/brain.glb");

  useEffect(() => {
    if (!rawScene) return;
    const clone = rawScene.clone(true);
    const brainMat = createBrainShader();
    brainMatRef.current = brainMat;

    clone.traverse((node) => {
      if ((node as THREE.Mesh).isMesh) {
        const mesh = node as THREE.Mesh;
        if (Array.isArray(mesh.material)) mesh.material.forEach(m => m.dispose()); else mesh.material?.dispose();
        mesh.material = brainMat; 
        mesh.castShadow = false; mesh.receiveShadow = false; mesh.frustumCulled = true;
        mesh.geometry.computeVertexNormals(); 
      }
    });

    const box = new THREE.Box3().setFromObject(clone);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z);
    
    const scale = TARGET_DIAMETER / maxDim;
    clone.scale.setScalar(scale);
    clone.position.set(-center.x * scale, -center.y * scale, -center.z * scale);

    while (cloneRef.children.length) cloneRef.remove(cloneRef.children[0]);
    cloneRef.add(clone);
  }, [rawScene, cloneRef]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (pivotRef.current) {
      // Ultra-subtle, majestic breathing float
      pivotRef.current.position.y = Math.sin(t * 0.2) * 0.03; 
    }
    if (brainMatRef.current) brainMatRef.current.uniforms.uTime.value = t;
  });

  return <group ref={pivotRef}><primitive object={cloneRef} /></group>;
}
useGLTF.preload("/models/brain.glb");