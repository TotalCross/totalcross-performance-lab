# Physical UIScene check (manual only)

Use this branch as a test_ref. Keep main's standard graphics test intact.
Never dispatch the generic graphics workflow with execute=true for this matrix.
Its default pool and metered billing are not the selectors used here.

## 1. Inventory and billing

In a separate checkout with Python 3.12, recent boto3 and an existing authorized
AWS session for us-west-2, run the following. No device is scheduled.

```sh
git switch --detach 63a28270e8e805d1cd86e0c39924d4642b257880
python tools/scene_matrix.py
```

Review scene-evidence/catalog.json and the trial balance and iOS automated
slots printed by the command. Verify the intended account and project.
Use public physical devices only. Never infer available credits from a previous
run. A busy oldest major blocks selection until it becomes available. For a
missing major, record a partial matrix. Review exact patch versions and
exclude pre-release devices. Pick A/B/C in order, preferring the highest
stable 27 and 26 on iPhones and the oldest supported major >=13.
For C prefer an iPhone, then iPad. No pools are created.

## 2. Build once

Run in a shell with GitHub Actions write access. Check that the branch still
resolves to the intended SHA before dispatch. Skip the first dispatch if a
matching signed package already exists. The temporary merge build's unsigned
xcarchive is insufficient for tc.Deploy. Check runner pricing first.

```sh
set -eu
SDK=61743dc9e6ac8a7fda60ff827837f73b0dc9f108
LAB=63a28270e8e805d1cd86e0c39924d4642b257880
TC=TotalCross/totalcross
REPO=TotalCross/totalcross-performance-lab
test "$(gh pr view 611 -R "$TC" --json headRefOid --jq .headRefOid)" = "$SDK"
gh workflow run package.yml -R "$TC" --ref fix/610-ios-uiscene-lifecycle
gh run list -R "$TC" --workflow package.yml --commit "$SDK"
```

Wait for the iOS signed export and SDK packaging jobs. Set PACKAGE_RUN to
the reviewed run ID. Use the package metadata version (7.3.0 before the
patch bump). The lab workflow verifies source and artifact provenance.

```sh
gh workflow run ios-graphics-devicefarm.yml -R "$REPO" --ref main \
  -f sdk_run_id="${PACKAGE_RUN:?}" -f sdk_source_sha="$SDK" \
  -f sdk_version=7.3.0 -f test_ref="$LAB" -f native_markers=SceneDelegate -f execute=false
gh run list -R "$REPO" --workflow ios-graphics-devicefarm.yml
```

Check the resulting run and set LAB_RUN to its ID.

```sh
gh run download "${LAB_RUN:?}" -R "$REPO" -n ios-graphics-build -D build-611
IPA=build-611/deployed/install/ios/ios-graphics-smoke.ipa
DIGEST=$(shasum -a 256 "$IPA" | cut -d' ' -f1)
test "$(jq -r .testCommitSha build-611/ios-graphics-ipa.json)" = "$LAB"
test "$(jq -r .ipaSha256 build-611/ios-graphics-ipa.json)" = "$DIGEST"
```

Review the extracted app locally on macOS. Inspect Info.plist, otool -l
(LC_BUILD_VERSION, minimum, SDK), otool -L, lipo -archs and Objective-C
class metadata. Inspect codesign verification and entitlements privately.
The lab enables document access after deploy, so the input signature may
no longer verify. Use managed re-signing for public devices. Require AWS
upload success and installation. Never distribute this test build.

## 3. Only with confirmed unmetered capacity

Keep the downloaded directory structure. Set AWS_DEVICE_FARM_PROJECT_ARN
from the existing project configuration. Set A, B and C to the reviewed
device ARNs from inventory. Confirm the app and test package came from
the same run. Use an authorized environment with no paid runner dependency.

```sh
python tools/scene_matrix.py --execute-unmetered \
  --ipa "$IPA" --sha256 "$DIGEST" --commit "$SDK" \
  --devices "${A:?}" "${B:?}" "${C:?}"
```

Three serial runs, one device per run, eight-minute job timeout. No fallback
to metered, retries or automatic scheduling. Keep evidence private.
Stop on failure and inspect the recorded ARN before considering another run.
Use the existing collect operation for interrupted polling.
A trial-only account needs separate budget verification and a different
approved execution path. This command deliberately refuses metered billing.

## 4. Review

T01 requires the actual AWS installation result. T02–T07 require Java traces,
visible palette changes, lifecycle counts, stable session, orientations and
keyboard state. This is a sequential test. Mark later stages not executed
after the first failure. Appium/WDA availability, Documents access, keyboard
commands and coordinate alignment require verification on each OS.
T08 requires human review of logs, crashes, video, elapsed times, image
scaling, UIKit, watchdog, EXC_BREAKPOINT and GLES/framebuffer messages.
Check the actual device ARN and OS in each job, billing method and consumption.
Do not promote on pytest alone. Recheck PR SHA before reporting.
