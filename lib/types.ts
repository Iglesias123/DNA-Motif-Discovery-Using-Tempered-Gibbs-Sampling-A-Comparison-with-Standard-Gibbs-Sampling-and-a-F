export type SamplerState = {
  iter: number;
  temperature: number;
  score: number;
  recovery: number;
  consensus: string;
  starts: number[];
  field: Float32Array; // nSeq * nPos sampling probabilities
};

export type KmerState = {
  kmer: string;
  recovery: number;
  consensus: string;
  score: number;      // total log-odds of the k-mer configuration (flat baseline line in the chart)
  starts: number[];   // best-matching window per sequence
  field: Float32Array; // nSeq * nPos similarity to the top k-mer (rows sum to 1)
};

export type MotifState = {
  running: boolean;
  nSeq: number;
  nPos: number;
  width: number;
  maxIter: number;
  params: { T0: number; alpha: number; speed: number; mutRate: number; length: number };
  truth: { starts: number[]; consensus: string };
  kmer: KmerState;
  samplers: { gibbs: SamplerState; tempered: SamplerState };
};

export type Command =
  | { type: "config"; [key: string]: unknown }
  | { type: "step" }
  | { type: "restart" }
  | { type: "reset" };
