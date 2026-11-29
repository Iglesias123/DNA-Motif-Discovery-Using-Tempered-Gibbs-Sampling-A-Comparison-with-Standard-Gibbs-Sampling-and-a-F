"use client";

import dynamic from "next/dynamic";
import {
  Maximize2,
  Minimize2,
  Pause,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  RotateCcw,
  ScanEye,
  Shuffle,
  StepForward,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useMotifSocket } from "../lib/useMotifSocket";
import type { Command, MotifState } from "../lib/types";
import type { View } from "../components/MotifScene";

const MotifScene = dynamic(() => import("../components/MotifScene"), { ssr: false });

const BLUE = "#60a5fa";
const ORANGE = "#fb923c";
const GREEN = "#4ade80";

type Point = { iter: number; gibbs: number; tempered: number; T: number };
type PanelId = "gibbs" | "tempered" | "kmer" | "compare";

const DEFAULT_ROT = { x: 0.55, y: -0.25 };

function Slider(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format?: (v: number) => string;
  onCommit: (v: number) => void;
  live?: boolean;
}) {
  const { label, value, min, max, step, format, onCommit, live } = props;
  const [local, setLocal] = useState(value);
  const editing = useRef(false);
  useEffect(() => {
    if (!editing.current) setLocal(value);
  }, [value]);
  return (
    <label className="slider">
      <span>
        {label} <b>{format ? format(local) : local}</b>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={local}
        onPointerDown={() => (editing.current = true)}
        onChange={(e) => {
          const v = Number(e.target.value);
          setLocal(v);
          if (live) onCommit(v);
        }}
        onPointerUp={() => {
          editing.current = false;
          if (!live) onCommit(local);
        }}
      />
    </label>
  );
}

function Panel(props: {
  title: string;
  color: string;
  chips?: { label: string; value: string; mono?: boolean }[];
  expanded: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  const { title, color, chips, expanded, onToggle, children } = props;
  return (
    <section className="panel" style={{ borderColor: `${color}55` }}>
      <header className="panel-head">
        <div className="panel-title">
          <span className="dot" style={{ background: color }} />
          <h2 style={{ color }}>{title}</h2>
          <button className="icon-btn" onClick={onToggle} title={expanded ? "Back to all views" : "Expand this view"}>
            {expanded ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
          </button>
        </div>
        {chips && (
          <div className="chips">
            {chips.map((c) => (
              <span key={c.label} className="chip">
                {c.label} <b className={c.mono ? "mono" : undefined}>{c.value}</b>
              </span>
            ))}
          </div>
        )}
      </header>
      <div className="panel-body">{children}</div>
    </section>
  );
}

function ScoreChart({ history, kmerScore }: { history: Point[]; kmerScore: number }) {
  if (history.length < 2) return <div className="chart-empty">score history appears here once the samplers run</div>;
  const W = 640;
  const H = 260;
  const m = { l: 46, r: 12, t: 12, b: 26 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const all = history.flatMap((p) => [p.gibbs, p.tempered]).concat(kmerScore);
  let lo = Math.min(...all);
  let hi = Math.max(...all);
  const pad = Math.max(1, (hi - lo) * 0.06);
  lo -= pad;
  hi += pad;
  const first = history[0].iter;
  const last = history[history.length - 1].iter;
  const x = (it: number) => m.l + ((it - first) / Math.max(1, last - first)) * iw;
  const y = (v: number) => m.t + ih - ((v - lo) / Math.max(1e-6, hi - lo)) * ih;
  const line = (key: "gibbs" | "tempered") => history.map((p) => `${x(p.iter)},${y(p[key])}`).join(" ");
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => lo + f * (hi - lo));
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="#1f2a44" strokeWidth="1" />
          <text x={m.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#94a3b8">
            {t.toFixed(0)}
          </text>
        </g>
      ))}
      <text x={m.l} y={H - 6} fontSize="11" fill="#94a3b8">sweep {first}</text>
      <text x={W - m.r} y={H - 6} fontSize="11" fill="#94a3b8" textAnchor="end">sweep {last}</text>
      <line x1={m.l} x2={W - m.r} y1={y(kmerScore)} y2={y(kmerScore)} stroke={GREEN} strokeWidth="1.8" strokeDasharray="6 4" />
      <polyline points={line("gibbs")} fill="none" stroke={BLUE} strokeWidth="2" />
      <polyline points={line("tempered")} fill="none" stroke={ORANGE} strokeWidth="2" />
    </svg>
  );
}

