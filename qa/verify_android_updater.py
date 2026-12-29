"""Verify release feed and scope for the signed Android updater."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
import re

from verify_update_info import UPDATER_FIXTURES as UPDATE_INFO_FIXTURES, requires_update_info_results


ANDROID_UPDATER_RELEASE = "1.8.28"
ANDROID_UPDATER_BUILD = 54
ANDROID_UPDATER_PREDECESSOR_VERSION = "1.8.27"
ANDROID_UPDATER_PREDECESSOR_COMMIT = "c6ceda7087c3cb5edc96352ea3c4d3825d9b2331"
ANDROID_UPDATER_PREDECESSOR_HTML = "429d1a7c7b5d6c731c1d4f67ddb34a5e94779cad8e04dccb87d87779b6ce9cba"
ANDROID_UPDATER_PREDECESSOR_WORKER = "167f8cf6dc82993fc51f1c0d3b5ffd1d0d56d9f30af46d0550c0317c2a0ca677"
ANDROID_UPDATER_PREDECESSOR_APK = "cc35f94169ea89ab5167703e7aececb4387016c64160278d202b4727bbf167ee"
ANDROID_UPDATER_NATIVE_PREDECESSOR = (ANDROID_UPDATER_PREDECESSOR_VERSION, ANDROID_UPDATER_PREDECESSOR_APK)
ANDROID_UPDATE_FEED = "android-update.json"
MAX_APK_BYTES = 24 * 1024 * 1024
JAVA_ROOT = "app/src/main/java/com/vphold/trainer"
PREDECESSOR_ACTIVITY_SHA = "a9018aa5dfe89bc5e6334e3f2221ee4ca9b525e52681b00a2198bc4a30df9672"
NATIVE_SOURCES_UNCHANGED = {
    "TrainerDevice.java": "85fe581d710b5cf034900346ada4fcdfcc5b5da506470527a82de348e7ff1ea0",
    "TrainerWebView.java": "3087fa2b7a0c3a0ef3df625d9066b4842457cb138e481498456270d410fe02a6",
}
ANDROID_UPDATER_SOURCES = (
    "app/src/main/java/com/vphold/trainer/TrainerUpdateClient.java",
    "app/src/main/java/com/vphold/trainer/TrainerUpdater.java",
    "app/src/main/java/com/vphold/trainer/TrainerUpdateResultReceiver.java",
)

# The original AAPT manifest tree, without source line numbers or version values.
PREDECESSOR_MANIFEST = "d12ca6e33b0bad68ccf153e27f4acc649485cafbe09d5606ee67b81bac3b1a76"
NATIVE_BOUNDARY_SHA = "0b1e181c71bc9cb541c0a0ddf6f131e3444cc26e6d4ed04ae8739f9ae96a759c"
PERMISSIONS = ("INTERNET", "ACCESS_NETWORK_STATE", "REQUEST_INSTALL_PACKAGES", "UPDATE_PACKAGES_WITHOUT_USER_ACTION")
ANDROID_NS = b"http://schemas.android.com/apk/res/android:"
UPDATER_RECEIVER = b"com.vphold.trainer.TrainerUpdateResultReceiver"
ANDROID_UPDATER_EVIDENCE = "android-updater-native"
ANDROID_UPDATER_PNG = b"\x89PNG\r\n\x1a\n"
ANDROID_PRODUCTION_SIGNER = "1bfc6a3d90b2d9877850c27ae0ef0ee3f3a9a523fe4bafc3ee88c3544899e128"
ANDROID_UPDATER_RUNNER = "android/updater/run_android_updater.py"
ANDROID_UPDATER_FIXTURE = "android/updater/update_https_fixture.py"
ANDROID_UPDATER_INSTRUMENTATION = "android/updater/src/com/vphold/trainer/fixture/UpdateFixtureInstrumentation.java"
ANDROID_UPDATER_PROOF_SOURCES = (ANDROID_UPDATER_RUNNER, ANDROID_UPDATER_FIXTURE, ANDROID_UPDATER_INSTRUMENTATION)
QA = Path(__file__).resolve().parent
AVDS = {34: "VPUpdater34", 36: "VPUpdater36"}
FIXTURES = {
    "fixtureApkSha256": "614f35d908ec16a5abf1a4858d8f0608631d387c65dd67089452b61fa0ffdbd2",
    "forcedPromptFixtureApkSha256": "6d181cb6d578d6d835d47e645d35fb0a1acbffbc8c62288f7a21d110558b6883",
    "wrongSignerFixtureApkSha256": "86683566f736e3c5d31d1b41153e0aba4642374d6d948ce61e9d6d285457dbd8",
}
REJECTION_CASES = {
    "current": ("ignored", "", ["feed"]),
    "older": ("ignored", "", ["feed"]),
    "invalid-feed": ("rejected", "Unexpected trainer update feed field", ["feed"]),
    "untrusted-redirect": ("rejected", "redirected outside", ["feed", "asset"]),
    "checksum": ("rejected", "size or checksum mismatch", ["feed", "asset", "cdn"]),
    "interrupted": ("rejected", "", ["feed", "asset", "cdn"]),
    "signed-version-mismatch": ("rejected", "did not match", ["feed", "asset", "cdn"]),
    "wrong-signer": ("rejected", "did not match", ["feed", "asset", "cdn"]),
}
INSTALL_CASES = {
    "offline-no-op": "usable", "source-later": "deferred", "system-cancel": "cancelled",
    "forced-prompt-approved": "installed", "eligible-installed": "installed",
}
REQUIRED_SCREENSHOTS = {
    "offline-no-op.png", "permission-source.png", "permission-off.png", "permission-on.png",
    "system-cancel-approval.png", "system-cancel-returned.png", "forced-prompt-approved-approval.png",
    "forced-prompt-approved-reopened.png", "eligible-installed-reopened.png",
}


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_android_updater_results(version: str) -> bool:
    return version == ANDROID_UPDATER_RELEASE


def requires_android_updater_regression_results(version: str) -> bool:
    return requires_android_updater_results(version) or requires_update_info_results(version)


def verify_android_updater_predecessor(commit: str, html: bytes, worker: bytes) -> None:
    require(commit == ANDROID_UPDATER_PREDECESSOR_COMMIT and digest(html) == ANDROID_UPDATER_PREDECESSOR_HTML and
            digest(worker) == ANDROID_UPDATER_PREDECESSOR_WORKER,
            "The Android update gate must use the exact published 1.8.27 HTML and worker.")


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for name, value in pairs:
        require(name not in result, "The Android update feed must have unique keys.")
        result[name] = value
    return result


def verify_metadata(data: bytes, version: str, build: int, apk: bytes) -> None:
    fields = json.loads(data, object_pairs_hook=unique_object)
    expected = {"schemaVersion": 1, "version": version, "versionCode": build,
                "apkSha256": digest(apk), "sizeBytes": len(apk)}
    require(0 < len(apk) <= MAX_APK_BYTES and isinstance(fields, dict) and fields == expected and all(
        type(fields.get(name)) is int for name in ("schemaVersion", "versionCode", "sizeBytes")
    ), "The Android update feed must identify the exact signed APK version, build, digest, and byte count.")


def verify_shared_update_scope(previous: bytes, html: bytes, prior_worker: bytes, worker: bytes) -> None:
    old_start = b'    if (!window.VpTrainerDevice) {\n      window.addEventListener("vp-trainer-web-update-boundary",'
    new_start = b"    function updateScreenIsIdle() {\n"
    end = b'  })();\n  </script>\n<script>\n  (() => {\n    if (window.VpTrainerDevice'
    require(previous.count(old_start) == html.count(new_start) == previous.count(end) == html.count(end) == 1,
            "The Android update release must identify only the existing shared browser and native safety boundary.")
    old_head, old_tail = previous.split(old_start, 1)
    new_head, new_tail = html.split(new_start, 1)
    _, old_app = old_tail.split(end, 1)
    native_check, new_app = new_tail.split(end, 1)
    require(old_head.replace(b'content="1.8.27"', b'content="1.8.28"', 1) == new_head and
            old_app == new_app and digest(new_start + native_check) == NATIVE_BOUNDARY_SHA,
            "The shared layout, gameplay, saves, and web auto-update code must remain unchanged outside the native readiness check.")
    old_version = b'const VERSION = "1.8.27";'
    require(prior_worker.count(old_version) == 1 and prior_worker.replace(old_version, b'const VERSION = "1.8.28";', 1) == worker,
            "The Android update feature may only advance the existing web worker version.")


def remove_manifest_declaration(tree: bytes, declaration: bytes) -> bytes:
    require(tree.count(declaration) == 1, "The Android updater manifest must declare only its approved permissions and isolated receiver.")
    return tree.replace(declaration, b"", 1)


def permission_declaration(permission: str) -> bytes:
    value = f'"android.permission.{permission}"'.encode()
    return b"      E: uses-permission\n        A: " + ANDROID_NS + b"name(0x01010003)=" + value + b" (Raw: " + value + b")\n"


def verify_android_manifest(tree: bytes) -> None:
    versions = rb"(^\s*A: http://schemas.android.com/apk/res/android:version(?:Code|Name)\([^)]*\)=).*"
    normalized, fields = re.subn(versions, rb"\1<version>", tree, flags=re.M)
    normalized = re.sub(rb" \(line=\d+\)$", b"", normalized, flags=re.M)
    for name in PERMISSIONS:
        normalized = remove_manifest_declaration(normalized, permission_declaration(name))
    value = b'"' + UPDATER_RECEIVER + b'"'
    receiver = (b"          E: receiver\n            A: " + ANDROID_NS + b"name(0x01010003)=" + value +
                b" (Raw: " + value + b")\n            A: " + ANDROID_NS + b"exported(0x01010010)=false\n")
    normalized = remove_manifest_declaration(normalized, receiver)
    cleartext = rb"^        A: " + re.escape(ANDROID_NS) + rb"usesCleartextTraffic\(0x[0-9a-f]+\)=false\n"
    normalized, secure_fields = re.subn(cleartext, b"", normalized, flags=re.M)
    require(fields == 2 and secure_fields == 1 and digest(normalized) == PREDECESSOR_MANIFEST,
            "The Android updater may only add the HTTPS-only policy, approved permissions, and non-exported install receiver.")


def replace_source_once(source: bytes, before: bytes, after: bytes) -> bytes:
    require(source.count(before) == 1, "The trusted Android source must contain the expected scoped updater hook.")
    return source.replace(before, after, 1)


def verify_activity_scope(activity: bytes) -> None:
    for addition in (
        b"import android.app.AlertDialog;\n", b"import android.view.KeyEvent;\n",
        b"import android.view.MotionEvent;\n", b"import java.util.function.Consumer;\n",
        b"    private TrainerUpdater updater;\n", b"    private AlertDialog updateDialog;\n",
        b"        updater = TrainerUpdater.get(getApplicationContext());\n",
    ):
        activity = replace_source_once(activity, addition, b"")
    start = b"    @Override\n    protected void onResume() {"
    end = b"    private void loadTrainer() {"
    require(activity.count(start) == activity.count(end) == 1,
            "Keep Android updater lifecycle and update prompts together outside the existing trainer loader.")
    before, methods = activity.split(start, 1)
    hook, remainder = methods.split(end, 1)
    require(b"checkTrainerUpdateSafe(boolean beforeInteraction" in hook and
            b'view.evaluateJavascript("window.vpTrainerAndroidUpdateReady?.("' in hook and
            b"!TRAINER_URL.equals(view.getUrl())" in hook and
            b"addJavascriptInterface(" not in hook and b"loadUrl(" not in hook,
            "The Android updater may only consult the readiness hook on the existing offline trainer document.")
    activity = before + end + remainder
    activity = replace_source_once(activity, b"            webView = null;\n            updater.onWindowChanged();",
                                  b"            webView = null;")
    start = b"    private class LocalTrainerClient extends WebViewClient {\n"
    end = b"        @Override\n        public boolean shouldOverrideUrlLoading"
    require(activity.count(start) == activity.count(end) == 1,
            "The only change to the local WebView client must be the readiness notification.")
    before, methods = activity.split(start, 1)
    hook, remainder = methods.split(end, 1)
    require(b"onPageFinished(WebView view, String url)" in hook and
            b"webView == view && TRAINER_URL.equals(url)" in hook, "Notify the updater only when the bundled trainer is ready.")
    normalized = before + b"    private static class LocalTrainerClient extends WebViewClient {\n" + end + remainder
    require(digest(normalized) == PREDECESSOR_ACTIVITY_SHA,
            "Preserve Android's existing WebView storage, blocked networking, navigation and input behavior.")


def verify_native_source_scope(read: Callable[[str], bytes]) -> None:
    for name, expected in NATIVE_SOURCES_UNCHANGED.items():
        require(digest(read(f"{JAVA_ROOT}/{name}")) == expected,
                f"The existing native trainer source {name} must stay unchanged.")
    verify_activity_scope(read(f"{JAVA_ROOT}/MainActivity.java"))
    client = read(f"{JAVA_ROOT}/TrainerUpdateClient.java")
    origins = set(re.findall(rb'"(https?://[^" ]+)"', client))
    require(origins == {
        b"https://byukan.github.io/vp-hold-trainer-play/android-update.json",
        b"https://github.com/byukan/vp-hold-trainer-play/releases/download/",
    } and b'"release-assets.githubusercontent.com"' in client and b'setInstanceFollowRedirects(false)' in client,
            "Android updater production requests must stay on the official bounded HTTPS release routes.")


def is_sha(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def native_tap(value: str) -> bool:
    match = re.fullmatch(r"tap [0-9]+ [0-9]+ down=([0-9]+) up=([0-9]+)", value) if isinstance(value, str) else None
    return match is not None and 0 < int(match[1]) <= int(match[2])


def verify_rejections(cases: dict, practice_sha: str) -> None:
    for name, (result, reason, routes) in REJECTION_CASES.items():
        case = cases[name]
        require(case.get("expected") == case.get("actual") == result and
                case.get("installPromptShown") is False and case.get("routes") == routes and
                case.get("visibleUnchangedTrainer") is True and case.get("practiceSha256") == practice_sha and
                isinstance(case.get("reason"), str) and reason in case["reason"],
                f"Android updater security case {name} must reject the tested feed or APK without a prompt or practice change.")


def verify_approvals(cases: dict, report: dict) -> None:
    offline, later, cancelled, forced, eligible = (cases[name] for name in INSTALL_CASES)
    saved = report["practiceBeforeSha256"]
    require(offline.get("installPromptShown") is False and offline.get("networkOffline") is True and
            offline.get("practiceSha256") == saved, "The updater must leave the trainer usable offline without a prompt.")
    require(later.get("installPromptShown") is False and later.get("sourcePromptShown") is True and
            later.get("ungrantedSettingsReturnKeptTrainer") is True and native_tap(later.get("tap")),
            "A deferred or ungranted Android source permission must retain the trainer without a system install.")
    require(cancelled.get("installPromptShown") is True and native_tap(cancelled.get("tap")),
            "The installer cancellation test must decline a real Android confirmation.")
    require(forced.get("targetSdk") == 28 and forced.get("installPromptShown") is True and
            forced.get("installedApkSha256") == report["forcedPromptFixtureApkSha256"] and
            forced.get("practiceSha256") == saved and native_tap(forced.get("tap")),
            "The explicitly approved update must install the exact forced-prompt test APK and preserve practice.")
    prompt = report.get("eligibleUpdateSystemPromptShown")
    require(type(prompt) is bool and eligible.get("targetSdk") == 34 and eligible.get("installPromptShown") is prompt and
            eligible.get("installedApkSha256") == report["fixtureApkSha256"] and eligible.get("practiceSha256") == saved and
            (native_tap(eligible.get("tap")) if prompt else eligible.get("tap") is None),
            "The eligible update must install the exact fixture and record whether the OS asked for approval.")
    touches = report.get("consentTouches")
    require(isinstance(touches, dict) and all(native_tap(touches.get(name)) for name in ("openSettingsTap", "allowSourceTap")),
            "The updater must exercise native Android source settings and consent controls.")


def verify_installation_case_results(cases: dict, report: dict) -> None:
    require(isinstance(cases, dict) and cases.keys() == REJECTION_CASES.keys() | INSTALL_CASES.keys() and
            all(isinstance(case, dict) for case in cases.values()),
            "The Android updater must include all security, approval, and actual installation cases.")
    verify_rejections(cases, report.get("practiceBeforeSha256"))
    require(all(cases[name].get("expected") == cases[name].get("actual") == result for name, result in INSTALL_CASES.items()),
            "The Android updater must correctly defer, cancel, and complete the isolated native install cases.")
    verify_approvals(cases, report)


def verify_updater_device_report(report: dict, api: int, html_sha: str, apk_sha: str, release_version: str) -> None:
    require(report.get("schemaVersion") == 1 and report.get("apiLevel") == api and report.get("avd") == AVDS[api] and
            report.get("candidateApkSha256") == apk_sha and report.get("candidateHtmlSha256") == html_sha and
            isinstance(report.get("webView"), str) and bool(report["webView"].strip()) and
            report.get("transport") == "same-signer instrumentation / trusted private HTTPS over adb reverse" and
            report.get("runnerSha256") == digest((QA / ANDROID_UPDATER_RUNNER).read_bytes()) and
            report.get("instrumentationSourceSha256") == digest((QA / ANDROID_UPDATER_INSTRUMENTATION).read_bytes()), "The updater proof must identify exact release bytes and its isolated Android runtime.")
    fixtures, version, build = (UPDATE_INFO_FIXTURES, "1.8.30", 56) if requires_update_info_results(release_version) else (FIXTURES, "1.8.29", 55)
    require(report.get("fixtureVersion") == version and report.get("fixtureVersionCode") == build and
            all(report.get(field) == expected for field, expected in fixtures.items()) and
            report.get("fixtureSignerSha256") == ANDROID_PRODUCTION_SIGNER and
            report.get("installedVersionCode") == report["fixtureVersionCode"] and
            report.get("installedApkSha256") == report["fixtureApkSha256"],
            "The native updater must install the exact newer, production-signed synthetic APK.")
    require(all(report.get(field) is True for field in (
        "nativePackageInstaller", "unknownSourcesPromptShown", "unknownSourcesPermissionGranted",
        "systemInstallPromptShown", "installApproved",
    )), "The updater proof must exercise actual Android permission and installer consent.")
    saved = report.get("practiceBeforeSha256")
    require(is_sha(saved) and saved == report.get("practiceAfterInstallSha256") == report.get("practiceAfterReopenSha256"),
            "The Android automatic update must preserve the exact practice across install and reopening.")
    verify_installation_case_results(report.get("cases"), report)


def read_updater_screens(read: Callable[[str], bytes], folder: str, names: dict) -> dict[str, bytes]:
    require(isinstance(names, dict) and names.keys() >= REQUIRED_SCREENSHOTS and all(
        isinstance(name, str) and bool(re.fullmatch(r"[a-zA-Z0-9_-]+\.png", name)) and is_sha(expected)
        for name, expected in names.items()
    ), "Include the rendered Android permission, installer and completed-update screenshots.")
    evidence = {}
    for name, expected in names.items():
        path = f"{folder}/{name}"
        content = read(path)
        require(content.startswith(ANDROID_UPDATER_PNG) and digest(content) == expected,
                f"Android updater screenshot {path} differs from its receipt.")
        evidence[path] = content
    return evidence


def android_updater_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str, *,
                             release_version: str = ANDROID_UPDATER_RELEASE) -> dict[str, bytes]:
    evidence = {}
    avds = set()
    for api in (34, 36):
        folder = f"{ANDROID_UPDATER_EVIDENCE}/api{api}"
        path = f"{folder}/update-result.json"
        raw = read(path)
        report = json.loads(raw)
        require(isinstance(report, dict), "The device updater receipt must be a JSON object.")
        verify_updater_device_report(report, api, html_sha, apk_sha, release_version)
        evidence[path] = raw
        avds.add(report["avd"])
        evidence.update(read_updater_screens(read, folder, report.get("screenshots")))
    require(len(avds) == 2, "Android updater coverage must use separate isolated API 34 and 36 guests.")
    return evidence
