# Build it, trace it, defend it

## Start with the problem

We simulate a city as a grid. At each timestep we need to calculate every cell's next state from its current state and its four neighbours. Most work is local, so each MPI process can own a strip of rows. It needs only one row from the process above and one row from the process below.

The serial version owns all rows. The MPI version distributes ownership and adds communication, while preserving exactly the same cell rules. We change who calculates each cell, not what that calculation means.

## The build stages and their lab connections

| Stage | Supplied lab manual | Implementation |
|---|---|---|
| Learn identity and ownership | Lab 7, Basics of MPI | `COMM_WORLD.Get_rank()` and `Get_size()` |
| Exchange neighbouring boundary rows | Lab 8, Sendrecv and arrays | `exchange_blocking()` in `mpi_sim.py` |
| Express the project in Python | Lab 9, mpi4py | Same MPI concepts, NumPy arrays; uppercase buffer API from its Going Further section |
| Agree configuration and collect the result | Lab 10, Barrier/Bcast/Scatter/Gather | `bcast`, `Barrier`, `Gatherv`; unequal chunks are explicitly discussed in Lab 10 |
| Compute global population totals | Lab 11, Reduce/Allreduce | `Reduce(..., MPI.SUM)`; optional Allreduce |
| Compute while communication is pending | Lab 12, Isend/Irecv/Waitall | `exchange_start()`, interior update, `Waitall`, boundary update |

Lab 7 covers manual MPI Init/Finalize in C++. mpi4py initializes MPI when `MPI` is imported and normally finalizes at interpreter exit. We do not add duplicate initialization calls. Lab 11 also teaches Scan, but this problem needs a global sum rather than a prefix sum, so Scan is not used.

## Trace a small case before reading all the code

Run:

```powershell
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 17 --cols 19 --steps 10 --trace
```

Each of the four processes runs the same Python script. Rank changes its responsibilities:

| Rank | Global rows, inclusive | Owned rows | Padded local rows |
|---|---|---:|---:|
| 0 | 0..4 | 5 | 7 |
| 1 | 5..8 | 4 | 6 |
| 2 | 9..12 | 4 | 6 |
| 3 | 13..16 | 4 | 6 |

For rank 1, local row 1 is global row 5; local row 4 is global row 8. Local row 0 is a copy of global row 4 from rank 0. Local row 5 is a copy of global row 9 from rank 2. Those copies are the halos/ghost rows. They are read-only inputs for this update, not extra people counted in statistics.

Local arrays also have two extra columns. Those are always zero because the grid does not wrap horizontally. The first and last global ranks have no neighbour on their outer side; `MPI.PROC_NULL` makes those communications harmless no-ops, preserving the zero outer halos.

## Follow one timestep

1. `old` contains time t. Each rank owns the middle rows; its ghost rows need refreshing.
2. Exchange the first and last owned rows with adjacent ranks.
3. For each owned cell, count infectious neighbours in `old`.
4. If susceptible, use its deterministic random draw to decide infection. If infected, advance its age; it eventually becomes recovered.
5. Write the answer into `new`. Do not change `old` during this calculation.
6. After communication and all updates finish, swap `old` and `new`.
7. At the configured sampling interval, reduce local S/I/R totals onto rank 0. The initial state and final state are always included.

In the non-blocking version, step 2 starts communication and step 3 initially processes only interior rows. We call `Waitall` before touching the new halo data, then update the two boundary rows.

## Concepts and answers for the viva

### 1. Is MPI the same as threads?

No. MPI ranks are processes with separate address spaces, even when they run on one laptop. A rank cannot directly read another rank's NumPy array. It needs a message. OpenMP threads normally share an address space. The same MPI program can run across hosts, provided the runtime and environment are configured.

### 2. What are rank, size and communicator?

Rank is this process's index within a communicator. Size is that communicator's process count. `MPI.COMM_WORLD` contains all ranks launched for this program. Rank 0 also computes its strip; being root does not make it an idle coordinator.

### 3. Why strips instead of two-dimensional blocks?

Strips keep owned rows and outgoing halo rows contiguous in C-order memory. There are only two neighbours and a simple gather layout. For R rows, C columns and p ranks, a rank computes approximately RC/p cells but sends at most 2(C+2) uint16 elements per timestep. The `+2` comes from the padded columns deliberately sent for contiguity.

For p > 1, total directed halo payload is `2(p-1)(C+2)*2` bytes per timestep: p-1 interfaces, two directions, two bytes per element. This excludes protocol overhead and statistics/gather traffic. There is no actual inter-rank halo payload at p=1. An interior rank sends and receives up to two rows each.

As p increases at fixed global size, work per rank shrinks but halo width stays constant. Two-dimensional blocks can reduce per-rank perimeter at high rank counts, but require more neighbours and careful column communication. Strips are our deliberately simpler starting design.

