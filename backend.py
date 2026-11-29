"""DNA Motif Discovery backend (stdlib websocket server, same style as the wave backend).
Streams two Gibbs samplers (standard T=1 vs tempered) running on the SAME synthetic data.
Run: python3 backend.py   ->  ws://127.0.0.1:8765     (needs only numpy)"""
import asyncio
import base64
import hashlib
import json
import struct
from typing import Any

import numpy as np

import motif_lib as ml

HOST, PORT = "127.0.0.1", 8765
WIDTH = 8
TICK = 1 / 30


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class LiveGibbs:
    """Incremental Gibbs sampler: one sweep() = one pass over all sequences."""

    def __init__(self, enc, init_starts, tempered: bool, seed: int) -> None:
        self.enc, self.tempered = enc, tempered
        self.n = len(enc)
        self.npos = len(enc[0]) - WIDTH + 1
        self.starts = np.array(init_starts, dtype=np.int64)
        self.rng = np.random.default_rng(seed)
        self.t = 0
        self.field = np.full((self.n, self.npos), 1.0 / self.npos, dtype=np.float32)
        self.score = ml.config_score(enc, self.starts, WIDTH)

    def temperature(self, T0: float, alpha: float) -> float:
        return max(1.0, T0 * alpha ** self.t) if self.tempered else 1.0

    def sweep(self, T0: float, alpha: float) -> None:
        T = self.temperature(T0, alpha)
        for i in self.rng.permutation(self.n):
            pwm = ml.pwm_from_counts(ml.count_matrix(self.enc, self.starts, WIDTH, skip=i))
            s = ml.window_scores(self.enc[i], pwm) / T
            p = np.exp(s - s.max())
            p /= p.sum()
            self.starts[i] = self.rng.choice(len(p), p=p)
            self.field[i] = p
        self.t += 1
        self.score = ml.config_score(self.enc, self.starts, WIDTH)


class Simulation:
    def __init__(self) -> None:
        self.running = False
        self.speed = 4.0          # sweeps per second
        self.T0, self.alpha = 3.0, 0.99
        self.mut, self.n_seq, self.length = 0.10, 20, 100
        self.max_iter = 250
        self.seed = 1
        self.budget = 0.0
        self.regenerate()

    def regenerate(self) -> None:
        rng = np.random.default_rng(self.seed)
        seqs, self.true, self.cons = ml.make_synthetic(self.n_seq, self.length, WIDTH, self.mut, rng)
        self.enc = [ml.encode(s) for s in seqs]
        km_starts, km_top = ml.frequent_kmer(seqs, WIDTH)
        self.kmer_starts = km_starts
        self.kmer_top = km_top
        # k-mer baseline is static per dataset: compute its surface + score once and cache
        field = ml.kmer_similarity_field(self.enc, km_top, WIDTH)
        self.kmer_field_b64 = base64.b64encode(field.astype("<f4").tobytes()).decode("ascii")
        self.kmer_score = float(ml.config_score(self.enc, km_starts, WIDTH))
        self.restart()

    def restart(self) -> None:
        """Same data, fresh random starting positions (shared by both samplers)."""
        self.seed += 1
        rng = np.random.default_rng(self.seed * 7919)
        init = [int(rng.integers(0, self.length - WIDTH + 1)) for _ in range(self.n_seq)]
        self.samplers = {
            "gibbs": LiveGibbs(self.enc, init, False, self.seed * 31 + 1),
            "tempered": LiveGibbs(self.enc, init, True, self.seed * 31 + 2),
        }
        self.budget = 0.0

    @property
    def iteration(self) -> int:
        return self.samplers["gibbs"].t

    def sweep(self) -> None:
        for s in self.samplers.values():
            s.sweep(self.T0, self.alpha)

    def advance(self) -> bool:
        if not self.running:
            return False
        self.budget += self.speed * TICK
        did = False
        while self.budget >= 1:
            self.budget -= 1
            if self.iteration >= self.max_iter:
                self.running = False
                return True
            self.sweep()
            did = True
        return did

    def configure(self, d: dict[str, Any]) -> None:
        if "running" in d:
            self.running = bool(d["running"])
        if "speed" in d:
            self.speed = clamp(float(d["speed"]), 0.25, 30)
        if "T0" in d:
            self.T0 = clamp(float(d["T0"]), 1.0, 10.0)
        if "alpha" in d:
            self.alpha = clamp(float(d["alpha"]), 0.80, 0.999)
        if "maxIter" in d:
            self.max_iter = int(clamp(float(d["maxIter"]), 10, 1000))
        changed = False
        if "mutRate" in d and abs(float(d["mutRate"]) - self.mut) > 1e-9:
            self.mut, changed = clamp(float(d["mutRate"]), 0.0, 0.5), True
        if "nSeq" in d and int(d["nSeq"]) != self.n_seq:
            self.n_seq, changed = int(clamp(float(d["nSeq"]), 5, 50)), True
        if "length" in d and int(d["length"]) != self.length:
            self.length, changed = int(clamp(float(d["length"]), 50, 500)), True
        if changed:
            self.regenerate()

    def command(self, d: dict[str, Any]) -> None:
        c = d.get("type")
        if c == "config":
            self.configure(d)
        elif c == "step":
            if self.iteration < self.max_iter:
                self.sweep()
        elif c == "restart":
            self.restart()
        elif c == "reset":          # brand-new dataset
            self.seed += 1
            self.regenerate()

    def snapshot(self) -> str:
        out: dict[str, Any] = {}
        for name, s in self.samplers.items():
            out[name] = {
                "iter": s.t,
                "temperature": s.temperature(self.T0, self.alpha),
                "score": float(s.score),
                "recovery": ml.recovery_rate(s.starts, self.true, WIDTH),
                "consensus": ml.consensus_of(self.enc, s.starts, WIDTH),
                "starts": [int(x) for x in s.starts],
                "field": base64.b64encode(s.field.astype("<f4").tobytes()).decode("ascii"),
            }
        return json.dumps({
            "type": "state", "running": self.running, "nSeq": self.n_seq,
            "nPos": self.length - WIDTH + 1, "width": WIDTH, "maxIter": self.max_iter,
            "params": {"T0": self.T0, "alpha": self.alpha, "speed": self.speed,
                       "mutRate": self.mut, "length": self.length},
            "truth": {"starts": [int(x) for x in self.true], "consensus": self.cons},
            "kmer": {
                "kmer": self.kmer_top,
                "recovery": ml.recovery_rate(self.kmer_starts, self.true, WIDTH),
                "consensus": ml.consensus_of(self.enc, self.kmer_starts, WIDTH),
                "score": self.kmer_score,
                "starts": [int(x) for x in self.kmer_starts],
                "field": self.kmer_field_b64,
            },
            "samplers": out,
        }, separators=(",", ":"))


