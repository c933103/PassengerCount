"""Offline analysis of the two immutable API 37.2 captures from run 51736489618."""
from pathlib import Path
import json
import hashlib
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
    if hashlib.sha256(data).hexdigest() != expected_dex:
        raise ValueError("unexpected DEX")
    header = api["dex_header"](data)
    counts = [item["classes"] for item in header["members"]]
    if counts != [6957, 6969, 6055]:
        raise ValueError("unexpected class counts")
    return jar, dict(captures=captures, archiveSHA256=digest, dexSHA256=expected_dex,
                      header=header, status="headers-only", originalAcceptance=False)


def replay(root, tool):
    jar, receipt = inspect(root)
    with tempfile.TemporaryDirectory() as work:
        # Only device transport is simulated. The original captured bytes, collector,
        # installed SDK tool, timeouts, output budgets and status handling are real.
        shim = Path(work) / "archive-adb"
        shim.write_text("""#!/usr/bin/env python3
import hashlib, shutil, sys
from pathlib import Path
jar = Path(__file__).with_name("services.jar")
remote = "/system/framework/services.jar"
args = sys.argv[1:]
if args == ["-s", "archive-replay", "shell", "sha256sum", remote]:
    print(hashlib.sha256(jar.read_bytes()).hexdigest(), remote, sep="  ")
elif len(args) == 5 and args[:4] == ["-s", "archive-replay", "pull", remote]:
    shutil.copyfile(jar, args[4])
else:
    sys.exit(2)
""")
        shim.chmod(0o700)
        (Path(work) / "services.jar").symlink_to(jar.resolve())
        dest, code = api["collect"]("archive-replay", work, tool, str(shim))
        result = json.loads((dest / "receipt.json").read_text())
        if code or result["status"] != "complete-static-analysis":
            raise ValueError(result.get("failure", result["status"]))
        dex, = result["dexFiles"]
        if dex["disassembledClasses"] != 19981 or result["archive"]["sha256"] != expected_jar:
            raise ValueError("incomplete replay")
        # dexdump includes the path in its banners. Compare all output bytes
        # after replacing only the literal input path on each side.
        direct = Path(work) / "classes.dex"
        direct.write_bytes((dest / "classes.dex").read_bytes())
        check = api["bounded_command"]([str(tool), "-d", str(direct)], work, "direct",
                                       90, limits.total_disassembly_bytes, limits.stderr_bytes)
        if check["status"] != "completed" or check["stderr"]["bytes"]:
            raise ValueError(check["status"])

        def normalized(path, source):
            name = bytes(source)
            count, digest = 0, hashlib.sha256()
            with path.open("rb") as stream:
                for line in stream:
                    count += line.count(name)
                    digest.update(line.replace(name, b"classes.dex"))
            return {"pathMentions": count, "sha256": digest.hexdigest()}

        left = normalized(dest / dex["disassembly"]["file"], dest / "classes.dex")
        right = normalized(Path(work) / check["stdout"]["file"], direct)
        if left != right or not left["pathMentions"]:
            raise ValueError((left, right))
        receipt.update(normalized=left, direct=check["stdout"])
        receipt.update(transport="archived inputs only", status="completed-static-replay",
                       tool=result["hostTool"], disassembly=dex["disassembly"],
                       disassembledClasses=dex["disassembledClasses"])
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