### 4. How do you split a height that is not divisible by p?

Let q = R // p and rem = R % p. The first rem ranks own q+1 rows; the rest own q. Start row = rank*q + min(rank, rem). Every row belongs to exactly one rank and loads differ by at most one row. We reject p > R so no rank owns zero rows.

### 5. Why can naive Send then Recv deadlock?

If every rank sends first, a blocking send may wait for a matching receive. Everyone can be waiting before anyone posts a receive. Small buffered messages can hide the bug. `Sendrecv` expresses a paired send and receive, with matching source/destination/tag choices; its use here avoids that cyclic ordering dependency.

First call: send first owned row upward with tag UP; receive from below into bottom halo with tag UP. Second call: send last owned row downward with tag DOWN; receive from above into top halo with tag DOWN. Walk through two adjacent ranks to demonstrate the matching.

### 6. What does non-blocking actually buy us?

It lets us post receives and sends, perform independent interior updates, wait for completion, then compute boundary rows. Interior cells do not depend on newly received halos. This gives an opportunity to hide communication behind useful work.

It does not guarantee better performance. MPI progress, message size, memory bandwidth, NumPy operation size and additional Python calls affect the result. Our non-blocking version calls the update kernel separately for interior and edges, adding overhead. If each rank owns one or two rows there is no interior work to overlap.

### 7. Which buffer operations are unsafe before Waitall?

Do not modify an active send buffer. Do not read or modify an active receive buffer. Here communication reads boundary rows of `old` and fills its ghost rows. The interior kernel reads only safe owned rows and writes a different array, `new`. Only after `Waitall` do we read received halos or reuse arrays for the next step. A send completing means its buffer is reusable, not that the destination's application has processed the message.

### 8. Why two buffers?

Writing into the same grid that neighbours are reading would allow some updates to see time t and others time t+1. The answer could depend on traversal order or process timing. Double buffering preserves synchronous semantics. Races can change the algorithm even when there is no crash.

### 9. Why not seed one RNG per rank?

Changing rank count changes which rank owns each cell and which draws it consumes. Even using the same seed separately on each rank repeats streams rather than preserving one global scenario. Our draw is a function of `(global_cell_ID, step, seed)`, so it stays attached to a cell regardless of ownership. The initialization uses a distinct salt. The integer hash is a reproducibility device for this educational model, not a scientifically validated random-number generator.

### 10. Why Reduce instead of Gather for S/I/R totals?

We need three sums, not all ranks' separate count vectors. Reduce with SUM expresses that operation directly and returns the result to root. Allreduce returns it to every rank and is useful if ranks need a shared decision, such as stopping when global infected count is zero. The current simulation runs a fixed number of timesteps and only root writes the report, so Reduce is enough. An optional Allreduce mode lets us measure the alternative.

### 11. Why Gatherv instead of Gather for the final grid?

Normal Gather expects the same number of elements from every rank. Uneven row partitions require variable counts. Rank r sends `row_counts[r] * cols` elements and its root displacement is `row_starts[r] * cols`. Those are element counts, not byte counts. The padded halos are excluded. Because slicing out padded columns creates a strided view, we explicitly pack a contiguous array before Gatherv.

### 12. Why not Scatter the initial grid?

Every rank can generate its own initial strip from global IDs and seed. This avoids allocating and distributing a full initial grid on root. We broadcast the small configuration instead. Root still gathers the final result because that is a project requirement. This is a design choice, not a missing communication step.

### 13. Must every rank call a collective?

Yes, every rank in that communicator must participate in matching collective calls in the same order. Only the root's printing is inside `if rank == 0`; the Reduce and Gatherv themselves are called by all ranks. A collective is not automatically a full barrier. We explicitly use Barrier before timing.

### 14. How do you show correctness?

We first compare the fast vectorized rules with an independent scalar implementation on small grids. Then the verification script compares every final infectious-age value, the sampled S/I/R history, and snapshots when enabled, against a serial baseline on real MPI runs. A checksum is a useful display summary; full array equality is the actual acceptance check. Matching population totals alone can hide spatial mistakes.

The matrix covers rank counts 1/2/4/8, both communication modes, non-divisible heights, one-row partitions, one-column grids, beta=0, beta=1, no initial infections, all initially infected, duration=1, sparse sampling and zero steps. These tests provide strong evidence for the tested cases; they are not a mathematical proof for every input.

### 15. Strong scaling versus weak scaling?

Strong: fix the global grid and timesteps, increase p. Speed-up S = T_serial/T_p; efficiency E = S/p. Weak: increase global cells proportional to p, maintaining local rows and columns. Ideally runtime stays constant. Our weak efficiency is T_MPI(1, base grid)/T_MPI(p, p times the cells).

