"""Small independent scalar oracle catches bugs shared by both fast versions."""
import unittest
import numpy as np
from model import Config, initial_grid, partition_rows, random_words
from serial import simulate


def scalar_word(cell, step, seed, salt=0):
    mask = 0xFFFFFFFF
    x = cell ^ seed ^ salt ^ ((step * 0x9E3779B9) & mask)
    x = ((x ^ (x >> 16)) * 0x7FEB352D) & mask
    x = ((x ^ (x >> 15)) * 0x846CA68B) & mask
    return x ^ (x >> 16)


def oracle(config):
    grid = [[int(scalar_word(r * config.cols + c, 0, config.seed, 0xA511E9B3)
                 < int(config.initial_infected * 2**32)) for c in range(config.cols)]
            for r in range(config.rows)]
    history = []
    for step in range(config.steps + 1):
        values = [value for row in grid for value in row]
        counts = [sum(v == 0 for v in values),
                  sum(1 <= v <= config.recovery_steps for v in values),
                  sum(v == config.recovery_steps + 1 for v in values)]
        history.append([step, *counts])
        if step == config.steps:
            break
        new = [row.copy() for row in grid]
        for r in range(config.rows):
            for c in range(config.cols):
                value = grid[r][c]
                if 1 <= value <= config.recovery_steps:
                    new[r][c] = value + 1
                elif value == 0:
                    n = sum(1 for rr, cc in ((r-1, c), (r+1, c), (r, c-1), (r, c+1))
                            if 0 <= rr < config.rows and 0 <= cc < config.cols
                            and 1 <= grid[rr][cc] <= config.recovery_steps)
                    threshold = int((1 - (1 - config.beta)**n) * 2**32)
                    if scalar_word(r * config.cols + c, step, config.seed) < threshold:
                        new[r][c] = 1
        grid = new
    return np.array(grid, dtype=np.uint16), history


class ModelTests(unittest.TestCase):
    def test_vectorized_against_scalar_oracle(self):
        for rows, cols in ((1, 1), (1, 9), (8, 1), (7, 11)):
            for beta in (0.0, 0.28, 1.0):
                with self.subTest(rows=rows, cols=cols, beta=beta):
                    config = Config(rows=rows, cols=cols, steps=12, initial_infected=0.3,
                                    beta=beta, recovery_steps=3)
                    grid, history, *_ = simulate(config)
                    expected_grid, expected_history = oracle(config)
                    self.assertEqual(history, expected_history)
                    np.testing.assert_array_equal(grid, expected_grid)

    def test_initialization_independent_of_partition(self):
        config = Config(rows=17, cols=13)
        counts, starts = partition_rows(17, 8)
        joined = np.concatenate([initial_grid(config, start, count)
                                 for start, count in zip(starts, counts)])
        np.testing.assert_array_equal(initial_grid(config), joined)

    def test_partition_coverage_and_rejection(self):
        counts, starts = partition_rows(17, 8)
        self.assertEqual(counts, [3, 2, 2, 2, 2, 2, 2, 2])
        self.assertEqual(starts, [0, 3, 5, 7, 9, 11, 13, 15])
        with self.assertRaises(ValueError):
            partition_rows(3, 4)

    def test_zero_and_full_infection(self):
        for fraction in (0.0, 1.0):
            config = Config(rows=5, cols=7, steps=6, recovery_steps=2, initial_infected=fraction)
            grid, history, *_ = simulate(config)
            self.assertTrue(np.all(grid == (0 if fraction == 0 else 3)))
            self.assertTrue(all(sum(row[1:]) == 35 for row in history))

    def test_hash_overflow_matches_python_modular_arithmetic(self):
        ids = np.array([0, 1, 2**31, 2**32-1], dtype=np.uint32)
        actual = random_words(ids, 1_000_000, 2**32-1)
        self.assertEqual(actual.tolist(), [scalar_word(int(v), 1_000_000, 2**32-1) for v in ids])


if __name__ == '__main__':
    unittest.main()

