"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";

export type View = {
  rot: { current: { x: number; y: number } };
  zoom: { current: number };
};

const SURF_W = 9;
const SURF_D = 6;
const HEIGHT = 2.2;
const FIT_RADIUS = 5.2; // world-space radius the camera must keep in frame

const gridX = (k: number, nPos: number) => (k / Math.max(1, nPos - 1) - 0.5) * SURF_W;
const gridZ = (i: number, nSeq: number) => (i / Math.max(1, nSeq - 1) - 0.5) * SURF_D;
const heightOf = (p: number) => Math.sqrt(Math.max(0, p)) * HEIGHT;

function buildGeometry(nSeq: number, nPos: number): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  const positions = new Float32Array(nSeq * nPos * 3);
  const colors = new Float32Array(nSeq * nPos * 3);
  for (let i = 0; i < nSeq; i++) {
    for (let k = 0; k < nPos; k++) {
      const v = (i * nPos + k) * 3;
      positions[v] = gridX(k, nPos);
      positions[v + 2] = gridZ(i, nSeq);
    }
  }
  const index: number[] = [];
  for (let i = 0; i < nSeq - 1; i++) {
    for (let k = 0; k < nPos - 1; k++) {
      const a = i * nPos + k;
      const b = a + 1;
      const c = a + nPos;
      const d = c + 1;
      index.push(a, c, b, b, c, d);
    }
  }
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geometry.setIndex(index);
  return geometry;
}

const LOW = new THREE.Color("#1e3a8a");
const HIGH = new THREE.Color("#f97316");
const tmp = new THREE.Color();

function Landscape({
  field,
  starts,
  truthStarts,
  nSeq,
  nPos,
  markerColor,
}: {
  field: Float32Array;
  starts: number[];
  truthStarts: number[];
  nSeq: number;
  nPos: number;
  markerColor: string;
}) {
  const geometry = useMemo(() => buildGeometry(nSeq, nPos), [nSeq, nPos]);
  useEffect(() => () => geometry.dispose(), [geometry]);

  useEffect(() => {
    if (field.length !== nSeq * nPos) return;
    const pos = geometry.getAttribute("position") as THREE.BufferAttribute;
    const col = geometry.getAttribute("color") as THREE.BufferAttribute;
    for (let n = 0; n < field.length; n++) {
      const h = heightOf(field[n]);
      pos.setY(n, h);
      tmp.copy(LOW).lerp(HIGH, Math.min(1, h / HEIGHT));
      col.setXYZ(n, tmp.r, tmp.g, tmp.b);
    }
    pos.needsUpdate = true;
    col.needsUpdate = true;
    geometry.computeVertexNormals();
    geometry.computeBoundingSphere();
  }, [field, geometry, nSeq, nPos]);

  const ready = field.length === nSeq * nPos;
  // markers scale down a little when there are many rows so they don't smother the surface
  const s = Math.max(0.55, Math.min(1, 20 / Math.max(1, nSeq)));
  return (
    <group>
      <mesh geometry={geometry}>
        <meshStandardMaterial vertexColors side={THREE.DoubleSide} roughness={0.7} metalness={0.05} />
      </mesh>
      {ready &&
        starts.map((start, i) => {
          const h = heightOf(field[i * nPos + start]);
          return (
            <mesh key={`s${i}`} position={[gridX(start, nPos), h + 0.18, gridZ(i, nSeq)]}>
              <sphereGeometry args={[0.11 * s, 10, 10]} />
              <meshBasicMaterial color={markerColor} />
            </mesh>
          );
        })}
      {ready &&
        truthStarts.map((start, i) => {
          const h = heightOf(field[i * nPos + start]);
          return (
            <mesh
              key={`t${i}`}
              position={[gridX(start, nPos), h + 0.04, gridZ(i, nSeq)]}
              rotation={[Math.PI / 2, 0, 0]}
            >
              <torusGeometry args={[0.16 * s, 0.03 * s, 6, 16]} />
              <meshBasicMaterial color="#ef4444" />
            </mesh>
          );
        })}
    </group>
  );
}

/** Keeps the whole surface in frame whatever the panel's size / aspect ratio is. */
function Rig({ view }: { view: View }) {
  const { camera, size } = useThree();
  useFrame(() => {
    const cam = camera as THREE.PerspectiveCamera;
    const aspect = size.width / Math.max(1, size.height);
    const vHalf = THREE.MathUtils.degToRad(cam.fov) / 2;
    const hHalf = Math.atan(Math.tan(vHalf) * aspect);
    const d = (FIT_RADIUS / Math.tan(Math.min(vHalf, hHalf))) * view.zoom.current;
    cam.position.set(0, d * 0.45, d * 0.89);
    cam.lookAt(0, 0.5, 0);
  });
  return null;
}

function World(props: React.ComponentProps<typeof Landscape> & { view: View }) {
  const { view, ...landscape } = props;
  const group = useRef<THREE.Group>(null);
  useFrame(() => {
    if (!group.current) return;
    group.current.rotation.y += (view.rot.current.y - group.current.rotation.y) * 0.15;
    group.current.rotation.x += (view.rot.current.x - group.current.rotation.x) * 0.15;
  });
  return (
    <group ref={group}>
      <Landscape {...landscape} />
    </group>
  );
}

export default function MotifScene({
  field,
  starts,
  truthStarts,
  nSeq,
  nPos,
  markerColor = "#facc15",
  view,
}: {
  field: Float32Array;
  starts: number[];
  truthStarts: number[];
  nSeq: number;
  nPos: number;
  markerColor?: string;
  view: View;
}) {
  const el = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);

  // wheel-to-zoom needs a non-passive native listener so the page doesn't scroll underneath
  useEffect(() => {
    const node = el.current;
    if (!node) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      view.zoom.current = Math.max(0.35, Math.min(1.8, view.zoom.current * Math.exp(e.deltaY * 0.001)));
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [view]);

  return (
    <div
      ref={el}
      className="scene"
      onPointerDown={(e) => {
        if (e.button !== 0) return; // left button only (right-click menu used to leave drag stuck on)
        dragging.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerUp={() => (dragging.current = false)}
      onPointerCancel={() => (dragging.current = false)}
      onLostPointerCapture={() => (dragging.current = false)}
      onPointerLeave={() => (dragging.current = false)}
      onContextMenu={() => (dragging.current = false)}
      onPointerMove={(e) => {
        // safety net: if the button isn't held anymore, never rotate
        if (!(e.buttons & 1)) {
          dragging.current = false;
          return;
        }
        if (!dragging.current) return;
        view.rot.current.y += e.movementX * 0.006;
        view.rot.current.x = Math.max(0.05, Math.min(1.4, view.rot.current.x + e.movementY * 0.006));
      }}
    >
      <Canvas camera={{ position: [0, 6, 12], fov: 40 }}>
        <color attach="background" args={["#0d1428"]} />
        <ambientLight intensity={0.8} />
        <directionalLight position={[5, 10, 6]} intensity={1.6} />
        <Rig view={view} />
        <World
          view={view}
          field={field}
          starts={starts}
          truthStarts={truthStarts}
          nSeq={nSeq}
          nPos={nPos}
          markerColor={markerColor}
        />
      </Canvas>
    </div>
  );
}
