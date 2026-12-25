"""Offline analysis of the two immutable API 37.2 captures from run 51736489618."""
from pathlib import Path
import json
import re
import runpy
import sys
import tempfile
import zipfile

api = runpy.run_path(str(Path(__file__).with_name("capture-android-framework.py")))
limits = api["Limits"]()
identity = api["identity"]
expected_jar = "129867d34efd7c92fbee3dc136ab45842b2372b5f9dc7ea5ad5497bad829af40"
expected_dex = "45d303b0f90534d27ef579261f037ae50667486f824a2ac97779f7d977a62607"


def inspect(root):
    captures = []
    for folder in (root, root / "no-trigger-control"):
        jar, = folder.glob("framework-static.*/framework-binary-*/services.jar")
        digest = identity(jar, limits.jar_bytes)["sha256"]
        if digest != expected_jar:
            raise ValueError("unexpected framework capture")
        captures.append(str(jar.relative_to(root)))
    with zipfile.ZipFile(jar) as archive:
        entry, = api["archive_dex_entries"](archive, limits)
        data = archive.read(entry)
    import hashlib
    if hashlib.sha256(data).hexdigest() != expected_dex:
        raise ValueError("unexpected DEX")
    header = api["dex_header"](data)
    counts = [item["classes"] for item in header["members"]]
    if counts != [6957, 6969, 6055]:
        raise ValueError("unexpected class counts")
    return data, dict(captures=captures, archiveSHA256=digest, dexSHA256=expected_dex,
                      header=header, status="headers-only", originalAcceptance=False)


def replay(root, tool):
    data, receipt = inspect(root)
    revision = (tool.parent / "source.properties").read_text()
    if re.findall(r"(?m)^Pkg\.Revision\s*=\s*([^\r\n]+)", revision) != ["37.0.0"]:
        raise ValueError("Build Tools 37.0.0 required")
    receipt["dexdump"] = identity(tool, limits.tool_bytes)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "classes.dex"
        path.write_bytes(data)
        # Keep the container intact. Members can share data at absolute offsets.
        result = api["bounded_command"]([str(tool), "-d", str(path)], work, "dump",
                                        90, limits.total_disassembly_bytes, limits.stderr_bytes)
        receipt["command"] = result
        if result["status"] != "completed" or result["stderr"]["bytes"]:
            raise ValueError(result)
        with (Path(work) / result["stdout"]["file"]).open("rb") as stream:
            classes = sum(re.match(rb"\s*Class descriptor\s*:", line) is not None for line in stream)
        if classes != sum(part["classes"] for part in receipt["header"]["members"]):
            raise ValueError(f"disassembled {classes} classes, expected 19981")
        if identity(tool, limits.tool_bytes) != receipt["dexdump"]:
            raise ValueError("tool changed")
    receipt.update(status="completed-static-replay", disassembledClasses=classes)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
