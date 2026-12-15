# Tour of Egypt (C-AI 311 Project 07) — Team 13 Starter Skeleton

This starter package contains the **full runnable web app** (FastAPI backend + React 19 / Leaflet frontend + Egypt 27-governorate dataset + test suite) with **Track 2 (`2-Opt Hill Climbing` + shared solver engine + full React/Leaflet Web Interface — Nader Fayed)** already implemented so you can run the project immediately, see it working live on the Egypt map, and plug in your own algorithm track!

---

## Quick Start (Run Immediately)

1. Double-click **`run-project.bat`** (Windows) — it creates `backend/.venv`, installs dependencies, and launches both the FastAPI server (`http://127.0.0.1:8000`) and React app (`http://127.0.0.1:5173`).
2. Watch **`docs/showcase/Tour_of_Egypt_Showcase.mp4`** (with toggleable English captions or `Tour_of_Egypt_Showcase.srt`) for the complete 18-minute walkthrough of every algorithm, mathematical proof, ablation, and live web-app feature before coding your track!
3. In the browser, click **Generate Tours & Solve Best** — **2-Opt Hill Climbing (Track 2)** is pre-selected and works out of the box (`3,001.7 km` across all 27 Egyptian governorates!).
4. Open your assigned solver file below, replace the `raise NotImplementedError(...)` with your implementation, save, and immediately test it both in the live UI and with `pytest`!

---

## Team 13 Track Assignments & Files to Implement

| Track | Owner | Solver File(s) & Ownership | Exact `pytest` Verification Command |
| :--- | :--- | :--- | :--- |
| **Track 1** | **Abdullah Safwat** | `backend/app/solvers/genetic_algorithm.py` (`solve_genetic_algorithm`, `generate_ga_tour_batch`) + GA scaling ablation | `pytest tests/test_genetic_algorithm.py` |
| **Track 2** | **Nader Fayed** | `backend/app/solvers/hill_climbing.py` + `base.py` + **Full React/Leaflet Web Interface (`frontend/`)** *(ALREADY COMPLETE)* | `pytest tests/test_track2_hill_climbing.py` |
| **Track 3** | **Mariam Hussien** | `backend/app/solvers/simulated_annealing.py` (`solve_simulated_annealing`) + 10/30-trial benchmarks & statistical tests | `pytest tests/test_local_search.py` |
| **Track 4** | **Abdullah (`@zbeider`)** | `backend/app/solvers/nearest_neighbor.py` (`solve_nearest_neighbor`) + Haversine metric (`distance.py`) & CSV loader (`data_loader.py`) | `pytest tests/test_constructive_solvers.py -k nearest_neighbor tests/test_distance.py tests/test_data_loader.py` |
| **Track 5** | **Seif Ahmed Ahmed** | `backend/app/solvers/brute_force.py` (`solve_brute_force`) + `backend/app/solvers/astar_mst.py` (`solve_astar_mst`) — Complete Exact Search & Optimality Proof | `pytest tests/test_brute_force.py tests/test_curriculum_solvers.py -k astar` |
| **Track 6** | **Jannah Refay** | `backend/app/solvers/local_beam.py` (`solve_local_beam_search`) + `backend/app/solvers/random_sampler.py` (`generate_random_tours`) + FastAPI REST API (`main.py`, `schemas.py`) | `pytest tests/test_constructive_solvers.py -k random tests/test_curriculum_solvers.py -k beam tests/test_api.py` |

---

## Shared Helpers Already Provided in `app/solvers/base.py`

Every solver imports and returns `SolverResult` from `app.solvers.base`:
- `validate_solver_inputs(matrix, start_index) -> int` — checks matrix shape and returns city count `n`.
- `evaluate_tour_km(order, matrix) -> float` — computes closed-loop Haversine distance (`order[-1] -> order[0]` included).
- `two_opt_delta(order, i, j, matrix) -> float` — O(1) distance delta for reversing `order[i:j+1]`.
- `two_opt_polish(order, matrix, ...) -> tuple[list[int], int]` — steepest-descent 2-opt refinement helper.
- `ConvergencePoint(step, distance_km, progress_pct)` and `TourSnapshot(step, distance_km, order, note)` — power the live convergence charts and Map Replay bar!

To run your track tests from `backend/`:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/<your_test_file>.py -v
```
