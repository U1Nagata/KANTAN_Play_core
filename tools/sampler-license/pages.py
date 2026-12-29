"""Assemble a Pages artifact without changing the beta build/test inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs"
PREFIX = "https://u1nagata.github.io/KANTAN_Play_core/firmware/"


BETA_USB = "KANTAN_Sampler_CoreS3_full.bin"
BETA_SHA256 = "7eebfff737439cf583c28ff6a949a46a40ed9f9c41c4722da610b0f935f44b87"


def build(docs, output):
    if output.exists() or docs.resolve() in output.resolve().parents:
        raise ValueError("Choose a new directory outside docs")
    folder = docs / "firmware"
    catalog = json.loads((folder / "catalog.json").read_text())
    sampler, = [x for x in catalog["firmware"] if x["app"] == "sampler"]
    if sampler["id"] == "kantan-sampler-current":
        shutil.copytree(docs, output)
        return
    if sampler["id"] != "sampler-migration" or sampler["version"] != "0.9.8":
        raise ValueError("Review the new Sampler distribution route before deploying")
    url = sampler["url"]["cores3"]
    name = url.split("/")[-1]
    if url != PREFIX + name or not name.startswith("sampler-migration-") or not name.endswith(".bin"):
        raise ValueError("Invalid bridge URL")
    image = (folder / name).read_bytes()
    expected = "sampler-migration-" + hashlib.sha256(image).hexdigest()[:16] + ".bin"
    if (name != expected or b"https://update.kantan-play.com/v1/install/image\0" not in image
            or b"KANTAN/Sampler/v1" in image):
        raise ValueError("Expected the public factory bridge")
    # Freeze the final USB trial independently of the factory Wi-Fi bridge.
    manifest = json.loads((docs / "manifest_sampler.json").read_text())
    parts = [{"path": "firmware/" + BETA_USB + "?v=0.9.41", "offset": 0}]
    if (manifest.get("version") != "0.9.41"
            or manifest.get("builds") != [{"chipFamily": "ESP32-S3", "parts": parts}]
            or hashlib.sha256((folder / BETA_USB).read_bytes()).hexdigest() != BETA_SHA256):
        raise ValueError("Expected the archived 0.9.41 USB beta")

    def omit(parent, names):
        if Path(parent) == folder:
            return {n for n in names if n not in (name, BETA_USB) and n.endswith(".bin")
                    and n.startswith(("KANTAN_Sampler_", "sampler-migration-"))}
        return set()
    shutil.copytree(docs, output, ignore=omit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(DOCS, parser.parse_args().output)
