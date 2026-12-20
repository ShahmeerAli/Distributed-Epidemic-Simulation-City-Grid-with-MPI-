# Validation on the current machine

These are observations from the saved local run, not predicted or fabricated results. See `output/verification/verification.json` and `output/benchmarks/RESULTS.md` for generated evidence. Output files can be regenerated with the documented commands.

**Environment.** Windows 11, Microsoft MPI 10.0.12498.5, Python 3.13.5, mpi4py 4.1.2, NumPy 2.5.5. CPU: Intel Core i5-1235U, 10 physical cores and 12 logical CPUs, approximately 16 GiB installed RAM. Its heterogeneous physical cores can differ in performance. The complete installed Python dependency versions are recorded in `requirements-lock.txt`.

**Correctness.** Five independent model tests passed, including scalar-versus-vectorized final-grid/history comparisons. The real MPI verification matrix passed 57 serial/MPI comparisons, covering both modes, 1/2/4/8 ranks, an Allreduce run and difficult dimensions/rules. A too-many-ranks case exited clearly without hanging. The benchmark's 38 additional MPI configurations all matched their same-parameter serial baseline. A final evidence audit checked every benchmark's distinct raw output path, five-run median, stored checksum and speed-up calculation.

**Measurements.** Each benchmark configuration used 60 steps, a fixed seed, no snapshots, one discarded warmup and five measured repetitions. Strong scaling used 256/512/1024 square grids and 1/2/4/8 ranks in each mode. Weak scaling held 128 rows per rank and 512 columns fixed. Additional experiments varied statistics intervals 1/5/20 and Reduce/Allreduce. Raw repetitions remain in `output/benchmarks/runs`.

For 512 x 512 with statistics every five steps:

| Implementation | Ranks | Median seconds | Serial speed-up |
|---|---:|---:|---:|
| Serial | 1 | 0.275105 | 1.000 |
| Blocking MPI | 4 | 0.102396 | 2.687 |
| Blocking MPI | 8 | 0.101888 | 2.700 |

Four and eight ranks were almost tied in this run. Four ranks is therefore a sensible initial choice for this problem size: it uses fewer processes for nearly the same observed runtime. Nonblocking did not consistently win across the tested sizes/rank counts. These comparisons are candidates for explanation and further controlled experiments, not proof of a universal optimum. CPU affinity and frequency were not fixed; laptop temperature and background activity can change results.

**Replay.** The four-rank 128 x 160, 100-step demo ran successfully, saved real snapshots, and generated an offline HTML replay. The template's JavaScript passed a syntax check. The in-app browser blocked `file:` URLs, so interactive replay rendering/controls have not been browser-verified here. Open `output/demo/viewer.html` in your normal browser for that check. The generated scaling PNG was visually inspected.

**Remaining submission work.** Rerun on the lab's MPICH/Open MPI environment if required; Windows/MS-MPI results do not establish Linux or cluster performance. Set up the required private Git remote, record each partner's actual contributions, and sign the contribution log yourselves. The current implementation and evidence are ready for a source walkthrough and debugging session.

