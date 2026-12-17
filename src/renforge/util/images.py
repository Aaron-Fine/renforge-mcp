"""Keep gameplay images small enough for common MCP event limits."""
from __future__ import annotations

import io
import struct

MCP_PNG_MAX_BYTES = 384 * 1024

# IEND has no data, so its whole chunk is fixed: length 0, type, CRC-32 of "IEND".
_PNG_IEND = b"\x00\x00\x00\x00IEND\xaeB`\x82"


def bounded_png(png: bytes) -> tuple[bytes, dict]:
    """Return ``png`` at most ``MCP_PNG_MAX_BYTES`` long, with its size metadata.

    A PNG under the limit comes back unchanged. A larger one is fitted within
    1280x1280 and shrunk until it fits. The metadata gives ``width`` and
    ``height`` (of the returned image), ``original_width``/``original_height``
    and ``scaled``. Data that is not a whole PNG (no image header, a missing
    or corrupt chunk, pixel data that does not decode, an end chunk that is
    missing, cut short or corrupt, or bytes after it) raises ValueError,
    whatever its size.
    """
    from PIL import Image

    if len(png) < 24 or png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR":
        raise ValueError("not a PNG image")
    if not png.endswith(_PNG_IEND):
        # Pillow stops at the IEND type and does not read its CRC, so a cut or
        # damaged end chunk passes verify(), load() and convert().
        raise ValueError("not a whole PNG image: no intact IEND chunk at its end")
    if len(png) <= MCP_PNG_MAX_BYTES:
        try:
            with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
                # Reads every chunk to IEND and checks its CRC, without decoding.
                image.verify()
            with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
                # verify() leaves the image unusable and does not inflate the
                # pixels; decoding them catches image data that is corrupt
                # under correct CRCs.
                image.load()
        except Exception as exc:
            raise ValueError("not a whole PNG image: %s" % exc) from exc
        width, height = struct.unpack(">II", png[16:24])
        return png, {"width": width, "height": height,
                     "original_width": width, "original_height": height,
                     "scaled": False}

    try:
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            # As for a small image: every chunk to IEND, with its CRC.
            image.verify()
        with Image.open(io.BytesIO(png), formats=["PNG"]) as source:
            image = source.convert("RGB")
    except Exception as exc:
        raise ValueError("not a whole PNG image: %s" % exc) from exc
    original_width, original_height = image.size
    image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    while True:
        output = io.BytesIO()
        # optimize=True tries every filter at zlib level 9: about 8x slower
        # for ~6% less, and observations wait on it (2.7 s per 1080p frame).
        image.save(output, format="PNG", compress_level=6)
        data = output.getvalue()
        if len(data) <= MCP_PNG_MAX_BYTES:
            return data, {"width": image.width, "height": image.height,
                          "original_width": original_width, "original_height": original_height,
                          "scaled": image.size != (original_width, original_height)}
        # PNG size grows with the pixel count: aim just under the limit.
        factor = min(0.9, max(0.5, (MCP_PNG_MAX_BYTES / len(data)) ** 0.5 * 0.95))
        image = image.resize((max(1, int(image.width * factor)), max(1, int(image.height * factor))),
                             Image.Resampling.LANCZOS)
