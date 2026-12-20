"""True single-process baseline: no MPI import, launcher, or halo traffic."""
from time import perf_counter
import numpy as np
from model import (cell_ids, initial_grid, infection_thresholds, population_counts,
                   update_rows, categories, sample_due)
from support import parser, config_from_args, save_result, aggregate_runs


def simulate(config):
    old = np.zeros((config.rows + 2, config.cols + 2), dtype=np.uint16)
    new = np.zeros_like(old)
    old[1:-1, 1:-1] = initial_grid(config)
    ids = cell_ids(config, 0, config.rows)
    thresholds = infection_thresholds(config)
    history, frames, frame_steps = [], [], []
    compute = statistics = snapshots = 0.0
    start = perf_counter()
    for step in range(config.steps + 1):
        if sample_due(step, config.stats_every, config.steps):
            t = perf_counter()
            history.append([step, *population_counts(old[1:-1, 1:-1], config).tolist()])
            statistics += perf_counter() - t
        if config.snapshot_every and sample_due(step, config.snapshot_every, config.steps):
            t = perf_counter()
            frames.append(categories(old[1:-1, 1:-1], config))
            frame_steps.append(step)
            snapshots += perf_counter() - t
        if step < config.steps:
            t = perf_counter()
            update_rows(old, new, ids, 1, config.rows + 1, step, config, thresholds)
            old, new = new, old
            compute += perf_counter() - t
    final = old[1:-1, 1:-1].copy()
    elapsed = perf_counter() - start
    return final, history, frames, frame_steps, {
        'implementation': 'serial', 'ranks': 1, 'elapsed_seconds': elapsed,
        'phase_seconds': {'compute': compute, 'halo_post_wait': 0.0,
                          'statistics': statistics, 'snapshots': snapshots, 'final_gather': 0.0},
        'timing_scope': 'Update loop, statistics, optional snapshots and final grid copy; excludes initialization and disk I/O.'}


def main():
    p = parser(__doc__)
    args = p.parse_args()
    try:
        config = config_from_args(args)
    except ValueError as error:
        p.error(str(error))
    for _ in range(args.warmup):
        simulate(config)
    run_metadata = []
    for _ in range(args.repeat):
        result = simulate(config)
        run_metadata.append(result[-1].copy())
    grid, history, frames, steps, metadata = aggregate_runs(result, run_metadata, args.warmup)
    save_result(args.output, config, grid, history, frames, steps, metadata)


if __name__ == '__main__':
    main()

