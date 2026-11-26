"""
Download a π (pi) symbol icon and convert to multi-resolution .ico.
No external dependencies — uses urllib + struct.
"""
import struct
import urllib.request
import os
import json

OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pi_manager.ico")

# Download sources (PNG icons with π symbol)
SOURCES = [
    # icons8 pi — π symbol in colored circle
    {
        "url": "https://img.icons8.com/color/480/pi.png",
        "label": "icons8-pi-color-480",
    },
    # flaticon pi symbol
    {
        "url": "https://cdn-icons-png.flaticon.com/512/5722/5722524.png",
        "label": "flaticon-pi-512",
    },
    # icons8 pi flat version
    {
        "url": "https://img.icons8.com/fluency/256/pi.png",
        "label": "icons8-pi-fluency-256",
    },
    # simple pi icon
    {
        "url": "https://img.icons8.com/ios/452/pi.png",
        "label": "icons8-pi-ios-452",
    },
]


def download_png(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def png_to_ico(png_data: bytes) -> bytes:
    """Wrap a single PNG as a valid ICO file."""
    import io

    # Parse PNG dimensions
    if png_data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a valid PNG")

    # IHDR is at offset 8+4+4=16 (after signature, length, type)
    ihdr = png_data[16:24]
    width = struct.unpack(">I", png_data[16:20])[0]
    height = struct.unpack(">I", png_data[20:24])[0]

    # ICO header: reserved(2) + type(2) + count(2)
    header = struct.pack("<HHH", 0, 1, 1)

    # Directory entry
    w = min(width, 256)  # 0 = 256 in ICO spec
    h = min(height, 256)
    if w >= 256:
        w = 0
    if h >= 256:
        h = 0
    data_offset = 6 + 16  # header + 1 entry
    data_size = len(png_data)

    entry = struct.pack(
        "<BBBBHHII",
        w, h, 0, 0, 1, 32, data_size, data_offset,
    )

    return header + entry + png_data


def make_multi_ico(png_list: list[bytes]) -> bytes:
    """Create ICO with multiple PNG images at different sizes."""
    header = struct.pack("<HHH", 0, 1, len(png_list))
    entries = b""
    img_data = b""
    offset = 6 + 16 * len(png_list)

    for png in png_list:
        size = len(png)
        # Parse dimensions
        w_raw = struct.unpack(">I", png[16:20])[0]
        h_raw = struct.unpack(">I", png[20:24])[0]
        w = min(w_raw, 256)
        h = min(h_raw, 256)
        if w >= 256:
            w = 0
        if h >= 256:
            h = 0

        entries += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, size, offset)
        img_data += png
        offset += size

    return header + entries + img_data


def main():
    print("Downloading π icons...")
    pngs = []
    for src in SOURCES:
        try:
            print(f"  {src['label']} ... ", end="", flush=True)
            data = download_png(src["url"])
            print(f"{len(data)} bytes OK")
            pngs.append(data)
        except Exception as e:
            print(f"FAILED: {e}")

    if not pngs:
        print("No icons downloaded!")
        return 1

    if len(pngs) == 1:
        ico = png_to_ico(pngs[0])
    else:
        ico = make_multi_ico(pngs)

    with open(OUTPUT, "wb") as f:
        f.write(ico)
    print(f"\nSaved: {OUTPUT} ({len(ico)} bytes, {len(pngs)} resolutions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
