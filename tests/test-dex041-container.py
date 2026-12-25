import importlib.util
import hashlib
from pathlib import Path
import struct
import sys
import unittest
import zlib

spec = importlib.util.spec_from_file_location("framework", Path(__file__).resolve().parents[1] / "scripts/capture-android-framework.py")
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def member(count, index, version=b"041", **overrides):
    size = 120 if version == b"041" else 112
    data = bytearray(size)
    data[:8] = b"dex\n" + version + b"\0"
    struct.pack_into("<III", data, 32, overrides.get("size", size), size, 0x12345678)
    if size == 120:
        struct.pack_into("<II", data, 112, overrides.get("total", count*size), overrides.get("offset", index*size))
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return data


class TestContainer(unittest.TestCase):
    def test_legacy(self):
        for version in (b"035", b"037", b"038", b"039", b"040"):
            self.assertEqual(m.dex_header(member(1, 0, version))["version"], version.decode())

    def test_offsets(self):
        data = b"".join(member(3, n) for n in range(3))
        self.assertEqual([p["offset"] for p in m.dex_header(data)["members"]], [0, 120, 240])
        self.assertEqual(len(m.dex_header(member(1, 0))["members"]), 1)

    def test_invalid_members(self):
        for bad in (dict(total=120), dict(offset=0), dict(size=0), dict(size=124)):
            with self.assertRaises(m.Incomplete):
                m.dex_header(member(2, 0)+member(2, 1, **bad))
        data = member(2, 0)+member(2, 1)
        for pos in [8, 12, 120, 128, 132, 228]:
            bad = data.copy()
            bad[pos] ^= 1
            with self.assertRaises(m.Incomplete):
                m.dex_header(bad)
        for bad in [data[:-1], data+b"x", data[:120], member(1, 0, b"042"),
                    b"".join(member(65, n) for n in range(65))]:
            with self.assertRaises(m.Incomplete):
                m.dex_header(bad)


if __name__ == "__main__":
    unittest.main()
