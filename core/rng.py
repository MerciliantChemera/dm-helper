"""Low-level random number generator.

Only provides raw primitives: randint, choice, seed.
Dice notation and expression evaluation live in core.expression.
"""

import random as _random


class RNG:
    def __init__(self, seed: int | None = None):
        self.seed = seed
        self._rng = _random.Random(seed)

    def randint(self, a: int, b: int) -> int:
        return self._rng.randint(a, b)

    def choice(self, seq):
        return self._rng.choice(seq)

    def reseed(self, seed: int | None) -> None:
        self.seed = seed
        self._rng = _random.Random(seed)
