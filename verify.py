"""Run real MPI jobs and compare EVERY final cell, sampled counts and snapshots."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import numpy as np

ROOT = Path(__file__).resolve().parent


def launch(command, timeout=180, expect_success=True):
    env = os.environ.copy()
    # Numerical libraries should not silently spawn a second layer of threads.
    env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    try:
        completed = subprocess.run([str(part) for part in command], cwd=ROOT, env=env,
                                   capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f'Job exceeded {timeout}s: {command}') from error
    if expect_success and completed.returncode:
        raise RuntimeError(f"Command failed: {command}\n{completed.stdout}\n{completed.stderr}")
    return completed


def compare(reference, candidate):
    expected = np.load(reference / 'final_grid.npy', allow_pickle=False)
    actual = np.load(candidate / 'final_grid.npy', allow_pickle=False)
    np.testing.assert_array_equal(actual, expected, err_msg=f'Grid differs: {candidate}')
    if (reference / 'history.csv').read_text() != (candidate / 'history.csv').read_text():
        raise AssertionError(f'Population histories differ: {candidate}')
    if (reference / 'snapshots.npz').exists():
        with np.load(reference / 'snapshots.npz', allow_pickle=False) as a, np.load(candidate / 'snapshots.npz', allow_pickle=False) as b:
            np.testing.assert_array_equal(a['steps'], b['steps'])
            np.testing.assert_array_equal(a['frames'], b['frames'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ranks', nargs='+', type=int, default=[1, 2, 4, 8])
    p.add_argument('--mpiexec', default=shutil.which('mpiexec') or 'mpiexec')
    p.add_argument('--mpi-args', nargs='*', default=[], help='Extra launcher flags; use --mpi-args=--oversubscribe for Open MPI.')
    p.add_argument('--output', type=Path, default=ROOT / 'output/verification')
    args = p.parse_args()
    args.output = args.output.resolve()
    launch([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'])
    print('PASS independent scalar-oracle and model tests', flush=True)
    # Uneven strips; exactly 1/2 local rows; one column; no spread; immediate recovery;
    # no initial cases; all infected; sparse sampling and zero timesteps.
    cases = [
        ('uneven', ['--rows',17,'--cols',19,'--steps',25,'--initial-infected',0.13,'--snapshot-every',3]),
        ('one_row_per_rank', ['--rows',8,'--cols',11,'--steps',12,'--initial-infected',0.25,'--recovery-steps',2]),
        ('one_column', ['--rows',19,'--cols',1,'--steps',16,'--initial-infected',0.3,'--beta',1]),
        ('no_transmission', ['--rows',9,'--cols',13,'--steps',12,'--initial-infected',0.3,'--beta',0]),
        ('no_initial_cases', ['--rows',11,'--cols',7,'--steps',9,'--initial-infected',0,'--stats-every',4]),
        ('all_infected', ['--rows',13,'--cols',9,'--steps',7,'--initial-infected',1,'--recovery-steps',1]),
        ('zero_steps', ['--rows',17,'--cols',9,'--steps',0,'--snapshot-every',2]),
    ]
    passed = []
    for name, options in cases:
        reference = args.output / name / 'serial'
        launch([sys.executable, 'serial.py', *options, '--output', reference])
        for ranks in args.ranks:
            for mode in ('blocking', 'nonblocking'):
                candidate = args.output / name / f'{mode}_{ranks}'
                launch([args.mpiexec, *args.mpi_args, '-n', ranks, sys.executable, 'mpi_sim.py',
                        *options, '--mode', mode, '--output', candidate])
                compare(reference, candidate)
                passed.append({'case': name, 'mode': mode, 'ranks': ranks})
        print(f'PASS {name}: both modes, ranks {args.ranks}', flush=True)
    # Exercise the alternative collective on a non-divisible grid.
    candidate = args.output / 'uneven/allreduce'
    launch([args.mpiexec, *args.mpi_args, '-n', max(args.ranks), sys.executable, 'mpi_sim.py',
            *cases[0][1], '--mode', 'nonblocking', '--reduction', 'allreduce', '--output', candidate])
    compare(args.output / 'uneven/serial', candidate)
    passed.append({'case': 'uneven_allreduce', 'mode': 'nonblocking', 'ranks': max(args.ranks)})
    invalid = launch([args.mpiexec, *args.mpi_args, '-n', 2, sys.executable, 'mpi_sim.py',
                      '--rows', 1, '--cols', 3], expect_success=False)
    if invalid.returncode == 0 or 'Invalid configuration' not in invalid.stdout:
        raise AssertionError('Too many ranks must fail clearly without hanging.')
    report = {'passed_mpi_comparisons': len(passed), 'checks': passed,
              'independent_model_tests': True, 'invalid_partition_rejected': True}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'PASS {len(passed)} MPI comparisons + invalid-configuration check. Report: {args.output}', flush=True)


if __name__ == '__main__':
    main()

