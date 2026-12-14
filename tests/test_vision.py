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
