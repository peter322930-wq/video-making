"""C delivery style tests with fictional data and no model calls."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import compose
import intro
import site_script
import story
import timeline
import voice_style


class ConversationalStyle(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("VIDEO_STUDIO_STYLE", None)

    def test_punctuation_is_idempotent_and_literal_is_exact(self):
        text = "你想想看這兩張卡片放在一起才看得出來嗎"
        out = voice_style.spoken_text(text)
        self.assertEqual(out, "你想想看，這兩張卡片放在一起，才看得出來嗎？")
        self.assertEqual(out, voice_style.spoken_text(out))
        two = "打開頁面之後才知道進入內頁就能看到清單"
        prepared = voice_style.spoken_text(two)
        self.assertEqual(prepared, voice_style.spoken_text(prepared))
        for exact in ["請點「下星期才知道」", "Version 2.35", "3.5 公里，約 12 分鐘。"]:
            self.assertEqual(voice_style.spoken_text(exact), exact)
        os.environ["VIDEO_STUDIO_STYLE"] = "literal"
        self.assertEqual(text, voice_style.spoken_text(text))
        os.environ["VIDEO_STUDIO_STYLE"] = "typo"
        with self.assertRaisesRegex(ValueError, "VIDEO_STUDIO_STYLE"):
            voice_style.spoken_text(text)

    def test_generated_narration_matches_captions_and_keeps_labels(self):
        for topic in intro.STORIES:
            for presentation in ["standard", "story"]:
                with self.subTest(topic=topic, presentation=presentation):
                    root = self.root / (topic + presentation)
                    root.mkdir()
                    with patch("narration.voice_samples", return_value=np.zeros(144000)) as synth:
                        intro.build(root, topic, presentation, speaker=object())
                    project, style = timeline.load_project(root)
                    core = project["shots"][2:-1] if presentation == "story" else project["shots"]
                    self.assertEqual(
                        [s["event"] for s in core], [s[0] for s in intro.STORIES[topic]]
                    )
                    self.assertCountEqual(
                        [call.args[1] for call in synth.call_args_list],
                        [cue["text"] for cue in project["cues"]],
                    )
                    self.assertIn("？", "".join(c["text"] for c in project["cues"][:2]))
                    for cue in project["cues"]:
                        if compose.font_path(root, style, cue["text"]):
                            compose.lettering(root, style, cue)

    def test_literal_and_silent_preserve_original_copy(self):
        for style, speaker in [("literal", object()), ("c", None)]:
            root = self.root / style
            root.mkdir()
            with (
                patch.dict(os.environ, VIDEO_STUDIO_STYLE=style),
                patch("narration.voice_samples", return_value=np.zeros(144000)),
            ):
                intro.build(root, "industry", speaker=speaker)
            project, _ = timeline.load_project(root)
            self.assertEqual(
                [c["text"] for c in project["cues"]],
                [line for _, line in intro.STORIES["industry"]],
            )

    def test_site_callback_requires_a_verified_navigation(self):
        scenes = [
            dict(kind="start", title="手作工坊"),
            dict(kind="link", label="課程表"),
            dict(kind="page", heading="本月課程", summary="週六上午有木工課。"),
        ]
        self.assertNotIn("？", site_script.draft(scenes[:1])[0]["text"])
        plain = site_script.draft(scenes)
        self.assertIn("？", plain[0]["text"])
        self.assertIn("課程表", plain[1]["text"])
        self.assertIn("週六上午", plain[2]["text"])
        acted = site_script.draft(scenes, story=True)
        self.assertNotIn("？", acted[1]["text"])
        fallback = story.prompt_for_site(scenes[:2], conversational=True)
        self.assertNotIn("課程表", str(fallback))
        lines = story.prompt_for_site(scenes, conversational=True)
        self.assertIn("課程表", lines["ending"][0])
        with patch.dict(os.environ, VIDEO_STUDIO_STYLE="literal"):
            self.assertNotEqual(plain, site_script.draft(scenes))

    def test_authored_dialogue_is_not_rewritten(self):
        data = dict(
            question=["欸，幾點了？"],
            reply=[{"text": "5:03", "spoken": "五點三分"}],
            ending=["謝謝！"],
        )
        src = self.root / "lines.json"
        timeline.save(src, data)
        self.assertEqual(story.dialogue_file(self.root, "company", src, voiced=True), data)
        self.assertEqual(story.dialogue_file(self.root, "company", voiced=True), data)
