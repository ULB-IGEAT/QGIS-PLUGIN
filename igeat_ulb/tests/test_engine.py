import csv
import tempfile
import unittest
from pathlib import Path
import numpy as np
from igeat_ulb.engine import distance_matrix, gravity, Cancelled, validate_size
from igeat_ulb.matrix_io import read_matrix


def scalar_reference(s, d, distances, power=2, max_iter=100, delta=.001, improvement=.0001):
    """Independent literal loop translation of R/gravity.R."""
    flows = [[s[i]*d[j]/distances[i][j]**power for j in range(len(d))] for i in range(len(s))]
    residual = float("inf")
    previous = float("inf")
    n = 0
    while residual > delta and n < max_iter:
        n += 1
        for i in range(len(s)):
            row_total = sum(flows[i])
            flows[i] = [f*s[i]/row_total for f in flows[i]]
        for j in range(len(d)):
            col_total = sum(row[j] for row in flows)
            for i in range(len(s)):
                flows[i][j] = flows[i][j]*d[j]/col_total
        residual = sum(abs(sum(row)-s[i]) for i,row in enumerate(flows))
        if n>1 and previous != float("inf") and (previous-residual)/previous < improvement:
            break
        previous = residual
    return np.array(flows), n, residual


class EngineTests(unittest.TestCase):
    def test_distance_floor(self):
        actual = distance_matrix([[0,0],[300,400]], [[0,0],[600,800]], 400)
        np.testing.assert_array_equal(actual, [[400,1000],[500,500]])

    def test_scalar_reference(self):
        for s,d in [([17, 33, 50],[25,45,30]), ([3,4,10],[25,45,30])]:
            distances = [[400.,1300.,2700.],[700.,400.,1500.],[2000.,800.,400.]]
            expected, n, residual = scalar_reference(s,d,distances)
            actual = gravity(s,d,distances)
            np.testing.assert_allclose(actual.flows, expected, rtol=1e-12, atol=1e-12)
            self.assertEqual(actual.iterations, n)
            self.assertAlmostEqual(actual.delta_row,residual,places=10)
            np.testing.assert_allclose(actual.demand_allocated, d, rtol=1e-12)
            np.testing.assert_allclose(actual.demand_mean, (expected*np.array(distances)).sum(0)/d)
            np.testing.assert_allclose(actual.supply_mean, (expected*np.array(distances)).sum(1)/s)

    def test_unequal_and_balance(self):
        s,d,dist=[1.,2.],[20.,40.],[[400.,1000.],[1000.,400.]]
        a=gravity(s,d,dist)
        self.assertFalse(a.converged)
        self.assertAlmostEqual(a.delta_row,57.)
        b=gravity(s,d,dist,balance_supply=True)
        self.assertTrue(b.converged)
        np.testing.assert_allclose(b.supply_target,[20,40])
        np.testing.assert_allclose(b.supply_allocated,[20,40],atol=.001)
        np.testing.assert_allclose(b.demand_allocated,d)

    def test_max_iter(self):
        a=gravity([30.,70.],[60.,40.],[[400.,1000.],[1000.,400.]],max_iter=1)
        self.assertEqual(a.iterations,1)
        self.assertFalse(a.converged)

    def test_validation_cancel(self):
        with self.assertRaises(ValueError): gravity([0],[1],[[1]])
        with self.assertRaises(ValueError): distance_matrix([[0,0]],[[1,1]],0)
        with self.assertRaises(ValueError): validate_size(5001,1000)
        with self.assertRaises(Cancelled): gravity([1],[1],[[1]],cancel=lambda:True)

    def test_csv_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"m.csv"
            p.write_text("supply_id,demand_id,distance_m\ns2,d2,9\ns1,d2,4\ns2,d1,2\ns1,d1,0\n")
            np.testing.assert_array_equal(read_matrix(p,["s1","s2"],["d1","d2"],1),[[1,4],[2,9]])
            with p.open("a") as f: f.write("s2,d1,7\n")
            with self.assertRaises(ValueError): read_matrix(p,["s1","s2"],["d1","d2"],1)


if __name__ == "__main__":
    unittest.main()
