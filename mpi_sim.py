"""Labs 7-12: row strips, halo exchange, collectives, non-blocking overlap."""
import traceback
import numpy as np
from mpi4py import MPI
import mpi4py
from model import (partition_rows, cell_ids, initial_grid, infection_thresholds,
                   population_counts, update_rows, categories, sample_due)
from support import parser, config_from_args, save_result, aggregate_runs

UP, DOWN = 11, 12  # Tags describe the direction in which a row travels.


def exchange_blocking(comm, old, count, above, below):
    # Lab 8: each send has a matching receive in the SAME call on its neighbor.
    # Padded columns travel too: rows are contiguous in C-order memory.
    comm.Sendrecv(old[1, :], dest=above, sendtag=UP,
                  recvbuf=old[count + 1, :], source=below, recvtag=UP)
    comm.Sendrecv(old[count, :], dest=below, sendtag=DOWN,
                  recvbuf=old[0, :], source=above, recvtag=DOWN)


def exchange_start(comm, old, count, above, below):
    # Lab 12: receive first; keep these buffers alive and unchanged until Waitall.
    return [comm.Irecv(old[0, :], source=above, tag=DOWN),
            comm.Irecv(old[count + 1, :], source=below, tag=UP),
            comm.Isend(old[1, :], dest=above, tag=UP),
            comm.Isend(old[count, :], dest=below, tag=DOWN)]


