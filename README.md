# Epidemic spread on a city grid with MPI

CSC-334 Project 4. Python + NumPy + mpi4py, following Labs 7-12 of the supplied lab manual. Includes a real serial baseline, blocking and non-blocking MPI, exact verification, measured scaling, and an offline visual replay.

## Run on this Windows machine

The project-local `.venv` is installed. Microsoft MPI was already installed on the machine.

```powershell
cd D:\8th\PDC\Lab\Terminal
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 demo
```

Open `output\demo\viewer.html` in your normal browser. Press Play, drag the timestep slider, and toggle MPI rank boundaries. This is a replay of the saved MPI result, not a separate JavaScript simulation. The small demo includes snapshots and is not a performance benchmark.

Other commands:

```powershell
# Independently check the model, then compare serial against real MPI jobs.
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 verify

# Full benchmark: five measured repetitions after one warmup per configuration.
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 benchmark

# Recreate dependencies on another Windows machine (install Microsoft MPI first).
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 setup
```

`ExecutionPolicy Bypass` applies only to that PowerShell process; it does not change the machine's execution policy. Direct Python commands work without running a PowerShell script:

```powershell
.\.venv\Scripts\python.exe serial.py --rows 257 --cols 321 --steps 60 --output output/serial
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 257 --cols 321 --steps 60 --mode blocking --trace --output output/blocking
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 257 --cols 321 --steps 60 --mode nonblocking --trace --output output/nonblocking
.\.venv\Scripts\python.exe verify.py
```

The three direct simulation commands above share parameters. Their final arrays and histories should match exactly; `verify.py` automates comparisons over a larger test matrix.

## Lab toolchain: Linux / WSL2

The handout specifies MPICH or Open MPI; the manual recommends Linux. Windows/MS-MPI is the local development environment verified here. Before submission, rerun verification and benchmarks in the intended lab environment; do not combine Windows and WSL timings into one scaling curve.

```bash
sudo apt-get update
sudo apt-get install -y python3-venv openmpi-bin libopenmpi-dev
python3 -m venv .venv-linux
source .venv-linux/bin/activate
python -m pip install -r requirements.txt
python serial.py --rows 257 --cols 321 --steps 60
mpiexec -n 4 python mpi_sim.py --rows 257 --cols 321 --steps 60 --mode nonblocking
python verify.py
python benchmark.py
```

For Open MPI, if you deliberately launch more ranks than available slots, `verify.py` and `benchmark.py` accept `--mpi-args=--oversubscribe`. Declare oversubscription in the report. For a multi-node run, Python, this project, and compatible MPI must be available on every host; the current evidence covers one host only.

## Rules of the simulation

- Each cell represents one person/site: susceptible (S), infected (I), or recovered (R).
- Only north, south, east, and west neighbours can transmit. The grid does not wrap.
- A susceptible cell with `n` infected neighbours is infected with probability `1 - (1 - beta)^n` per step. Default `beta = 0.28`.
- An infected cell remains infectious for `recovery_steps` updates, then recovers permanently. Newly infected cells can transmit starting on the next update.
- All cells read time t and write time t+1. Two buffers enforce synchronous updates.
- A stateless integer hash uses global cell ID, timestep, and seed for deterministic pseudo-random choices. A separate salt initializes infections. Changing rank count does not change the scenario.
- This is an educational model; its parameters are not a calibrated disease forecast.

Storage: `uint16`, `0 = S`, `1..D = infectious age`, `D+1 = R`, where D is the infectious duration. Replay files collapse the age codes to `0/1/2` for display. Exact correctness checks compare full age codes, not just colours or counts.

## How the files fit together

| File | Responsibility | Read in this order |
|---|---|---:|
| `model.py` | Cell rules, deterministic draws, row partitioning | 1 |
| `serial.py` | Single-process reference loop; no MPI import | 2 |
| `mpi_sim.py` | Halo exchange, overlap, reductions and final gather | 3 |
| `tests/test_model.py` | Independent scalar reference and edge cases | 4 |
| `verify.py` | Real MPI verification matrix | 5 |
| `benchmark.py` | Repetitions, scaling, timing tables and charts | 6 |
| `support.py` | CLI, output, timing aggregation and hardware | As needed |
| `visualize.py`, `viewer_template.html` | Replay of the saved snapshots | Last |

The lab-by-lab mapping, code walkthrough, viva answers and debugging exercises are in [docs/LEARNING_GUIDE.md](docs/LEARNING_GUIDE.md). Design choices are in [docs/DESIGN_NOTE.md](docs/DESIGN_NOTE.md).

Current test results, observed performance and verification limits are recorded in [docs/VALIDATION.md](docs/VALIDATION.md).

## Useful experiments

```powershell
# See uneven ownership: 17 rows become 5, 4, 4, 4.
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 17 --cols 19 --steps 10 --trace

# Collect statistics less frequently. Always includes the initial and final state.
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --stats-every 10 --mode nonblocking

# All ranks receive S/I/R totals instead of just root. Same simulation result.
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --reduction allreduce

# Save a smaller visual run, then build the replay.
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 128 --cols 160 --steps 100 --snapshot-every 2 --output output/demo
.\.venv\Scripts\python.exe visualize.py output/demo
```

## Output and measurement

Each simulation writes `final_grid.npy`, `history.csv`, and `result.json`. Snapshot runs also write `snapshots.npz`; `visualize.py` converts those to `viewer.html`. Only rank 0 writes files. `result.json` contains the seed, full configuration, SHA-256 of the final age grid, measured phase times, hardware, and MPI library/version. With `--repeat 5 --warmup 1`, it retains every measured run and reports the median.

`benchmark.py` produces:

- `output/benchmarks/benchmark.csv` and `.json`: strong/weak scaling and statistics experiments.
- `output/benchmarks/scaling.png`: speed-up, efficiency, weak scaling, and exposed communication time.
- `output/benchmarks/RESULTS.md`: generated measurements and timing qualifications.
- `output/benchmarks/runs/*/result.json`: raw repetition/per-rank evidence and baseline results.

Strong scaling fixes grid size and increases ranks. Weak scaling fixes rows per rank and column count while increasing global height. Speed-up uses the true serial baseline on the same problem. Weak efficiency uses the one-rank MPI time on the base problem.

Timing excludes initialization, Python startup/imports and disk output; it includes the update loop, sampled counts, final packing/gather (serial copy), and snapshots when enabled. Benchmarks disable snapshots. MPI wall time is the maximum rank elapsed time. Non-blocking halo timing is exposed time in MPI post/wait calls, not a measurement of total network transfer duration or proof of overlap. Each repeated run starts from a fresh initial grid. Run experiments without another compute-heavy job competing for the machine.

## Submission preparation

Keep the project in a private Git repository, have both partners make their own commits, and fill [docs/CONTRIBUTIONS.md](docs/CONTRIBUTIONS.md) with work actually done. No contribution signatures or private remote have been fabricated. Exclude `.venv`, temporary files, and large generated outputs from Git; keep selected benchmark/verification evidence for submission. A pinned `requirements-lock.txt` records this Windows environment. For another platform, install `requirements.txt` instead.

Both partners must understand the whole system. Read the source attribution in `random_words`; the lowbias32 mixing constants come from Chris Wellons' public hash work. MPI patterns follow the supplied manual, Labs 7-12; API reference: https://mpi4py.github.io/mpi4py/stable/html/tutorial.html .

