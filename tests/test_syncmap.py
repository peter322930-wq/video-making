"""Deterministic, synthetic tests for the optional rhythm report."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
from syncmap import analyze


class SyncMapTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hits = Path(folder.name) / "onsets.tsv"
        self.study = {
            "window": {"start_s": 30, "duration_s": 16},
            "audio": {"onset_step_s": 0.01, "tempo_candidates": []},
            "video": {"sample_fps": 60, "avg_frame_rate": "30/1", "cuts_s": [30.08, 38.1]},
        }

    def run_map(self, times):
        self.hits.write_text(
            "seconds\tstrength\n" + "".join(f"{t:.4f}\t1\n" for t in times), encoding="utf-8"
        )
        result = analyze(self.study, self.hits, 60)
        json.dumps(result, allow_nan=False)
        return result

    def test_absolute_times_nearest_sign_and_gradual(self):
        video = self.study["video"]
        video.update(gradual_s=[30.3], boundaries_s=[30.08, 30.3, 38.1])
        result = self.run_map([29.7, 30.1, 30.25, 38.04, 46])
        a, b, c = result["boundaries"]
        self.assertEqual((a["frame"], a["onset_frame"], a["delta_ms"]), (1805, 1806, -20))
        self.assertEqual((b["kind"], b["delta_ms"], b["match"]), ("gradual", 50, "near"))
        self.assertEqual((c["delta_ms"], c["match"]), (60, "distant"))
        self.assertIsNone(c["pulse_delta_ms"])
        self.assertEqual(result["summary"]["hit_count"], 3)
        self.assertEqual(result["timing_resolution_ms"], 33.33)

    def test_silence_and_missing_audio_track(self):
        self.study["video"]["sample_fps"] = 12
        silent = self.run_map([])
        self.assertTrue(silent["coarse_sampling"])
        self.assertIsNone(silent["summary"]["median_abs_delta_ms"])
        self.assertIsNone(silent["boundaries"][0]["delta_ms"])
        self.study["audio"] = None
        self.hits.unlink()
        self.assertEqual(analyze(self.study, self.hits, 60), silent)

    def test_density_baseline_counts_overlapping_intervals_once(self):
        result = self.run_map([30, 30.08, 45.99])
        self.assertAlmostEqual(
            result["summary"]["uniform_within_50ms_fraction"], 0.19 / 16, places=4
        )
        self.assertIsNone(result["pulse"])

    def test_slow_pulse_drift_and_ambiguous_counts(self):
        self.study["audio"]["tempo_candidates"] = [
            {"bpm": 60, "first_pulse_s": 30.1, "alternative_counts_bpm": [120]}
        ]
        result = self.run_map([30.08 + i for i in range(8)] + [38.12 + i for i in range(8)])
        self.assertEqual(result["pulse"]["bpm"], 60)
        self.assertEqual(result["pulse"]["alternative_counts_bpm"], [120])
        self.assertEqual([s["drift_ms"] for s in result["sections"]], [-20, 20])
        self.assertEqual(result["boundaries"][1]["pulse_delta_ms"], -20)
        self.assertEqual(result["summary"]["supported_sections"], 2)

    def test_weak_phase_and_sparse_tail_do_not_extrapolate(self):
        self.study["video"] = None
        self.study["audio"]["tempo_candidates"] = [{"bpm": 60, "first_pulse_s": 30}]
        result = self.run_map([30 + i * 0.5 for i in range(16)] + [38, 39])
        self.assertEqual(result["boundaries"], [])
        self.assertEqual([s["phase_status"] for s in result["sections"]], ["weak", "sparse"])
        self.assertTrue(all(s["drift_ms"] is None for s in result["sections"]))

    def test_no_drift_claim_for_single_section(self):
        self.study["window"]["duration_s"] = 8
        self.study["audio"]["tempo_candidates"] = [{"bpm": 60, "first_pulse_s": 30.1}]
        result = self.run_map([30.1 + i for i in range(8)])
        self.assertIsNone(result["sections"][0]["drift_ms"])
        self.assertEqual(result["boundaries"][0]["pulse_delta_ms"], -20)

    def test_reject_bad_frame_rate_and_nonmonotonic_hits(self):
        with self.assertRaises(ValueError):
            self.run_map([31, 30])
        with self.assertRaises(ValueError):
            analyze(self.study, self.hits, 0)
