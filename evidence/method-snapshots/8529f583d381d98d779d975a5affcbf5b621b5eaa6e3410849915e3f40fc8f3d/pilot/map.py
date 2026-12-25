"""Exact publisher PGM bytes and documented ROS trinary occupancy semantics."""

import math
import json

from .contract import ROOT, digest


def pgm(raw):
    position = 0

    def token():
        nonlocal position
        while position < len(raw):
            if raw[position] == 35:
                end = raw.find(b"\n", position)
                if end < 0:
                    raise ValueError("Unterminated PGM comment")
                position = end + 1
            elif raw[position] in b" \t\r\n":
                position += 1
            else:
                break
        start = position
        while position < len(raw) and raw[position] not in b" \t\r\n#":
            position += 1
        if start == position:
            raise ValueError("Truncated PGM header")
        return raw[start:position]

    if token() != b"P5":
        raise ValueError("Expected binary PGM")
    width, height, maximum = (int(token()) for _ in range(3))
    if not (1 <= width <= 512 and 1 <= height <= 512 and maximum == 255):
        raise ValueError("Unsupported PGM dimensions or sample range")
    if position >= len(raw) or raw[position] not in b" \t\r\n":
        raise ValueError("Missing PGM raster separator")
    position += 1
    pixels = raw[position:]
    if len(pixels) != width * height:
        raise ValueError("PGM raster length mismatch")
    return width, height, pixels


class Map:
    def __init__(self):
        folder = ROOT / "sources/nav2"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        files = {}
        for item in manifest["files"]:
            raw = (folder / item["file"]).read_bytes()
            if digest(raw) != item["sha256"] or len(raw) != item["bytes"]:
                raise ValueError("Publisher source integrity failure")
            files[item["file"]] = raw
        self.width, self.height, pixels = pgm(files["tb3_sandbox.pgm"])
        self.sha256 = digest(files["tb3_sandbox.pgm"])
        self.metadata_sha256 = digest(files["tb3_sandbox.yaml"])
        # Exact hash-bound publisher YAML declares this profile. No inferred scale.
        self.resolution, self.origin = 0.05, (-10.0, -10.0)
        expected = {
            "resolution: 0.050000",
            "origin: [-10.000000, -10.000000, 0.000000]",
            "negate: 0",
            "occupied_thresh: 0.65",
            "free_thresh: 0.196",
        }
        if not expected <= set(files["tb3_sandbox.yaml"].decode().splitlines()):
            raise ValueError("Unexpected publisher map profile")
        self.cells = []
        for y in range(self.height - 1, -1, -1):
            for sample in pixels[y * self.width : (y + 1) * self.width]:
                occupied = (255 - sample) / 255
                self.cells.append(
                    100 if occupied > 0.65 else 0 if occupied < 0.196 else -1
                )

    def cell(self, x, y):
        ix = math.floor((x - self.origin[0]) / self.resolution)
        iy = math.floor((y - self.origin[1]) / self.resolution)
        if not (0 <= ix < self.width and 0 <= iy < self.height):
            return -1
        return self.cells[iy * self.width + ix]

    def clearance(self, x, y, limit=0.6):
        """Exact distance to occupied/unknown cell rectangles, capped at limit."""
        r, (ox, oy) = self.resolution, self.origin
        left, bottom = ox, oy
        right, top = ox + self.width * r, oy + self.height * r
        result = min(limit, x - left, right - x, y - bottom, top - y)
        if result <= 0:
            return 0.0
        x0, x1 = (
            max(0, math.floor((x - limit - ox) / r)),
            min(self.width - 1, math.floor((x + limit - ox) / r)),
        )
        y0, y1 = (
            max(0, math.floor((y - limit - oy) / r)),
            min(self.height - 1, math.floor((y + limit - oy) / r)),
        )
        for iy in range(y0, y1 + 1):
            for ix in range(x0, x1 + 1):
                if self.cells[iy * self.width + ix] != 0:
                    dx = max(ox + ix * r - x, 0, x - (ox + (ix + 1) * r))
                    dy = max(oy + iy * r - y, 0, y - (oy + (iy + 1) * r))
                    result = min(result, math.hypot(dx, dy))
        return result

    def describe(self):
        return {
            "source": "Nav2 tb3_sandbox simulation map",
            "source_sha256": self.sha256,
            "metadata_sha256": self.metadata_sha256,
            "width": self.width,
            "height": self.height,
            "resolution": self.resolution,
            "origin": list(self.origin),
            "cells": self.cells,
            "unknown_policy": "Blocked for planning and plant collision checks",
        }
