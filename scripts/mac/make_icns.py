#!/usr/bin/env python3
"""Generate pi_manager.icns from pi_manager.ico (or fallback PNG)."""
import os
import struct
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(ROOT))
ICO = os.path.join(PROJECT, "pi_manager.ico")
ICNS = os.path.join(PROJECT, "pi_manager.icns")


def ico_to_pngs(ico_path, out_dir):
    """Extract 256x256 (or largest) PNG from ICO container if present."""
    try:
        with open(ico_path, "rb") as f:
            data = f.read()
        if data[:4] != b"\x00\x00\x01\x00":
            return []
        count = struct.unpack("<H", data[4:6])[0]
        pngs = []
        for i in range(count):
            off = struct.unpack("<I", data[18 + i * 16 + 8: 18 + i * 16 + 12])[0]
            size = struct.unpack("<I", data[18 + i * 16 + 12: 18 + i * 16 + 16])[0]
            chunk = data[off:off + size]
            if chunk[:8] == b"\x89PNG\r\n\x1a\n":
                w = struct.unpack(">I", chunk[16:20])[0]
                pngs.append((w, chunk))
        pngs.sort(reverse=True)
        if pngs:
            best = pngs[0][1]
            path = os.path.join(out_dir, "icon_256.png")
            with open(path, "wb") as f:
                f.write(best)
            return [path]
    except Exception as e:
        print(f"  [warn] ICO extraction failed: {e}")
    return []


def main():
    tmp = tempfile.mkdtemp(prefix="pi_icns_")
    iconset = os.path.join(tmp, "icon.iconset")
    os.makedirs(iconset, exist_ok=True)

    srcs = ico_to_pngs(ICO, tmp)
    if not srcs:
        print("  [info] No PNG in .ico, generating simple icon via sips? Skipping icns.")
        shutil.rmtree(tmp)
        return 1

    # sips resize to required sizes
    base = srcs[0]
    sizes = [16, 32, 64, 128, 256, 512, 1024]
    for s in sizes:
        out = os.path.join(iconset, f"icon_{s}x{s}.png")
        subprocess.run(["sips", "-z", str(s), str(s), base, "--out", out],
                       check=True, capture_output=True)
        if s * 2 <= 1024:
            out2 = os.path.join(iconset, f"icon_{s}x{s}@2x.png")
            subprocess.run(["sips", "-z", str(s * 2), str(s * 2), base, "--out", out2],
                           check=True, capture_output=True)

    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", ICNS], check=True)
    print(f"  ✅ icns created: {ICNS}")
    shutil.rmtree(tmp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
