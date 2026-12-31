"""The space between solids: boxes, pipes and ducts, apart, touching and overlapping."""
import math

import pytest

from solids import box, duct, gap, meeting, near, pipe


def test_boxes_side_by_side_corner_to_corner_and_overlapping():
    a = box(0, 0, 0, 1, 1, 1)
    assert gap(a, box(3, 0, 0, 1, 1, 1)) == pytest.approx(2)
    assert gap(a, box(4, 5, 0, 1, 1, 1)) == pytest.approx(5)                    # corner to corner: 3, 4, 5
    assert gap(a, box(1, 0, 0, 1, 1, 1)) == pytest.approx(0, abs=1e-9)
    assert gap(a, box(0.7, 0, 0, 1, 1, 1)) == pytest.approx(-0.3)               # 0.3 is the shortest way out


def test_pipes_crossing_parallel_and_end_to_end():
    a = pipe((0, 0, 0), (10, 0, 0), 0.4)
    assert gap(a, pipe((5, -5, 1), (5, 5, 1), 0.6)) == pytest.approx(1 - 0.2 - 0.3)
    assert gap(a, pipe((0, 2, 0), (10, 2, 0), 0.4)) == pytest.approx(1.6)
    assert gap(a, pipe((13, 4, 0), (20, 4, 0), 0.0)) == pytest.approx(5 - 0.2)
    assert gap(a, pipe((5, -5, 0), (5, 5, 0), 0.4)) == pytest.approx(-0.4)      # through each other


def test_a_pipe_over_and_through_a_duct_bank():
    bank = duct((0, 0, -1), (10, 0, -1), 0.6, 0.5)                              # top at -0.75
    assert gap(bank, pipe((5, -5, -0.4), (5, 5, -0.4), 0.3)) == pytest.approx(0.2)
    assert gap(bank, pipe((5, -5, -0.8), (5, 5, -0.8), 0.3)) == pytest.approx(-0.2)
    assert gap(pipe((5, -5, -0.8), (5, 5, -0.8), 0.3), bank) == pytest.approx(-0.2)


def test_slanting_ducts():
    level, steep = duct((0, 0, 0), (10, 0, 0), 1, 1), duct((0, 5, 0), (10, 5, 10), 1, 1)
    assert gap(level, steep) == pytest.approx(4)
    up = duct((0, 0, 0), (0, 0, 5), 2, 1)                                       # straight up: its width is along x
    assert up.bounds() == (pytest.approx((-1, -0.5, 0)), pytest.approx((1, 0.5, 5)))


def test_a_duct_can_be_made_longer_to_fill_a_bend():
    assert duct((0, 0, 0), (4, 0, 0), 1, 1, before=0.5, after=1).bounds()[0][0] == pytest.approx(-0.5)
    assert duct((0, 0, 0), (4, 0, 0), 1, 1, before=0.5, after=1).bounds()[1][0] == pytest.approx(5)


def test_the_quick_test_never_hides_something_close():
    a, b = box(0, 0, 0, 1, 1, 1), box(2, 0, 0, 1, 1, 1)
    assert not near(a, b) and near(a, b, reach=1) and gap(a, b) == pytest.approx(1)
    assert meeting(a, b) == pytest.approx((1.5, 0.5, 0.5))
    assert len(a.edges()) == 12 and all(math.dist(*e) == pytest.approx(1) for e in a.edges())


def test_a_duct_that_turns_up_keeps_its_width_across_the_way_it_came():
    low, high = duct((0, 0, 0), (0, 0, 5), 2, 1, turned=(1, 0, 0)).bounds()                                  # it came along x
    assert (high[0] - low[0], high[1] - low[1]) == pytest.approx((1, 2))
