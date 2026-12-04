# Copyright (c) 2026 TotalCross Platform
# SPDX-License-Identifier: MIT
"""Focused physical iOS checks for cooperative and blocked POSIX shutdown.

The first launch exits cooperatively while a worker owns an open file and SQLite
transaction. The next launch plants the existing timeout-mode marker and exits
with that worker blocked. Appium requires both processes to terminate, then
checks the committed and rollback-preserved Documents artifacts.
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


def launch_until_terminated(driver, bundle, scenario):
    started = time.monotonic()
    driver.execute_script("mobile: launchApp", {"bundleId": bundle})
    states = []
    deadline = started + TERMINATION_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        state = int(driver.execute_script("mobile: queryAppState", {
            "bundleId": bundle,
        }))
        states.append(state)
        # XCUIApplicationState.notRunning is 1.
        if state == 1:
            break
        time.sleep(0.5)
    elapsed = time.monotonic() - started
    if not states or states[-1] != 1:
        raise AssertionError(
            "%s app did not reach NOT_RUNNING within %ss; states=%s"
            % (scenario, TERMINATION_TIMEOUT_SECONDS, states))
    return {"terminationSeconds": round(elapsed, 3), "appStates": states}


def read_database(driver, bundle):
    database_bytes = pull_document(driver, bundle, DATABASE_NAME)
    with tempfile.NamedTemporaryFile(prefix="tc-ios-shutdown-", suffix=".sqlite") as tmp:
        tmp.write(database_bytes)
        tmp.flush()
        with sqlite3.connect(tmp.name) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            state = connection.execute(
                "SELECT state FROM shutdown_probe WHERE id=1").fetchone()[0]
    return integrity, state


class IOSPosixShutdownTest(unittest.TestCase):
    def test_cooperative_and_blocked_worker_shutdown(self):
        report = {
            "result": "INCONCLUSIVE",
            "scenarios": [],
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

            cooperative = launch_until_terminated(driver, bundle, "cooperative")

            file_bytes = pull_document(driver, bundle, FILE_NAME)
            expected_file = FILE_PREFIX + FILE_TAIL
            if file_bytes != expected_file:
                raise AssertionError(
                    "Cooperative worker file mismatch: expected %d bytes, got %d"
                    % (len(expected_file), len(file_bytes)))
            integrity, state = read_database(driver, bundle)
            if integrity != "ok" or state != "worker-shutdown-committed":
                raise AssertionError(
                    "Cooperative SQLite persistence mismatch: integrity=%r state=%r"
                    % (integrity, state))

            cooperative.update({
                "scenario": "cooperative worker drain",
                "workerFileBytes": len(file_bytes),
                "workerFileSha256": hashlib.sha256(file_bytes).hexdigest(),
                "sqliteIntegrity": integrity,
                "sqliteState": state,
            })
            report["scenarios"].append(cooperative)

            # The same deployed probe enters its blocked path when this marker
            # exists in Settings.appPath (the app's Documents directory).
            driver.execute_script("mobile: pushFile", {
                "remotePath": "@%s:documents/native-shutdown-timeout" % bundle,
                "payload": base64.b64encode(b"blocked-worker-timeout").decode("ascii"),
            })
            blocked = launch_until_terminated(driver, bundle, "blocked-worker timeout")
            if blocked["terminationSeconds"] < 1.5:
                raise AssertionError(
                    "Blocked worker terminated before the configured shutdown grace: %.3fs"
                    % blocked["terminationSeconds"])

            blocked_file = pull_document(driver, bundle, FILE_NAME)
            if blocked_file != FILE_PREFIX:
                raise AssertionError(
                    "Blocked worker did not preserve only the flushed prefix: expected %d bytes, got %d"
                    % (len(FILE_PREFIX), len(blocked_file)))
            blocked_integrity, blocked_state = read_database(driver, bundle)
            if blocked_integrity != "ok" or blocked_state != "worker-shutdown-committed":
                raise AssertionError(
                    "Blocked worker changed durable SQLite state: integrity=%r state=%r"
                    % (blocked_integrity, blocked_state))
            blocked.update({
                "scenario": "blocked worker timeout",
                "timeoutMarker": "native-shutdown-timeout",
                "workerFileBytes": len(blocked_file),
                "workerFileSha256": hashlib.sha256(blocked_file).hexdigest(),
                "sqliteIntegrity": blocked_integrity,
                "sqliteState": blocked_state,
                "persistedState": "cooperative file prefix and SQLite row retained",
            })
            report["scenarios"].append(blocked)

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
