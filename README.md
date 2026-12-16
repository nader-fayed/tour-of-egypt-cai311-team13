# Tour of Egypt (C-AI 311 Project 07) — Team 13 Starter Repo

Interactive Traveling Salesperson Problem (TSP) route planner & AI benchmark across all **27 Egyptian governorate capitals** (**FastAPI + Python 3.11** backend & **React 19 + TypeScript + Leaflet** frontend).

**Instructor:** Dr. Farid Zaky — Egypt University of Informatics (EUI)  
**Team 13:** Nader Fayed (`24-101422`), Jannah Refay (`24-200139`), Mariam Hussien (`24-101023`), Seif Ahmed Ahmed (`23-101052`), Abdullah Yasser (`24-101426`), Abdullah Mohammed Mohammed (`24-101386`)

---

## Project Showcase Video (18-Minute Walkthrough & Live Demo)

- **Release Page:** https://github.com/nader-fayed/tour-of-egypt-cai311-team13/releases/tag/v1.0-showcase
- **Download 1080p MP4 (140 MB):** [Tour_of_Egypt_Showcase.mp4](https://github.com/nader-fayed/tour-of-egypt-cai311-team13/releases/download/v1.0-showcase/Tour_of_Egypt_Showcase.mp4)
- **English Subtitles (.srt):** [Tour_of_Egypt_Showcase.srt](https://github.com/nader-fayed/tour-of-egypt-cai311-team13/releases/download/v1.0-showcase/Tour_of_Egypt_Showcase.srt)

## What Already Works Out of the Box
- **Track 2 (`Nader Fayed`)** is complete: `backend/app/solvers/hill_climbing.py`, `backend/app/solvers/base.py`, and the **entire React 19 / Leaflet Web Interface (`frontend/`)**.
- Double-click **`run-project.bat`** on Windows (or start `uvicorn` + `vite` manually), open `http://127.0.0.1:5173`, and click **Generate Tours & Solve Best** — **2-Opt Hill Climbing** immediately solves all 27 governorates (`3,001.7 km`).
- Every other solver file is a clean, documented **`TODO` skeleton** with exact function signatures, docstrings, step-by-step checklists, and automated `pytest` tests. Unfinished tracks return a clean HTTP `501` `TODO` message until implemented.

---

## Team 13 Track Assignments

| Track | Owner | Solver File(s) to Implement | Branch Name | Verification Command (`backend/`) |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Abdullah Safwat** | `backend/app/solvers/genetic_algorithm.py` | `track-1-genetic-algorithm` | `pytest tests/test_genetic_algorithm.py` |
| **2** | **Nader Fayed** | `backend/app/solvers/hill_climbing.py` + `base.py` + `frontend/` *(Done)* | `main` | `pytest tests/test_track2_hill_climbing.py` |
| **3** | **Mariam Hussien** | `backend/app/solvers/simulated_annealing.py` | `track-3-simulated-annealing` | `pytest tests/test_local_search.py` |
| **4** | **Abdullah (`@zbeider`)** | `backend/app/solvers/nearest_neighbor.py` | `track-4-nearest-neighbor` | `pytest tests/test_constructive_solvers.py -k nearest_neighbor tests/test_distance.py tests/test_data_loader.py` |
| **5** | **Seif Ahmed Ahmed** | `backend/app/solvers/brute_force.py`, `backend/app/solvers/astar_mst.py` | `track-5-exact-search` | `pytest tests/test_brute_force.py tests/test_curriculum_solvers.py -k astar` |
| **6** | **Jannah Refay** | `backend/app/solvers/local_beam.py`, `backend/app/solvers/random_sampler.py` | `track-6-beam-and-api` | `pytest tests/test_constructive_solvers.py -k random tests/test_curriculum_solvers.py -k beam tests/test_api.py` |

See [TEAM_TRACKS_GUIDE.md](TEAM_TRACKS_GUIDE.md) for the full design checklist and shared `base.py` helper API.

---

## How to Contribute Your Track (Git Workflow)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/nader-fayed/tour-of-egypt-cai311-team13.git
   cd tour-of-egypt-cai311-team13
   ```
2. **Create your track branch (never push directly over another member's solver):**
   ```bash
   git checkout -b track-<num>-<your-name>
   ```
3. **Run the project locally:**
   - Windows one-click: double-click **`run-project.bat`**
   - Or manually:
     ```bash
     # Terminal 1 (Backend)
     cd backend
     python -m venv .venv
     .venv\Scripts\activate
     pip install -r requirements.txt
     uvicorn app.main:app --reload --port 8000

     # Terminal 2 (Frontend)
     cd frontend
     npm install
     npm run dev
     ```
4. **Implement your assigned file(s) in `backend/app/solvers/`**, then run your `pytest` command from `backend/` and test live at `http://127.0.0.1:5173`.
5. **Commit, push your branch, and open a Pull Request into `main`:**
   ```bash
   git add backend/app/solvers/<your_file>.py
   git commit -m "Implement Track <num>: <algorithm name>"
   git push -u origin track-<num>-<your-name>
   ```
