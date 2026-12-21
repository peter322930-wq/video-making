"""Offline regression tests using the pack's own code or generated primitives."""

import json
import subprocess as sp
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
import compose
import timeline
import trials


def cmd(script, *args, success=True):
    p = sp.run([sys.executable, SCRIPTS / script, *map(str, args)], capture_output=True, text=True)
    if bool(p.returncode) == success:
        raise AssertionError(f"{args} {p.returncode} {p.stdout} {p.stderr}")
    return p


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


class StudioTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.root = self.work / "fixture"
        self.root.mkdir()
        self.style = timeline.read(SKILL / "assets/style.json")
        self.project = dict(
            schema_version=1,
            title="Regression",
            fps=60,
            cover_frame=22,
            audio=None,
            shots=[
                dict(start=0, end=24, kind="solid", color="ink"),
                dict(start=24, end=60, kind="solid", color="paper", transition="dissolve"),
            ],
            cues=[dict(start=0, end=24, text="PHASE", layout="center")],
        )
        write(self.root / "style.json", self.style)
        write(self.root / "project.json", self.project)
        self.study = self.work / "study.json"
        write(
            self.study,
            dict(schema_version=1, video=dict(cuts_s=[1], shot_duration_s={"median": 1})),
        )

    def test_bad_timing_and_paths(self):
        timeline.load_project(self.root)
        with self.assertRaises(ValueError):
            timeline.asset(self.root, "../study.json")
        self.project["shots"][1]["start"] += 1
        write(self.root / "project.json", self.project)
        with self.assertRaises(ValueError):
            timeline.load_project(self.root)
        self.project["shots"][1]["start"] = 24
        self.project["cues"][0]["end"] = 61
        write(self.root / "project.json", self.project)
        with self.assertRaises(ValueError):
            timeline.load_project(self.root)

    def test_override_transition_length_and_style_limits(self):
        second = self.project["shots"][1]
        second.update(transition="mosaic", transition_frames=36)
        write(self.root / "project.json", self.project)
        p, s = timeline.load_project(self.root)
        part = next(compose.frames(self.root, p, s, 40, 41))[1]
        self.assertEqual(
            part.tobytes(), list(compose.frames(self.root, p, s, 23, 41))[-1][1].tobytes()
        )
        self.assertNotEqual(part.getpixel((0, 0)), part.getpixel((640, 360)))
        for mode, duration in [("cut", 10), ("wipe", 37), ("blinds", 0), ("mosaic", True)]:
            second.update(transition=mode, transition_frames=duration)
            write(self.root / "project.json", self.project)
            with self.assertRaises(ValueError):
                timeline.load_project(self.root)
        for size in (24, 25):
            compose.lettering(self.root, dict(s, caption_px=size), {"text": "subtitle"})
        with self.assertRaises(ValueError):
            timeline.style_ok(self.root, dict(s, crf=0))

    def test_crop_and_all_transitions(self):
        for mode in timeline.TRANSITIONS:
            self.project["shots"][1]["transition"] = mode
            tail = list(compose.frames(self.root, self.project, self.style, 23, 29))[-1][1]
            partial = next(compose.frames(self.root, self.project, self.style, 28, 29))[1]
            self.assertEqual(tail.tobytes(), partial.tobytes())
        for mode in timeline.LAYOUTS:
            x, y, layer = compose.lettering(
                self.root, self.style, {"layout": mode, "text": "QUARTZ"}
            )
            self.assertGreaterEqual(x, self.style["safe_x"])
            self.assertGreaterEqual(y, self.style["safe_y"])
            self.assertLessEqual(x + layer.width, 1280 - self.style["safe_x"])
            self.assertLessEqual(y + layer.height, 720 - self.style["safe_y"])

    def test_review_isolated_accept_reject(self):
        # Synthetic branch tests only. These scores are not an evaluation of a real video.
        ab = self.work / "ab"
        result = trials.experiment(self.root, self.study, ab)
        self.assertEqual(result["after"], 7)
        with self.assertRaises(ValueError):
            trials.decide(self.root, ab, self.work / "skip")
        review = timeline.read(ab / "trial.json")
        review.update(reviewer="fixture", hypothesis="branch test only", decision="accept")
        for window in review["windows"]:
            window["checks"] = dict.fromkeys(window["checks"], True)
            for criterion in window["scores"].values():
                criterion.update(A=1, B=2, frame=window["start"], note="synthetic")
        write(ab / "trial.json", review)
        self.assertEqual(
            trials.decide(self.root, ab, self.work / "approved")["decision"], "accept"
        )
        self.assertTrue((self.work / "approved/accepted.json").exists())
        review["windows"][1]["scores"]["sync"]["B"] = 0
        write(ab / "trial.json", review)
        self.assertEqual(
            trials.decide(self.root, ab, self.work / "regression")["decision"], "keep"
        )
        self.assertFalse((self.work / "regression/accepted.json").exists())
        self.assertEqual(timeline.read(self.root / "style.json"), self.style)
        write(ab / "B.json", {**self.style, "entry_frames": 4})
        with self.assertRaises(ValueError):
            trials.decide(self.root, ab, self.work / "unlocked")

    def test_render_study_and_audit(self):
        out = self.work / "out"
        cmd("studio.py", "render", self.root, "--out", out)
        film = out / "film.mp4"
        report = timeline.read(out / "report.json")
        self.assertEqual(report["frames"], 60)
        self.assertTrue(all(report["checks"].values()))
        cmd("studio.py", "render", self.root, "--out", out, success=False)
        cmd("study.py", film, "--out", self.work / "study")
        obs = timeline.read(self.work / "study/study.json")
        self.assertIsNone(obs["audio"])
        self.assertTrue(any(0.35 <= t <= 0.65 for t in obs["video"]["boundaries_s"]))
        cmd(
            "deliver.py",
            film,
            "--verify-only",
            "--fps",
            "60",
            "--split-mb",
            ".01",
            "--out",
            self.work / "qc",
        )
        self.assertTrue(timeline.read(self.work / "qc/report.json")["verified"])
        cmd(
            "deliver.py",
            film,
            "--verify-only",
            "--fps",
            "30",
            "--out",
            self.work / "bad",
            success=False,
        )

    def test_subtitles_in_isolation(self):
        old = timeline.sha(self.root / "project.json")
        for ext, content in [
            ("srt", "1\r\n00:00:00,000 --> 00:00:00,500\r\nFIRST\r\nLINE"),
            ("lrc", "[00:00.0]FIRST LINE\n[00:00.5]NEXT LINE"),
        ]:
            file = self.work / f"words.{ext}"
            file.write_bytes(content.encode("utf-8-sig"))
            cmd("captions.py", self.root, file, "--out", self.work / ext)
            cue = timeline.read(self.work / ext / "project.json")["cues"][0]
            self.assertEqual((cue["start"], cue["end"], cue["text"]), (0, 30, "FIRST LINE"))
        self.assertEqual(timeline.sha(self.root / "project.json"), old)

    def test_clip_alignment(self):
        source = self.root / "clip.mp4"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=160x90:rate=20:duration=1",
                "-c:v",
                "libx264",
                source,
            ],
            check=True,
        )
        shot = {"kind": "clip", "source": "clip.mp4", "start": 0, "end": 60}
        seq = compose.clip(self.root, shot, 60, 0, 8)
        last = None
        for frame in seq:
            last = frame
        trimmed = list(compose.clip(self.root, shot, 60, 7, 1))[0]
        self.assertEqual(last.tobytes(), trimmed.tobytes())

    def test_demo_cues_and_plate_shapes(self):
        demo = timeline.read(SKILL / "assets/project.json")
        for cue in demo["cues"]:
            compose.lettering(self.root, self.style, cue)
        for shot in demo["shots"]:
            self.assertEqual(shot["end"] - shot["start"], 120)


if __name__ == "__main__":
    unittest.main()