sim = Simulation()
clients: set[asyncio.StreamWriter] = set()
state_lock = asyncio.Lock()


# ----------------------------------------------------------- minimal websocket protocol
async def read_http_headers(reader: asyncio.StreamReader) -> dict[str, str]:
    request = await reader.readuntil(b"\r\n\r\n")
    headers: dict[str, str] = {}
    for line in request.decode("latin-1").split("\r\n")[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return headers


async def handshake(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    headers = await read_http_headers(reader)
    key = headers.get("sec-websocket-key")
    if not key:
        raise ConnectionError("Missing WebSocket key")
    accept = base64.b64encode(hashlib.sha1(
        (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()).decode("ascii")
    writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode("ascii"))
    await writer.drain()


async def read_frame(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    head = await reader.readexactly(2)
    opcode, masked, length = head[0] & 0x0F, bool(head[1] & 0x80), head[1] & 0x7F
    if length == 126:
        length = struct.unpack(">H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack(">Q", await reader.readexactly(8))[0]
    mask = await reader.readexactly(4) if masked else b""
    payload = await reader.readexactly(length)
    if masked:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return opcode, payload


async def send_raw(writer: asyncio.StreamWriter, opcode: int, payload: bytes) -> None:
    n = len(payload)
    if n < 126:
        header = bytes([0x80 | opcode, n])
    elif n < 65536:
        header = bytes([0x80 | opcode, 126]) + struct.pack(">H", n)
    else:
        header = bytes([0x80 | opcode, 127]) + struct.pack(">Q", n)
    writer.write(header + payload)
    await writer.drain()


async def send_text(writer: asyncio.StreamWriter, message: str) -> None:
    await send_raw(writer, 0x1, message.encode("utf-8"))


async def broadcast() -> None:
    if not clients:
        return
    async with state_lock:
        message = sim.snapshot()
    stale = []
    for c in list(clients):
        try:
            await send_text(c, message)
        except (ConnectionError, OSError):
            stale.append(c)
    for c in stale:
        clients.discard(c)


async def client_connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        await handshake(reader, writer)
        clients.add(writer)
        await broadcast()
        while True:
            opcode, payload = await read_frame(reader)
            if opcode == 0x8:
                break
            if opcode == 0x9:                       # ping -> pong
                await send_raw(writer, 0xA, payload)
            elif opcode == 0x1:
                async with state_lock:
                    sim.command(json.loads(payload.decode("utf-8")))
                await broadcast()
    except (asyncio.IncompleteReadError, ConnectionError, OSError, json.JSONDecodeError, ValueError):
        pass
    finally:
        clients.discard(writer)
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass


async def simulation_loop() -> None:
    while True:
        await asyncio.sleep(TICK)
        async with state_lock:
            changed = sim.advance()
        if changed:
            await broadcast()


async def main() -> None:
    server = await asyncio.start_server(client_connected, HOST, PORT)
    print(f"Motif backend listening on ws://{HOST}:{PORT}")
    async with server:
        await asyncio.gather(server.serve_forever(), simulation_loop())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
