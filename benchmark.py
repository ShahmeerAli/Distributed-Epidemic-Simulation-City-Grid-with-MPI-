"""Five-run medians, strong/weak scaling, interval experiments, honest plots."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import numpy as np
from support import hardware_info
from verify import ROOT, compare, launch


def read_result(path):
    return json.loads((path / 'result.json').read_text(encoding='utf-8'))


def plots(records, output):
    os.environ.setdefault('MPLCONFIGDIR', str(output / '.matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'figure.dpi': 150, 'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    strong = [r for r in records if r['experiment'] == 'strong']
    for mode in ('blocking', 'nonblocking'):
        for n in sorted({r['rows'] for r in strong}):
            selected = sorted([r for r in strong if r['mode'] == mode and r['rows'] == n], key=lambda r:r['ranks'])
            label = f'{mode}, {n} x {n}'
            axes[0, 0].plot([r['ranks'] for r in selected], [r['speedup'] for r in selected], 'o-', label=label)
            axes[0, 1].plot([r['ranks'] for r in selected], [r['efficiency'] for r in selected], 'o-', label=label)
        weak = sorted([r for r in records if r['experiment'] == 'weak' and r['mode'] == mode], key=lambda r:r['ranks'])
        axes[1, 0].plot([r['ranks'] for r in weak], [r['seconds'] for r in weak], 'o-', label=mode)
    largest = max(r['rows'] for r in strong)
    phases = [r for r in strong if r['rows'] == largest and r['ranks'] == max(x['ranks'] for x in strong)]
    labels = [r['mode'] for r in phases]
    bottom = np.zeros(len(phases))
    for name in ('compute', 'halo_post_wait', 'statistics', 'final_gather'):
        values = [r[name] for r in phases]
        axes[1, 1].bar(labels, values, bottom=bottom, label=name)
        bottom += values
    axes[0, 0].set(title='Strong scaling vs true serial baseline', xlabel='MPI ranks', ylabel='Speed-up S = Tserial / Tp')
    axes[0, 1].set(title='Strong scaling efficiency', xlabel='MPI ranks', ylabel='Efficiency E = S / p')
    axes[1, 0].set(title='Weak scaling: constant cells per rank', xlabel='MPI ranks', ylabel='Median seconds (lower is better)')
    axes[1, 1].set(title=f'Slowest-rank phases, {largest} x {largest}\nSeparate phase medians; MPI time is exposed post/wait time', ylabel='Seconds')
    for axis in axes.flat:
        axis.grid(alpha=0.2, axis='y')
        axis.legend(fontsize=7)
    fig.savefig(output / 'scaling.png')
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sizes', nargs='+', type=int, default=[256, 512, 1024])
    p.add_argument('--ranks', nargs='+', type=int, default=[1, 2, 4, 8])
    p.add_argument('--steps', type=int, default=60)
    p.add_argument('--repeat', type=int, default=5)
    p.add_argument('--stats-every', type=int, default=5)
    p.add_argument('--weak-rows', type=int, default=128)
    p.add_argument('--weak-cols', type=int, default=512)
    p.add_argument('--skip-intervals', action='store_true')
    p.add_argument('--mpiexec', default=shutil.which('mpiexec') or 'mpiexec')
    p.add_argument('--mpi-args', nargs='*', default=[])
    p.add_argument('--output', type=Path, default=ROOT / 'output/benchmarks')
    args = p.parse_args()
    if args.repeat < 5 or 1 not in args.ranks or min(args.ranks) < 1 or min(args.sizes) < max(args.ranks):
        p.error('Use repeat >= 5, include rank 1, and keep sizes >= the largest rank count.')
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    records, serial_cache = [], {}
    hardware = hardware_info()

    def run(rows, cols, mode, ranks, interval, reduction='reduce', experiment='baseline'):
        name = f'{experiment}_{rows}x{cols}_{mode}_{ranks}_k{interval}_{reduction}'
        folder = args.output / 'runs' / name
        options = ['--rows',rows,'--cols',cols,'--steps',args.steps,'--seed',334,
                   '--stats-every',interval,'--repeat',args.repeat,'--warmup',1,'--output',folder]
        if mode == 'serial':
            command = [sys.executable, 'serial.py', *options]
        else:
            command = [args.mpiexec, *args.mpi_args, '-n', ranks, sys.executable, 'mpi_sim.py',
                       '--mode',mode,'--reduction',reduction,*options]
        result = launch(command, timeout=600)
        print(result.stdout.splitlines()[0], flush=True)
        return folder, read_result(folder)

    def baseline(rows, cols, interval):
        key = rows, cols, interval
        if key not in serial_cache:
            serial_cache[key] = run(rows, cols, 'serial', 1, interval)
        return serial_cache[key]

    def measure(experiment, rows, cols, ranks, mode, interval, reduction='reduce'):
        reference, serial = baseline(rows, cols, interval)
        folder, result = run(rows, cols, mode, ranks, interval, reduction, experiment)
        compare(reference, folder)
        record = dict(experiment=experiment, rows=rows, cols=cols, ranks=ranks, mode=mode,
                      stats_every=interval, reduction=reduction, repeats=args.repeat,
                      seconds=result['elapsed_seconds'], serial_seconds=serial['elapsed_seconds'],
                      speedup=serial['elapsed_seconds']/result['elapsed_seconds'],
                      efficiency=serial['elapsed_seconds']/result['elapsed_seconds']/ranks,
                      weak_efficiency='', checksum=result['checksum'],
                      run_directory=str(folder.relative_to(args.output)),
                      baseline_directory=str(reference.relative_to(args.output)),
                      min_seconds=min(run['elapsed_seconds'] for run in result['runs']),
                      max_seconds=max(run['elapsed_seconds'] for run in result['runs']),
                      oversubscribed_logical=bool(ranks > (hardware['logical_cpus'] or 1)),
                      ranks_exceed_physical=bool(hardware['physical_cores'] and ranks > hardware['physical_cores']),
                      **result['phase_seconds'])
        records.append(record)
        # Save incrementally so an interrupted benchmark retains completed evidence.
        (args.output / 'benchmark.json').write_text(json.dumps({'hardware':hardware, 'records':records}, indent=2), encoding='utf-8')

    for n in args.sizes:
        for ranks in args.ranks:
            for mode in ('blocking', 'nonblocking'):
                measure('strong', n, n, ranks, mode, args.stats_every)
    for ranks in args.ranks:
        for mode in ('blocking', 'nonblocking'):
            measure('weak', args.weak_rows * ranks, args.weak_cols, ranks, mode, args.stats_every)
    for mode in ('blocking', 'nonblocking'):
        selected = [r for r in records if r['experiment'] == 'weak' and r['mode'] == mode]
        one = next(r['seconds'] for r in selected if r['ranks'] == 1)
        for record in selected:
            record['weak_efficiency'] = one / record['seconds']
    if not args.skip_intervals:
        for interval in (1, 5, 20):
            for reduction in ('reduce', 'allreduce'):
                measure('statistics', max(args.sizes), max(args.sizes), max(args.ranks),
                        'nonblocking', interval, reduction)
    with (args.output / 'benchmark.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    (args.output / 'benchmark.json').write_text(json.dumps({'hardware':hardware, 'records':records}, indent=2), encoding='utf-8')
    plots(records, args.output)
    strong = [r for r in records if r['experiment'] == 'strong']
    best = max(strong, key=lambda r:r['speedup'])
    text = ['# Measured benchmark results', '',
            f"CPU: {hardware['cpu']}. Physical cores: {hardware['physical_cores']}; logical CPUs: {hardware['logical_cpus']}; RAM bytes: {hardware['ram_bytes']}.", '',
            f"Each configuration: {args.repeat} measured runs after one discarded warmup; same seed, {args.steps} steps; snapshots off. Every MPI result was compared cell-for-cell and count-for-count with its serial baseline.", '',
            'Timing includes the loop, sampled S/I/R counts, final contiguous packing and Gatherv (or serial copy). Initialization, process startup, imports and disk output are excluded. Serial and MPI use the same NumPy rules. Speed-up is against the actual serial script, not MPI at one rank.', '',
            '| Grid | Mode | Ranks | Median s | Speed-up | Efficiency |',
            '|---|---|---:|---:|---:|---:|']
    for r in strong:
        text.append(f"| {r['rows']} x {r['cols']} | {r['mode']} | {r['ranks']} | {r['seconds']:.6f} | {r['speedup']:.3f} | {r['efficiency']:.3f} |")
    text += ['', f"Largest observed speed-up in this run: {best['speedup']:.3f}x on {best['rows']} x {best['cols']}, {best['mode']}, {best['ranks']} ranks. This is an observation on this machine, not a universal recommendation.", '',
             'Weak scaling holds rows/rank and columns fixed: rows = base_rows * ranks, cols = base_cols. The city becomes taller; local geometry and halo width stay constant. Weak efficiency = T_MPI(1, base grid) / T_MPI(p, p times the cells). The CSV also retains same-size serial speed-up for these jobs.', '',
             'Communication is measured as time inside halo post/wait calls. In the non-blocking version it excludes communication hidden behind interior computation. Phase charts use the slowest rank in each repetition and separate medians; phase medians need not sum exactly to the median wall time.', '',
             'All runs here use one host. More ranks than physical cores share core resources; more than logical CPUs is oversubscription. Both conditions are recorded in the CSV. Single-host communication and shared memory bandwidth do not predict cluster scaling.', '',
             'Efficiency above 1, if observed, is an apparent superlinear speed-up relative to this baseline; possible causes include improved cache locality and measurement/frequency effects. Inspect raw repetitions before drawing a conclusion. Laptop thermals, background load and heterogeneous cores can affect timings; no CPU affinity or frequency policy is imposed.', '',
             'See benchmark.csv for weak scaling, statistics-interval/Reduce-vs-Allreduce experiments, and all phase timings. Each runs/*/result.json retains raw repetition and per-rank measurements.']
    (args.output / 'RESULTS.md').write_text('\n'.join(text), encoding='utf-8')
    print(f'Completed {len(records)} configurations. Results: {args.output}', flush=True)


if __name__ == '__main__':
    main()

