from collections import Counter
from itertools import pairwise

import numpy as np

from tools.validation.phase5.paced import command, design, probe


def test_counterbalance_and_writer_is_the_only_toggle():
    a, b = (list(design(host, 4)) for host in ("elab1", "elab3"))
    assert len(a) == len(b) == 32
    transitions = Counter()
    for index in range(0, 32, 8):
        group = a[index : index + 8]
        assert len({r["seed"] for r in group}) == 1
        transitions.update(pairwise([c["rooms"] for c in group[::2]]))
        for one, two in zip(group, reversed(b[index : index + 8]), strict=True):
            assert dict(one, host="elab3") == two
        for left, right in zip(group[::2], group[1::2], strict=True):
            on, off = (left, right) if left["record"] else (right, left)
            assert command(on, "out") == command(off, "out") + ["--record"]
    assert len(transitions) == 12 and set(transitions.values()) == {1}
    assert len({r["seed"] for r in a}) == 4


def test_fresh_inputs_and_no_four_second_loop():
    x = probe(101, 0, 8)
    assert np.array_equal(x, probe(101, 0, 8))
    for y in [probe(102, 0, 8), probe(101, 1, 8)]:
        assert not np.array_equal(x, y)
    assert not np.array_equal(x[:64000], x[64000:])
