import unittest

import numpy as np

from experiment.controls import sparse_reconstruct
from experiment.metrics import cosine_rows, seed_ci, summarize
from experiment.models import keep_topk
from experiment.prepare import split_validation, stratified_split
from experiment.textutil import is_cognate, is_garbage


class CoreTest(unittest.TestCase):
    def test_garbage_and_cognates(self):
        self.assertTrue(is_garbage("ааа"))
        self.assertFalse(is_garbage("дом"))
        self.assertTrue(is_cognate("стол", "столик"))
        self.assertFalse(is_cognate("вода", "водить"))

    def test_split_is_deterministic(self):
        freqs = np.linspace(10, 1, 200)
        a_train, a_test = stratified_split(200, freqs, seed=42)
        b_train, b_test = stratified_split(200, freqs, seed=42)
        np.testing.assert_array_equal(a_train, b_train)
        np.testing.assert_array_equal(a_test, b_test)
        self.assertEqual(len(set(a_train) & set(a_test)), 0)
        fit, val = split_validation(a_train, freqs, seed=43, ratio=0.15)
        self.assertEqual(len(set(fit) & set(val)), 0)
        self.assertEqual(len(fit) + len(val), len(a_train))

    def test_topk_keeps_largest(self):
        weights = np.array([[0.1, 0.9, 0.2, 0.0]], dtype=np.float32)
        kept = keep_topk(weights, 1, signed=False)
        self.assertEqual(int(np.argmax(kept[0])), 1)
        self.assertEqual(int(np.sum(kept > 0)), 1)

    def test_sparse_reconstruction_improves_with_k(self):
        rng = np.random.default_rng(0)
        atoms = rng.normal(size=(12, 8)).astype(np.float32)
        target = (atoms[1] * 0.8 + atoms[4] * 0.5 + atoms[7] * 0.2)[None, :]
        recon1, _ = sparse_reconstruct(target, atoms, 1)
        recon3, _ = sparse_reconstruct(target, atoms, 3)
        c1 = float(cosine_rows(recon1, target)[0])
        c3 = float(cosine_rows(recon3, target)[0])
        self.assertGreaterEqual(c3 + 1e-5, c1)

    def test_seed_ci(self):
        ci = seed_ci([0.4, 0.5, 0.6, 0.5, 0.45])
        self.assertEqual(ci["n"], 5)
        self.assertLess(ci["low"], ci["mean"])
        self.assertGreater(ci["high"], ci["mean"])

    def test_expressed_criterion(self):
        cos = np.array([0.7, 0.7, 0.2])
        ranks = np.array([1, 20, 1])
        summary = summarize(cos, ranks)
        self.assertAlmostEqual(summary["expressed_share"], 1 / 3, places=3)


if __name__ == "__main__":
    unittest.main()