function RecoveryBars({ rows }: { rows: { label: string; value: number; color: string }[] }) {
  return (
    <div className="bars">
      {rows.map((r) => (
        <div key={r.label} className="bar-row">
          <span className="bar-label">{r.label}</span>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${Math.round(r.value * 100)}%`, background: r.color }} />
          </div>
          <b className="bar-val">{Math.round(r.value * 100)}%</b>
        </div>
      ))}
    </div>
  );
}

export default function Page() {
  const { state, connected, send } = useMotifSocket();
  const [history, setHistory] = useState<Point[]>([]);
  const [focus, setFocus] = useState<PanelId | null>(null);
  const [sideOpen, setSideOpen] = useState(true);

  // rotation + zoom are shared by the three 3D views so they always show the same angle
  const view = useRef<View>({ rot: { current: { ...DEFAULT_ROT } }, zoom: { current: 1 } }).current;

  useEffect(() => {
    if (!state) return;
    const g = state.samplers.gibbs;
    const t = state.samplers.tempered;
    setHistory((prev) => {
      if (g.iter === 0) return [];
      const last = prev[prev.length - 1];
      if (last && last.iter === g.iter) return prev;
      const base = last && last.iter > g.iter ? [] : prev;
      return [...base, { iter: g.iter, gibbs: g.score, tempered: t.score, T: t.temperature }];
    });
  }, [state]);

  const cfg = (patch: Record<string, unknown>) => send({ type: "config", ...patch } as Command);
  const toggle = (id: PanelId) => setFocus((f) => (f === id ? null : id));
  const resetView = () => {
    view.rot.current = { ...DEFAULT_ROT };
    view.zoom.current = 1;
  };

  if (!state) {
    return (
      <main className="center">
        <p>{connected ? "Waiting for state…" : "Connecting to ws://127.0.0.1:8765 — start the backend with `npm run backend`"}</p>
      </main>
    );
  }

  const p = state.params;
  const g = state.samplers.gibbs;
  const t = state.samplers.tempered;
  const k = state.kmer;
  const common = { nSeq: state.nSeq, nPos: state.nPos, truthStarts: state.truth.starts, view };
  const show = (id: PanelId) => focus === null || focus === id;

  return (
    <main className="app">
      {sideOpen ? (
        <aside className="side">
          <div className="side-head">
            <h1>DNA Motif Discovery</h1>
            <button className="icon-btn" onClick={() => setSideOpen(false)} title="Hide controls for more room">
              <PanelLeftClose size={17} />
            </button>
          </div>
          <div className="buttons">
            <button onClick={() => cfg({ running: !state.running })}>
              {state.running ? <Pause size={16} /> : <Play size={16} />} {state.running ? "Pause" : "Run"}
            </button>
            <button onClick={() => send({ type: "step" })}><StepForward size={16} /> Step</button>
            <button onClick={() => send({ type: "restart" })}><RotateCcw size={16} /> Restart</button>
            <button onClick={() => send({ type: "reset" })}><Shuffle size={16} /> New data</button>
          </div>
          <Slider label="Speed (sweeps/s)" value={p.speed} min={0.5} max={30} step={0.5} live onCommit={(v) => cfg({ speed: v })} />
          <Slider label="T0" value={p.T0} min={1} max={10} step={0.5} live onCommit={(v) => cfg({ T0: v })} />
          <Slider label="α" value={p.alpha} min={0.9} max={0.999} step={0.001} live format={(v) => v.toFixed(3)} onCommit={(v) => cfg({ alpha: v })} />
          <Slider label="Mutation rate" value={p.mutRate} min={0} max={0.4} step={0.05} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => cfg({ mutRate: v })} />
          <Slider label="Sequences" value={state.nSeq} min={5} max={50} step={5} onCommit={(v) => cfg({ nSeq: v })} />
          <Slider label="Length (bp)" value={p.length} min={50} max={500} step={50} onCommit={(v) => cfg({ length: v })} />

          <div className="truth">planted consensus <b className="mono">{state.truth.consensus}</b></div>

          <div className="legend">
            <div><span className="swatch" style={{ background: "#facc15" }} /> method&apos;s current motif position</div>
            <div><span className="swatch ring" /> planted (true) site</div>
            <div><span className="swatch grad" /> surface height = sampling probability (rows = sequences, columns = positions)</div>
          </div>

          <button className="wide" onClick={resetView}><ScanEye size={16} /> Reset 3D view</button>
          <p className="sub">Drag any 3D view to rotate all three together · scroll to zoom · use ⤢ on a panel to enlarge it.</p>
        </aside>
      ) : (
        <button className="side-open icon-btn" onClick={() => setSideOpen(true)} title="Show controls">
          <PanelLeftOpen size={18} />
        </button>
      )}

      <div className={`grid${focus ? " focus" : ""}`}>
        {show("gibbs") && (
          <Panel
            title="Standard Gibbs (T = 1)"
            color={BLUE}
            expanded={focus === "gibbs"}
            onToggle={() => toggle("gibbs")}
            chips={[
              { label: "sweep", value: String(g.iter) },
              { label: "log-odds", value: g.score.toFixed(1) },
              { label: "recovery", value: `${(g.recovery * 100).toFixed(0)}%` },
              { label: "consensus", value: g.consensus, mono: true },
            ]}
          >
            <MotifScene field={g.field} starts={g.starts} {...common} />
          </Panel>
        )}
        {show("tempered") && (
          <Panel
            title="Tempered Gibbs"
            color={ORANGE}
            expanded={focus === "tempered"}
            onToggle={() => toggle("tempered")}
            chips={[
              { label: "sweep", value: String(t.iter) },
              { label: "T", value: t.temperature.toFixed(2) },
              { label: "log-odds", value: t.score.toFixed(1) },
              { label: "recovery", value: `${(t.recovery * 100).toFixed(0)}%` },
              { label: "consensus", value: t.consensus, mono: true },
            ]}
          >
            <MotifScene field={t.field} starts={t.starts} {...common} />
          </Panel>
        )}
        {show("kmer") && (
          <Panel
            title="Frequent k-mer (baseline)"
            color={GREEN}
            expanded={focus === "kmer"}
            onToggle={() => toggle("kmer")}
            chips={[
              { label: "top 8-mer", value: k.kmer, mono: true },
              { label: "log-odds", value: k.score.toFixed(1) },
              { label: "recovery", value: `${(k.recovery * 100).toFixed(0)}%` },
              { label: "consensus", value: k.consensus, mono: true },
            ]}
          >
            <MotifScene field={k.field} starts={k.starts} {...common} />
            <div className="note">surface = similarity to the top k-mer (static, no sampling)</div>
          </Panel>
        )}
        {show("compare") && (
          <Panel
            title="Score history & recovery"
            color="#e2e8f0"
            expanded={focus === "compare"}
            onToggle={() => toggle("compare")}
            chips={[{ label: "planted", value: state.truth.consensus, mono: true }]}
          >
            <div className="compare">
              <div className="chart-wrap">
                <ScoreChart history={history} kmerScore={k.score} />
              </div>
              <div className="chart-legend">
                <span style={{ color: BLUE }}>━ standard</span>
                <span style={{ color: ORANGE }}>━ tempered</span>
                <span style={{ color: GREEN }}>╌ k-mer baseline</span>
                <span className="muted">total log-odds per sweep</span>
              </div>
              <RecoveryBars
                rows={[
                  { label: "Standard", value: g.recovery, color: BLUE },
                  { label: "Tempered", value: t.recovery, color: ORANGE },
                  { label: "k-mer", value: k.recovery, color: GREEN },
                ]}
              />
            </div>
          </Panel>
        )}
      </div>
    </main>
  );
}
