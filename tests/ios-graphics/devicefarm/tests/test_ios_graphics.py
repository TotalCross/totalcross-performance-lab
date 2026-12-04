# Copyright (c) 2026 TotalCross Platform
# SPDX-License-Identifier: MIT
"""Focused physical iOS check for cooperative POSIX worker shutdown.

The deployed app exits from MainWindow.initUI while a worker owns an open file
and SQLite transaction. Its onExit callback releases the worker. Appium requires
process termination within a fixed deadline, then reads the Documents artifacts
and verifies the flushed file bytes and committed SQLite row.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

from appium import webdriver
from appium.options.ios import XCUITestOptions

OUT = Path(os.environ.get("DEVICEFARM_LOG_DIR", "/tmp"))
OUT.mkdir(parents=True, exist_ok=True)
APP_NAME = "ios-graphics-smoke"
FILE_NAME = "native-worker-write.bin"
DATABASE_NAME = "native-worker.sqlite"
FILE_PREFIX = b"TC_WORKER_PREFIX\n"
FILE_TAIL = bytes((index * 17 + 3) & 0xFF for index in range(65536))
TERMINATION_TIMEOUT_SECONDS = 45


def save_report(report):
    (OUT / "ios-posix-shutdown-appium-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")


def app_bundle_id(driver):
    apps = driver.execute_script("mobile: listApps", {
        "applicationType": "User",
        "returnAttributes": ["CFBundleIdentifier", "CFBundleName",
                             "CFBundleDisplayName", "UIFileSharingEnabled"],
    })
    if not isinstance(apps, dict):
        raise RuntimeError("Unexpected installed-app listing: " + repr(apps))
    candidates = [(bundle, meta) for bundle, meta in apps.items()
                  if isinstance(meta, dict) and meta.get("UIFileSharingEnabled") is True]
    matching = [(bundle, meta) for bundle, meta in candidates
                if bundle == "com.application.name"
                or APP_NAME in (bundle + " " + str(meta.get("CFBundleName") or "")).lower()]
    if len(matching) == 1:
        return matching[0][0]
    if not matching and len(candidates) == 1:
        return candidates[0][0]
    raise RuntimeError("Could not identify the file-sharing test app: " + repr(candidates))


def pull_document(driver, bundle, name):
    payload = driver.execute_script("mobile: pullFile", {
        "remotePath": "@%s:documents/%s" % (bundle, name),
    })
    if not isinstance(payload, str):
        raise RuntimeError("Appium pullFile returned non-base64 data for " + name)
    return base64.b64decode(payload, validate=True)


class IOSPosixShutdownTest(unittest.TestCase):
    def test_worker_completes_persists_and_exits_within_deadline(self):
        report = {
            "result": "INCONCLUSIVE",
            "scenario": "exit during open file write and SQLite transaction",
            "terminationTimeoutSeconds": TERMINATION_TIMEOUT_SECONDS,
            "iosVersion": os.environ.get("DEVICEFARM_DEVICE_OS_VERSION"),
            "deviceName": os.environ.get("DEVICEFARM_DEVICE_NAME"),
        }
        driver = None
        try:
            options = XCUITestOptions()
            options.platform_name = "iOS"
            options.automation_name = "XCUITest"
            options.set_capability("appium:autoLaunch", False)
            options.set_capability("appium:newCommandTimeout", 180)
            driver = webdriver.Remote("http://127.0.0.1:4723", options=options)
            bundle = app_bundle_id(driver)
            report["bundleId"] = bundle

            started = time.monotonic()
            driver.execute_script("mobile: launchApp", {"bundleId": bundle})
            states = []
            deadline = started + TERMINATION_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                state = int(driver.execute_script("mobile: queryAppState", {
                    "bundleId": bundle,
                }))
                states.append(state)
                # XCUIApplicationState.notRunning is 1. The probe has to launch
                # before reaching this state; the persisted artifacts below
                # confirm that it entered the worker scenario.
                if state == 1:
                    break
                time.sleep(0.5)
            elapsed = time.monotonic() - started
            report["appStates"] = states
            report["terminationSeconds"] = round(elapsed, 3)
            if not states or states[-1] != 1:
                raise AssertionError(
                    "App did not reach NOT_RUNNING within %ss; states=%s"
                    % (TERMINATION_TIMEOUT_SECONDS, states))

            file_bytes = pull_document(driver, bundle, FILE_NAME)
            expected_file = FILE_PREFIX + FILE_TAIL
            report["workerFileBytes"] = len(file_bytes)
            report["workerFileSha256"] = hashlib.sha256(file_bytes).hexdigest()
            if file_bytes != expected_file:
                raise AssertionError(
                    "Worker file was incomplete or corrupted: expected %d bytes, got %d"
                    % (len(expected_file), len(file_bytes)))

            database_bytes = pull_document(driver, bundle, DATABASE_NAME)
            with tempfile.NamedTemporaryFile(prefix="tc-ios-shutdown-", suffix=".sqlite") as tmp:
                tmp.write(database_bytes)
                tmp.flush()
                with sqlite3.connect(tmp.name) as connection:
                    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
                    state = connection.execute(
                        "SELECT state FROM shutdown_probe WHERE id=1").fetchone()[0]
            report["sqliteIntegrity"] = integrity
            report["sqliteState"] = state
            if integrity != "ok" or state != "worker-shutdown-committed":
                raise AssertionError(
                    "SQLite persistence mismatch: integrity=%r state=%r"
                    % (integrity, state))

            report["result"] = "PASS"
        except BaseException as error:
            report["result"] = "FAIL"
            report["error"] = repr(error)
            raise
        finally:
            save_report(report)
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass


if __name__ == "__main__":
    unittest.main()
