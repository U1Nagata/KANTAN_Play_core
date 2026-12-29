"""Assemble a Pages artifact without changing the beta build/test inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs"
PREFIX = "https://u1nagata.github.io/KANTAN_Play_core/firmware/"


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
    # Exclude all historical Sampler USB and OTA binaries from the artifact.
    # Never delete repository files. Keep the Sequencer and File Editor intact.
    def omit(parent, names):
        if Path(parent) == docs:
            return {"sampler.html", "manifest_sampler.json"}
        if Path(parent) == folder:
            return {n for n in names if n != name and n.endswith(".bin")
                    and n.startswith(("KANTAN_Sampler_", "sampler-migration-"))}
        return set()
    shutil.copytree(docs, output, ignore=omit)
    shutil.copyfile(HERE / "beta-closed.html", output / "sampler.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(DOCS, parser.parse_args().output)
