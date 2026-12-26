from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

k = pytest.importorskip("kestrel_py")


@pytest.mark.parametrize("motors", [False, True])
def test_array_step_and_scan_match_python_rows(motors):
    a, b = [k.World("", 42, [(0., 0.), (10., 0.)]) for _ in range(2)]
    u = np.full((2, 4), .52) if motors else np.array([[0., 0., -1.], [1., 0., -2.]])
    for _ in range(10):
        rows = a.step(u.tolist(), 20, motors)
        state = b.step_array(u, 20, motors)
        expected = [[*s["p"], *s["v"], *s["attitude"], *s["gyro"], *s["accel"],
                     s["charge"], s["ground"], s["saturated"]] for s in rows]
        np.testing.assert_array_equal(state, expected)
        assert state.flags.c_contiguous and a.sample() == b.sample()
    rays = np.array([[0., 0., 1.], [0., 1., 0.]])
    for ref, got in zip(a.scan(1, rays), b.scan_array(1, rays)):
        np.testing.assert_array_equal(ref, got)
        assert got.flags.c_contiguous
    for bad in (np.ones((1, 3)), np.zeros(3), np.full((2, 3), np.nan)):
        with pytest.raises(ValueError):
            b.step_array(bad)
    assert a.time == b.time
    with pytest.raises(ValueError):
        b.scan_array(0, np.zeros((2, 4)))


def test_independent_worlds_repeat_across_threads():
    def flight(seed):
        w = k.World("", seed, [(0., 0.)])
        for _ in range(4):
            w.step_array(np.array([[0., 0., -1.]]), 200)
        return w.sample()

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(flight, range(4))) == [flight(i) for i in range(4)]
