"""Require first-tap regression evidence for the exact APK being released."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import visible_plan as plan

PINCH_NEGATIVE_CONTROL_SHA256 = "4a31ea89a60aa4f7be7f6a9a71929bce29aa844b6ba4a47f46a8befd1cf923d4"
PREVIOUS_ANDROID_SHA256 = "fe5309004f5acdadba1739eaa8ec5ce9d33192d2854f43c3655f86dbae7a8909"
AXE_TAGS = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"}
ACCESSIBILITY_STATES = (
    "trainer-ready", "trainer-graded", "why-review", "ev-chart", "settings", "settings-zoom-enabled",
    "custom-paytable-settings", "quiz-selector", "quiz-hand", "checker-deck",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def verify_browser_results(html: bytes, report: Path) -> None:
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


def verify_accessibility_results(html: bytes, path: Path) -> None:
    report = json.loads(path.read_text())
    tags = report.get("tags", [])
    require(report.get("htmlSha256") == sha256(html).hexdigest() and isinstance(tags, list) and set(tags) == AXE_TAGS,
            "The accessibility audit must use the exact release HTML and its full ruleset.")
    checks = report.get("checks", [])
    expected = {(engine, width, height, state) for engine in ("chromium", "webkit")
                for width, height in ((320, 488), (390, 844)) for state in ACCESSIBILITY_STATES}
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


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("tested_html", type=Path)
    parser.add_argument("browser_results", type=Path)
    parser.add_argument("native_results", type=Path)
    parser.add_argument("--edge-results", type=Path, required=True)
    parser.add_argument("--native-overlap-results", type=Path, required=True)
    parser.add_argument("--web-pinch-results", type=Path, required=True)
    parser.add_argument("--native-pinch-results", type=Path, required=True)
    parser.add_argument("--native-review-results", type=Path, required=True)
    parser.add_argument("--native-enlarged-results", type=Path, required=True)
    parser.add_argument("--native-quiz-start-results", type=Path, required=True)
    parser.add_argument("--native-a11y-preferences-results", type=Path, required=True)
    parser.add_argument("--accessibility-results", type=Path, required=True)
    args = parser.parse_args()

    html = args.tested_html.read_bytes()
    with ZipFile(args.apk) as apk:
        require(apk.read("assets/index.html") == html,
                "The APK does not contain the HTML tested in the browser suite.")

    verify_browser_results(html, args.browser_results)
    verify_accessibility_results(html, args.accessibility_results)

    native = json.loads(args.native_results.read_text())
    apk_sha = sha256(args.apk.read_bytes()).hexdigest()
    require(apk_sha == native.get("apkAfterSha256"),
            "The native results must come from the exact signed APK being published.")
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
    duplicate = native.get("duplicate", {})
    require(duplicate.get("gradedOnce") is True and duplicate.get("sameHand") is True,
            "A rapid repeat tap must leave the same hand graded once.")
    require(native.get("apkBeforeSha256") == PREVIOUS_ANDROID_SHA256 and
            native.get("savedPracticeBytesPreserved") is True and native.get("oldGradeAndStatsReopened") is True,
            "Updating the published 1.8.12 Android app in place must preserve its practice.")
    require(native.get("twoFingerHoldsPreserved") is True and native.get("whyModalAndAndroidBack") is True,
            "The signed APK must preserve simultaneous Hold taps and return to the same hand with Android Back.")
    edges = json.loads(args.edge_results.read_text())
    require(apk_sha == edges.get("apkAfterSha256") and
            all(edges.get(key) is True for key in (
                "cardEdgeHeld", "drawEdgeGradedOnce", "heldLabelReleased",
                "otherCardNotSelected", "drawReleaseOnCardIgnored", "canceledTouchIgnored",
            )),
            "The exact signed APK must pass edge taps, HELD label taps, and rejected touch releases.")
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
    native_pinch = json.loads(args.native_pinch_results.read_text())
    require(apk_sha == native_pinch.get("apkAfterSha256") and native_pinch.get("noZoomOnNativePinch") is True,
            "The exact signed APK must pass the Android pinch and spread checks.")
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
