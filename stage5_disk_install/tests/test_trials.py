import unittest
import numpy as np
from stage5_disk_install.prepare_trials import descent

class DescentTests(unittest.TestCase):
    def test_smooth_descent_keeps_left_arm_and_grasp(self):
        start = np.zeros(20)
        start[6] = start[13] = 1
        start[15] = -1
        goal = start.copy()
        goal[7:10] = (.1, -.02, -.08)
        rows = descent(start, goal, 100)
        np.testing.assert_allclose(rows[-1, 7:14], goal[7:14])
        np.testing.assert_allclose(rows[:, :7], np.repeat(start[None, :7], 100, axis=0))
        self.assertTrue(np.all(rows[:, 15] < 0))
        self.assertTrue(np.all(np.diff(rows[:, 9]) <= 0))
        np.testing.assert_allclose(np.linalg.norm(rows[:, 10:14], axis=1), 1)
        self.assertLess(np.max(np.linalg.norm(np.diff(rows[:, 7:10], axis=0), axis=1)), .002)

    def test_slow_descent_reduces_largest_step(self):
        start = np.zeros(20)
        start[6] = start[13] = 1
        goal = start.copy()
        goal[9] = -.12
        fast = descent(start, goal, 100)
        slow = descent(start, goal, 250)
        self.assertLess(np.max(np.abs(np.diff(slow[:,9]))),np.max(np.abs(np.diff(fast[:,9]))))

if __name__ == '__main__':
    unittest.main()
