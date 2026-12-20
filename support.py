"""CLI, result files and local machine details; outside the timed simulation."""
import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import numpy as np
from model import Config


def parser(description, mpi=False):
    p = argparse.ArgumentParser(description=description)
    defaults = Config()
    for name in ('rows', 'cols', 'steps', 'seed', 'recovery_steps', 'stats_every', 'snapshot_every'):
        p.add_argument('--' + name.replace('_', '-'), type=int, default=getattr(defaults, name))
    for name in ('beta', 'initial_infected'):
        p.add_argument('--' + name.replace('_', '-'), type=float, default=getattr(defaults, name))
    p.add_argument('--output', type=Path, default=Path('output/mpi' if mpi else 'output/serial'))
    p.add_argument('--repeat', type=int, default=1, help='Timed runs, reinitializing the same scenario each time.')
    p.add_argument('--warmup', type=int, default=0, help='Untimed/discarded warmup runs before measured runs.')
    if mpi:
        p.add_argument('--mode', choices=('blocking', 'nonblocking'), default='blocking')
        p.add_argument('--reduction', choices=('reduce', 'allreduce'), default='reduce')
        p.add_argument('--trace', action='store_true', help='Print row ownership before timing.')
    return p


def config_from_args(args):
    if args.repeat < 1 or args.warmup < 0:
        raise ValueError('repeat must be positive and warmup cannot be negative.')
    config = Config(**{name: getattr(args, name) for name in Config.__dataclass_fields__})
    config.validate()
    return config


def aggregate_runs(result, run_metadata, warmup):
    """Preserve raw timings, then use the median as required by the handout."""
    metadata = result[-1]
    metadata['runs'] = run_metadata
    metadata['repeats'] = len(run_metadata)
    metadata['warmup_runs'] = warmup
    metadata['elapsed_seconds'] = median(run['elapsed_seconds'] for run in run_metadata)
    metadata['phase_seconds'] = {key: median(run['phase_seconds'][key] for run in run_metadata)
                                 for key in metadata['phase_seconds']}
    metadata['aggregation_note'] = 'Median runtime; phase values are separate medians of slowest-rank phase times, not an exact additive decomposition of the median runtime.'
    return result


def hardware_info():
    cpu = platform.processor()
    memory = None
    physical_cores = None
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                               r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                cpu = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
        except OSError:
            pass
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                        ('total_phys', ctypes.c_ulonglong), ('avail_phys', ctypes.c_ulonglong),
                        ('total_page', ctypes.c_ulonglong), ('avail_page', ctypes.c_ulonglong),
                        ('total_virtual', ctypes.c_ulonglong), ('avail_virtual', ctypes.c_ulonglong),
                        ('avail_extended', ctypes.c_ulonglong)]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            memory = status.total_phys
        length = ctypes.c_ulong(0)
        get_topology = ctypes.windll.kernel32.GetLogicalProcessorInformationEx
        get_topology(0, None, ctypes.byref(length))  # RelationProcessorCore = 0.
        if length.value:
            buffer = ctypes.create_string_buffer(length.value)
            if get_topology(0, buffer, ctypes.byref(length)):
                offset = 0
                physical_cores = 0
                while offset < length.value:
                    record_size = int.from_bytes(buffer.raw[offset+4:offset+8], 'little')
                    if record_size < 8:
                        physical_cores = None
                        break
                    physical_cores += 1
                    offset += record_size
    else:
        try:
            memory = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
            lines = Path('/proc/cpuinfo').read_text().splitlines()
            cpu = next(line.split(':', 1)[1].strip() for line in lines if line.startswith('model name'))
            records = Path('/proc/cpuinfo').read_text().split('\n\n')
            pairs = set()
            for record in records:
                fields = dict(line.split(':', 1) for line in record.splitlines() if ':' in line)
                fields = {key.strip(): value.strip() for key, value in fields.items()}
                if 'physical id' in fields and 'core id' in fields:
                    pairs.add((fields['physical id'], fields['core id']))
            physical_cores = len(pairs) or None
        except (OSError, ValueError, StopIteration):
            pass
    return {'cpu': cpu, 'logical_cpus': os.cpu_count(), 'physical_cores': physical_cores,
            'ram_bytes': memory, 'os': platform.platform(), 'python': platform.python_version(),
            'numpy': np.__version__,
            'note': 'Single-host measurements. Physical cores null means not detected; logical CPUs are not physical cores.'}


def save_result(output, config, grid, history, frames, frame_steps, metadata):
    output.mkdir(parents=True, exist_ok=True)
    np.save(output / 'final_grid.npy', grid, allow_pickle=False)
    with (output / 'history.csv').open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['step', 'susceptible', 'infected', 'recovered'])
        writer.writerows(history)
    if frames:
        np.savez_compressed(output / 'snapshots.npz', frames=np.stack(frames),
                            steps=np.array(frame_steps, dtype=np.int64))
    elif (output / 'snapshots.npz').exists():
        (output / 'snapshots.npz').unlink()  # Avoid reusing frames from an older run.
    metadata.update(config=config.dictionary(), checksum=hashlib.sha256(grid.astype('<u2').tobytes()).hexdigest(),
                    final_counts=history[-1][1:], hardware=hardware_info())
    (output / 'result.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(f"{metadata['implementation']}: {config.rows}x{config.cols}, {config.steps} steps, "
          f"{metadata.get('ranks', 1)} rank(s), {metadata['elapsed_seconds']:.6f} s")
    print(f"S/I/R={history[-1][1:]}  SHA256={metadata['checksum'][:16]}  -> {output}")