def simulate(comm, config, mode, reduction, trace=False):
    rank, size = comm.Get_rank(), comm.Get_size()  # Labs 7 and 9.
    counts, starts = partition_rows(config.rows, size)
    count, start_row = counts[rank], starts[rank]
    above = rank - 1 if rank > 0 else MPI.PROC_NULL
    below = rank + 1 if rank < size - 1 else MPI.PROC_NULL
    old = np.zeros((count + 2, config.cols + 2), dtype=np.uint16)
    new = np.zeros_like(old)
    old[1:-1, 1:-1] = initial_grid(config, start_row, count)
    ids = cell_ids(config, start_row, count)
    thresholds = infection_thresholds(config)
    element_counts = [n * config.cols for n in counts]
    displacements = [n * config.cols for n in starts]
    final = np.empty((config.rows, config.cols), dtype=np.uint16) if rank == 0 else None
    gather_buffer = [final, element_counts, displacements, MPI.UNSIGNED_SHORT] if rank == 0 else None
    history, frames, frame_steps = [], [], []
    phase = dict(compute=0.0, halo_post_wait=0.0, statistics=0.0, snapshots=0.0, final_gather=0.0)
    if trace:
        descriptions = comm.gather(f'rank {rank}: global rows [{start_row}, {start_row + count}), '
                                   f'above={above}, below={below}, local shape={old.shape}', root=0)
        if rank == 0:
            print('\n'.join(descriptions), flush=True)
    comm.Barrier()  # Lab 10: exclude initialization skew from timings.
    begin = MPI.Wtime()
    for step in range(config.steps + 1):
        if sample_due(step, config.stats_every, config.steps):
            t = MPI.Wtime()
            local = population_counts(old[1:-1, 1:-1], config)
            total = np.empty(3, dtype=np.int64)
            # Lab 11: Reduce suffices for root-only reporting; Allreduce is an experiment.
            if reduction == 'allreduce':
                comm.Allreduce(local, total, op=MPI.SUM)
            else:
                comm.Reduce(local, total if rank == 0 else None, op=MPI.SUM, root=0)
            if rank == 0:
                history.append([step, *total.tolist()])
            phase['statistics'] += MPI.Wtime() - t
        if config.snapshot_every and sample_due(step, config.snapshot_every, config.steps):
            t = MPI.Wtime()
            comm.Gatherv(np.ascontiguousarray(old[1:-1, 1:-1]), gather_buffer, root=0)
            if rank == 0:
                frames.append(categories(final, config))
                frame_steps.append(step)
            phase['snapshots'] += MPI.Wtime() - t
        if step == config.steps:
            break
        t = MPI.Wtime()
        if mode == 'blocking':
            exchange_blocking(comm, old, count, above, below)
            phase['halo_post_wait'] += MPI.Wtime() - t
            t = MPI.Wtime()
            update_rows(old, new, ids, 1, count + 1, step, config, thresholds)
            phase['compute'] += MPI.Wtime() - t
        else:
            requests = exchange_start(comm, old, count, above, below)
            phase['halo_post_wait'] += MPI.Wtime() - t
            t = MPI.Wtime()
            # Rows 2..count-1 only read local OLD rows, never unfinished halo receives.
            update_rows(old, new, ids, 2, count, step, config, thresholds)
            phase['compute'] += MPI.Wtime() - t
            t = MPI.Wtime()
            MPI.Request.Waitall(requests)
            phase['halo_post_wait'] += MPI.Wtime() - t
            t = MPI.Wtime()
            update_rows(old, new, ids, 1, 2, step, config, thresholds)
            if count > 1:  # A one-row partition must be updated exactly once.
                update_rows(old, new, ids, count, count + 1, step, config, thresholds)
            phase['compute'] += MPI.Wtime() - t
        old, new = new, old  # All sends complete before either buffer is reused.
    t = MPI.Wtime()
    # Lab 10 extension: Gatherv supports the unequal strip sizes.
    comm.Gatherv(np.ascontiguousarray(old[1:-1, 1:-1]), gather_buffer, root=0)
    phase['final_gather'] += MPI.Wtime() - t
    local_elapsed = MPI.Wtime() - begin
    elapsed = comm.reduce(local_elapsed, op=MPI.MAX, root=0)
    # Keep complete per-rank records. Do not sum unrelated phase maxima.
    records = comm.gather({'rank': rank, 'elapsed_seconds': local_elapsed, **phase}, root=0)
    if rank != 0:
        return None
    slowest = max(records, key=lambda record: record['elapsed_seconds'])
    metadata = {'implementation': mode, 'ranks': size, 'reduction': reduction,
                'elapsed_seconds': elapsed, 'slowest_rank': slowest['rank'],
                'phase_seconds': {name: slowest[name] for name in phase},
                'per_rank_timings': records, 'row_counts': counts, 'row_starts': starts,
                'mpi_library': MPI.Get_library_version().strip(), 'mpi4py': mpi4py.__version__,
                'timing_scope': 'Max rank wall time: update loop, statistics, optional snapshots, final Gatherv; excludes initialization and disk I/O.',
                'overlap_note': 'halo_post_wait is time inside post/wait MPI calls, not total in-flight transfer duration. Overlap is not guaranteed.'}
    return final, history, frames, frame_steps, metadata


def main():
    comm = MPI.COMM_WORLD
    p = parser(__doc__, mpi=True)
    args = p.parse_args()
    try:
        config = config_from_args(args)
        partition_rows(config.rows, comm.Get_size())
    except ValueError as error:
        if comm.Get_rank() == 0:
            print(f'Invalid configuration: {error}', flush=True)
        return 2
    # Lab 10: root broadcasts the authoritative configuration to every rank.
    config = comm.bcast(config if comm.Get_rank() == 0 else None, root=0)
    for _ in range(args.warmup):
        simulate(comm, config, args.mode, args.reduction)
    run_metadata = []
    for run in range(args.repeat):
        result = simulate(comm, config, args.mode, args.reduction, args.trace and run == 0)
        if comm.Get_rank() == 0:
            run_metadata.append(result[-1].copy())
    if comm.Get_rank() == 0:
        grid, history, frames, frame_steps, metadata = aggregate_runs(result, run_metadata, args.warmup)
        save_result(args.output, config, grid, history, frames, frame_steps, metadata)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        MPI.COMM_WORLD.Abort(1)  # Prevent peers waiting forever after an unexpected error.