The weak experiment grows height while fixing width, keeping strip geometry fixed. A square-growing experiment would also be valid but would change halo width and ask a different question.

### 16. Why take the maximum rank time?

The parallel job finishes only when its slowest participant finishes. Averaging rank times would hide a straggler. We use MPI wall-clock timing after a Barrier, take the maximum local elapsed time, and report a median over at least five independent repetitions. Initialization and file writing are excluded in both versions; loop statistics and final grid collection/copy are included.

### 17. What limits speed-up?

Communication latency, halo traffic, collectives, uneven row loads, shared memory bandwidth, the serial root's collection/output responsibilities, and process scheduling. On this hybrid Intel CPU, physical cores differ in capability, so equal row counts do not guarantee equal execution times. At small problem sizes, fixed call overhead can dominate useful work.

Amdahl's law S(p) <= 1 / (f + (1-f)/p) gives a useful fixed-work model, but real MPI overhead and bandwidth also vary with p. Do not treat a fitted serial fraction as a universal machine-independent constant.

### 18. How often should statistics be collected?

More often gives a finer epidemic curve but adds counts and a collective. Less often reduces overhead but loses temporal detail. This does not change the grid trajectory: statistics do not feed back into the rules. Benchmark intervals 1, 5 and 20; choose based on measured cost and the reporting requirement. The serial baseline always uses the same sampling interval as the MPI job it is compared with.

### 19. What exactly does the communication bar measure?

Time spent inside Sendrecv, or inside non-blocking post calls plus Waitall. It includes exposed waiting and MPI overhead. It does not include communication happening concurrently with interior computation, and cannot by itself measure network bandwidth or prove communication progressed asynchronously. Root gathers full per-rank records; phase charts use the slowest rank of each repetition, then separate medians. We never sum maxima from unrelated ranks.

### 20. Why is the result exact rather than tolerance-based?

Cell states and infection ages are integers. Global counts use integer sums. Each cell computes the same probability threshold and integer hash on the same host regardless of ownership, so MPI rearranges no floating-point reduction in the model. We require exact full-grid equality across rank counts in the tested environment. Cross-platform floating-point library differences would need separate verification; we do not claim universal bitwise portability.

## Debugging together: a sensible order

1. Read `Config`, `initial_grid`, and `update_rows`. Explain a susceptible cell with two infected neighbours. Its infection probability is `1-(1-beta)^2`, not simply `2*beta`.
2. Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` (or `python -m unittest discover -s tests -v` in the activated Linux environment). Inspect one independent oracle case.
3. Run MPI with one rank. This isolates update logic from actual neighbour messaging.
4. Run two ranks on 5x7 for a few steps; inspect the printed ownership and compare arrays. Check cells directly on the split.
5. Run four ranks on 17x19. Explain why the first rank owns one extra row.
6. Switch to nonblocking. Point to the exact lines that keep the old array alive, skip halo-dependent work, and wait before the edge update.
7. Run the complete verification matrix, then discuss the performance results. Correctness comes before speed.

Useful inspection command after any saved run:

```powershell
.\.venv\Scripts\python.exe -c "import numpy as np; print(np.load('output/mpi/final_grid.npy'))"
```

Suggested exercises on a copy or Git branch: replace the deterministic cell draw with rank-seeded RNG and observe reproducibility fail; remove one halo exchange and see cross-boundary infections fail; move Waitall after the edge update and explain why behaviour becomes unsafe even if a small test happens to pass. Restore the correct code afterward. Never deliberately run the send-first deadlock example without a job timeout.

## Five-minute demonstration

- 0:00-0:45: explain S/I/R, synchronous updates, and the strip diagram.
- 0:45-1:45: run/show the four-rank replay and toggle rank boundaries. Identify a halo dependency.
- 1:45-2:30: show `verification.json` and one matching serial/MPI final grid checksum. Explain why verification also compares the actual arrays.
- 2:30-3:45: show the scaling chart. Explain a measured plateau or a case where nonblocking loses.
- 3:45-5:00: point to Sendrecv versus Isend/Irecv/Waitall and defend strips, deterministic randomness and statistics interval.

Start the complete verification before the presentation or retain its actual saved output; do not spend all five minutes waiting for dozens of job launches.

## Sources

Primary teaching source: `D:\8th\PDC\CSC334_PDC_Lab_Manual_v3 (3).pdf`, Labs 7-12. Project requirements: `CSC334_PDC_Final_Lab_Projects.docx`, Project 4 and general submission rules. Supplementary API references: [mpi4py tutorial](https://mpi4py.github.io/mpi4py/stable/html/tutorial.html), [MPI non-blocking semantics](https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node71.htm), [hash mixing source](https://github.com/skeeto/hash-prospector).

