"""Check automatic-update release identity and unchanged Android payload."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from verify_android_updater import (
    ANDROID_UPDATER_PREDECESSOR_VERSION, ANDROID_UPDATER_RELEASE, requires_android_updater_regression_results,
)
from verify_update_info import UPDATE_INFO_PREDECESSOR_VERSION, UPDATE_INFO_RELEASE


AUTOMATIC_UPDATE_RELEASE = "1.8.27"
AUTOMATIC_UPDATE_PREDECESSOR_VERSION = "1.8.26"
AUTOMATIC_UPDATE_PREDECESSOR_COMMIT = "e0845e9f1977468367e6280bfdf76d442fc708e1"
AUTOMATIC_UPDATE_PREDECESSOR_HTML = "69374ab9d14336dbfe91b51cbb8734d08fa9f7b202973818698101ec3efeaaf9"
AUTOMATIC_UPDATE_PREDECESSOR_WORKER = "64a13de67970c4dc4779761fef8b80bea7bdfdcdf98c96e70dcc672e2bdb7e05"
AUTOMATIC_UPDATE_PREDECESSOR_APK = "bb2879970d6d3e3f9b0e66998489f62803816c0d429d421449baabbf19c04d76"
AUTOMATIC_UPDATE_NATIVE_PREDECESSOR = (AUTOMATIC_UPDATE_PREDECESSOR_VERSION, AUTOMATIC_UPDATE_PREDECESSOR_APK)
AUTOMATIC_UPDATE_RUNNER = "audit_automatic_web_update.py"
AUTOMATIC_UPDATE_BASELINE_EVIDENCE = "automatic-web-update-baseline"
AUTOMATIC_UPDATE_CANDIDATE_EVIDENCE = "automatic-web-update"

QA = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n"
ENGINES = {"chromium", "webkit"}
CANDIDATE_CASES = {
    "predecessor-cold-upgrade", "foreground-auto-apply", "held-foreground-restores", "held-hand-deferral",
    "quiz-deferral", "invalid-update-retains-shell", "rapid-draw-deal-deferral",
}

ANDROID_NATIVE_MEMBERS = {
    "classes.dex": "700981301ad23679eda392a6b9b322416d748395489179908231edb9a5b00d35",
    "resources.arsc": "a46b56bc87c060d2b44e4d76a179ee8d089ebe187f5148098e342a2a8bef32fc",
    "res/drawable/ic_launcher_background.xml": "d22b2de708cf724b788f987fb189191aa8dd4495bc8d3ec410e61a52c9025059",
    "res/drawable/ic_launcher_foreground.xml": "c8303d7c42dab0978280ae51e28909832eadf89db34f78629c5cd7face5f732c",
    "res/mipmap-anydpi-v21/ic_launcher.xml": "776e2cb4671adb9fd297484b0a29f40064080d567a16c27d714113bdb641221b",
    "res/mipmap-anydpi-v26/ic_launcher.xml": "2e0a2b30ec4242004a45ca3b1e23e454a73fb72342bcae03d9b328395f6cd0b7",
}
ANDROID_MANIFEST_DECLARATIONS = "3425e1c6300d1aeeae5c812c62582a1cc1e8220a124ce6d9891d6f21f1f35204"


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_automatic_update_results(version: str) -> bool:
    return version == AUTOMATIC_UPDATE_RELEASE


def requires_automatic_update_regression_results(version: str) -> bool:
    return requires_automatic_update_results(version) or requires_android_updater_regression_results(version)


def verify_automatic_update_predecessor(commit: str, html: bytes, worker: bytes) -> None:
    require(commit == AUTOMATIC_UPDATE_PREDECESSOR_COMMIT and digest(html) == AUTOMATIC_UPDATE_PREDECESSOR_HTML and
            digest(worker) == AUTOMATIC_UPDATE_PREDECESSOR_WORKER,
            "The automatic update gate must use the exact published 1.8.26 HTML and service worker.")


def verify_unchanged_android_payload(apk: ZipFile) -> None:
    changed = {"AndroidManifest.xml", "assets/index.html"}
    names = {name for name in apk.namelist() if not name.startswith("META-INF/") and not name.endswith("/")}
    require(names == ANDROID_NATIVE_MEMBERS.keys() | changed and all(
        digest(apk.read(name)) == expected for name, expected in ANDROID_NATIVE_MEMBERS.items()
    ), "The automatic web update must retain the published Android code and resources.")


def verify_unchanged_android_resources(apk: ZipFile) -> None:
    names = [name for name in apk.namelist() if not name.startswith("META-INF/") and not name.endswith("/")]
    require(len(names) == len(set(names)) and set(names) == ANDROID_NATIVE_MEMBERS.keys() | {"AndroidManifest.xml", "assets/index.html"} and
            all(digest(apk.read(name)) == expected for name, expected in ANDROID_NATIVE_MEMBERS.items() if name != "classes.dex") and
            digest(apk.read("classes.dex")) != ANDROID_NATIVE_MEMBERS["classes.dex"],
            "The native updater may change the compiled Android code, but must retain the existing resources and single trainer HTML.")


def verify_unchanged_android_manifest(tree: bytes) -> None:
    version = rb"(^\s*A: http://schemas.android.com/apk/res/android:version(?:Code|Name)\([^)]*\)=).*"
    normalized, fields = re.subn(version, rb"\1<version>", tree, flags=re.M)
    require(fields == 2 and digest(normalized) == ANDROID_MANIFEST_DECLARATIONS,
            "The automatic web update may only advance Android's manifest version fields.")


def split_registration(html: bytes) -> tuple[bytes, bytes]:
    marker = b'<script>\n  (() => {\n    if (window.VpTrainerDevice || !window.isSecureContext ||'
    closing = b"</body>\n</html>\n"
    require(html.count(marker) == 1 and html.endswith(closing),
            "The automatic update must preserve the single browser registration and document boundary.")
    core, tail = html.split(marker, 1)
    return core, marker + tail[:-len(closing)]


def verify_existing_game(previous: bytes, current: bytes) -> None:
    old_meta = b'<meta name="vp-trainer-version" content="1.8.26" />'
    new_meta = b'<meta name="vp-trainer-version" content="1.8.27" />'
    save = b"        reportPracticeSave(result);\n      };"
    notify = (b'        reportPracticeSave(result);\n'
              b'        if (result === "full") window.dispatchEvent(new Event("vp-trainer-practice-committed"));\n'
              b'      };')
    closing = b"  })();\n  </script>\n"
    require(previous.count(old_meta) == previous.count(save) == 1 and previous.endswith(closing) and current.endswith(closing),
            "The update source must retain the original trainer and browser save boundary.")
    saved_game = previous.replace(old_meta, new_meta, 1).replace(save, notify, 1)[:-len(closing)]
    overlay, shared_overlay = b"androidOverlayOpen()", b"trainerOverlayOpen()"
    if shared_overlay in current:
        require(saved_game.count(overlay) == 3, "The shared overlay name must preserve each existing Android call.")
        saved_game = saved_game.replace(overlay, shared_overlay)
    require(current.startswith(saved_game), "Automatic updates may not change the gameplay, layout, saves or native behavior.")
    hook = current[len(saved_game):-len(closing)]
    required = (
        b'window.addEventListener("vp-trainer-web-update-boundary"',
        b"pendingBrowserSnapshot", b"browserWriteScheduled", b"saveConflictDetected", b"incompatibleSaveDetected",
        b"readBrowserSnapshot()", b"detail.ready", b"currentHand", b"heldMask",
    )
    require(hook.startswith(b'\n    if (!window.VpTrainerDevice) {\n') and hook.endswith(b'    }\n') and
            all(part in hook for part in required), "The automatic update readiness hook must be browser-only and check saved gameplay.")


def verify_automatic_update_scope(prior_html: bytes, html: bytes, prior_worker: bytes, worker: bytes) -> bytes:
    old_core, _ = split_registration(prior_html)
    current_core, registration = split_registration(html)
    verify_existing_game(old_core, current_core)
    ready = b"reply.postMessage({ ready: Boolean(stored) });"
    with_version = b"reply.postMessage({ ready: Boolean(stored), version: stored?.version });"
    old = b'const VERSION = "1.8.26";'
    new = b'const VERSION = "1.8.27";'
    require(prior_worker.count(old) == prior_worker.count(ready) == 1 and
            prior_worker.replace(old, new, 1).replace(ready, with_version, 1) == worker,
            "The automatic update service worker may only advance the version and report the stored release.")
    require(b"vp-trainer-web-update-boundary" in registration and b"location.reload();" in registration,
            "The browser must apply confirmed automatic updates through the guarded application boundary.")
    return registration


def artifact_identity(version: str, html: bytes, worker: bytes) -> dict[str, str]:
    return {"version": version, "htmlSha256": digest(html), "serviceWorkerSha256": digest(worker)}


def synthetic_successor(version: str, html: bytes, worker: bytes) -> dict[str, str]:
    major, minor, patch = version.split(".")
    successor = f"{major}.{minor}.{int(patch) + 1}"
    marker = f'<meta name="vp-trainer-version" content="{version}"'.encode()
    updated_html = html.replace(marker, f'<meta name="vp-trainer-version" content="{successor}"'.encode(), 1)
    updated_worker = worker.replace(version.encode(), successor.encode()).replace(digest(html).encode(), digest(updated_html).encode())
    return artifact_identity(successor, updated_html, updated_worker)


def read_receipt(content: bytes) -> dict:
    decoded = json.loads(content)
    require(isinstance(decoded, dict), "Automatic update evidence must be a JSON object.")
    return decoded


def all_true(observed: dict, fields: tuple[str, ...]) -> bool:
    return all(observed.get(key) is True for key in fields)


def same_raw_practice(observed: dict) -> bool:
    value = observed.get("rawPracticeHashBefore")
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value)) and value == observed.get("rawPracticeHashAfter")


def receipt_engines(receipt: dict) -> dict[str, str]:
    values = receipt.get("engines")
    require(isinstance(values, list) and len(values) == len(ENGINES) and all(
        isinstance(value, dict) and isinstance(value.get("version"), str) and bool(value["version"].strip())
        for value in values
    ), "The automatic update receipt must identify both browser engines and their versions.")
    engines = {value.get("name"): value["version"] for value in values}
    require(engines.keys() == ENGINES, "The automatic update must be tested in Chromium and WebKit.")
    return engines


def verify_report(receipt: dict, level: str, current: dict, previous: dict, successor: dict) -> None:
    require(receipt.get("schemaVersion") == 1 and receipt.get("level") == level and receipt.get("profile") == "iPhone 13" and
            all(receipt.get(name) == value for name, value in current.items()) and
            receipt.get("predecessor") == previous and receipt.get("successor") == successor and
            receipt.get("runnerSha256") == digest((QA / AUTOMATIC_UPDATE_RUNNER).read_bytes()) and
            receipt.get("offlineRunnerSha256") == digest((QA / "audit_offline_web_app.py").read_bytes()),
            "Automatic update evidence must identify the exact published predecessor, candidate and successor assets and runners.")
    checks = receipt.get("checks")
    expected = {(engine, name) for engine in ENGINES for name in (CANDIDATE_CASES if level == "candidate" else {"foreground-auto-apply"})}
    if level == "candidate":
        expected.add(("chromium", "active-touch-deferral"))
    require(isinstance(checks, list) and len(checks) == len(expected) and all(isinstance(case, dict) for case in checks) and
            {(case.get("engine"), case.get("id")) for case in checks} == expected,
            "Automatic update evidence must contain every required case from both browser engines.")


def verify_existing_behavior(row: dict, previous: dict, successor: dict) -> None:
    observed = row.get("observed")
    require(isinstance(observed, dict) and row.get("result") == "expected-regression" and
            observed.get("displayedVersion") == previous["version"] and observed.get("savedUpdateVersion") == successor["version"] and
            observed.get("savedUpdateHtmlSha256") == successor["htmlSha256"] and
            observed.get("sameDocumentAfterForeground") is True and observed.get("automaticNavigations") == 0 and
            same_raw_practice(observed),
            "The published 1.8.26 app must demonstrably save a newer shell but retain the foreground document.")


def verify_cold_install_over(observed: dict, current: dict, upgrade: dict | None = None) -> None:
    previous_version = upgrade["version"] if upgrade is not None else AUTOMATIC_UPDATE_PREDECESSOR_VERSION
    require(observed.get("previousVersion") == previous_version and
            observed.get("displayedVersion") == current["version"] and
            observed.get("offlineColdLaunchHtmlSha256") == observed.get("onlineColdLaunchHtmlSha256") == current["htmlSha256"] and
            observed.get("offlineSuccessfulServerResponses") == 0 and observed.get("preservedHeldMask") == 9 and
            observed.get("settingsPreserved") is True and same_raw_practice(observed),
            "The first online launch after the installed predecessor must open the new shell and preserve practice for offline launch.")
    if upgrade is not None:
        before = observed.get("automaticUpgradeRawPracticeHashBefore")
        after = observed.get("automaticUpgradeRawPracticeHashAfter")
        require(observed.get("automaticUpgradeHtmlSha256") == current["htmlSha256"] and
                observed.get("automaticUpgradeNavigations") == 1 and observed.get("automaticUpgradePreservedHeldMask") == 9 and
                isinstance(before, str) and bool(re.fullmatch("[0-9a-f]{64}", before)) and before == after,
                "The installed predecessor must also apply the current release from a live foreground and preserve the exact held practice.")


def verify_foreground(observed: dict, checked: bool, successor: dict) -> None:
    restored = observed.get("restoredHand")
    require(observed.get("automaticNavigations") == 1 and
            all_true(observed, ("backgroundStayedOnOldDocument", "repeatedSignalsStayedOnNewDocument")) and
            isinstance(restored, list) and len(restored) == len(set(restored)) == 5 and
            all(type(card) is int and 0 <= card < 52 for card in restored) and
            observed.get("preservedHeldMask") == 9 and observed.get("preservedChecked") is checked and
            same_raw_practice(observed) and observed.get("offlineColdLaunchHtmlSha256") == successor["htmlSha256"] and
            observed.get("offlineSuccessfulServerResponses") == 0,
            "Foreground application must navigate once, restore the exact held hand, and keep the successor playable offline.")


def verify_handoff_after_draw(observed: dict, *, active_contact: bool, current: dict) -> None:
    target_mask = 25 if active_contact else 27
    require(observed.get("heldMaskBeforeDraw") == observed.get("heldMaskAfterDraw") == target_mask and
            observed.get("gradesBeforeDraw") == 2 and observed.get("gradesAfterDraw") == 3 and
            all_true(observed, ("rawSaveAtNavigationPreserved",)) and observed.get("automaticNavigations") == 1,
            "After active input the new document must retain the committed Hold and exactly one graded Draw.")
    if active_contact:
        require(all_true(observed, ("trustedTouchStartAndEnd", "sameDocumentWhileFingerDown")),
                "Automatic update must wait for an active physical browser touch to finish.")
    else:
        require(observed.get("offlineColdLaunchHtmlSha256") == current["htmlSha256"] and
                all_true(observed, ("offlineInputCommitted", "newInputBeforeResponsePreserved", "sameDocumentUntilDraw")),
                "A late foreground response must not replace a hand with new input while it remains ungraded.")


def verify_quiz_deferral(observed: dict) -> None:
    require(observed.get("automaticNavigations") == 1 and observed.get("preservedPausedQuestion") == 1 and
            observed.get("preservedQuizHold") == 8 and all_true(observed, (
                "stayedInQuestionWithCardsHeld", "stayedBetweenQuestions", "trainerCheckpointPreserved",
                "rawSaveAtNavigationPreserved",
            )), "Automatic update must wait through the active Quiz and retain the paused round and trainer practice.")


def verify_rapid_deal_deferral(observed: dict) -> None:
    interval = observed.get("pressIntervalMs")
    require(observed.get("trustedTouchLabels") == ["DRAW", "DEAL"] and
            type(interval) in (int, float) and 0 < interval < 250 and
            observed.get("nextHandNumber") == 4 and observed.get("nextHandHeldMask") == 0 and
            observed.get("gradesBeforeDraw") == 2 and observed.get("gradesAfterDeal") == 3 and
            observed.get("sameDocumentThroughBothTouches") is True and observed.get("automaticNavigations") == 1 and
            same_raw_practice(observed),
            "Automatic update must preserve the fast Draw-to-Deal sequence and the next ungraded hand.")


def verify_bad_update(observed: dict, current: dict) -> None:
    require(observed.get("displayedVersion") == current["version"] and
            observed.get("rejectedResponses") == ["404", "200-non-app", "200-predecessor"] and
            observed.get("retainedCacheHtmlSha256") == current["htmlSha256"] and
            observed.get("offlineSuccessfulServerResponses") == 0 and observed.get("automaticNavigations") == 0 and
            same_raw_practice(observed),
            "Invalid and older network responses must preserve the cached trainer and practice without a reload.")


def verify_candidate_case(row: dict, current: dict, successor: dict, upgrade: dict | None = None) -> None:
    observed, name = row.get("observed"), row["id"]
    require(isinstance(observed, dict) and row.get("result") == "pass", f"Automatic update check {row['engine']} {name} must pass.")
    if name == "predecessor-cold-upgrade":
        verify_cold_install_over(observed, current, upgrade)
        return
    if name == "invalid-update-retains-shell":
        verify_bad_update(observed, current)
        return
    require(observed.get("previousVersion") == current["version"] and observed.get("displayedVersion") == successor["version"],
            "The automatic browser navigation must advance from the exact current release to the verified successor.")
    if name in ("foreground-auto-apply", "held-foreground-restores"):
        verify_foreground(observed, name == "foreground-auto-apply", successor)
    elif name in ("held-hand-deferral", "active-touch-deferral"):
        verify_handoff_after_draw(observed, active_contact=name == "active-touch-deferral", current=current)
    elif name == "quiz-deferral":
        verify_quiz_deferral(observed)
    elif name == "rapid-draw-deal-deferral":
        verify_rapid_deal_deferral(observed)


def screenshot_member(read: Callable[[str], bytes], folder: str, case: dict) -> tuple[str, bytes]:
    picture = f"{case['engine']}-{case['id']}.png"
    path = f"{folder}/{picture}"
    require(case.get("screenshot") == picture, "The automatic update proof must name each rendered checkpoint.")
    data = read(path)
    require(data.startswith(PNG) and case.get("screenshotSha256") == digest(data),
            f"Automatic update screenshot {path} differs from its receipt.")
    return path, data


def automatic_update_evidence(read: Callable[[str], bytes], old_html: bytes, old_worker: bytes, html: bytes, worker: bytes, *,
                              upgrade_html: bytes | None = None, upgrade_worker: bytes | None = None) -> dict[str, bytes]:
    baseline_path = f"{AUTOMATIC_UPDATE_BASELINE_EVIDENCE}/results.json"
    candidate_path = f"{AUTOMATIC_UPDATE_CANDIDATE_EVIDENCE}/results.json"
    evidence = {baseline_path: read(baseline_path), candidate_path: read(candidate_path)}
    baseline, candidate = read_receipt(evidence[baseline_path]), read_receipt(evidence[candidate_path])
    previous = artifact_identity(AUTOMATIC_UPDATE_PREDECESSOR_VERSION, old_html, old_worker)
    released_version = re.search(rb'<meta name="vp-trainer-version" content="(\d+\.\d+\.\d+)"', html)
    require(released_version is not None, "Automatic update tests must identify the exact current version.")
    release = released_version[1].decode()
    upgrade_versions = {ANDROID_UPDATER_RELEASE: ANDROID_UPDATER_PREDECESSOR_VERSION,
                        UPDATE_INFO_RELEASE: UPDATE_INFO_PREDECESSOR_VERSION}
    require(release == AUTOMATIC_UPDATE_RELEASE or release in upgrade_versions, "Unknown automatic update release.")
    current = artifact_identity(release, html, worker)
    upgrade = None
    if release in upgrade_versions:
        require(upgrade_html is not None and upgrade_worker is not None,
                "The actual automatic-update predecessor needs its exact HTML and worker.")
        upgrade = artifact_identity(upgrade_versions[release], upgrade_html, upgrade_worker)
        require(candidate.get("upgradeFrom") == upgrade,
                "The current automatic update report must identify the exact installed upgrade sources.")
    old_next = synthetic_successor(previous["version"], old_html, old_worker)
    new_next = synthetic_successor(current["version"], html, worker)
    verify_report(baseline, "baseline", previous, previous, old_next)
    verify_report(candidate, "candidate", current, previous, new_next)
    require(receipt_engines(baseline) == receipt_engines(candidate),
            "The automatic update comparison must use the same browser versions.")
    for case in baseline["checks"]:
        verify_existing_behavior(case, previous, old_next)
        evidence.update([screenshot_member(read, AUTOMATIC_UPDATE_BASELINE_EVIDENCE, case)])
    for case in candidate["checks"]:
        verify_candidate_case(case, current, new_next, upgrade)
        evidence.update([screenshot_member(read, AUTOMATIC_UPDATE_CANDIDATE_EVIDENCE, case)])
    return evidence
