"""Shared synchronous SIR grid rules. No MPI code belongs in this file."""
from dataclasses import asdict, dataclass
import numpy as np


@dataclass(frozen=True)
class Config:
    rows: int = 256
    cols: int = 256
    steps: int = 80
    seed: int = 334
    beta: float = 0.28
    recovery_steps: int = 8
    initial_infected: float = 0.002
    stats_every: int = 1
    snapshot_every: int = 0

    def validate(self):
        if self.rows < 1 or self.cols < 1 or self.rows * self.cols >= 2**32:
            raise ValueError('Grid dimensions must be positive and contain fewer than 2^32 cells.')
        if not 0 <= self.steps <= 1_000_000:
            raise ValueError('steps must be between 0 and 1000000.')
        if not 0 <= self.seed < 2**32:
            raise ValueError('seed must fit an unsigned 32-bit integer.')
        if not 1 <= self.recovery_steps <= 65533:
            raise ValueError('recovery-steps must be in [1, 65533].')
        if not 0 <= self.beta <= 1 or not 0 <= self.initial_infected <= 1:
            raise ValueError('beta and initial-infected must lie in [0, 1].')
        if self.stats_every < 1 or self.snapshot_every < 0:
            raise ValueError('stats-every must be positive; snapshot-every cannot be negative.')

    def dictionary(self):
        return asdict(self)


def partition_rows(rows, size):
    """First rows % size ranks own one extra row; reject empty partitions."""
    if size < 1 or size > rows:
        raise ValueError('Use at least one rank and no more ranks than grid rows.')
    quotient, remainder = divmod(rows, size)
    counts = [quotient + (rank < remainder) for rank in range(size)]
    starts = [rank * quotient + min(rank, remainder) for rank in range(size)]
    return counts, starts


def cell_ids(config, start, count):
    return np.arange(start * config.cols, (start + count) * config.cols,
                     dtype=np.uint32).reshape(count, config.cols)


def random_words(ids, step, seed, salt=0):
    """Stateless 32-bit avalanche hash, NOT a per-rank random stream.

    Adapted mixing constants: Chris Wellons' lowbias32 hash,
    https://github.com/skeeto/hash-prospector . Not a cryptographic RNG.
    Global cell ID + time + seed identifies each draw, independent of ranks.
    """
    x = ids ^ np.uint32(seed) ^ np.uint32(salt) ^ np.uint32((step * 0x9E3779B9) & 0xFFFFFFFF)
    x = (x ^ (x >> np.uint32(16))) * np.uint32(0x7FEB352D)
    x = (x ^ (x >> np.uint32(15))) * np.uint32(0x846CA68B)
    return x ^ (x >> np.uint32(16))


def initial_grid(config, start=0, count=None):
    if count is None:
        count = config.rows
    ids = cell_ids(config, start, count)
    # Separate salt keeps initialization draws separate from infection draws.
    draws = random_words(ids, 0, config.seed, salt=0xA511E9B3).astype(np.uint64)
    return (draws < int(config.initial_infected * 2**32)).astype(np.uint16)


def infection_thresholds(config):
    # A susceptible cell escapes n independent infected contacts with (1-beta)^n.
    return np.array([int((1 - (1 - config.beta)**n) * 2**32)
                     for n in range(5)], dtype=np.uint64)


def update_rows(old, new, ids, first, stop, step, config, thresholds):
    """Update padded local rows [first, stop), reading only OLD, writing NEW.

    Row 0 and row -1 are halos; columns 0 and -1 are fixed outer boundaries.
    The half-open interval makes interior and edge work disjoint.
    """
    if first >= stop:
        return
    center = old[first:stop, 1:-1]
    neighbors = np.zeros(center.shape, dtype=np.uint8)
    for neighbor in (old[first-1:stop-1, 1:-1], old[first+1:stop+1, 1:-1],
                     old[first:stop, :-2], old[first:stop, 2:]):
        neighbors += (neighbor > 0) & (neighbor <= config.recovery_steps)
    infected = (center > 0) & (center <= config.recovery_steps)
    out = new[first:stop, 1:-1]
    out[:] = center
    out[infected] += 1  # Last infectious age advances to recovered code D+1.
    draws = random_words(ids[first-1:stop-1], step, config.seed).astype(np.uint64)
    out[(center == 0) & (draws < thresholds[neighbors])] = 1


def population_counts(grid, config):
    s = int(np.count_nonzero(grid == 0))
    i = int(np.count_nonzero((grid > 0) & (grid <= config.recovery_steps)))
    return np.array([s, i, grid.size - s - i], dtype=np.int64)


def categories(grid, config):
    """Small display encoding: susceptible=0, infected=1, recovered=2."""
    return np.where(grid == 0, 0, np.where(grid <= config.recovery_steps, 1, 2)).astype(np.uint8)


def sample_due(step, every, final_step):
    return step == 0 or step == final_step or (every > 0 and step % every == 0)

