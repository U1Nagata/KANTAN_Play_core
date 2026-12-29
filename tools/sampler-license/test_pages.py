import hashlib
import json
from pathlib import Path
import tempfile
from unittest import TestCase

from pages import build, PREFIX, DOCS, BETA_USB


class PagesTest(TestCase):
    def test_cutover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            firmware = docs / "firmware"
            firmware.mkdir(parents=True)
            for file in ("sampler.html", "manifest_sampler.json", "index.html"):
                (docs / file).write_text("original")
            beta = firmware / "KANTAN_Sampler_CoreS3_full_0.4.0.bin"
            beta.write_bytes(b"old")
            core = firmware / "KANTAN_Play_CoreS3_OTA.bin"
            core.write_bytes(b"sequencer")
            catalog = firmware / "catalog.json"
            item = {"app": "sampler", "id": "kantan-sampler-current"}
            catalog.write_text(json.dumps({"firmware": [item]}))
            build(docs, root / "old")
            self.assertEqual((root / "old/sampler.html").read_text(), "original")
            self.assertTrue((root / "old/firmware" / beta.name).exists())
            data = b"https://update.kantan-play.com/v1/install/image\0"
            name = "sampler-migration-" + hashlib.sha256(data).hexdigest()[:16] + ".bin"
            item.update(id="sampler-migration", version="0.9.8", url={"cores3": PREFIX + name})
            catalog.write_text(json.dumps({"firmware": [item]}))
            (firmware / name).write_bytes(data + b"wrong")
            with self.assertRaises(ValueError):
                build(docs, root / "bad")
            (firmware / name).write_bytes(data)
            for file in ("sampler.html", "manifest_sampler.json"):
                (docs / file).write_bytes((DOCS / file).read_bytes())
            ota = firmware / "KANTAN_Sampler_CoreS3_OTA.bin"
            ota.write_bytes(b"not for distribution")
            (firmware / BETA_USB).write_bytes(b"different build")
            with self.assertRaises(ValueError):
                build(docs, root / "unexpected")
            (firmware / BETA_USB).write_bytes((DOCS / "firmware" / BETA_USB).read_bytes())
            out = root / "new"
            build(docs, out)
            self.assertEqual((out / "firmware" / name).read_bytes(), data)
            self.assertEqual((out / "firmware" / core.name).read_bytes(), core.read_bytes())
            self.assertFalse((out / "firmware" / beta.name).exists())
            self.assertTrue(beta.exists())
            self.assertIn("kantan-play.com/sampler/update/", (out / "sampler.html").read_text())
            self.assertTrue((out / "manifest_sampler.json").exists())
            self.assertTrue((out / "firmware" / BETA_USB).exists())
            self.assertFalse((out / "firmware" / ota.name).exists())
            self.assertIn("12月28日", (out / "sampler.html").read_text())
            self.assertEqual((out / "firmware/catalog.json").read_bytes(), catalog.read_bytes())
            (docs / "manifest_sampler.json").write_text("{}")
            with self.assertRaises(ValueError):
                build(docs, root / "bad-manifest")
