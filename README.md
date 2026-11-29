# DNA Motif Discovery (websocket)

Two terminals, from this folder:

    npm install
    npm run backend      # py backend.py  -> ws://127.0.0.1:8765  (needs numpy)
    npm run dev          # second terminal -> http://localhost:3000

The backend streams standard Gibbs, tempered Gibbs and the frequent k-mer baseline on the same
synthetic data.

## Layout

Three 3D landscapes plus a comparison panel, in a 2x2 grid next to a controls column (nothing
overlaps the 3D views):

- **Standard Gibbs (T = 1)**, **Tempered Gibbs**, **Frequent k-mer (baseline)**: each surface shows,
  per sequence (rows) and position (columns), the sampling probability (k-mer: similarity to the top
  k-mer). Yellow = the method's current motif position, red ring = planted site.
- **Score history & recovery**: total log-odds per sweep for both samplers with the k-mer score as a
  dashed line, plus recovery bars for all three methods.

Interaction: drag any 3D view to rotate all three together, scroll to zoom, the expand button on a
panel enlarges it to the full area, the left-arrow button hides the controls, "Reset 3D view" restores
the default angle.

Controls: Run/Pause, Step, Restart (same data, new random start), New data, speed, T0, alpha (live),
mutation rate, sequences, length.
