"""Verify the release introducing the About / Updates status and manual check."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
import re


UPDATE_INFO_RELEASE = "1.8.29"
UPDATE_INFO_BUILD = 55
UPDATE_INFO_PREDECESSOR_VERSION = "1.8.28"
UPDATE_INFO_PREDECESSOR_COMMIT = "4f471955634e0c43ebacc2ab752d813255342e8d"
UPDATE_INFO_PREDECESSOR_HTML = "5699dccf2203744815d2b46b5cb4fdda76ad075dad38b90dace50ce5e0e1685b"
UPDATE_INFO_PREDECESSOR_WORKER = "509b10f9c155fa5a9d733caf33b0d5461ab5a25243ba5f1b97d93fc9cf88509d"
UPDATE_INFO_PREDECESSOR_APK = "ca35f1c540ac26fc541a7673bf6b4e481e0cf846ee9163e7e1b687683a943697"
UPDATE_INFO_PREDECESSOR_FEED = "fe239fa9d44058fb6802cffc7d204a5d6d18bc93dee2349ffab1dabe3f291379"
UPDATE_INFO_NATIVE_PREDECESSOR = (UPDATE_INFO_PREDECESSOR_VERSION, UPDATE_INFO_PREDECESSOR_APK)
UPDATE_INFO_WEB_RUNNER = "audit_update_info_web.py"
UPDATE_INFO_NATIVE_RUNNER = "android/updater/run_android_update_info.py"
UPDATE_INFO_WEB_BASELINE = "update-info-web-baseline"
UPDATE_INFO_WEB_EVIDENCE = "update-info-web"
UPDATE_INFO_NATIVE_EVIDENCE = "android-update-info-native"
QA = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n"
ENGINES = {"chromium", "webkit"}
UPDATER_FIXTURES = {
    "fixtureApkSha256": "0c8db063ebeed2be668aca69c30f0f39e91e0b4216630cd33a4770ae011c9615",
    "forcedPromptFixtureApkSha256": "39ea8fad80487be3eb5785bde9a5c329043c16984c55e089ef36e975be349a83",
    "wrongSignerFixtureApkSha256": "679288ec7c97afd81b835e881f97cf468ec8054ffaa17d704d8dd4ee16dee5ee",
}
ABOUT_VIEWPORTS = {
    "about-menu-compact": {"width": 320, "height": 568},
    "about-menu-standard": {"width": 390, "height": 664},
    "about-menu-tall": {"width": 430, "height": 932},
}
WEB_CASES = ABOUT_VIEWPORTS.keys() | {
    "manual-up-to-date", "manual-offline", "manual-invalid-server-response", "manual-in-flight-coalescing",
    "manual-pending-held", "manual-pending-overlay",
}
NATIVE_CASES = {
    "offline", "automatic-current", "manual-checking", "malformed-failed",
    "manual-current", "retry-after-later", "retry-after-cancel", "safe-active-hand",
}
NATIVE_MESSAGES = {
    "checking": "Checking for updates…",
    "offline": "You're offline. Reconnect to check for updates.",
    "current": "You're up to date.",
    "failed": "Couldn't check for updates. Try again.",
    "available": "Update 1.8.30 ready. It will apply when practice can safely reopen.",
    "postponed": "Update postponed. Use Check for updates to try again.",
}

JAVA_ROOT = "app/src/main/java/com/vphold/trainer"
NATIVE_APPROVED_SOURCES = {
    "AndroidManifest.xml": "2477a91cf3c9d8b0995f9430f2fb633d060809a081cfd83865650a8a6f4fcacc",
    f"{JAVA_ROOT}/MainActivity.java": "0625f61fa1159b44cd7b31ea9f78496637069005f4cbd997a3010ae2059e6d57",
    f"{JAVA_ROOT}/TrainerDevice.java": "8cf72796112bfb575afe14bd29a9ff875923d0ed72a2d2d34e3c28ac7d83f0c8",
    f"{JAVA_ROOT}/TrainerUpdateClient.java": "b9ccc7512252532f0e574812626d723e0752556cd4e82613172df46ae4ce5bc3",
    f"{JAVA_ROOT}/TrainerUpdater.java": "5b39b700cc35d409c4def32ea00a3de6b960bf1295a22a44b8e26e9c7e87253b",
    f"{JAVA_ROOT}/TrainerUpdateResultReceiver.java": "0f895ccac04160718c9c68e43f8ee277de741a6a84c8803f409db17602012796",
    f"{JAVA_ROOT}/TrainerWebView.java": "3087fa2b7a0c3a0ef3df625d9066b4842457cb138e481498456270d410fe02a6",
}


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_update_info_results(version: str) -> bool:
    return version == UPDATE_INFO_RELEASE


def verify_update_info_predecessor(commit: str, html: bytes, worker: bytes, feed: bytes) -> None:
    require(commit == UPDATE_INFO_PREDECESSOR_COMMIT and digest(html) == UPDATE_INFO_PREDECESSOR_HTML and
            digest(worker) == UPDATE_INFO_PREDECESSOR_WORKER and digest(feed) == UPDATE_INFO_PREDECESSOR_FEED,
            "The update info gate must use the exact published 1.8.28 HTML, service worker and Android feed.")


def section(source: bytes, start: bytes, end: bytes) -> tuple[bytes, bytes, bytes]:
    require(source.count(start) == 1 and source.count(end) == 1 and source.index(start) < source.index(end),
            "The update status source must identify and preserve the existing document boundaries.")
    before, rest = source.split(start, 1)
    body, after = rest.split(end, 1)
    return before, start + body, end + after


def split_web_bootstrap(html: bytes) -> tuple[bytes, bytes]:
    start = b"\n<script>\n  (() => {\n"
    require(html.count(start) == 1 and html.endswith(b"</script>\n</body>\n</html>\n"),
            "Preserve the single web update bootstrap and closing document structure.")
    before, script = html.split(start, 1)
    return before, start + script


def verify_menu_markup(previous: bytes, current: bytes) -> None:
    css_before, css, css_after = section(current, b"    .update-details {\n", b"    .settings-section-title {")
    require(css.count(b".update-details") >= 6 and b"min-height: 48px" in css and b"@import" not in css,
            "Keep the new update controls within the existing accessible Settings styling.")
    without_css = css_before + css_after
    panels = list(re.finditer(rb'      <section class="update-details" id="updateDetails"[^>]*>.*?\n      </section>\n',
                              without_css, re.S))
    require(len(panels) == 1, "The update details must be a single scoped Settings section.")
    panel = panels[0]
    menu = panel[0]
    controls = (b'id="installedAppVersion"', b'id="lastUpdateCheck"', b'id="updateCheckStatus" role="status"',
                b'id="checkForUpdatesBtn">Check for updates</button>')
    require(all(menu.count(value) == 1 for value in controls) and b"<script" not in menu,
            "The About and updates section must present version, last check, status and the manual check.")
    require(previous.replace(b'content="1.8.28"', b'content="1.8.29"', 1) == without_css[:panel.start()] + without_css[panel.end():],
            "The release must preserve trainer gameplay, layout and markup outside the new About section.")


def verify_safe_web_bootstrap(previous: bytes, current: bytes) -> None:
    start, end = b"    function isNewerVersion(", b"    function askWorker("
    require(section(previous, start, end)[1] == section(current, start, end)[1],
            "The new status controls must preserve the existing safe automatic-update boundary.")
    web_scope = (
        b'if (window.VpTrainerDevice) {', b"window.VpTrainerDevice.updateStatus()", b"window.VpTrainerDevice.checkForUpdates()",
        b"if (!window.isSecureContext ||", b'location.protocol !== "https:" && location.protocol !== "http:"',
        b'location.pathname !== scope.pathname && location.pathname !== scope.pathname + "index.html"',
        b'new URL("sw.js", scope).href', b'workers.register(workerURL, { scope: scope.href, updateViaCache: "none" })',
        b"worker.scriptURL !== workerURL",
        b"let appliedStatusId = 0;", b"if (id > appliedStatusId) {", b"appliedStatusId = id;",
    )
    require(all(current.count(marker) == 1 if marker != b"worker.scriptURL !== workerURL" else current.count(marker) >= 1 for marker in web_scope)
            and b".innerHTML" not in current,
            "Update status must use the native bridge or the scoped browser worker and apply worker replies in order.")


def worker_envelope(worker: bytes) -> tuple[bytes, bytes, bytes]:
    before, _, tail = section(worker, b"async function refreshTrainer()", b"let refreshing = null;")
    anchor = b"    return (await refreshOnce()).response.clone();"
    tail = tail.replace(anchor, b"    return (await refreshOnce()).clone();", 1)
    start = b'  event.waitUntil((async () => {\n    '
    marker = b'self.addEventListener("message", event => {'
    require(tail.count(marker) == 1, "Use the existing first-party update status message route.")
    routes, message = tail.split(marker, 1)
    require(message.count(start) == 1, "Preserve the existing worker message source and scope validation.")
    guard, payload = message.split(start, 1)
    return before, routes + marker + guard, payload


def verify_update_info_scope(previous_html: bytes, html: bytes, previous_worker: bytes, worker: bytes) -> None:
    old_core, old_bootstrap = split_web_bootstrap(previous_html)
    core, bootstrap = split_web_bootstrap(html)
    verify_menu_markup(old_core, core)
    verify_safe_web_bootstrap(old_bootstrap, bootstrap)
    original, old_routes, _ = worker_envelope(previous_worker)
    new, routes, payload = worker_envelope(worker)
    require(original.replace(b'const VERSION = "1.8.28";', b'const VERSION = "1.8.29";', 1) == new and
            old_routes == routes and b"report.checkResult" in payload and b"report.checkedAt" in payload,
            "The worker may report a manual check result while retaining its secure fetch, storage and scope.")


def verify_update_info_native_sources(read: Callable[[str], bytes]) -> None:
    for name, expected in NATIVE_APPROVED_SOURCES.items():
        require(digest(read(name)) == expected, f"The update info release must retain the reviewed native source {name}.")


def read_receipt(content: bytes) -> dict:
    result = json.loads(content)
    require(isinstance(result, dict), "The update status receipt must be a JSON object.")
    return result


def all_true(observed: dict, names: tuple[str, ...]) -> bool:
    return all(observed.get(name) is True for name in names)


def epoch(value: object) -> bool:
    return type(value) is int and value > 0


def increasing(*values: int) -> bool:
    return all(epoch(value) for value in values) and all(before < after for before, after in zip(values, values[1:]))


def is_sha(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def same_practice(observed: dict) -> bool:
    before = observed.get("rawPracticeHashBefore")
    return is_sha(before) and before == observed.get("rawPracticeHashAfter")


def assets(version: str, html: bytes, worker: bytes) -> dict[str, str]:
    return {"version": version, "htmlSha256": digest(html), "serviceWorkerSha256": digest(worker)}


def successor_assets(version: str, html: bytes, worker: bytes) -> dict[str, str]:
    major, minor, patch = version.split(".")
    successor = f"{major}.{minor}.{int(patch) + 1}"
    marker = f'<meta name="vp-trainer-version" content="{version}"'.encode()
    next_html = html.replace(marker, f'<meta name="vp-trainer-version" content="{successor}"'.encode(), 1)
    next_worker = worker.replace(version.encode(), successor.encode()).replace(digest(html).encode(), digest(next_html).encode())
    return assets(successor, next_html, next_worker)


def engine_versions(report: dict) -> dict[str, str]:
    values = report.get("engines")
    require(isinstance(values, list) and len(values) == len(ENGINES) and all(
        isinstance(value, dict) and isinstance(value.get("version"), str) and bool(value["version"].strip()) for value in values
    ), "Update status evidence must identify the actual Chromium and WebKit engines.")
    versions = {value.get("name"): value["version"] for value in values}
    require(versions.keys() == ENGINES, "Update status evidence must cover both browser engines.")
    return versions


def verify_web_report(report: dict, level: str, current: dict, predecessor: dict, successor: dict) -> None:
    runners = {"runnerSha256": UPDATE_INFO_WEB_RUNNER, "automaticRunnerSha256": "audit_automatic_web_update.py",
               "offlineRunnerSha256": "audit_offline_web_app.py"}
    require(report.get("schemaVersion") == 1 and report.get("level") == level and report.get("profile") == "iPhone 13" and
            all(report.get(key) == value for key, value in current.items()) and
            report.get("predecessor") == predecessor and report.get("successor") == successor and
            all(report.get(key) == digest((QA / name).read_bytes()) for key, name in runners.items()),
            "Update status evidence must identify the exact published predecessor, successor, candidate and test runners.")
    cases = report.get("checks")
    names = WEB_CASES if level == "candidate" else {"legacy-about-menu-missing"}
    expected = {(engine, name) for engine in ENGINES for name in names}
    require(isinstance(cases, list) and len(cases) == len(expected) and all(isinstance(case, dict) for case in cases) and
            {(case.get("engine"), case.get("id")) for case in cases} == expected,
            "Update status evidence must contain every required test case from both engines.")


def web_layout(observed: dict, name: str, engine: str) -> None:
    target = observed.get("checkTargetCss")
    require(observed.get("viewportCss") == ABOUT_VIEWPORTS[name] and observed.get("dialogLabel") == "Game & settings" and
            observed.get("status") == "current" and epoch(observed.get("lastCheckEpochMs")) and
            observed.get("keyboardNavigation") == ("Alt+Tab" if engine == "webkit" else "Tab") and
            all_true(observed, (
                "installedVersionVisible", "statusLiveRegion", "focusReachedViaTab", "focusWrappedBothWays",
                "focusReturnedViaEscape", "sectionFitsViewport", "noHorizontalOverflow", "plainTabStayedInDialog",
            )) and isinstance(target, dict) and all(type(target.get(axis)) is int and target[axis] >= 44 for axis in ("width", "height")),
            "About and updates must fit the phone viewport with readable status, a full tap target and reliable keyboard focus.")


def web_manual_result(observed: dict, case: str, html_sha: str) -> None:
    if case == "manual-up-to-date":
        require(observed.get("status") == "current" and all_true(observed, (
            "keyboardActivatedCheck", "focusRetained", "sameDocument", "networkReceivedExactHtml", "practiceUnchanged",
        )) and increasing(observed.get("timestampBefore"), observed.get("timestampAfter")),
            "A successful manual check must request the exact app, update its timestamp and preserve practice and focus.")
    elif case == "manual-offline":
        require(observed.get("status") == "offline" and observed.get("onlineRecoveryStatus") == "current" and
                all_true(observed, ("knownOffline", "coldOfflineLastCheckPreserved", "practiceUnchanged")) and
                observed.get("offlineSuccessfulServerResponses") == observed.get("coldOfflineSuccessfulServerResponses") == 0 and
                increasing(observed.get("timestampBefore"), observed.get("timestampAfter"), observed.get("reconnectTimestamp")),
                "An offline manual check must preserve practice, remember the attempt across relaunch, and recover online.")
    elif case == "manual-invalid-server-response":
        expected = {name: "failed" for name in ("http404", "invalidHtml", "staleHtml", "lostConnection")}
        moments = observed.get("strictlyIncreasingTimestamps")
        require(observed.get("failureStatuses") == expected and observed.get("staleResponseVersion") == UPDATE_INFO_PREDECESSOR_VERSION and
                observed.get("recoveredStatus") == "current" and isinstance(moments, list) and len(moments) == 6 and
                increasing(*moments) and observed.get("retainedCachedHtmlSha256") == html_sha and observed.get("practiceUnchanged") is True,
                "A failed check must reject invalid and stale network results while retaining the exact app and practice.")
    else:
        require(observed.get("inFlightStatus") == "checking" and observed.get("resultStatus") == "current" and
                observed.get("repeatTrustedActions") == 6 and observed.get("oneCanonicalRequest") == 1 and
                all_true(observed, ("keyboardFocusRetained", "ariaDisabledWhileChecking", "practiceUnchanged")) and
                increasing(observed.get("timestampBefore"), observed.get("timestampAfter")),
                "Repeat manual checks while busy must coalesce to one request and preserve keyboard focus and practice.")


def web_pending_result(observed: dict, case: str, successor: dict) -> None:
    require(observed.get("statusBeforeSafePoint") == "available" and epoch(observed.get("availableCheckEpochMs")) and
            observed.get("installedAfterSafePoint") == successor["version"] and observed.get("automaticNavigations") == 1,
            "A verified manual update must become available and apply once at the safe boundary.")
    if case == "manual-pending-overlay":
        require(observed.get("deferredWhileOverlayOpen") is True and same_practice(observed),
                "The manual check must defer reload while Menu stays open and restore exactly the same practice.")
    else:
        require(observed.get("deferredAfterMenuClosedUntilDraw") is True and
                observed.get("beforeHeldMask") == observed.get("afterHeldMask") == 9 and
                observed.get("gradesBefore") == 2 and observed.get("gradesAfter") == 3 and
                observed.get("rawSaveAtNavigationPreserved") is True,
                "The manual check must wait for one Draw, retaining the selected cards and exact saved grade.")
        withheld = observed.get("withheldStartupRefreshRequests")
        require(all_true(observed, ("affirmativeOfflineReadyReply", "offlineReadyWithNewerRefreshPending")) and
                type(withheld) is int and withheld > 0,
                "The verified offline status must remain visible while a newer refresh is pending.")


def verify_web_case(case: dict, level: str, current: dict, successor: dict) -> None:
    observed, name = case.get("observed"), case["id"]
    require(isinstance(observed, dict) and observed.get("displayedVersion") == current["version"],
            "Each About status test must begin from the exact displayed trainer version.")
    if level == "baseline":
        require(case.get("result") == "expected-regression" and all_true(observed, (
            "menuOpenedByKeyboard", "offlineReadinessPresent", "aboutPanelAbsent", "manualCheckAbsent",
        )), "The exact prior Menu must reproduce the missing About panel and manual check.")
        return
    require(case.get("result") == "pass", f"Update status test {case['engine']} {name} must pass.")
    if name in ABOUT_VIEWPORTS:
        web_layout(observed, name, case["engine"])
    elif name in ("manual-pending-held", "manual-pending-overlay"):
        web_pending_result(observed, name, successor)
    else:
        web_manual_result(observed, name, current["htmlSha256"])


def picture(read: Callable[[str], bytes], folder: str, name: str, sha: str) -> tuple[str, bytes]:
    require(isinstance(name, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]+\.png", name)),
            "Update status screenshots must use simple named PNG files.")
    path = f"{folder}/{name}"
    body = read(path)
    require(body.startswith(PNG) and digest(body) == sha, f"Update status screenshot {path} differs from its receipt.")
    return path, body


def web_update_info_evidence(read: Callable[[str], bytes], prior_html: bytes, prior_worker: bytes,
                             html: bytes, worker: bytes) -> dict[str, bytes]:
    evidence = {}
    versions = []
    predecessor = assets(UPDATE_INFO_PREDECESSOR_VERSION, prior_html, prior_worker)
    for level, folder, version, source_html, source_worker in (
        ("baseline", UPDATE_INFO_WEB_BASELINE, UPDATE_INFO_PREDECESSOR_VERSION, prior_html, prior_worker),
        ("candidate", UPDATE_INFO_WEB_EVIDENCE, UPDATE_INFO_RELEASE, html, worker),
    ):
        path = f"{folder}/results.json"
        evidence[path] = read(path)
        receipt = read_receipt(evidence[path])
        current = assets(version, source_html, source_worker)
        successor = successor_assets(version, source_html, source_worker)
        verify_web_report(receipt, level, current, predecessor, successor)
        versions.append(engine_versions(receipt))
        for case in receipt["checks"]:
            verify_web_case(case, level, current, successor)
            name = f"{case['engine']}-{case['id']}.png"
            require(case.get("screenshot") == name, "Each update status test must identify the matching rendered checkpoint.")
            evidence.update([picture(read, folder, name, case.get("screenshotSha256"))])
    require(versions[0] == versions[1], "Compare update status on the same Chromium and WebKit versions.")
    return evidence


def status_panel(panel: dict, status: str, *, never: bool = False) -> None:
    require(isinstance(panel, dict) and panel.get("version") == f"{UPDATE_INFO_RELEASE} · build {UPDATE_INFO_BUILD}" and
            panel.get("status") == NATIVE_MESSAGES[status] and panel.get("buttonEnabled") is (status != "checking") and
            isinstance(panel.get("lastChecked"), str) and bool(panel["lastChecked"].strip()) and
            (panel["lastChecked"] == "Not checked yet") is never,
            "The real Android Menu must show the exact installed build, check time, status and usable check control.")


def tap(value: object) -> bool:
    match = re.fullmatch(r"tap [0-9]+ [0-9]+ down=([0-9]+) up=([0-9]+)", value) if isinstance(value, str) else None
    return match is not None and 0 < int(match[1]) <= int(match[2])


def verify_native_checks(cases: dict) -> None:
    offline, current, checking, failed, manual = (cases[name] for name in (
        "offline", "automatic-current", "manual-checking", "malformed-failed", "manual-current",
    ))
    status_panel(offline.get("visible"), "offline")
    status_panel(offline.get("afterManual"), "offline")
    require(all_true(offline, ("networkOffline", "practicePreserved")) and tap(offline.get("manualTap")) and
            increasing(offline.get("initialEpoch"), offline.get("lastCheckedEpoch")), "Offline manual status must retain native practice.")
    status_panel(current.get("beforeFirstCompletion"), "checking", never=True)
    status_panel(current.get("visible"), "current")
    status_panel(checking.get("visible"), "checking")
    require(current.get("routes") == ["feed"] and all_true(checking, ("lastCheckUnchanged", "oneRequest")) and
            tap(checking.get("manualTap")) and tap(checking.get("duplicateTap")), "Repeated checks must share one feed request in the native Menu.")
    status_panel(failed.get("visible"), "failed")
    status_panel(manual.get("visible"), "current")
    require(failed.get("routes") == ["feed"] and failed.get("installPromptShown") is False and
            manual.get("installPromptShown") is False and manual.get("persistedCheckAcrossRelaunch") is True and
            tap(manual.get("manualTap")) and increasing(current.get("lastCheckedEpoch"), failed.get("lastCheckedEpoch"),
                                                      manual.get("lastCheckedEpoch")), "Native manual status must recover from a failed feed and survive relaunch.")


def verify_native_retry(cases: dict) -> None:
    later, cancelled, held = (cases[name] for name in ("retry-after-later", "retry-after-cancel", "safe-active-hand"))
    for branch in (later, cancelled):
        status_panel(branch.get("visible"), "postponed")
        status_panel(branch.get("available"), "available")
        require(branch.get("sameBuild") == 56 and all_true(branch, (
            "noPromptBeforeManual", "actualPromptShown", "practicePreserved",
        )) and tap(branch.get("manualTap")), "The native user must be able to retry the same postponed build without an automatic prompt.")
        require(branch.get("menuDismissAction") == "KEYCODE_BACK" and all_true(branch, (
            "menuOpenBeforeBack", "noPromptBeforeBack", "promptWithoutFurtherInput",
        )), "Android Back must dismiss Menu and wake the verified installer without another interaction.")
    require(tap(later.get("laterTap")) and isinstance(later.get("consentTouches"), dict) and
            all(tap(later["consentTouches"].get(name)) for name in ("openSettingsTap", "allowSourceTap")) and
            all(tap(cancelled.get(name)) for name in ("firstCancelTap", "secondCancelTap")),
            "Verify physical Android controls for deferral, source permission and system cancellation.")
    touches = held.get("nativeTouches")
    require(held.get("gradeDelta") == 1 and all_true(held, (
        "heldStatePersistedBeforeDownload", "verifiedDownloadCompleted", "sameHeldHandAfterDownload",
        "noInstallPromptDuringPlay", "actualPromptAfterGrade", "cancelPreservedGrade",
    )) and isinstance(touches, dict) and all(tap(touches.get(name)) for name in ("deal", "hold", "draw", "cancel")),
            "The Android update must wait for the active hand to finish and retain the one grade if cancelled.")


def native_update_info_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str) -> dict[str, bytes]:
    evidence = {}
    runner_sha = digest((QA / UPDATE_INFO_NATIVE_RUNNER).read_bytes())
    for api in (34, 36):
        folder = f"{UPDATE_INFO_NATIVE_EVIDENCE}/api{api}"
        path = f"{folder}/update-result.json"
        evidence[path] = read(path)
        report = read_receipt(evidence[path])
        require(report.get("schemaVersion") == 1 and report.get("apiLevel") == api and report.get("avd") == f"VPUpdater{api}" and
                isinstance(report.get("webView"), str) and bool(report["webView"]) and
                report.get("candidateApkSha256") == apk_sha and report.get("candidateHtmlSha256") == html_sha and
                report.get("candidateVersion") == UPDATE_INFO_RELEASE and report.get("candidateVersionCode") == UPDATE_INFO_BUILD and
                report.get("fixtureApkSha256") == UPDATER_FIXTURES["forcedPromptFixtureApkSha256"] and
                report.get("runnerSha256") == runner_sha, "Native update info tests must identify both exact signed artifacts and the real isolated Android runtime.")
        saved = report.get("practiceBeforeSha256")
        require(is_sha(saved) and saved == report.get("practiceAfterSha256"),
                "Checking or postponing a native update must preserve exact practice bytes.")
        checks = report.get("checks")
        require(isinstance(checks, dict) and checks.keys() == NATIVE_CASES and all(isinstance(case, dict) for case in checks.values()),
                "The native update info report must cover status, manual checks, both retry cases and active-hand timing.")
        verify_native_checks(checks)
        verify_native_retry(checks)
        shots = report.get("screenshots")
        require(isinstance(shots, dict) and len(shots) >= 8, "Include the rendered native status and installer checkpoints.")
        evidence.update(picture(read, folder, name, sha) for name, sha in shots.items())
    return evidence
