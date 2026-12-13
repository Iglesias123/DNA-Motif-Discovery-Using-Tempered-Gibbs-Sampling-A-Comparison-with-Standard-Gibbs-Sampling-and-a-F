import sys, json, time
import numpy as np
from motif_lib import *

N, L, W = 20, 100, 8
N_DATASETS = 20
SWEEPS, RESTARTS = 100, 5
T0, ALPHA = 3.0, 0.97


def eval_pred(pred, true, seqs, consensus):
    enc = [encode(s) for s in seqs]
    pc = consensus_of(enc, pred, W)
    return dict(recovery=recovery_rate(pred, true, W), exact=exact_rate(pred, true),
                cons=consensus_similarity(pc, consensus))


def run_one(rate, seed, restarts=RESTARTS, methods=("kmer", "gibbs", "tempered")):
    rng_data = np.random.default_rng(1000 * int(round(rate * 100)) + seed)
    seqs, true, cons = make_synthetic(N, L, W, rate, rng_data)
    out = {}
    for m in methods:
        rng = np.random.default_rng(seed * 7919 + 13)   # same seed stream for each sampler
        pred, dt = run_method(m, seqs, W, rng, n_iter=SWEEPS, T0=T0, alpha=ALPHA, restarts=restarts)
        r = eval_pred(pred, true, seqs, cons); r["time"] = dt
        out[m] = r
    return out


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "main":
        pct = int(sys.argv[2]); rate = pct / 100
        res = [run_one(rate, s) for s in range(N_DATASETS)]
        json.dump(res, open(f"results/main_{pct}.json", "w"))
        print(pct, "done")
    elif mode == "single":
        res = [run_one(0.30, 500 + s, restarts=1, methods=("gibbs", "tempered")) for s in range(30)]
        json.dump(res, open("results/single_start_30.json", "w"))
        print("single done")
    elif mode == "fig1":
        rng = np.random.default_rng(2024)
        seqs, true, cons = make_synthetic(N, L, W, 0.20, rng)
        enc = [encode(s) for s in seqs]
        def trace(T0_, a_, seed):
            r = np.random.default_rng(seed)
            starts = np.array([r.integers(0, L - W + 1) for _ in enc]); sc = []
            for t in range(SWEEPS):
                T = max(1.0, T0_ * a_ ** t)
                for i in r.permutation(N):
                    pwm = pwm_from_counts(count_matrix(enc, starts, W, skip=i))
                    s = window_scores(enc[i], pwm) / T
                    p = np.exp(s - s.max()); p /= p.sum()
                    starts[i] = r.choice(len(p), p=p)
                sc.append(config_score(enc, starts, W))
            return sc
        std = [trace(1.0, 1.0, s) for s in range(10)]
        tmp = [trace(T0, ALPHA, s) for s in range(10)]
        # distribution for one sequence, using the PWM of a partially converged state (3 standard sweeps)
        r = np.random.default_rng(7)
        starts = np.array([r.integers(0, L - W + 1) for _ in enc])
        for _ in range(3):
            for j in r.permutation(N):
                pw = pwm_from_counts(count_matrix(enc, starts, W, skip=j))
                sj = window_scores(enc[j], pw); pj = np.exp(sj - sj.max()); pj /= pj.sum()
                starts[j] = r.choice(len(pj), p=pj)
        i = 0
        pwm = pwm_from_counts(count_matrix(enc, starts, W, skip=i))
        s = window_scores(enc[i], pwm)
        dist = {}
        for T in (1.0, 3.0):
            p = np.exp(s / T - (s / T).max()); dist[str(T)] = (p / p.sum()).tolist()
        json.dump(dict(std=std, tmp=tmp, dist=dist, true_pos=int(true[i])), open("results/fig1.json", "w"))
        print("fig1 done")