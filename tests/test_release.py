from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import desktop_engine
import management
import recover
import releases
import showcase


class ReleaseTests(unittest.TestCase):
    def test_update_channels(self):
        def release(tag):
            return {"tag_name": tag, "assets": [{"name": f"CacheFlow-{tag}-windows-x64.exe"}]}

        items = [release("v1.0.4"), release("v1.1.0-beta.2"), release("v1.1.0-beta.10"),
                 {**release("v3.0.0"), "draft": True}, {"tag_name": "v8.0.0"}]
        self.assertEqual(releases.newest(items, "1.0.1"), "v1.0.4")
        self.assertEqual(releases.newest(items, "1.1.0-beta.1"), "v1.1.0-beta.10")
        self.assertIsNone(releases.newest(items, "1.1.0"))
        with self.assertRaises(ValueError):
            releases.open_page("https://example.invalid")

    def test_merge_conflicting_bytes(self):
        with tempfile.TemporaryFile() as out:
            spans = recover.merge(out, [], 4, b"abcd")
            spans = recover.merge(out, spans, 0, b"1234a")
            self.assertEqual(spans, [(0, 8)])
            with self.assertRaises(ValueError):
                recover.merge(out, spans, 5, b"xyz")

    def test_reject_unrelated_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(recover, "DEST", Path(tmp)):
            file = Path(tmp) / "personal.mp4"
            file.write_bytes(b"fixture")
            with patch.object(management, "send2trash") as trash:
                with self.assertRaises(ValueError):
                    management.trash_export(file, management.identity(file))
                trash.assert_not_called()

    def test_demo_preview_and_export(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(showcase, "HOME", Path(tmp)),
              patch.object(recover, "DEST", Path(tmp)), patch.object(recover, "load_local_key",
              side_effect=AssertionError("Showcase accessed a personal key"))):
            library = desktop_engine.Library()
            try:
                view = library.scan()
                self.assertTrue(view["demo"])
                self.assertEqual(len(view["videos"]), 8)
                for item in view["videos"]:
                    request = {"ids":[item["id"]], "generation":view["generation"], "start":0}
                    self.assertTrue(library.preview(request, True).startswith("data:image/jpeg;"))
                self.assertEqual(library.preview(request, False)[4:8], b"ftyp")
                ids = [row["id"] for row in view["videos"][:2]]
                self.assertFalse(view["videos"][0]["complete"])
                request = {"action":"start", "generation":view["generation"], "ids":ids}
                self.assertEqual(library.dispatch(request), 2)
                deadline = time.monotonic() + 90
                while library.running() and time.monotonic() < deadline:
                    time.sleep(.2)
                self.assertFalse(library.running())
                for tag, scene in zip(ids, showcase.SCENES):
                    source = recover.RESOURCES / "showcase/media" / (scene[0]+".mp4")
                    output = recover.DEST / f"Telegram-{tag}.mp4"
                    self.assertEqual(source.read_bytes(), output.read_bytes())
                library.scan()
                with self.assertRaises(ValueError):
                    library.dispatch(request)
                request["generation"] = library.generation
                self.assertEqual(library.dispatch(request), 0)
            finally:
                library.close()
