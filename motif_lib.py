"""Core library: synthetic data, k-mer baseline, standard + tempered Gibbs sampling,
metrics. Pure numpy (no Biopython needed)."""
import time
from collections import Counter
import numpy as np

BASES = "ACGT"
B2I = {b: i for i, b in enumerate(BASES)}
COMP = str.maketrans("ACGT", "TGCA")


def encode(seq):
    return np.fromiter((B2I[c] for c in seq), dtype=np.int8, count=len(seq))


def revcomp(seq):
    return seq.translate(COMP)[::-1]


# ------------------------------------------------------------------ data
def make_synthetic(n_seq, length, width, mut_rate, rng):
    """Uniform random background; one planted motif copy per sequence, each
    motif position mutated independently with probability `mut_rate`."""
    consensus = "".join(rng.choice(list(BASES), size=width))
    seqs, pos = [], []
    for _ in range(n_seq):
        s = list(rng.choice(list(BASES), size=length))
        p = int(rng.integers(0, length - width + 1))
        for j, b in enumerate(consensus):
            if rng.random() < mut_rate:
                b = rng.choice([x for x in BASES if x != b])
            s[p + j] = b
        seqs.append("".join(s))
        pos.append(p)
    return seqs, np.array(pos), consensus


# ------------------------------------------------------------------ PWM / scoring
def count_matrix(enc, starts, width, skip=None):
    cnt = np.zeros((width, 4))
    for i, (e, p) in enumerate(zip(enc, starts)):
        if i == skip:
            continue
        cnt[np.arange(width), e[p:p + width]] += 1
    return cnt


def pwm_from_counts(cnt, eps=0.5):
    c = cnt + eps
    return c / c.sum(axis=1, keepdims=True)


def window_scores(e, pwm, bg=0.25):
    """Log-odds S_k for every window start k of encoded sequence e."""
    W = pwm.shape[0]
    n = len(e) - W + 1
    lo = np.log(pwm / bg)
    s = np.zeros(n)
    for j in range(W):
        s += lo[j, e[j:j + n]]
    return s


def config_score(enc, starts, width, eps=0.5):
    """Total log-odds of a configuration under its own PWM (used to pick best state)."""
    pwm = pwm_from_counts(count_matrix(enc, starts, width), eps)
    lo = np.log(pwm / 0.25)
    return sum(lo[np.arange(width), e[p:p + width]].sum() for e, p in zip(enc, starts))


def consensus_of(enc, starts, width):
    cnt = count_matrix(enc, starts, width)
    return "".join(BASES[i] for i in cnt.argmax(axis=1))


# ------------------------------------------------------------------ algorithms
def gibbs(seqs, width, n_iter=100, T0=1.0, alpha=1.0, eps=0.5, rng=None):
    """Gibbs motif sampler. T0=1, alpha=1 -> standard Gibbs (Lawrence 1993).
    T_t = max(1, T0*alpha**t) -> tempered Gibbs. One iteration = one sweep over
    all sequences. Returns best configuration seen (by total log-odds)."""
    rng = rng or np.random.default_rng()
    enc = [encode(s) for s in seqs]
    n = len(enc)
    starts = np.array([rng.integers(0, len(e) - width + 1) for e in enc])
    best, best_sc = starts.copy(), config_score(enc, starts, width, eps)
    for t in range(n_iter):
        T = max(1.0, T0 * alpha ** t)
        for i in rng.permutation(n):
            pwm = pwm_from_counts(count_matrix(enc, starts, width, skip=i), eps)
            s = window_scores(enc[i], pwm) / T
            p = np.exp(s - s.max())
            p /= p.sum()
            starts[i] = rng.choice(len(p), p=p)
        sc = config_score(enc, starts, width, eps)
        if sc > best_sc:
            best_sc, best = sc, starts.copy()
    return best, best_sc


def frequent_kmer(seqs, width):
    """Baseline: most frequent k-mer (each sequence counted once per k-mer).
    Motif position in each sequence = window with the fewest mismatches to it."""
    cnt = Counter()
    for s in seqs:
        cnt.update({s[k:k + width] for k in range(len(s) - width + 1)})
    top = min(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    tv = encode(top)
    starts = []
    for s in seqs:
        e = encode(s)
        mm = np.array([(e[k:k + width] != tv).sum() for k in range(len(e) - width + 1)])
        starts.append(int(mm.argmin()))
    return np.array(starts), top


def kmer_similarity_field(enc, kmer, width, beta=2.0):
    """Per-sequence, per-position similarity to the top k-mer, shaped like the Gibbs
    sampling field (each row sums to 1) so it can be drawn as the same kind of surface.
    weight(k) ~ exp(-beta * mismatches(window_k, kmer)); a perfect match is the tallest peak."""
    tv = encode(kmer)
    n_pos = len(enc[0]) - width + 1
    field = np.empty((len(enc), n_pos), dtype=np.float32)
    for i, e in enumerate(enc):
        mm = np.zeros(n_pos)
        for j in range(width):
            mm += (e[j:j + n_pos] != tv[j])
        w = np.exp(-beta * (mm - mm.min()))
        field[i] = w / w.sum()
    return field


# ------------------------------------------------------------------ metrics
def recovery_rate(pred, true, width, min_overlap=4):
    """Fraction of sequences where predicted window overlaps true site by >= min_overlap bp."""
    overlap = width - np.abs(np.asarray(pred) - np.asarray(true))
    return float((overlap >= min_overlap).mean())


def exact_rate(pred, true):
    return float((np.asarray(pred) == np.asarray(true)).mean())


def consensus_similarity(c1, c2):
    """1 - Hamming/W (0.25 is chance level)."""
    return 1 - sum(a != b for a, b in zip(c1, c2)) / len(c1)


def pwm_similarity(enc, pred, true, width):
    """Mean per-column Pearson correlation between predicted and true-site PWMs."""
    a = pwm_from_counts(count_matrix(enc, pred, width))
    b = pwm_from_counts(count_matrix(enc, true, width))
    with np.errstate(all="ignore"):
        r = [np.corrcoef(a[j], b[j])[0, 1] for j in range(width)]
    return float(np.nanmean(r))


def gibbs_restarts(seqs, width, n_iter, T0, alpha, restarts, rng):
    """Multiple random initialisations; keep the highest-scoring result (step 6)."""
    best, best_sc = None, -np.inf
    for _ in range(restarts):
        st, sc = gibbs(seqs, width, n_iter, T0, alpha, rng=rng)
        if sc > best_sc:
            best, best_sc = st, sc
    return best, best_sc


def run_method(name, seqs, width, rng, n_iter=150, T0=2.0, alpha=0.95, restarts=10):
    t0 = time.perf_counter()
    if name == "kmer":
        starts, _ = frequent_kmer(seqs, width)
    elif name == "gibbs":
        starts, _ = gibbs_restarts(seqs, width, n_iter, 1.0, 1.0, restarts, rng)
    elif name == "tempered":
        starts, _ = gibbs_restarts(seqs, width, n_iter, T0, alpha, restarts, rng)
    else:
        raise ValueError(name)
    return starts, time.perf_counter() - t0
