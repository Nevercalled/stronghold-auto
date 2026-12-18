import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from vision import inspect


class VisionTest(unittest.TestCase):
    def test_unrelated_image(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "blank.png"
            for size in [(800,360), (1080,1920), (1600,900)]:
                Image.new("RGB", size).save(path)
                self.assertEqual(inspect(path), {"page":"unknown"})

    @unittest.skipUnless(Path("captures/1797226294039475000.png").exists(), "local handset replay")
    def test_handset(self):
        for stamp, page in [(1797219455304243000, "joint"),
                            (1797225789980246000, "solo"),
                            (1797225930351354000, "unknown"),
                            (1797226258326206000, "direction")]:
            self.assertEqual(inspect(f"captures/{stamp}.png")["page"], page)
        for stamp, slot, gold in [(1797225942071971000,"bison","6"),
                                  (1797225969225538000,"confirm","6"),
                                  (1797225997821812000,"empty","4"),
                                  (1797226156004329000,"empty","4"),
                                  (1797226294039475000,"empty","4")]:
            self.assertEqual(inspect(f"captures/{stamp}.png"),
                             {"page":"shop","slot4":slot,"gold":gold})

    @unittest.skipUnless(Path("captures/1797225942071971000.png").exists(), "local phone replay")
    def test_batch_replay_includes_phone_shop(self):
        from replay import screenshots
        event = next(e for e in screenshots(Path("captures"))
                     if e["file"] == "1797225942071971000.png")
        self.assertEqual(event["observation"]["page"], "shop")
        self.assertEqual(event["observation"]["gold"], "6")
        self.assertEqual(event["action"], "observe")

    @unittest.skipUnless(Path("captures/1797230677968402000.png").exists(), "local phone replay")
    def test_phone_dialogs_are_not_shops(self):
        from vision import inspect_replay
        for stamp, page in [(1797225969225538000, "confirm"),
                            (1797229620688777000, "confirm"),
                            (1797230677968402000, "confirm"),
                            (1797230054136084000, "upgrade_confirm"),
                            (1797229803182373000, "reward_confirm"),
                            (1797229627584081000, "reward"),
                            (1797225942071971000, "shop")]:
            with self.subTest(stamp=stamp):
                self.assertEqual(inspect_replay(f"captures/{stamp}.png")["page"], page)

    def test_replay_page_labels(self):
        import csv
        from vision import inspect_replay
        with Path("samples/frames.csv").open(encoding="utf8") as manifest:
            rows = list(csv.DictReader(manifest))
        if not all((Path("captures") / row["file"]).is_file() for row in rows):
            self.skipTest("local annotated phone captures")
        for row in rows:
            expected = row["page"]
            if expected in ("system", "transition", "loading"):
                expected = "unknown"
            with self.subTest(frame=row["id"]):
                self.assertEqual(inspect_replay(Path("captures") / row["file"])["page"], expected)
