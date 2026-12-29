"""Validate the phone layout and Last Hand evidence for this trainer release."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import json
from math import log10
from pathlib import Path
import re
from typing import Any

import visible_plan as plan
from verify_ios_audio import IOS_AUDIO_PREDECESSOR_HTML, requires_ios_audio_regression_results
from verify_legacy_viewport import LEGACY_VIEWPORT_PREDECESSOR_HTML, requires_legacy_viewport_results
from verify_offline_web_app import OFFLINE_WEB_APP_PREDECESSOR_HTML, requires_offline_web_app_results
from verify_automatic_web_update import AUTOMATIC_UPDATE_PREDECESSOR_HTML, requires_automatic_update_results
from verify_android_updater import ANDROID_UPDATER_PREDECESSOR_HTML, requires_android_updater_results
from verify_paytable_layout import PAYTABLE_PREDECESSOR_HTML, requires_paytable_layout_results
from verify_update_info import UPDATE_INFO_PREDECESSOR_HTML, requires_update_info_results
from verify_rapid_deal import native_tap_interval


QA = Path(__file__).resolve().parent
PRACTICE_FEEDBACK_BASELINE_HTML = "56eeacc325fc205c29a1dfd5f92bf484eacf90e584eba6cf2eb0d4fda622bab4"
PRACTICE_FEEDBACK_BASELINE_APK = "4c7cfdbbcc474fe73b28255144edd90352773a719a2be731c37e584552b2795b"
HOLD_VOLUME_PREDECESSOR_VERSION = "1.8.21"
HOLD_VOLUME_PREDECESSOR_COMMIT = "f586ab2030a0619ae9fdc2429ab8c745bd3866e1"
HOLD_VOLUME_PREDECESSOR_HTML = "6e783eada7814d75ffceee5917483bd77166ea3494b890768c2abdb4f72a6ec2"
HOLD_VOLUME_PREDECESSOR_APK = "b61e400fc6b98cd30b311721f83380490463dbe1ccb87b7176a47181b60afd3f"
HOLD_VOLUME_NATIVE_PREDECESSOR = (HOLD_VOLUME_PREDECESSOR_VERSION, HOLD_VOLUME_PREDECESSOR_APK)
HOLD_VOLUME_SUPPLEMENTAL_SUITE = "test_hold_gesture.cjs"
HOLD_VOLUME_MEASUREMENTS = "hold-volume-measurements.json"
BROWSER_PRACTICE_FEEDBACK_BASELINE = "browser-practice-feedback-baseline.json"
NATIVE_PRACTICE_FEEDBACK_RUNNER = "audit_native_practice_cycle.py"
NATIVE_PRACTICE_FEEDBACK_BASELINE = "baseline-native-practice-cycle-result.json"
NATIVE_PRACTICE_FEEDBACK_REPORT = "native-practice-cycle-result.json"
API36_PRACTICE_FEEDBACK_BASELINE = "native-api36-baseline-practice-cycle-result.json"
API36_PRACTICE_FEEDBACK_REPORT = "native-api36-practice-cycle-result.json"
NATIVE_PRACTICE_REPORTS_BY_API = {
    34: (NATIVE_PRACTICE_FEEDBACK_BASELINE, NATIVE_PRACTICE_FEEDBACK_REPORT),
    36: (API36_PRACTICE_FEEDBACK_BASELINE, API36_PRACTICE_FEEDBACK_REPORT),
}
PRACTICE_FEEDBACK_REPORTS = {
    "--browser-practice-feedback-baseline": BROWSER_PRACTICE_FEEDBACK_BASELINE,
    "--native-practice-feedback-baseline": NATIVE_PRACTICE_FEEDBACK_BASELINE,
    "--native-practice-feedback-results": NATIVE_PRACTICE_FEEDBACK_REPORT,
    "--native-api36-practice-feedback-baseline": API36_PRACTICE_FEEDBACK_BASELINE,
    "--native-api36-practice-feedback-results": API36_PRACTICE_FEEDBACK_REPORT,
}
BROWSER_PRACTICE_FEEDBACK_FAILURES = {
    "tall_phone_reach": "Tall portrait Draw remained within the pre-lift bottom region",
    "last_hand_after_deal": "Last hand is unavailable after a new Deal",
    "hold_release_audio": "Hold and Release rendered the same audio cue",
}
BROWSER_PRACTICE_FEEDBACK_SIZES = {
    "tall_phone_reach": {(360, 800), (375, 812), (390, 844), (430, 932)},
    "last_hand_after_deal": {(320, 488), (390, 844)},
    "hold_release_audio": {(390, 844)},
}
BROWSER_TRACE_FILES = {
    "tall_phone_reach": ("reach-metrics.json", ("ready.png",), ("held.png", "graded.png", "next.png")),
    "last_hand_after_deal": ("last-hand-trace.json", ("after-deal.png",), ("review.png", "reopened-review.png")),
    "hold_release_audio": ("hold-release-audio.json", (), ("held.png", "muted.png")),
}
BROWSER_PRACTICE_SURFACES = ("web-finish-three-baseline", "web-ui", "packaged-ui")
PNG = b"\x89PNG\r\n\x1a\n"
ROYAL_FIXTURE = [15, 37, 41, 44, 49]
ROYAL_NAMES = ["5 of clubs", "Jack of hearts", "Queen of hearts", "King of spades", "Ace of hearts"]
NATIVE_BASELINE_SCREENSHOTS = ("compact-draw", "tall-draw", "tall-edge-held", "tall-graded")
NATIVE_CANDIDATE_SCREENSHOTS = (
    *NATIVE_BASELINE_SCREENSHOTS, "review-from-predecessor", "rapid-after", "review", "after-back",
    "after-offline-restart", "review-reopened", "enlarged-review", "enlarged-why-visible",
)


def requires_practice_feedback_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 19)


def requires_hold_volume_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 22)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_hold_volume_change(prior: bytes, candidate: bytes) -> None:
    prior_version = b'<meta name="vp-trainer-version" content="1.8.21"'
    candidate_version = b'<meta name="vp-trainer-version" content="1.8.22"'
    prior_hold = b'playTone(850, delay, 0.028, "triangle", 0.07, 1260, 0.018)'
    candidate_hold = b'playTone(850, delay, 0.028, "triangle", 0.11, 1260, 0.018)'
    require(sha256(prior).hexdigest() == HOLD_VOLUME_PREDECESSOR_HTML and
            prior.count(prior_version) == prior.count(prior_hold) == 1 and
            prior.replace(prior_version, candidate_version, 1).replace(prior_hold, candidate_hold, 1) == candidate,
            "The 1.8.22 trainer HTML must change only the Hold gain and version from the published 1.8.21.")


def verify_hold_audio_retained(previous: bytes, candidate: bytes) -> str:
    start = b"    // --- Sound effects (WebAudio, no external files) ---"
    end = b"    // Build 5 reusable card slot DOM nodes once"
    require(all(source.count(start) == source.count(end) == 1 for source in (previous, candidate)),
            "The exact trainer HTML must contain one Hold and Release audio implementation.")
    before = previous.split(start, 1)[1].split(end, 1)[0]
    current = candidate.split(start, 1)[1].split(end, 1)[0]
    require(bool(current) and before == current,
            "This layout release must retain the published Hold and Release audio implementation.")
    return sha256(current).hexdigest()


def verify_hold_volume_measurements(data: bytes, html_sha: str, *, version: str = "1.8.22",
                                    sound_sha: str | None = None) -> None:
    report = json.loads(data)
    layout_release, ios_release = requires_paytable_layout_results(version), requires_ios_audio_regression_results(version)
    require(isinstance(report, dict) and report.get("beforeHtmlSha256") == HOLD_VOLUME_PREDECESSOR_HTML and
            report.get("candidateHtmlSha256") == html_sha and
            (layout_release or ios_release or report.get("onlyHoldGainAndVersionChanged") is True) and
            report.get("preDestinationWebAudioSignal") is True,
            "The Hold volume measurement must identify the exact predecessor and released HTML.")
    if layout_release or ios_release:
        require(report.get("schemaVersion") == 1 and
                report.get("beforeVersion") == HOLD_VOLUME_PREDECESSOR_VERSION and
                report.get("candidateVersion") == version and report.get("previewHtmlSha256") == PAYTABLE_PREDECESSOR_HTML and
                report.get("packagedAndroidHtmlMatchesWeb") is True and is_digest(sound_sha),
                "The Hold volume measurement must identify both exact new artifacts and the original sound fix.")
    if layout_release:
        require(report.get("soundSourceMatches122") is True and report.get("soundSourceSha256") == sound_sha,
                "The Hold volume measurement must preserve the 1.8.22 audio source.")
    if ios_release:
        immediate_prior = IOS_AUDIO_PREDECESSOR_HTML
        if requires_legacy_viewport_results(version):
            immediate_prior = LEGACY_VIEWPORT_PREDECESSOR_HTML
        if requires_offline_web_app_results(version):
            immediate_prior = OFFLINE_WEB_APP_PREDECESSOR_HTML
        if requires_automatic_update_results(version):
            immediate_prior = AUTOMATIC_UPDATE_PREDECESSOR_HTML
        if requires_android_updater_results(version):
            immediate_prior = ANDROID_UPDATER_PREDECESSOR_HTML
        if requires_update_info_results(version):
            immediate_prior = UPDATE_INFO_PREDECESSOR_HTML
        require(report.get("immediatePredecessorHtmlSha256") == immediate_prior and
                report.get("toneSourceMatches123") is True and report.get("toneSourceSha256") == sound_sha,
                "The Hold volume measurement must preserve the published 1.8.23 tone definitions.")
    regression = report.get("regression", {})
    test_source = QA.parent / "tests" / HOLD_VOLUME_SUPPLEMENTAL_SUITE
    require(report.get("candidateTransport") == "localExactArtifact" and is_digest(report.get("waveformRunnerSha256")) and
            regression.get("expectedRed") is True and regression.get("candidatePass") is True and
            regression.get("expectedFailure") == "Hold needs a stronger cue with room below full-scale output" and
            regression.get("testSourceSha256") == sha256(test_source.read_bytes()).hexdigest() and
            is_digest(regression.get("expectedRedOutputSha256")) and is_digest(regression.get("candidateOutputSha256")),
            "The Hold volume measurement must document the expected predecessor failure and current regression result.")
    checks = report.get("checks", {})
    require(isinstance(checks, dict) and checks.keys() == {"chromium", "webkit"},
            "Measure the Hold level in Chromium and WebKit.")
    for engine, record in checks.items():
        require(isinstance(record, dict) and isinstance(record.get("browserVersion"), str) and bool(record["browserVersion"]),
                f"The Hold volume measurement must record the {engine} browser version.")
        verify_hold_volume_runtime(record, engine)


def verify_hold_volume_runtime(record: dict[str, Any], engine: str) -> None:
    taps = []
    for phase, gain in (("prior", 0.385), ("candidate", 0.605)):
        state = record.get(phase, {})
        capture = state.get("taps", {})
        require(capture.get("trustedTouch") is True and capture.get("mutedHoldAndReleaseSilent") is True,
                f"The {engine} volume test must use trusted taps and exercise Sound Off.")
        hold, release = capture.get("hold", {}), capture.get("release", {})
        require(abs(hold.get("gain", 0) - gain) < 1e-6 and abs(release.get("gain", 0) - 0.253) < 1e-6 and
                all(tone.get("done") is True and tone.get("finalState") == "running" and 0 < tone.get("peak", 0) < 1
                    for tone in (hold, release)),
                f"The {engine} hold must use its specified gain while retaining the Release level.")
        swipe = state.get("swipe", {})
        expected_input = "touch" if engine == "chromium" else "mouse"
        require(swipe.get("trusted") is True and swipe.get("input") == expected_input and
                swipe.get("heldCards") == swipe.get("audibleCues") == 5 and 0 < swipe.get("movementMilliseconds", 0) < 100 and
                0 < swipe.get("mixPeak", 0) < 1 and swipe.get("headroomDb", 0) >= 5 and
                abs(swipe["headroomDb"] + 20 * log10(swipe["mixPeak"])) < 0.05,
                f"The {engine} five-card swipe must hold five cards, sound five cues, and retain at least 5 dB headroom.")
        taps.append((hold["peak"], release["peak"]))
    old, new = taps
    gain_db = 20 * log10(new[0] / old[0])
    release_ratio = new[1] / old[1]
    require(3.7 <= gain_db <= 4.1 and 0.97 <= release_ratio <= 1.03 and
            abs(record.get("measuredHoldIncreaseDb", 0) - gain_db) < 0.05 and
            abs(record.get("measuredReleasePeakRatio", 0) - release_ratio) < 0.01,
            f"The {engine} measured Hold signal must rise about 3.9 dB while the Release signal stays at its prior level.")


def read_report(path: Path) -> dict[str, Any]:
    require(path.is_file(), f"Missing practice feedback evidence {path.name}.")
    report = json.loads(path.read_bytes())
    require(isinstance(report, dict), f"Practice feedback evidence {path.name} must contain a JSON object.")
    return report


def expected_browser_failures() -> dict[str, str]:
    definitions = plan.FINISH_THREE_REGRESSION_CASES
    expected = {(handler, width, height) for handler, sizes in BROWSER_PRACTICE_FEEDBACK_SIZES.items()
                for width, height in sizes}
    require(len(definitions) == len(expected) and
            {(handler, width, height) for width, height, _, handler in definitions} == expected,
            "The browser practice feedback control must cover each requested interaction at the planned phone sizes.")
    return {plan.name(engine, width, height, label): BROWSER_PRACTICE_FEEDBACK_FAILURES[handler]
            for engine in ("chromium", "webkit") for width, height, label, handler in definitions}


def verify_browser_practice_feedback_baseline(report: Path) -> None:
    require(report.is_file(), "Include the browser practice feedback control from the published 1.8.18 HTML.")
    baseline = report.read_bytes()
    provenance = read_report(report.with_suffix(".provenance.json"))
    failures = expected_browser_failures()
    require(provenance.get("schemaVersion") == 2 and provenance.get("profile") == "finish-three-baseline" and
            provenance.get("htmlSha256") == PRACTICE_FEEDBACK_BASELINE_HTML and
            provenance.get("resultsSha256") == sha256(baseline).hexdigest() and
            provenance.get("runnerSha256") == sha256((QA / "visible_journeys.py").read_bytes()).hexdigest() and
            provenance.get("planSha256") == sha256(Path(plan.__file__).read_bytes()).hexdigest() and
            provenance.get("documentsLoaded") == provenance.get("checkCount") == len(failures),
            "The browser practice feedback control must use the exact 1.8.18 HTML and current runner and plan.")
    rows = json.loads(baseline)
    require(isinstance(rows, list) and len(rows) == len(failures) and
            all(isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"] in failures and
                row.get("result") == "FAIL" and isinstance(row.get("evidence"), str) and
                row["evidence"].startswith(failures[row["name"]]) for row in rows) and
            {row["name"] for row in rows} == failures.keys(),
            "The browser control must reproduce the previous layout, missing Last Hand, and repeated audio cue in both engines.")


def browser_frame(trace: dict[str, Any], phases: set[str]) -> dict[str, Any]:
    frames = trace.get("frames", {})
    require(isinstance(frames, dict) and frames.keys() == phases and
            all(frame == frames["ready"] for frame in frames.values()) and frames["ready"].get("scrollY") == 0,
            "The tall browser playfield must stay stable through Hold, Draw, and the next Deal.")
    frame = frames["ready"]
    require(isinstance(frame.get("cards"), list) and len(frame["cards"]) == 5 and
            all(isinstance(box, dict) and set(box) == {"x", "y", "width", "height"} and
                all(type(value) in (int, float) for value in box.values()) and box["width"] > 0 and box["height"] > 0
                for box in (*frame["cards"], frame.get("draw"))),
            "The tall browser proof must measure five card faces and the Draw control.")
    return frame


def verify_browser_layout(trace: dict[str, Any], prior: dict[str, Any] | None) -> None:
    phases = {"ready"} if prior is None else {"ready", "held", "graded", "next"}
    new = browser_frame(trace, phases)
    height = trace["viewport"]["height"]
    inset = height - new["draw"]["y"] - new["draw"]["height"]
    require(trace.get("drawBottomInsetPx") == inset, "The recorded browser Draw inset must match its measured bounds.")
    if prior is None:
        require(abs(inset - 12) <= 0.125, "The published 1.8.18 tall browser capture must show its original bottom inset.")
        return
    old = browser_frame(prior, {"ready"})
    lift = inset - prior["drawBottomInsetPx"]
    minimum_lift = {800: 8, 812: 12, 844: 18, 932: 20}[height]
    require(minimum_lift <= lift <= 32 and all(
        current == {**previous, "y": previous["y"] - lift}
        for previous, current in zip((*old["cards"], old["draw"]), (*new["cards"], new["draw"]), strict=True)
    ), "The tall browser playfield must lift the whole row and Draw while preserving every control dimension.")


def verify_browser_review(trace: dict[str, Any], prior: dict[str, Any] | None) -> None:
    next_cards = trace.get("newCards")
    require(trace.get("originalCards") == ROYAL_NAMES and isinstance(next_cards, list) and len(next_cards) == 5 and
            all(isinstance(card, str) and " of " in card for card in next_cards) and
            len(set(next_cards)) == 5 and next_cards != ROYAL_NAMES and
            trace.get("gradesBefore") == 1 and trace.get("gradesAfter") == 2,
            "Browser Last Hand evidence must record exactly one grade and a different new hand.")
    if prior is None:
        require("review" not in trace, "The exact 1.8.18 browser control must stop where Last Hand is unavailable.")
        return
    review = trace.get("review")
    require(trace.get("persistedHoldMask") == 4 and trace.get("practiceUnchanged") is True and
            trace.get("focusRestored") is True and isinstance(review, str) and all(text in review for text in (
                "Your hold", "Discard all", "Best hold", "Your EV", "$1.54", "Best EV", "$7.10", "5.556733", "Why",
            )), "Last Hand must display the independently checked EV and explanation without changing the active hand.")


def tone_signature(tone: dict[str, Any]) -> tuple[str, float, float | None]:
    return tone["type"], tone["frequency"], tone.get("sweepTo")


def verify_browser_audio(trace: dict[str, Any], prior: dict[str, Any] | None) -> None:
    cues = trace.get("cues", {})
    require(all(isinstance(cues.get(event), list) and len(cues[event]) == 1 for event in ("hold", "release")),
            "Each browser Hold or Release must schedule a single cue.")
    hold, release = (tone_signature(cues[event][0]) for event in ("hold", "release"))
    if prior is None:
        require(hold == release, "The 1.8.18 audio control must record the same cue for Hold and Release.")
        return
    require(hold[0] != release[0] and hold[1] - release[1] >= 100 and
            hold[2] is not None and release[2] is not None and hold[2] > hold[1] and release[2] < release[1],
            "The exact browser release must produce distinguishable Hold and Release cues.")
    verify_audio_sequences(cues, hold, release)


def verify_audio_sequences(cues: dict[str, Any], hold: tuple, release: tuple) -> None:
    expected = {
        "beforeFirstPress": [], "simultaneousHold": [hold, hold], "mixedSwipe": [release, hold],
        "rapidReentry": [hold], "fingersUp": [], "keyboardRelease": [release],
        "mutedHoldAndRelease": [], "mutedAfterReload": [],
    }
    require(all(isinstance(cues.get(event), list) and [tone_signature(tone) for tone in cues[event]] == signatures
                for event, signatures in expected.items()) and all(
        0.015 <= tone["stops"][-1] - tone["start"] <= 0.25
        for event in ("hold", "release") for tone in cues[event]
    ), "The browser must play the matching cue once per Hold transition and respect mute through reload.")


def capture_browser_trace(read: Callable[[str], bytes], root: str, filename: str, screenshots: tuple[str, ...],
                          html_sha: str, engine: str, width: int, height: int) -> tuple[dict[str, bytes], dict[str, Any]]:
    evidence = {f"{root}/{filename}": read(f"{root}/{filename}")}
    trace = json.loads(evidence[f"{root}/{filename}"])
    require(trace.get("htmlSha256") == html_sha and trace.get("engine") == engine and
            trace.get("viewport") == {"width": width, "height": height},
            "Browser practice feedback traces must identify the exact tested HTML, engine, and viewport.")
    image_hashes = trace.get("screenshotsSha256")
    require(isinstance(image_hashes, dict) and image_hashes.keys() == set(screenshots) and
            all(is_digest(value) for value in image_hashes.values()),
            "Browser practice feedback traces must identify every rendered screenshot for the case.")
    for name, digest in image_hashes.items():
        path = f"{root}/{name}"
        evidence[path] = read(path)
        verify_screen(evidence[path], digest, path)
    return evidence, trace


def browser_practice_evidence(read: Callable[[str], bytes], html_sha: str) -> dict[str, bytes]:
    verifiers = {"tall_phone_reach": verify_browser_layout, "last_hand_after_deal": verify_browser_review,
                 "hold_release_audio": verify_browser_audio}
    evidence = {}
    for engine in ("chromium", "webkit"):
        for width, height, label, handler in plan.FINISH_THREE_REGRESSION_CASES:
            prior = None
            filename, original, extra = BROWSER_TRACE_FILES[handler]
            if handler == "last_hand_after_deal" and width == 320:
                extra += ("review-scrolled.png",)
            for surface in BROWSER_PRACTICE_SURFACES:
                baseline = surface == BROWSER_PRACTICE_SURFACES[0]
                case = f"{engine}-{width}x{height}-{label.lower().replace(' ', '-')}"
                artifacts, trace = capture_browser_trace(
                    read, f"{surface}/{case}", filename, original if baseline else original + extra,
                    PRACTICE_FEEDBACK_BASELINE_HTML if baseline else html_sha, engine, width, height,
                )
                verifiers[handler](trace, prior)
                evidence.update(artifacts)
                if baseline:
                    prior = trace
    return evidence


def verify_native_identity(report: dict[str, Any], sdk: int) -> None:
    android = QA / "android"
    webview = report.get("webViewVersion")
    require(type(report.get("schemaVersion")) is int and report["schemaVersion"] == 1 and
            type(report.get("sdkInt")) is int and report["sdkInt"] == sdk and
            isinstance(webview, str) and bool(webview.strip()) and
            report.get("apkBeforeSha256") == PRACTICE_FEEDBACK_BASELINE_APK and
            report.get("runnerSha256") == sha256((android / NATIVE_PRACTICE_FEEDBACK_RUNNER).read_bytes()).hexdigest() and
            report.get("inputSourceSha256") == sha256((android / "NativeTapSequence.java").read_bytes()).hexdigest(),
            f"The API {sdk} practice feedback evidence must identify the exact 1.8.18 APK, input sources and WebView.")


def is_box(box: Any) -> bool:
    return (isinstance(box, list) and len(box) == 4 and all(type(value) is int for value in box) and
            0 <= box[0] < box[2] and 0 <= box[1] < box[3])


def contains(outside: list[int], inside: list[int]) -> bool:
    return all(outer <= inner for outer, inner in zip(outside[:2], inside[:2], strict=True)) and all(
        outer >= inner for outer, inner in zip(outside[2:], inside[2:], strict=True)
    )


def layout_boxes(layout: dict[str, Any]) -> list[list[int]]:
    cards = layout.get("cards")
    viewport, row, action = (layout.get(name) for name in ("viewport", "row", "action"))
    require(isinstance(cards, list) and len(cards) == 5 and all(is_box(box) for box in (*cards, viewport, row, action)),
            "Native practice feedback must measure the viewport, five separate cards, row, and Draw control.")
    require(layout.get("actionLabel") == "DRAW" and all(contains(row, card) for card in cards) and
            all(card[2] - card[0] >= 108 and card[3] - card[1] >= 154 for card in cards) and
            all(a[2] <= b[0] for a, b in zip(cards, cards[1:])) and row[3] <= action[1] and
            action[3] - action[1] >= 88 and contains(viewport, row) and contains(viewport, action),
            "The native cards and Draw must stay separated and fit the initial visible viewport.")
    return [*cards, row, action]


def verify_native_layout(before: Any, after: Any, recorded_lift: Any, sdk: int) -> None:
    require(isinstance(before, dict) and isinstance(after, dict) and before.keys() == after.keys() == {"compact", "tall"},
            f"The API {sdk} practice feedback proof must cover compact and tall portrait.")
    layout_boxes(before["compact"])
    require(before["compact"] == after["compact"] and before["compact"]["viewport"][2] == 640,
            f"The API {sdk} compact playfield geometry must remain stable.")
    old, new = before["tall"], after["tall"]
    old_boxes, new_boxes = layout_boxes(old), layout_boxes(new)
    lifts = [prior[1] - current[1] for prior, current in zip(old_boxes, new_boxes, strict=True)]
    require(old["viewport"] == new["viewport"] and old["viewport"][2] == 800 and old["viewport"][3] > 1700 and
            lifts == recorded_lift and all(44 <= lift <= 58 for lift in lifts) and max(lifts) - min(lifts) <= 1 and all(
        current == [prior[0], prior[1] - lift, prior[2], prior[3] - lift]
        for prior, current, lift in zip(old_boxes, new_boxes, lifts, strict=True)
    ), f"The API {sdk} tall playfield must lift the whole row and Draw while preserving every control dimension.")


def verify_tall_input(record: Any, layout: dict[str, Any], sdk: int) -> None:
    require(isinstance(record, dict) and record.get("leftEdgeHeldMask") == 31 and
            record.get("drawGradeDelta") == 1 and record.get("backAboveCards") is True,
            f"The API {sdk} tall playfield must hold all five cards from the left edge, grade once, and allow Back above.")
    foreground = record.get("foregroundAfterBack")
    require(isinstance(foreground, str) and foreground.strip() and foreground != "com.vphold.trainer.ev",
            f"The API {sdk} tall Back gesture must return to a real Android foreground package outside the trainer.")
    left, *_, right = layout["cards"]
    edge_y = (left[1] + left[3]) // 2
    back_y = (layout["viewport"][1] + left[1]) // 2
    swipe = record.get("leftEdgeTrace", {})
    back = record.get("backTrace", {})
    require(swipe.get("start") == [left[0] + 2, edge_y] and
            swipe.get("end") == [(right[0] + right[2]) // 2, (right[1] + right[3]) // 2] and
            bool(swipe.get("trace")) and bool(record.get("drawTrace")) and
            back.get("start") == [2, back_y] and back.get("end") == [400, back_y],
            f"The API {sdk} tall touchscreen traces must use the measured card and Back coordinates.")


def is_digest(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def verify_native_upgrade(saved: Any, upgrade: Any, sdk: int) -> None:
    require(isinstance(saved, dict) and isinstance(upgrade, dict) and all(upgrade.get(name) is True for name in (
        "inPlaceInstall", "rawPracticeBytesUnchanged", "historyUnchanged", "pausedQuizUnchanged",
        "trainerCheckpointUnchanged", "reviewOfReopenedGrade",
    )) and is_digest(saved.get("savedPracticeSha256")) and is_digest(saved.get("historySha256")) and
            upgrade.get("savedPracticeSha256") == saved["savedPracticeSha256"] and
            saved["historySha256"] == upgrade.get("historyBeforeSha256") == upgrade.get("historyAfterSha256") and
            type(saved.get("gradedHands")) is int and saved["gradedHands"] > 0 and
            saved["gradedHands"] == upgrade.get("gradedHandsBefore") == upgrade.get("gradedHandsAfter"),
            f"The API {sdk} in-place update must preserve practice bytes, score history, and the paused hands.")


def verify_native_review(review: Any, *, baseline: bool, sdk: int) -> None:
    require(isinstance(review, dict) and type(review.get("gradeDelta")) is int and review["gradeDelta"] == 1 and
            type(review.get("freshOnsetMs")) is int and 0 < review["freshOnsetMs"] < 250 and
            review["freshOnsetMs"] == native_tap_interval(review.get("trace")) and
            review.get("lastHandOpenerAfterDeal") is (not baseline) and review.get("previousHand") == ROYAL_FIXTURE and
            review.get("selectedMask") == 8 and review.get("bestMask") == 22,
            f"The API {sdk} review proof must show one grade and a fresh Deal, with Last Hand available in the candidate.")
    hand = review.get("latestActiveHand")
    require(isinstance(hand, list) and len(hand) == 5 and all(type(card) is int and 0 <= card < 52 for card in hand) and
            len(set(hand)) == 5 and hand != ROYAL_FIXTURE,
            f"The API {sdk} rapid Deal must leave a different hand ready for Draw.")
    if baseline:
        return
    require(all(review.get(name) is True for name in (
        "nativeBackDismissed", "activeHandAndPracticeUnchanged", "offlineReviewRestored", "activeHandRestored",
        "gradeCountsAndHistoryUnchanged", "lastHandShownAfterDeal",
    )) and bool(review.get("reviewTapTrace")),
            f"The API {sdk} Last Hand report must preserve the active hand through review, Back, and offline reopen.")
    feedback = review.get("feedback", {})
    labels = feedback.get("labels", [])
    words = " ".join(labels) if isinstance(labels, list) and all(isinstance(label, str) for label in labels) else ""
    require(all(text in words.casefold() for text in ("dealt", "your hold", "best hold", "your ev", "best ev")) and
            "royal" in feedback.get("why", "").casefold(),
            f"The API {sdk} Last Hand review must show the previous cards, chosen hold, best hold, EVs, and Why.")


def verify_enlarged_native_review(review: Any, sdk: int) -> None:
    require(isinstance(review, dict) and review.get("fontScale") == 2.0 and all(review.get(name) is True for name in (
        "openerReachable", "whyReachable", "backDismissed", "activeHandAndPracticeUnchanged",
    )), f"The API {sdk} Last Hand explanation and Back must work at 200% Android system text.")


def verify_native_practice_feedback(baseline_path: Path, candidate_path: Path, apk_sha: str, *, sdk: int) -> None:
    baseline = read_report(baseline_path)
    candidate = read_report(candidate_path)
    verify_native_identity(baseline, sdk)
    verify_native_identity(candidate, sdk)
    require("apkAfterSha256" not in baseline and candidate.get("apkAfterSha256") == apk_sha and
            candidate.get("baselineResultsSha256") == sha256(baseline_path.read_bytes()).hexdigest() and
            candidate["webViewVersion"] == baseline["webViewVersion"],
            f"The API {sdk} practice feedback evidence must match the exact signed candidate and its 1.8.18 control.")
    verify_native_layout(baseline.get("layout"), candidate.get("layout"), candidate.get("tallLiftPhysicalPx"), sdk)
    for report in (baseline, candidate):
        verify_tall_input(report.get("tallInput"), report["layout"]["tall"], sdk)
    verify_native_review(baseline.get("review"), baseline=True, sdk=sdk)
    verify_native_review(candidate.get("review"), baseline=False, sdk=sdk)
    verify_native_upgrade(baseline.get("savedPractice"), candidate.get("upgrade"), sdk)
    verify_enlarged_native_review(candidate.get("enlargedReview"), sdk)


def native_screen_hashes(report: bytes, *, baseline: bool) -> dict[str, str]:
    prefix = "baseline-practice-cycle" if baseline else "native-practice-cycle"
    names = NATIVE_BASELINE_SCREENSHOTS if baseline else NATIVE_CANDIDATE_SCREENSHOTS
    provided = json.loads(report).get("screenshots", {})
    require(isinstance(provided, dict) and all(is_digest(provided.get(f"{prefix}-{name}.png")) for name in names),
            "The native practice report must identify its compact, tall, and review screenshots.")
    return {f"{prefix}-{name}.png": provided[f"{prefix}-{name}.png"] for name in names}


def native_screen_path(sdk: int, name: str) -> str:
    return f"practice-feedback/android-api{sdk}/{name}"


def verify_screen(image: bytes, expected_sha: str, path: str) -> None:
    require(image.startswith(PNG) and sha256(image).hexdigest() == expected_sha,
            f"The practice feedback screenshot {path} differs from the recorded PNG.")
