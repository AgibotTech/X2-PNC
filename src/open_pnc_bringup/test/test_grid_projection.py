"""Known perception cells override the base map; unknown cells leave memory alone."""
import unittest

import numpy as np

from open_pnc_bringup.grid_projection import project_cells


class PerceptionPriorityTest(unittest.TestCase):
    def project(self, base, source, origin=(0., 0., 0.)):
        return project_cells(
            base, np.zeros(2), np.eye(2), 1.,
            source, np.array(origin), np.eye(3), 1.)

    def test_free_observations_clear_walls_and_obstacles_override_free_space(self):
        base = np.array([[100, 0, -1]], dtype=np.int8)
        indices, values = self.project(base, np.array([[0, 100, 0]], dtype=np.int8))
        np.testing.assert_array_equal(indices, [0, 1, 2])
        np.testing.assert_array_equal(values, [0, 100, 0])
        # Projection must preserve the base map for expiry restoration.
        np.testing.assert_array_equal(base, [[100, 0, -1]])

    def test_unknown_and_intermediate_cells_do_not_refresh_observations(self):
        base = np.full((1, 3), 100, dtype=np.int8)
        indices, values = self.project(base, np.array([[-1, 50, 0]], dtype=np.int8))
        np.testing.assert_array_equal(indices, [2])
        np.testing.assert_array_equal(values, [0])

    def test_updates_are_limited_to_source_coverage(self):
        base = np.full((4, 4), 100, dtype=np.int8)
        indices, values = self.project(
            base, np.zeros((2, 2), dtype=np.int8), origin=(1., 1., 0.))
        np.testing.assert_array_equal(indices, [5, 6, 9, 10])
        np.testing.assert_array_equal(values, [0, 0, 0, 0])


if __name__ == '__main__':
    unittest.main()
