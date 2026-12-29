"""Read-only by default. Never fall back to metered billing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile
import plistlib

READY = {"AVAILABLE", "HIGHLY_AVAILABLE"}


def version(device):
    return tuple(map(int, device["os"].split(".")))


def candidates(devices):
    return [d for d in devices if d.get("platform") == "IOS"
            and d.get("type") == "PHYSICAL" and d.get("fleetType") == "PUBLIC"
            and re.fullmatch(r"\d+(\.\d+)*", d.get("os", ""))
            and version(d)[0] >= 13]


def select(devices):
    pool = candidates(devices)
    oldest = min((version(d)[0] for d in pool), default=None)

    def pick(major, model):
        matches = [d for d in pool if version(d)[0] == major
                   and model in d["name"] and d.get("availability") in READY]
        return max(matches, key=lambda d: (version(d), d["availability"], d["arn"]), default=None)

    # Do not silently advance past a busy or temporarily unavailable oldest OS.
    return [pick(27, "iPhone"), pick(26, "iPhone"),
            (pick(oldest, "iPhone") or pick(oldest, "iPad"))
            if oldest not in (26, 27) else None]


def verify_ipa(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Digest mismatch")
    with zipfile.ZipFile(path) as z:
        info, = [n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info.plist", n)]
        p = plistlib.loads(z.read(info))
        base = info[:-10]
        roles = p["UIApplicationSceneManifest"]["UISceneConfigurations"]
        if not (p["DTPlatformName"] == "iphoneos" and float(p["MinimumOSVersion"]) == 13
                and int(p["DTSDKName"].removeprefix("iphoneos").split(".")[0]) >= 27
                and p.get("UIFileSharingEnabled") and p["CFBundleName"] == "ios-graphics-smoke"
                and roles["UIWindowSceneSessionRoleApplication"][0]["UISceneDelegateClassName"] == "SceneDelegate"
                and b"SceneDelegate" in z.read(base+p["CFBundleExecutable"])
                and base+"ios-graphics-smoke.tcz" in z.namelist()):
            raise ValueError("Wrong platform, probe, file sharing or scene configuration")


def main():
    from devicefarm_ios import get_client, paginate, upload, collect_completed_run, dump
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-unmetered", action="store_true")
    parser.add_argument("--ipa", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--commit")
    parser.add_argument("--devices", nargs=3, help="Exact public ARNs A B C, in that order")
    parser.add_argument("--out", type=Path, default=Path("scene-evidence"))
    args = parser.parse_args()
    client = get_client()
    devices = paginate(client, "list_devices", "devices")
    pool = candidates(devices)
    fields = "manufacturer name model arn os architecture cpu formFactor availability type fleetType".split()
    rows = [{k: d.get(k) for k in fields} for d in sorted(pool, key=version)]
    picks = select(pool)
    dump(args.out/"catalog.json", rows)
    print(json.dumps(rows, default=str))
    print("A B C", [d["arn"] if d else None for d in picks])
    account = client.get_account_settings()["accountSettings"]
    slots = account.get("unmeteredDevices", {}).get("IOS", 0)
    print("iOS test slots", slots, "trial minutes", account.get("trialMinutes", {}).get("remaining"))
    if not args.execute_unmetered:
        return
    if not slots or not all(picks) or not re.fullmatch("[0-9a-f]{40}", args.commit or ""):
        raise SystemExit("Missing unmetered iOS capacity, matrix or commit")
    if not args.ipa or not args.devices:
        raise SystemExit("Require verified IPA and three reviewed device ARNs")
    selected = []
    for i, arn in enumerate(args.devices):
        d, = [v for v in pool if v["arn"] == arn]
        if (version(d)[0] != version(picks[i])[0] or d.get("availability") not in READY
                or ("iPhone" if "iPhone" in picks[i]["name"] else "iPad") not in d["name"]):
            raise SystemExit("Recheck device selection")
        selected.append(d)
    verify_ipa(args.ipa, args.sha256)
    meta = json.loads((args.ipa.parents[2]/"ios-graphics-ipa.json").read_text())
    if meta["sdkSourceSha"] != args.commit or meta["ipaSha256"] != args.sha256:
        raise SystemExit("Build provenance mismatch")
    project = os.environ["AWS_DEVICE_FARM_PROJECT_ARN"]
    bundle = args.ipa.parents[2]/"devicefarm-appium-python.zip"
    spec = Path("tests/ios-graphics/devicefarm/devicefarm-test-spec.yml")
    if not bundle.is_file() or not spec.is_file():
        raise SystemExit("Missing test package or spec")
    folder = args.out / args.sha256
    folder.mkdir(parents=True, exist_ok=False)
    app = upload(client, project, args.ipa, "IOS_APP")
    tests = upload(client, project, bundle, "APPIUM_PYTHON_TEST_PACKAGE")
    yaml = upload(client, project, spec, "APPIUM_PYTHON_TEST_SPEC")
    for label, device in zip("ABC", selected):
        dest = folder/label
        dest.mkdir()
        summary = dict(commit=args.commit, sha256=args.sha256, device=device["arn"])
        run = client.schedule_run(
            projectArn=project, appArn=app, name="Scene-"+args.commit[:12]+"-"+label,
            configuration={"billingMethod": "UNMETERED"},
            deviceSelectionConfiguration={"maxDevices": 1, "filters": [
                {"attribute": "ARN", "operator": "IN", "values": [device["arn"]]}]},
            test={"type": "APPIUM_PYTHON", "testPackageArn": tests, "testSpecArn": yaml},
            executionConfiguration={"jobTimeoutMinutes": 8, "videoCapture": True,
                                    "skipAppResign": False})["run"]
        dump(dest/"run.json", dict(summary, runArn=run["arn"]))
        if collect_completed_run(client, run["arn"], dest, summary):
            raise SystemExit("Inspect failed run before continuing")
        dump(dest/"summary.json", summary)


if __name__ == "__main__":
    main()
