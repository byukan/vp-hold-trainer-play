"""Validate the offline trainer web release and its published predecessor."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
from verify_automatic_web_update import requires_automatic_update_regression_results
from verify_android_updater import ANDROID_UPDATER_RELEASE
from verify_update_info import UPDATE_INFO_RELEASE
import re

OFFLINE_WEB_APP_RELEASE = "1.8.26"
OFFLINE_WEB_APP_PREDECESSOR_VERSION = "1.8.25"
OFFLINE_WEB_APP_PREDECESSOR_COMMIT = "4569ef828bda8a63b1c473901e26aef844989fec"
OFFLINE_WEB_APP_PREDECESSOR_HTML = "103ae26ad7e1a948c5846ad6b17a99163dd903f9034d1475bb2e2f8d95039089"
OFFLINE_WEB_APP_PREDECESSOR_APK = "ca9ea137bc0c530edb87d8938db824ceb5944f01e5e94f7debe696d85dfb4582"
OFFLINE_WEB_APP_NATIVE_PREDECESSOR = (OFFLINE_WEB_APP_PREDECESSOR_VERSION, OFFLINE_WEB_APP_PREDECESSOR_APK)
OFFLINE_WEB_APP_RUNNER = "audit_offline_web_app.py"
SERVICE_WORKER = "sw.js"
OFFLINE_BASELINE_EVIDENCE = "offline-web-app-baseline"
OFFLINE_CANDIDATE_EVIDENCE = "offline-web-app"

QA = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n"
ENGINES = {"chromium", "webkit"}
CASES = {"cold-reopen", "reconnect-update", "failed-update-keeps-cache", "scoped-cache", "native-file-isolation"}


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_offline_web_app_results(version: str) -> bool:
    return version == OFFLINE_WEB_APP_RELEASE


def requires_offline_web_app_regression_results(version: str) -> bool:
    return requires_offline_web_app_results(version) or requires_automatic_update_regression_results(version)


def verify_offline_web_app_predecessor(commit: str, html: bytes) -> None:
    require(commit == OFFLINE_WEB_APP_PREDECESSOR_COMMIT and digest(html) == OFFLINE_WEB_APP_PREDECESSOR_HTML,
            "The offline web app gate must use the exact published 1.8.25 predecessor.")


def verify_offline_app_assets(names: list[str]) -> None:
    require([name for name in names if name.startswith("assets/") and not name.endswith("/")] == ["assets/index.html"],
            "The offline web worker must stay outside the signed Android package.")


def expected_web_markup(previous: bytes) -> bytes:
    pairs = (
        (b'<meta name="vp-trainer-version" content="1.8.25" />', b'<meta name="vp-trainer-version" content="1.8.26" />'),
        (b"manifest-src data:; base-uri 'none';", b"manifest-src data:; worker-src 'self'; base-uri 'none';"),
        (b'<p class="practice-save-status settings-save-status" id="settingsPracticeSaveStatus" role="status"></p>\n',
         b'<p class="practice-save-status settings-save-status" id="settingsPracticeSaveStatus" role="status"></p>\n'
         b'      <p class="practice-save-status" id="offlinePracticeStatus" role="status" hidden></p>\n'),
    )
    for before, after in pairs:
        require(previous.count(before) == 1, "The exact predecessor must identify the approved offline web changes.")
        previous = previous.replace(before, after, 1)
    return previous


def verify_registration_scope(registration: bytes) -> None:
    guards = (
        b'if (window.VpTrainerDevice || !window.isSecureContext ||',
        b'(location.protocol !== "https:" && location.protocol !== "http:")',
        b'if (location.pathname !== scope.pathname && location.pathname !== scope.pathname + "index.html") return;',
        b'const workerURL = new URL("sw.js", scope).href;',
        b'if (!worker || worker.scriptURL !== workerURL) return;',
        b'workers.register(workerURL, { scope: scope.href, updateViaCache: "none" })',
    )
    require(registration.startswith(b"<script>\n") and registration.endswith(b"</script>\n") and
            registration.count(b"<script>") == registration.count(b"</script>") == 1 and
            all(registration.count(guard) == 1 for guard in guards),
            "The offline registration must be same-scope, secure-context only and dormant in Android.")


def verify_offline_html_scope(previous: bytes, html: bytes, worker: bytes) -> None:
    suffix = b"</body>\n</html>\n"
    expected = expected_web_markup(previous)
    require(expected.endswith(suffix) and html.endswith(suffix), "The offline trainer must preserve the complete document.")
    prefix = expected[:-len(suffix)]
    require(html.startswith(prefix), "The offline release must preserve the existing gameplay, layout and native code.")
    verify_registration_scope(html[len(prefix):-len(suffix)])
    expected_version = f'const VERSION = "{OFFLINE_WEB_APP_RELEASE}";'.encode()
    guards = (
        b"new URL(self.registration.scope)", b"store.get(TRAINER_URL)", b"store.put(replacement, TRAINER_URL)",
        b'credentials: "omit"', b'mode: "same-origin"', b'redirect: "error"',
        b'request.method === "GET" && request.mode === "navigate" && isTrainerURL(request.url)',
    )
    require(worker.count(expected_version) == 1 and all(worker.count(guard) == 1 for guard in guards) and
            b"importScripts(" not in worker,
            "The service worker must identify this release and store only the scoped trainer HTML.")


def report_object(content: bytes) -> dict:
    loaded = json.loads(content)
    require(isinstance(loaded, dict), "Offline web app evidence must be a JSON object.")
    return loaded


def sha_value(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def all_true(data: dict, names: tuple[str, ...]) -> bool:
    return all(data.get(name) is True for name in names)


def same_practice(observed: dict, before: str, after: str) -> bool:
    return sha_value(observed.get(before)) and observed.get(before) == observed.get(after)


def verify_cold_reopen(observed: dict, html_sha: str) -> None:
    require(all_true(observed, ("browserClosedAndRelaunched", "offlineReload", "existingHomeScreenScope", "settingsPreserved")) and
            same_practice(observed, "practiceHashBeforeClose", "practiceHashAfterReopen") and
            observed.get("offlineGradeCount") == 3 and observed.get("offlineContinuedHand") == 4 and
            observed.get("cachedHtmlSha256") == html_sha and observed.get("offlineSuccessfulServerResponses") == 0,
            "The offline trainer must cold open, restore practice and settings, and complete a hand without server responses.")


def verify_reconnect(observed: dict, html: bytes, worker: bytes) -> None:
    version = re.search(rb'<meta name="vp-trainer-version" content="(\d+\.\d+\.\d+)"', html)
    require(version is not None, "The offline trainer must identify its exact release version.")
    current = version[1].decode()
    major, minor, patch = current.split(".")
    next_version = f"{major}.{minor}.{int(patch) + 1}"
    old_meta = f'<meta name="vp-trainer-version" content="{current}"'.encode()
    new_meta = f'<meta name="vp-trainer-version" content="{next_version}"'.encode()
    new_html = html.replace(old_meta, new_meta, 1)
    new_worker = worker.replace(current.encode(), next_version.encode())
    new_worker = new_worker.replace(digest(html).encode(), digest(new_html).encode())
    require(observed.get("priorVersion") == current and observed.get("newVersion") == next_version and
            observed.get("followupHtmlSha256") == digest(new_html) and
            observed.get("followupWorkerSha256") == digest(new_worker) and observed.get("coldOfflineHtmlSha256") == digest(html) and
            all_true(observed, ("coldOfflineDocumentBeforeReconnect", "firstOnlineUpdateRequested",
                                 "activeHandPreserved", "settingsPreserved", "updatedReleaseReloadOnline",
                                 "newReleaseOpenedOffline")) and
            same_practice(observed, "practiceHashBeforeUpdate", "practiceHashAfterUpdate"),
            "Reconnection must update the next offline launch without changing the current hand or practice.")


def verify_failed_update(observed: dict, html_sha: str) -> None:
    require(observed.get("invalidHttpStatusesRejected") == [404, 200] and
            observed.get("retainedCachedHtmlSha256") == html_sha and sha_value(observed.get("retainedPracticeHash")) and
            observed.get("failedUpdateOfflineReopen") is True and observed.get("offlineSuccessfulServerResponses") == 0,
            "A failed online refresh must preserve the exact offline trainer and practice.")


def verify_scope(observed: dict) -> None:
    require(observed.get("cachedPaths") == ["/vp-hold-trainer-play/"] and
            all_true(observed, ("uncachedInstallerAndSibling", "uncachedApk")) and observed.get("offlineSuccessfulServerResponses") == 0,
            "The service worker must leave installer, Android download, and neighboring projects outside its cache.")


def verify_android_isolation(observed: dict, html: bytes) -> None:
    require(all_true(observed, ("bundledFilePlayable", "bundledFileNoNetworkRequests",
                                 "bundledFileNoWorkerRegistration", "nativeBridgeNoWorkerRequest")),
            "Android file and bridge routes must work without registering the browser worker.")
    if any(f'<meta name="vp-trainer-version" content="{version}"'.encode() in html
           for version in (ANDROID_UPDATER_RELEASE, UPDATE_INFO_RELEASE)):
        require(all_true(observed, (
            "nativeBridgeNoWorkerRegistration", "nativeBridgeNoOfflineReady", "nativeBridgePlayable",
            "bundledFileNoNativeUpdater", "nativeBridgeHeldUpdateGuard", "nativeBridgeRejectsMismatchedSave",
        )), "The native update boundary must be bridge-only and reject a stale save revision while preserving play.")


def verify_candidate_case(case: dict, html: bytes, worker: bytes) -> None:
    observed = case.get("observed")
    name = case["id"]
    require(isinstance(observed, dict) and case.get("result") == "PASS",
            f"Offline web app check {case['engine']} {name} must pass.")
    if name == "cold-reopen":
        verify_cold_reopen(observed, digest(html))
    elif name == "reconnect-update":
        verify_reconnect(observed, html, worker)
    elif name == "failed-update-keeps-cache":
        verify_failed_update(observed, digest(html))
    elif name == "scoped-cache":
        verify_scope(observed)
    else:
        verify_android_isolation(observed, html)


def verify_baseline_case(case: dict) -> None:
    observed = case.get("observed")
    require(case.get("result") == "FAIL" and case.get("error") == "no-offline-cold-navigation" and
            isinstance(observed, dict) and observed.get("navigationFailed") is True and
            observed.get("offlineSuccessfulServerResponses") == 0 and sha_value(observed.get("practiceHashBeforeClose")),
            "The exact pre-worker 1.8.25 browser must reproduce a failed cold offline launch.")


def verify_report(report: dict, profile: str, html_sha: str, worker_sha: str | None) -> None:
    browsers = report.get("browsers")
    checks = report.get("checks")
    runner_sha = digest((QA / OFFLINE_WEB_APP_RUNNER).read_bytes())
    require(report.get("schemaVersion") == 1 and report.get("profile") == profile and report.get("htmlSha256") == html_sha and
            "serviceWorkerSha256" in report and report["serviceWorkerSha256"] == worker_sha and
            report.get("baselineSha256") == OFFLINE_WEB_APP_PREDECESSOR_HTML and report.get("runnerSha256") == runner_sha and
            isinstance(browsers, dict) and browsers.keys() == ENGINES and
            all(isinstance(version, str) and bool(version.strip()) for version in browsers.values()),
            "Offline evidence must identify the exact HTML, service worker, original baseline, runner, and browser engines.")
    expected_cases = {"cold-reopen"} if profile == "baseline" else CASES
    expected = {(engine, case) for engine in ENGINES for case in expected_cases}
    require(isinstance(checks, list) and len(checks) == len(expected) and all(isinstance(case, dict) for case in checks) and
            {(case.get("engine"), case.get("id")) for case in checks} == expected,
            "Offline browser evidence must cover every required case in both engines exactly once.")


def screenshot_evidence(read: Callable[[str], bytes], directory: str, case: dict) -> tuple[str, bytes]:
    expected = f"{case['engine']}-{case['id']}.png"
    path = f"{directory}/{expected}"
    require(case.get("screenshot") == expected, "The offline report must identify the rendered checkpoint.")
    screenshot = read(path)
    require(screenshot.startswith(PNG) and case.get("screenshotSha256") == digest(screenshot),
            f"Offline screenshot {path} does not match its recorded PNG.")
    return path, screenshot


def offline_web_app_evidence(read: Callable[[str], bytes], html: bytes, worker: bytes) -> dict[str, bytes]:
    baseline_path = f"{OFFLINE_BASELINE_EVIDENCE}/results.json"
    candidate_path = f"{OFFLINE_CANDIDATE_EVIDENCE}/results.json"
    evidence = {baseline_path: read(baseline_path), candidate_path: read(candidate_path)}
    baseline, candidate = report_object(evidence[baseline_path]), report_object(evidence[candidate_path])
    verify_report(baseline, "baseline", OFFLINE_WEB_APP_PREDECESSOR_HTML, None)
    verify_report(candidate, "candidate", digest(html), digest(worker))
    require(baseline["browsers"] == candidate["browsers"], "Use the same browser versions for the offline comparison.")
    for case in baseline["checks"]:
        verify_baseline_case(case)
    for case in candidate["checks"]:
        verify_candidate_case(case, html, worker)
    for directory, report in ((OFFLINE_BASELINE_EVIDENCE, baseline), (OFFLINE_CANDIDATE_EVIDENCE, candidate)):
        evidence.update(screenshot_evidence(read, directory, case) for case in report["checks"])
    return evidence
