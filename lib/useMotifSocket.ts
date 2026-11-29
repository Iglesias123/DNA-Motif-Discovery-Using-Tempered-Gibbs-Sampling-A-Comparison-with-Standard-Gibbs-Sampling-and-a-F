"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Command, MotifState } from "./types";

const URL = "ws://127.0.0.1:8765";

function decodeField(b64: string): Float32Array {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Float32Array(bytes.buffer);
}

type RawSampler = Omit<MotifState["samplers"]["gibbs"], "field"> & { field: string };
type RawState = Omit<MotifState, "samplers" | "kmer"> & {
  type: string;
  samplers: { gibbs: RawSampler; tempered: RawSampler };
  kmer: Omit<MotifState["kmer"], "field"> & { field: string };
};

export function useMotifSocket() {
  const [state, setState] = useState<MotifState | null>(null);
  const [connected, setConnected] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  // The k-mer surface only changes when the dataset changes, so decode it once and reuse the
  // same Float32Array between messages (keeps the 3D mesh from being rebuilt 30x per second).
  const kmerCache = useRef<{ b64: string; field: Float32Array } | null>(null);

  useEffect(() => {
    let closed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const connect = () => {
      const ws = new WebSocket(URL);
      socketRef.current = ws;
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!closed) timer = setTimeout(connect, 1000);
      };
      ws.onmessage = (ev) => {
        const raw = JSON.parse(ev.data as string) as RawState;
        if (raw.type !== "state") return;
        let kmerField: Float32Array;
        if (kmerCache.current && kmerCache.current.b64 === raw.kmer.field) {
          kmerField = kmerCache.current.field;
        } else {
          kmerField = decodeField(raw.kmer.field);
          kmerCache.current = { b64: raw.kmer.field, field: kmerField };
        }
        setState({
          ...raw,
          kmer: { ...raw.kmer, field: kmerField },
          samplers: {
            gibbs: { ...raw.samplers.gibbs, field: decodeField(raw.samplers.gibbs.field) },
            tempered: { ...raw.samplers.tempered, field: decodeField(raw.samplers.tempered.field) },
          },
        });
      };
    };
    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      socketRef.current?.close();
    };
  }, []);

  const send = useCallback((command: Command) => {
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(command));
  }, []);

  return { state, connected, send };
}
