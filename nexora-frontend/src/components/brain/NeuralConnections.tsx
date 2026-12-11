"use client";

import { useRef, useMemo } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

const CORTEX_RADIUS = 1.55; 
const NODE_COUNT    = 180; 
const MAX_CONNECT_DIST = 0.85; 

const LINE_VERT = `
  attribute float aLineT;
  attribute vec3  aColor;
  uniform float uTime;
  uniform float uOffset;
  varying float vAlpha;
  varying vec3  vColor;
  void main() {
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    float pulsePos = mod(uTime * 0.35 + uOffset, 1.0);
    float dist     = abs(aLineT - pulsePos);
    dist = min(dist, 1.0 - dist);
    float pulse    = exp(-dist * dist * 250.0);
    // Extremely faint baseline, highly visible traveling pulse
    vAlpha = 0.02 + pulse * 0.9;
    vColor  = aColor;
  }
`;

const LINE_FRAG = `
  varying float vAlpha;
  varying vec3  vColor;
  void main() {
    gl_FragColor = vec4(vColor, vAlpha);
  }
`;

const NODE_VERT = `
  attribute float aPhase;
  uniform float uTime;
  varying float vAlpha;
  varying vec3 vColor;
  void main() {
    vec4 mvPos   = modelViewMatrix * vec4(position, 1.0);
    gl_Position  = projectionMatrix * mvPos;
    
    // FIX: Razor-sharp point sizes for star-like synapses
    gl_PointSize = 12.0 / -mvPos.z;
    
    // Staccato, aggressive computational twinkling
    float twinkle = 0.1 + pow(sin(uTime * 5.0 + aPhase * 20.0), 4.0) * 0.9; 
    vAlpha = twinkle;
    
    // Dual-tone color matching the brain
    float verticalGradient = smoothstep(-1.2, 1.2, position.y);
    vec3 colorBottom = vec3(0.0, 0.8, 1.0); // Cyan
    vec3 colorTop = vec3(0.9, 0.2, 1.0);    // Magenta
    
    // ULTIMATE BLOOM TRIGGER: Multiplied by 5.0 to pierce the dark void
    vColor = mix(colorBottom, colorTop, verticalGradient) * 5.0; 
  }
`;

const NODE_FRAG = `
  varying float vAlpha;
  varying vec3 vColor;
  void main() {
    vec2  uv   = gl_PointCoord - vec2(0.5);
    float r    = length(uv);
    // Sharp core, rapid falloff
    float spark = exp(-r * r * 100.0);
    gl_FragColor = vec4(vColor, spark * vAlpha);
  }
`;

function sampleSurfacePoint(): THREE.Vector3 {
  const theta = Math.random() * Math.PI * 2;
  const phi   = Math.acos(2 * Math.random() - 1);
  // Strictly constrain to the absolute outer shell
  const r = CORTEX_RADIUS * (0.98 + Math.random() * 0.04); 
  return new THREE.Vector3(
    r * Math.sin(phi) * Math.cos(theta),
    r * Math.cos(phi),
    r * Math.sin(phi) * Math.sin(theta),
  );
}

function buildNeuralTract(start: THREE.Vector3, end: THREE.Vector3): { geo: THREE.BufferGeometry, color: THREE.Color } {
  const mid = new THREE.Vector3().addVectors(start, end).multiplyScalar(0.5);
  
  // ULTIMATE ROUTING FIX: Push the midpoint OUTWARD (1.15 multiplier). 
  // This completely eliminates internal spikes and forces the lines to elegantly hug and wrap around the brain surface.
  mid.normalize().multiplyScalar(CORTEX_RADIUS * 1.15); 

  const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
  const points = curve.getPoints(24); 

  const geo = new THREE.BufferGeometry().setFromPoints(points);
  const aLineT = new Float32Array(points.length);
  const aColor = new Float32Array(points.length * 3);
  
  // Calculate line color based on Y-height to perfectly match the dual-tone brain
  const verticalGradient = THREE.MathUtils.clamp((start.y + 1.2) / 2.4, 0.0, 1.0);
  const colorBottom = new THREE.Color("#00c3ff"); // Cyan
  const colorTop = new THREE.Color("#d946ef");    // Magenta
  const lineColor = colorBottom.clone().lerp(colorTop, verticalGradient);

  points.forEach((p, i) => {
    aLineT[i] = i / (points.length - 1);
    aColor.set([lineColor.r, lineColor.g, lineColor.b], i * 3);
  });
  
  geo.setAttribute("aLineT", new THREE.BufferAttribute(aLineT, 1));
  geo.setAttribute("aColor", new THREE.BufferAttribute(aColor, 3));
  return { geo, color: lineColor };
}

export default function NeuralConnections() {
  const groupRef = useRef<THREE.Group>(null);
  
  const { lineObjects, nodeMesh } = useMemo(() => {
    const nodes: THREE.Vector3[] = [];
    for (let i = 0; i < NODE_COUNT; i++) { nodes.push(sampleSurfacePoint()); }

    const lineObjects: { geo: THREE.BufferGeometry; mat: THREE.ShaderMaterial; offset: number }[] = [];
    
    for (let i = 0; i < nodes.length; i++) {
      let connections = 0;
      for (let j = i + 1; j < nodes.length; j++) {
        if (connections >= 2) break; // Limits branching, keeps lines organized
        const dist = nodes[i].distanceTo(nodes[j]);
        if (dist > MAX_CONNECT_DIST) continue;
        
        const { geo } = buildNeuralTract(nodes[i], nodes[j]);
        const offset = Math.random();
        const mat = new THREE.ShaderMaterial({
          vertexShader: LINE_VERT, fragmentShader: LINE_FRAG,
          uniforms: { uTime: { value: 0 }, uOffset: { value: offset } },
          transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
        });
        lineObjects.push({ geo, mat, offset });
        connections++;
      }
    }

    const nodePositions = new Float32Array(nodes.length * 3);
    const nodePhases    = new Float32Array(nodes.length);
    nodes.forEach((n, i) => {
      nodePositions[i * 3] = n.x; nodePositions[i * 3 + 1] = n.y; nodePositions[i * 3 + 2] = n.z;
      nodePhases[i] = Math.random() * Math.PI * 2;
    });

    const nodeGeo = new THREE.BufferGeometry();
    nodeGeo.setAttribute("position", new THREE.BufferAttribute(nodePositions, 3));
    nodeGeo.setAttribute("aPhase", new THREE.BufferAttribute(nodePhases, 1));
    const nodeMat = new THREE.ShaderMaterial({
      vertexShader: NODE_VERT, fragmentShader: NODE_FRAG, uniforms: { uTime: { value: 0 } },
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const nodeMesh = new THREE.Points(nodeGeo, nodeMat);

    return { lineObjects, nodeMesh };
  }, []);

  const allMats = useMemo(() => lineObjects.map((l) => l.mat).concat(nodeMesh.material as THREE.ShaderMaterial), [lineObjects, nodeMesh]);
  
  useFrame((state) => { 
    const t = state.clock.elapsedTime; 
    if (groupRef.current) {
      groupRef.current.position.y = Math.sin(t * 0.2) * 0.03; 
    }
    for (const mat of allMats) mat.uniforms.uTime.value = t; 
  });

  return (
    <group ref={groupRef}>
      {/* @ts-ignore */}
      {lineObjects.map(({ geo, mat }, i) => <line key={i} geometry={geo} material={mat} />)}
      <primitive object={nodeMesh} />
    </group>
  );
}