"""Require first-tap regression evidence for the exact APK being released."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

import visible_plan as plan
from verify_hold_gestures import (
    BROWSER_BASELINE_REPORT, HOLD_GESTURE_REPORTS, PARITY_BASELINE_APK, SELECTION_PARITY_REPORTS,
    expected_browser_failures, requires_hold_gesture_results, requires_selection_parity,
    verify_browser_hold_baseline, verify_historical_hold_reports, verify_native_hold_strokes,
)
from verify_rapid_deal import (
    RAPID_DEAL_BASELINE_APK, RAPID_DEAL_REPORTS, rapid_deal_browser_cases, requires_rapid_deal_results,
    verify_browser_rapid_deal_baseline, verify_historical_tap_report, verify_native_rapid_deal,
)
from verify_practice_feedback import (
    HOLD_VOLUME_NATIVE_PREDECESSOR, PRACTICE_FEEDBACK_BASELINE_APK, PRACTICE_FEEDBACK_REPORTS,
    requires_practice_feedback_results,
    expected_browser_failures as expected_practice_feedback_browser_failures,
    verify_browser_practice_feedback_baseline, verify_native_practice_feedback,
)
from verify_quiz_recap import QUIZ_RECAP_BASELINE_APK, QUIZ_RECAP_BASELINE_VERSION
from verify_paired_review import PAIRED_REVIEW_PREDECESSOR_APK, PAIRED_REVIEW_PREDECESSOR_VERSION
from verify_paytable_layout import PAYTABLE_NATIVE_PREDECESSOR, PAYTABLE_RELEASE
from verify_ios_audio import IOS_AUDIO_NATIVE_PREDECESSOR, IOS_AUDIO_RELEASE
from verify_legacy_viewport import LEGACY_VIEWPORT_NATIVE_PREDECESSOR, LEGACY_VIEWPORT_RELEASE
from verify_offline_web_app import OFFLINE_WEB_APP_NATIVE_PREDECESSOR, OFFLINE_WEB_APP_RELEASE
from verify_automatic_web_update import AUTOMATIC_UPDATE_NATIVE_PREDECESSOR, AUTOMATIC_UPDATE_RELEASE
from verify_android_updater import ANDROID_UPDATER_NATIVE_PREDECESSOR, ANDROID_UPDATER_RELEASE
from verify_update_info import UPDATE_INFO_NATIVE_PREDECESSOR, UPDATE_INFO_RELEASE

PINCH_NEGATIVE_CONTROL_SHA256 = "4a31ea89a60aa4f7be7f6a9a71929bce29aa844b6ba4a47f46a8befd1cf923d4"
PREVIOUS_ANDROID_RELEASES = {
    "1.8.14": ("1.8.13", "684e58a6f0c8b851f7bd0de30ed3bae1724e97706e42ea08fdf42ce9eb39a9d9"),
    "1.8.15": ("1.8.14", "f10249ef44aff30c5b2f116d96c7b87b9ab60f5084071d749a64fe9a18ded85d"),
    "1.8.16": ("1.8.15", "d1ea0ef243eca403fbe919c3168d58c8124ee7467912fec4cb0e916095867c61"),
    "1.8.17": ("1.8.16", PARITY_BASELINE_APK),
    "1.8.18": ("1.8.17", RAPID_DEAL_BASELINE_APK),
    "1.8.19": ("1.8.18", PRACTICE_FEEDBACK_BASELINE_APK),
    "1.8.20": (QUIZ_RECAP_BASELINE_VERSION, QUIZ_RECAP_BASELINE_APK),
    "1.8.21": (PAIRED_REVIEW_PREDECESSOR_VERSION, PAIRED_REVIEW_PREDECESSOR_APK),
    "1.8.22": HOLD_VOLUME_NATIVE_PREDECESSOR,
    PAYTABLE_RELEASE: PAYTABLE_NATIVE_PREDECESSOR,
    IOS_AUDIO_RELEASE: IOS_AUDIO_NATIVE_PREDECESSOR,
    LEGACY_VIEWPORT_RELEASE: LEGACY_VIEWPORT_NATIVE_PREDECESSOR,
    OFFLINE_WEB_APP_RELEASE: OFFLINE_WEB_APP_NATIVE_PREDECESSOR,
    AUTOMATIC_UPDATE_RELEASE: AUTOMATIC_UPDATE_NATIVE_PREDECESSOR,
    ANDROID_UPDATER_RELEASE: ANDROID_UPDATER_NATIVE_PREDECESSOR,
    UPDATE_INFO_RELEASE: UPDATE_INFO_NATIVE_PREDECESSOR,
}
NATIVE_GESTURE_REPORT = "native-gesture-result.json"
NATIVE_GESTURE_RUNNER = "audit_native_press_drag.py"
NATIVE_GESTURE_CASES = (
    "firstPressBeforeRelease", "simultaneousPresses", "dragTouchesEveryCard",
    "leftEdgeDragHoldsWithoutBack", "rightEdgeDragHoldsWithoutBack", "backOutsideRow",
)
NATIVE_MOTION_MASKS = {
    "atEightCssPixels": 1,
    "pastEightCssPixels": 3,
    "onePhysicalPixelWhileActive": 3,
    "moveIntoNextSlotAboveRow": 3,
    "liftIntoNextSlotWithoutMove": 1,
    "liftIntoNextSlotAfterActivation": 1,
}
AXE_TAGS = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"}
ACCESSIBILITY_STATES = (
    "trainer-ready", "trainer-graded", "why-review", "ev-chart", "settings", "settings-zoom-enabled",
    "custom-paytable-settings", "quiz-selector", "quiz-hand", "checker-deck",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def requires_native_gesture_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 15)


def previous_android_release(html: bytes) -> tuple[str, str, str]:
    version = re.search(rb'<meta name="vp-trainer-version" content="(\d+\.\d+\.\d+)"', html)
    require(version is not None, "The exact tested HTML must identify its trainer version.")
    current = version[1].decode()
    require(current in PREVIOUS_ANDROID_RELEASES or not requires_native_gesture_results(current),
            f"Record the exact signed Android predecessor before verifying {current}.")
    previous, digest = PREVIOUS_ANDROID_RELEASES.get(current, PREVIOUS_ANDROID_RELEASES["1.8.14"])
    return current, previous, digest


def verify_native_gesture_results(report: Path, candidate_sha: str, prior_sha: str, version: str) -> None:
    require(report.is_file(), f"Missing mandatory Android touchscreen evidence {NATIVE_GESTURE_REPORT}.")
    results = json.loads(report.read_bytes())
    require(isinstance(results, dict) and type(results.get("schemaVersion")) is int and results["schemaVersion"] == 1 and
            results.get("apkAfterSha256") == candidate_sha and results.get("apkBeforeSha256") == prior_sha,
            "The Android touchscreen evidence must match the exact signed candidate and published predecessor.")
    runner = Path(__file__).with_name("android") / NATIVE_GESTURE_RUNNER
    require(runner.is_file() and results.get("runnerSha256") == sha256(runner.read_bytes()).hexdigest(),
            "The Android touchscreen evidence must come from the current native gesture runner.")
    webview = results.get("webViewVersion")
    require(type(results.get("sdkInt")) is int and results["sdkInt"] >= 29 and
            isinstance(webview, str) and bool(webview.strip()),
            "Android touchscreen evidence must identify an API 29+ runtime and its WebView version.")
    parity = requires_selection_parity(version)
    gutter_case = "gutterStartSelectsPrecedingCard" if parity else "gutterStartLeavesHandUnchanged"
    cases = (*NATIVE_GESTURE_CASES, gutter_case)
    if parity:
        cases += ("aboveRowStartLeavesHandUnchanged", "preciseSlotTransitionAndLiftRules")
    if version == "1.8.15":
        cases += ("unchangedRowGeometry", "baselineLeftEdgeNavigatesBack")
    baseline_edge_protected = requires_native_gesture_results(version) and version != "1.8.15"
    if baseline_edge_protected:
        cases += ("unchangedRowGeometry", "baselineEdgeAlreadyProtected")
    failures = [name for name in cases if results.get(name) is not True]
    require(not failures, f"The Android touchscreen evidence must pass every case. Unverified: {', '.join(failures)}.")
    if version == "1.8.15" or baseline_edge_protected:
        verify_touch_release_geometry(results)
    if baseline_edge_protected:
        baseline = results.get("cases", {}).get("baselineLeftEdge", {})
        require(results.get("baselineLeftEdgeNavigatesBack") is False and
                baseline.get("foregroundAfter") == "com.vphold.trainer.ev" and baseline.get("heldMask") == 31,
                "The signed predecessor must demonstrate the existing Android edge protection.")
    if parity:
        gutters = results.get("cases", {}).get("gutter", {})
        require(gutters.get("gapTapMasks") == [1, 2, 4, 8] and
                gutters.get("edgeOfFollowingCardMasks") == [2, 4, 8, 16] and gutters.get("heldMask") == 31,
                "Android gap taps must select the preceding slots, and a gap-start drag must hold each crossed card.")
        outside = results.get("cases", {}).get("dragFromAbove", {})
        require(type(outside.get("heldMask")) is int and outside["heldMask"] == 0 and
                outside.get("foregroundAfter") == "com.vphold.trainer.ev",
                "A native drag starting above the row must leave all cards unheld and the trainer open.")
        verify_native_card_motion(results, runner)


def verify_native_card_motion(results: dict, runner: Path) -> None:
    input_source = runner.with_name("NativeTapSequence.java")
    require(input_source.is_file() and results.get("tapSourceSha256") == sha256(input_source.read_bytes()).hexdigest(),
            "The native precision evidence must identify the current touchscreen path helper.")
    precision = results.get("cases", {}).get("precisionCardMotion", {})
    paths = precision.get("paths", {})
    require(isinstance(paths, dict) and paths.keys() == NATIVE_MOTION_MASKS.keys(),
            "Android precision evidence must record every threshold, active slot, and lift path.")
    for case, expected in NATIVE_MOTION_MASKS.items():
        path = paths[case]
        require(isinstance(path, dict) and type(path.get("heldMask")) is int and path["heldMask"] == expected
                and isinstance(path.get("points"), list) and len(path["points"]) >= 2
                and isinstance(path.get("trace"), str) and bool(path["trace"].strip()),
                f"Android precision path {case} must finish with Hold mask {expected}.")


def verify_touch_release_geometry(results: dict) -> None:
    bounds = results.get("baselineCardBounds")
    require(isinstance(bounds, list) and len(bounds) == 5 and bounds == results.get("candidateCardBounds") and
            all(isinstance(box, list) and len(box) == 4 and all(type(value) is int for value in box) and
                0 <= box[0] < box[2] and 0 <= box[1] < box[3] for box in bounds) and
            all(a[2] < b[0] for a, b in zip(bounds, bounds[1:])),
            "The Android touchscreen proof must measure the same five separate card bounds in both builds.")
    draw = results.get("baselineDrawBounds")
    require(isinstance(draw, list) and len(draw) == 4 and draw == results.get("candidateDrawBounds") and
            all(type(value) is int for value in draw) and 0 <= draw[0] < draw[2] and 0 <= draw[1] < draw[3],
            "The Android touchscreen proof must also measure unchanged Draw bounds.")


def verify_browser_results(html: bytes, report: Path, version: str) -> None:
    sidecar = report.with_suffix(".provenance.json")
    require(sidecar.is_file(), f"Missing browser report provenance {sidecar}. Rerun the full visible-journey suite.")
    provenance = json.loads(sidecar.read_text())
    require(provenance.get("schemaVersion") == 2 and provenance.get("profile") == "full",
            "Release evidence must come from the full browser suite.")
    require(provenance.get("htmlSha256") == sha256(html).hexdigest(),
            "The browser suite did not load the exact HTML being published.")
    runner = Path(__file__).with_name("visible_journeys.py")
    require(provenance.get("runnerSha256") == sha256(runner.read_bytes()).hexdigest(),
            "The browser report came from a different visible-journey runner.")
    require(provenance.get("planSha256") == sha256(Path(plan.__file__).read_bytes()).hexdigest(),
            "The browser report came from a different visible-journey plan.")
    results = report.read_bytes()
    require(provenance.get("resultsSha256") == sha256(results).hexdigest(),
            "The browser report differs from the recorded test run.")
    require(provenance.get("documentsLoaded", 0) > 0, "The browser report lacks document load evidence.")
    checks = json.loads(results)
    require(isinstance(checks, list) and len(checks) == provenance.get("checkCount") and
            all(isinstance(check, dict) and isinstance(check.get("name"), str) and check.get("result") == "PASS"
                for check in checks), "The complete browser suite must pass before publishing.")
    names = {check["name"] for check in checks}
    require(len(names) == len(checks) and names == plan.plan_names(),
            "The browser report must include every planned Chromium and WebKit case exactly once.")
    if requires_hold_gesture_results(version):
        parity = requires_selection_parity(version)
        require(expected_browser_failures(selection_parity=parity).keys() <= names,
                "The browser report must include the required Hold regression journeys in each engine.")
    if requires_rapid_deal_results(version):
        require(rapid_deal_browser_cases() <= names,
                "The browser report must pass each fresh rapid Deal journey in Chromium and WebKit.")
    if requires_practice_feedback_results(version):
        require(expected_practice_feedback_browser_failures().keys() <= names,
                "The browser report must pass the phone layout, Last Hand, and hold audio journeys in both engines.")


def verify_accessibility_results(html: bytes, path: Path, version: str) -> None:
    report = json.loads(path.read_text())
    tags = report.get("tags", [])
    require(report.get("htmlSha256") == sha256(html).hexdigest() and isinstance(tags, list) and set(tags) == AXE_TAGS,
            "The accessibility audit must use the exact release HTML and its full ruleset.")
    checks = report.get("checks", [])
    states = ACCESSIBILITY_STATES
    if requires_practice_feedback_results(version):
        states += ("last-hand-review",)
    expected = {(engine, width, height, state) for engine in ("chromium", "webkit")
                for width, height in ((320, 488), (390, 844)) for state in states}
    require(isinstance(checks, list) and len(checks) == len(expected) and
            all(isinstance(row, dict) for row in checks) and
            {(row.get("engine"), row.get("width"), row.get("height"), row.get("state")) for row in checks} == expected,
            "Accessibility evidence must include every engine, viewport, and app state exactly once.")
    permitted = 0
    for row in checks:
        violations = row.get("violations")
        require(bool(row.get("version")) and type(row.get("automatedPasses")) is int and row["automatedPasses"] > 0 and
                isinstance(row.get("needsManualReview"), list) and isinstance(violations, list),
                "Every accessibility scan must record browser identity, passes, and raw findings.")
        if row["state"] == "settings-zoom-enabled":
            require(not violations, "Every zoom-enabled scan must pass without axe violations.")
        else:
            require(all(isinstance(finding, dict) and finding.get("rule") == "meta-viewport" for finding in violations),
                    "The default zoom policy may retain only the documented meta-viewport finding.")
            permitted += len(violations)
    evaluation = report.get("evaluation", {})
    require(evaluation.get("allowDefaultZoomLock") is True and evaluation.get("cleanZoomEnabledStates") is True and
            evaluation.get("retainedDefaultZoomFindings") == permitted and evaluation.get("blockingFindings") == 0,
            "The accessibility policy must account for the retained default findings and clean zoom opt-in checks.")


def verify_gesture_results(args, version: str, apk_sha: str, prior_sha: str) -> None:
    if requires_native_gesture_results(version):
        require(args.native_gesture_results is not None,
                "Supply --native-gesture-results for the mandatory Android touchscreen evidence.")
        verify_native_gesture_results(args.native_gesture_results, apk_sha, prior_sha, version)
    if requires_hold_gesture_results(version):
        require(all(getattr(args, flag[2:].replace("-", "_")) is not None for flag in HOLD_GESTURE_REPORTS),
                "Supply the browser Hold baseline and both Android API 34 and 36 Hold comparisons.")
        if requires_selection_parity(version):
            verify_selection_parity_results(args, apk_sha)
        else:
            verify_browser_hold_baseline(args.browser_hold_gesture_baseline)
            verify_native_hold_strokes(args.native_stroke_baseline, args.native_stroke_results, apk_sha, sdk=34)
            verify_native_hold_strokes(args.native_api36_stroke_baseline, args.native_api36_stroke_results, apk_sha, sdk=36)


def verify_selection_parity_results(args, apk_sha: str) -> None:
    require(all(getattr(args, flag[2:].replace("-", "_")) is not None for flag in SELECTION_PARITY_REPORTS),
            "Supply the browser selection parity baseline and both Android API 34 and 36 parity comparisons.")
    historical = {name: getattr(args, flag[2:].replace("-", "_")) for flag, name in HOLD_GESTURE_REPORTS.items()}
    historical[Path(BROWSER_BASELINE_REPORT).with_suffix(".provenance.json").name] = (
        args.browser_hold_gesture_baseline.with_suffix(".provenance.json")
    )
    verify_historical_hold_reports(historical)
    verify_browser_hold_baseline(args.browser_selection_parity_baseline, selection_parity=True)
    verify_native_hold_strokes(args.native_selection_parity_baseline, args.native_selection_parity_results,
                               apk_sha, sdk=34, selection_parity=True)
    verify_native_hold_strokes(args.native_api36_selection_parity_baseline, args.native_api36_selection_parity_results,
                               apk_sha, sdk=36, selection_parity=True)


def verify_rapid_deal_results(args, apk_sha: str) -> None:
    require(all(getattr(args, flag[2:].replace("-", "_")) is not None for flag in RAPID_DEAL_REPORTS),
            "Supply the rapid Deal browser baseline, historical native tap report, and both native comparisons.")
    verify_historical_tap_report(args.historical_native_tap_results)
    verify_browser_rapid_deal_baseline(args.browser_rapid_deal_baseline)
    verify_native_rapid_deal(args.native_rapid_deal_baseline, args.native_rapid_deal_results, apk_sha, sdk=34)
    verify_native_rapid_deal(args.native_api36_rapid_deal_baseline, args.native_api36_rapid_deal_results, apk_sha, sdk=36)


def verify_practice_feedback_results(args, apk_sha: str) -> None:
    require(all(getattr(args, flag[2:].replace("-", "_")) is not None for flag in PRACTICE_FEEDBACK_REPORTS),
            "Supply the browser practice feedback control and both native practice-cycle comparisons.")
    verify_browser_practice_feedback_baseline(args.browser_practice_feedback_baseline)
    verify_native_practice_feedback(args.native_practice_feedback_baseline, args.native_practice_feedback_results,
                                    apk_sha, sdk=34)
    verify_native_practice_feedback(args.native_api36_practice_feedback_baseline,
                                    args.native_api36_practice_feedback_results, apk_sha, sdk=36)


def verify_native_pinch(path: Path, apk_sha: str, version: str) -> None:
    report = json.loads(path.read_text())
    require(apk_sha == report.get("apkAfterSha256") and report.get("noZoomOnNativePinch") is True,
            "The exact signed APK must pass the Android pinch and spread checks.")
    if version == "1.8.15":
        require(report.get("noUnintendedHoldOrGrade") is True,
                "The 1.8.15 Android pinch proof must preserve the historical Hold and grade behavior.")
    if requires_hold_gesture_results(version):
        resting = report.get("resting")
        require(isinstance(resting, dict) and set(resting) == {"modeTabs", "verdictBox", "cardsGrid", "checkBtn"}
                and all(report.get(gesture) == resting for gesture in ("spread", "inward", "cardSpread", "cardInward"))
                and report.get("noBlankPinchHoldOrGrade") is True and report.get("noGradeOnCardGestures") is True
                and report.get("cardSpreadHeldMask") == report.get("cardInwardHeldMask") == 27,
                "Android pinch must preserve the playfield. Only card-start strokes may change their crossed Holds.")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("tested_html", type=Path)
    parser.add_argument("browser_results", type=Path)
    parser.add_argument("native_results", type=Path)
    parser.add_argument("--edge-results", type=Path, required=True)
    parser.add_argument("--native-overlap-results", type=Path, required=True)
    parser.add_argument("--native-gesture-results", type=Path)
    parser.add_argument("--web-pinch-results", type=Path, required=True)
    parser.add_argument("--native-pinch-results", type=Path, required=True)
    parser.add_argument("--native-review-results", type=Path, required=True)
    parser.add_argument("--native-enlarged-results", type=Path, required=True)
    parser.add_argument("--native-quiz-start-results", type=Path, required=True)
    parser.add_argument("--native-a11y-preferences-results", type=Path, required=True)
    parser.add_argument("--accessibility-results", type=Path, required=True)
    for flag in (*HOLD_GESTURE_REPORTS, *SELECTION_PARITY_REPORTS, *RAPID_DEAL_REPORTS, *PRACTICE_FEEDBACK_REPORTS):
        parser.add_argument(flag, type=Path)
    args = parser.parse_args()

    html = args.tested_html.read_bytes()
    version, prior_version, prior_sha = previous_android_release(html)
    with ZipFile(args.apk) as apk:
        require(apk.read("assets/index.html") == html,
                "The APK does not contain the HTML tested in the browser suite.")

    verify_browser_results(html, args.browser_results, version)
    verify_accessibility_results(html, args.accessibility_results, version)

    native = json.loads(args.native_results.read_text())
    apk_sha = sha256(args.apk.read_bytes()).hexdigest()
    require(apk_sha == native.get("apkAfterSha256"),
            "The native results must come from the exact signed APK being published.")
    has_card_gestures = requires_native_gesture_results(version)
    verify_gesture_results(args, version, apk_sha, prior_sha)
    if requires_rapid_deal_results(version):
        verify_rapid_deal_results(args, apk_sha)
    if requires_practice_feedback_results(version):
        verify_practice_feedback_results(args, apk_sha)
    overlap = json.loads(args.native_overlap_results.read_text())
    require(apk_sha == overlap.get("apkAfterSha256") and overlap.get("holdCommittedBeforeGrade") is True and
            overlap.get("gradedOnFirstTap") is True and overlap.get("heldMask") == 1 and
            overlap.get("gradedHeldMask") == 1 and overlap.get("gradeDelta") == 1 and
            overlap.get("actionOrder") == ["card-down", "draw-down", "card-up", "draw-up"],
            "The exact signed APK must grade the first overlapping Draw after committing the hold, once.")
    rapid = native.get("rapid", {})
    require(0 < rapid.get("dealToDrawMs", 0) < 250 and
            rapid.get("cardHeldOnFirstTap") is True and rapid.get("gradedOnFirstTap") is True,
            "The first native Draw must grade a held hand within 250 ms of Deal.")
    require(native.get("dealOnly", {}).get("graded") is False and
            native.get("discardAll", {}).get("graded") is True,
            "One Deal must not grade the next hand. A separate fast Draw with no holds must grade.")
    require(native.get("vertical", {}).get("heldMask") == 1 and
            native.get("diagonal", {}).get("heldMask") == 1 and
            native.get("drawDrift", {}).get("gradedOnFirstTap") is True,
            "Small finger drift must not drop a native Hold or Draw tap.")
    if has_card_gestures:
        require(native.get("pan", {}).get("heldMask") == 1,
                "A vertical drag starting on a card must preserve its first-press Hold.")
    if requires_rapid_deal_results(version):
        single = native.get("singleActivation", {})
        require(single.get("gradedOnce") is True and single.get("sameHand") is True,
                "One physical Draw activation must leave the original hand graded once.")
    else:
        duplicate = native.get("duplicate", {})
        require(duplicate.get("gradedOnce") is True and duplicate.get("sameHand") is True,
                "A rapid repeat tap must leave the same hand graded once.")
    require(native.get("apkBeforeSha256") == prior_sha and
            native.get("savedPracticeBytesPreserved") is True and native.get("oldGradeAndStatsReopened") is True,
            f"Updating the published {prior_version} Android app in place must preserve its practice.")
    require(native.get("twoFingerHoldsPreserved") is True and native.get("whyModalAndAndroidBack") is True,
            "The signed APK must preserve simultaneous Hold taps and return to the same hand with Android Back.")
    edges = json.loads(args.edge_results.read_text())
    edge_checks = ("cardEdgeHeld", "drawEdgeGradedOnce", "heldLabelReleased", "drawReleaseOnCardIgnored")
    if has_card_gestures:
        edge_checks += ("neighborDragHoldsBothCards", "canceledDrawIgnored", "canceledHoldKeepsPress")
    else:
        edge_checks += ("otherCardNotSelected", "canceledTouchIgnored")
    require(apk_sha == edges.get("apkAfterSha256") and
            all(edges.get(key) is True for key in edge_checks),
            "The exact signed APK must pass edge taps, HELD label taps, and Draw release protection.")
    web_pinch = json.loads(args.web_pinch_results.read_text())
    html_sha = sha256(html).hexdigest()
    control = web_pinch.get("baseline", {})
    reload = web_pinch.get("sameOriginReload", {})
    require(control.get("htmlSha256") == reload.get("oldHtmlSha256") == PINCH_NEGATIVE_CONTROL_SHA256 and
            control.get("before", {}).get("scale") == 1 and control.get("after", {}).get("scale", 0) > 1.2 and
            reload.get("before", {}).get("scale", 0) > 1.2 and reload.get("after", {}).get("scale") == 1,
            "The published 1.8.6 pinch control must zoom and the candidate must reset the scale on reload.")
    require(html_sha == web_pinch.get("htmlSha256") == reload.get("newHtmlSha256") and
            html_sha == web_pinch.get("webkit", {}).get("htmlSha256") and
            all(web_pinch.get(key) is True for key in ("pinchAndSpreadFixed", "scrollWorks", "twoFingerHoldWorks",
                                                       "reloadRestoresScale")),
            "The exact browser HTML must pass pinch, spread, scroll, simultaneous holds, and zoomed-tab reload.")
    if requires_hold_gesture_results(version):
        require(web_pinch.get("blankPinchPreservesHolds") is True and
                web_pinch.get("twoFingerSwipeHoldsAndReleases") is True,
                "Browser pinch evidence must cover blank-area pinch and deliberate two-finger card editing.")
    verify_native_pinch(args.native_pinch_results, apk_sha, version)
    native_review = json.loads(args.native_review_results.read_text())
    require(apk_sha == native_review.get("apkAfterSha256") and all(native_review.get(key) is True for key in (
        "whyOpenedOnFirstTap", "sameLayoutThroughGradeAndBack", "quizStateUnaffectedByReview",
        "oldQuizHoldResumedOffline", "trainerGradePreservedAcrossModeSwitch",
    )), "The signed APK must restore the previous Quiz hold offline and preserve hands through review and mode changes.")
    enlarged = json.loads(args.native_enlarged_results.read_text())
    scales = enlarged.get("scales", [])
    require(apk_sha == enlarged.get("apkAfterSha256") and bool(enlarged.get("webview")) and
            len(scales) == 2 and {record.get("scale") for record in scales} == {1.3, 2.0} and
            all(record.get("gradeDelta") == 1 and
                record.get("beforeDraw", {}).get("playControlVisible") is True and
                record.get("beforeDraw", {}).get("cardsAvailableForTouch") is True and
                record.get("immediatelyAfterDraw", {}).get("playControlVisible") is True and
                record.get("immediatelyAfterDraw", {}).get("fullFeedbackVisible") is True and
                all(record.get(key) is True for key in (
                    "dealWorkedOnFirstTapFromSameView", "whyOpenedOnFirstTap", "holdChartOpenedOnFirstTap",
                    "androidBackPreservedSameHand",
                )) for record in scales),
            "The exact signed APK must leave Draw and Deal usable and support Why and the EV chart at 130% and 200% text.")
    quiz_start = json.loads(args.native_quiz_start_results.read_text())
    require(apk_sha == quiz_start.get("apkAfterSha256") and bool(quiz_start.get("webview")) and
            quiz_start.get("savedRoundIntactUntilChoice") is True and
            quiz_start.get("resumeRestoredSavedRound") is True and
            quiz_start.get("newQuizStartedOnFirstTap") is True and quiz_start.get("replacePromptShown") is False,
            "The exact signed APK must resume saved Quiz practice and start a selected Quiz on the first tap.")
    preferences = json.loads(args.native_a11y_preferences_results.read_text())
    require(apk_sha == preferences.get("apkAfterSha256") and bool(preferences.get("webview")) and
            type(preferences.get("apiLevel")) is int and preferences.get("apiLevel") >= 24 and
            all(preferences.get(key) is True for key in (
                "defaultSingleKeyShortcutsOn", "numbersToggleAllFiveHolds", "eOpensValues", "bChangesOrdinaryBet",
                "optOutPersistsOffline", "singleKeysInertWhileOff", "focusedHoldAndDrawWorkWhileOff",
                "androidBrowserZoomHidden",
            )), "The exact signed APK must pass keyboard defaults, persistent opt-out, focused play, and Android zoom checks.")
    print("Android release gate passed for the exact signed APK.")


if __name__ == "__main__":
    main()
