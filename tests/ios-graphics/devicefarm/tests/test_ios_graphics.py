"""UIScene device regression. Appium + TotalCross Documents + PNG validation."""
import base64
import json
import os
from pathlib import Path
import re
import struct
import time
import unittest
import zlib

from appium import webdriver
from appium.options.ios import XCUITestOptions

OUT = Path(os.environ.get("DEVICEFARM_LOG_DIR", "/tmp"))
OUT.mkdir(parents=True, exist_ok=True)
TRACE_NAME = "tc-ios-graphics-report.log"
NATIVE_TRACE_NAME = "tc-ios-native-graphics.log"
PALETTE = {
    "initial": {"red": (255, 0, 0), "green": (0, 255, 0),
                "blue": (0, 0, 255), "yellow": (255, 255, 0)},
    "updated": {"cyan": (0, 255, 255), "magenta": (255, 0, 255),
                "orange": (255, 200, 0), "purple": (132, 60, 220)},
}


def save(name, value):
    (OUT / name).write_text(value, encoding="utf-8", errors="replace")


def iter_png_sampled_rgb(data):
    """Decode PNG RGB/RGBA 8-bit noninterlaced pixel samples (no dependencies).

    Decode all rows to handle PNG's differential filtering; sample about a
    90x90 grid to avoid keeping a second full-size pixel buffer in memory.
    """
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Appium screenshot is not PNG")
    pos = 8
    compressed = []
    width = height = channels = None
    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        name = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if name == b"IHDR":
            width, height, depth, kind, cm, fm, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or kind not in (2, 6) or interlace != 0:
                raise ValueError("Unsupported PNG encoding: bit=%s color=%s interlace=%s"
                                 % (depth, kind, interlace))
            channels = 4 if kind == 6 else 3
        elif name == b"IDAT":
            compressed.append(body)
        elif name == b"IEND":
            break
    if not width or not height or not compressed:
        raise ValueError("PNG missing dimensions or pixel data")
    decoded = zlib.decompress(b"".join(compressed))
    stride = width * channels
    if len(decoded) != (stride + 1) * height:
        raise ValueError("Unexpected PNG decompressed size")
    previous = bytearray(stride)
    xstep = max(1, width // 90)
    ystep = max(1, height // 90)
    offset = 0
    for y in range(height):
        kind = decoded[offset]
        current = bytearray(decoded[offset + 1:offset + 1 + stride])
        offset += stride + 1
        if kind == 1:
            for i in range(channels, stride):
                current[i] = (current[i] + current[i - channels]) & 255
        elif kind == 2:
            for i in range(stride):
                current[i] = (current[i] + previous[i]) & 255
        elif kind == 3:
            for i in range(stride):
                current[i] = (current[i] + ((current[i - channels] if i >= channels else 0)
                                             + previous[i]) // 2) & 255
        elif kind == 4:
            for i in range(stride):
                a = current[i - channels] if i >= channels else 0
                b = previous[i]
                c = previous[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
                current[i] = (current[i] + pred) & 255
        elif kind != 0:
            raise ValueError("Unsupported PNG scanline filter: " + str(kind))
        if y % ystep == 0:
            for x in range(0, width, xstep):
                i = x * channels
                yield width, height, (current[i], current[i + 1], current[i + 2])
        previous = current


def png_metrics(data, stage):
    colors = PALETTE[stage]
    hits = {name: 0 for name in colors}
    samples = colored = bright = dark = 0
    width = height = 0
    for width, height, (r, g, b) in iter_png_sampled_rgb(data):
        samples += 1
        if max(r, g, b) - min(r, g, b) > 85:
            colored += 1
        if max(r, g, b) >= 110:
            bright += 1
        if max(r, g, b) < 30:
            dark += 1
        for name, expected in colors.items():
            if max(abs(r - expected[0]), abs(g - expected[1]), abs(b - expected[2])) <= 45:
                hits[name] += 1
    # Distinct palette colors in multiple independent sample points are much
    # stronger evidence than "onPaint returned" or the Device Farm PASS flag.
    has_all_colors = min(hits.values()) >= max(10, int(samples * 0.004))
    visible = bright >= samples * 0.18 and colored >= samples * 0.03
    return {
        "stage": stage, "width": width, "height": height,
        "sampledPixels": samples, "brightFraction": round(bright / samples, 4),
        "colorfulFraction": round(colored / samples, 4),
        "darkFraction": round(dark / samples, 4),
        "expectedColorHits": hits,
        "allExpectedColorsVisible": has_all_colors,
        "significantVisibleContent": visible,
        "pass": has_all_colors and visible,
    }


def installed_bundle(driver):
    apps = driver.execute_script("mobile: listApps", {
        "applicationType": "User",
        "returnAttributes": ["CFBundleIdentifier", "CFBundleName",
                             "CFBundleDisplayName", "UIFileSharingEnabled"],
    })

    if not isinstance(apps, dict):
        raise RuntimeError("Unexpected installed-app listing")
    candidates = [(bundle, meta) for bundle, meta in apps.items()
                  if isinstance(meta, dict) and meta.get("UIFileSharingEnabled") is True]
    match = [(bundle, meta) for bundle, meta in candidates
             if bundle == "com.application.name" or
             "graphics" in (bundle + " " + str(meta.get("CFBundleName") or "")).lower()]
    if len(match) == 1:
        return match[0][0]
    raise RuntimeError("Missing or ambiguous probe")


def pull_trace(driver, bundle):
    b64 = driver.execute_script("mobile: pullFile", {
        "remotePath": "@%s:documents/%s" % (bundle, TRACE_NAME),
    })
    if not isinstance(b64, str):
        raise ValueError("pullFile returned non-base64 payload")
    contents = base64.b64decode(b64, validate=True).decode("utf-8", errors="replace")
    save(TRACE_NAME, contents)
    events = []
    for line in contents.splitlines():
        if line.startswith("TC_GRAPHICS_JSON "):
            events.append(json.loads(line[len("TC_GRAPHICS_JSON "):]))
    save("ios-graphics-events.json", json.dumps(events, indent=2))
    return events



def state(events):
    row = events[-1]["detail"].split(",", 7)
    assert len(row) == 8
    return [int(x) for x in row[:7]] + row[7:]


class SceneTest(unittest.TestCase):
    def test_scene(self):
        options = XCUITestOptions()
        options.platform_name = "iOS"
        options.automation_name = "XCUITest"
        options.set_capability("appium:autoLaunch", False)
        d = webdriver.Remote("http://127.0.0.1:4723", options=options)
        self.addCleanup(d.quit)
        report = []
        self.addCleanup(lambda: save("scene.json", json.dumps(report, indent=2)))
        bundle = installed_bundle(d)
        report.append({"T01": bundle})
        session = None

        def check(label, cycles, taps, text="", fresh=False):
            nonlocal session
            deadline = time.monotonic() + (30 if fresh else 9)
            error = "missing frame"
            while time.monotonic() < deadline:
                time.sleep(.5)
                png = d.get_screenshot_as_png()
                (OUT / (label + ".png")).write_bytes(png)
                try:
                    events = pull_trace(d, bundle)
                    st = state(events)
                    self.assertEqual(st[1:5], [1, cycles, cycles, taps])
                    self.assertEqual(st[-1].lower(), text)
                    self.assertEqual(sum(e["stage"] == "startup" for e in events), 1)
                    for name in ("min", "restore"):
                        self.assertEqual(sum(e["stage"] == name for e in events), cycles)
                    if fresh:
                        self.assertNotEqual(st[0], session)
                    else:
                        self.assertEqual(st[0], session)
                    metrics = png_metrics(png, "updated" if taps % 2 else "initial")
                    self.assertTrue(metrics["pass"], metrics)
                    if events[-1]["stage"] == "tap":
                        self.assertAlmostEqual(st[5] / st[6], metrics["width"] / metrics["height"], delta=.18)
                    session = st[0]
                    report.append(dict(step=label, state=st, png=metrics, elapsed=time.monotonic()-start))
                    save(label + ".json", json.dumps(events))
                    return
                except Exception as exc:
                    error = str(exc)
            self.fail(label + " " + error)

        def tap(y=.35):
            size = d.get_window_size()
            d.execute_script("mobile: tap", {"x": int(size["width"]*.5), "y": int(size["height"]*y)})

        def launch(label):
            d.terminate_app(bundle)
            self.assertLessEqual(d.query_app_state(bundle), 1)
            begin = time.monotonic()
            d.activate_app(bundle)
            check(label, 0, 0, fresh=True)
            report.append({"launchThroughVerificationSeconds": time.monotonic()-begin})

        start = time.monotonic()
        launch("T02")
        tap()
        check("T03", 0, 1)
        for i in range(1, 4):
            d.execute_script("mobile: pressButton", {"name": "home"})
            time.sleep(1.3)
            self.assertIn(d.query_app_state(bundle), (2, 3))
            d.activate_app(bundle)
            check("T04-return-%s" % i, i, i)
            tap()
            check("T04-tap-%s" % i, i, i+1)
        for n, orientation in enumerate(("LANDSCAPE", "PORTRAIT"), 5):
            d.orientation = orientation
            time.sleep(1.5)
            self.assertEqual(d.orientation, orientation)
            size = d.get_window_size()
            self.assertEqual(size["width"] > size["height"], n == 5)
            tap()
            check("T05-" + orientation, 3, n)
        tap(.25)
        time.sleep(1)
        self.assertTrue(d.is_keyboard_shown())
        (OUT/"T06-keyboard.png").write_bytes(d.get_screenshot_as_png())
        d.execute_script("mobile: keys", {"keys": list("scene")})
        tap()
        check("T06", 3, 7, "scene")
        self.assertFalse(d.is_keyboard_shown())
        tap()
        check("T06-again", 3, 8, "scene")
        launch("T07")
        tap()
        check("T07-tap", 0, 1)
        report.append({"T08": "review device logs, video and crash reports separately"})
