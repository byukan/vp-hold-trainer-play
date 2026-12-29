"""Check paired-review proof for the browser and signed Android release."""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

from verify_ios_audio import (
    IOS_AUDIO_PREDECESSOR_APK, IOS_AUDIO_PREDECESSOR_HTML, IOS_AUDIO_PREDECESSOR_VERSION,
    requires_ios_audio_results,
)
from verify_legacy_viewport import (
    LEGACY_VIEWPORT_PREDECESSOR_APK, LEGACY_VIEWPORT_PREDECESSOR_HTML, LEGACY_VIEWPORT_PREDECESSOR_VERSION,
    requires_legacy_viewport_results,
)
from verify_offline_web_app import (
    OFFLINE_WEB_APP_PREDECESSOR_APK, OFFLINE_WEB_APP_PREDECESSOR_HTML, OFFLINE_WEB_APP_PREDECESSOR_VERSION,
    requires_offline_web_app_results,
)
from verify_automatic_web_update import (
    AUTOMATIC_UPDATE_PREDECESSOR_APK, AUTOMATIC_UPDATE_PREDECESSOR_HTML, AUTOMATIC_UPDATE_PREDECESSOR_VERSION,
    requires_automatic_update_results,
)
from verify_android_updater import (
    ANDROID_UPDATER_PREDECESSOR_APK, ANDROID_UPDATER_PREDECESSOR_HTML, ANDROID_UPDATER_PREDECESSOR_VERSION,
    requires_android_updater_results,
)
from verify_update_info import (
    UPDATE_INFO_PREDECESSOR_APK, UPDATE_INFO_PREDECESSOR_HTML, UPDATE_INFO_PREDECESSOR_VERSION,
    requires_update_info_results,
)
from verify_paytable_layout import (
    PAYTABLE_PREDECESSOR_APK, PAYTABLE_PREDECESSOR_HTML, PAYTABLE_PREDECESSOR_VERSION,
    requires_paytable_layout_results,
)
from verify_practice_feedback import (
    HOLD_VOLUME_PREDECESSOR_APK, HOLD_VOLUME_PREDECESSOR_HTML, HOLD_VOLUME_PREDECESSOR_VERSION,
    is_box, is_digest, require, requires_hold_volume_results, verify_screen,
)
from verify_quiz_recap import (
    NATIVE_AVDS, QUIZ_RECAP_BROWSER_RUNNER, QUIZ_RECAP_SUPPLEMENTAL_SUITE,
    digest, is_ev, read_json, valid_hand, verify_tap,
)


QA = Path(__file__).resolve().parent
PAIRED_REVIEW_PREDECESSOR_VERSION = "1.8.20"
PAIRED_REVIEW_PREDECESSOR_COMMIT = "f8fe3c33724f2ef225280051c809165468328cc1"
PAIRED_REVIEW_PREDECESSOR_HTML = "13a1ead9e151faae0a6ce1f5e7e18b2edffcfee98af780267cc7a9616a5f0c83"
PAIRED_REVIEW_PREDECESSOR_APK = "b9649c7114b07ba9d97f81dd6a4971f61d4dec2c351fe3b397732e6a09b3fc3b"
PAIRED_REVIEW_NATIVE_PREDECESSOR = (PAIRED_REVIEW_PREDECESSOR_VERSION, PAIRED_REVIEW_PREDECESSOR_APK)
PAIRED_REVIEW_BROWSER_RUNNER = "audit_paired_browser.py"
PAIRED_REVIEW_NATIVE_RUNNER = "android/audit_native_pair_review.py"
PAIRED_REVIEW_BASELINE_BROWSER_DIR = "paired-browser-baseline"
PAIRED_REVIEW_CANDIDATE_BROWSER_DIR = "paired-browser-candidate"
PAIRED_REVIEW_BASELINE_FAILURE = "Pair comparison has no original dealt card faces."
NATIVE_SCREENSHOTS = (
    "candidate-after-upgrade-both-hands.png",
    "candidate-locked-a-offline.png",
    "candidate-compact-grade.png",
    "candidate-compact-review-a.png",
    "candidate-compact-review-b.png",
    "candidate-large-stacked-actions.png",
    "candidate-large-differences.png",
    "candidate-offline-last-hand.png",
    "candidate-finished-archive.png",
)
BROWSER_CASES = {"compact": 1, "enlarged": 2}
BROWSER_SCREENS = ("locked-a.png", "graded.png", "comparison-a.png")
BROWSER_CANDIDATE_SCREENS = ("comparison-b.png", "reloaded.png", "last-hand.png")
HAND_LABELS = ("A", "B")
BROWSER_DEALS = [["8s", "4d", "9s", "Ac", "Jh"], ["8h", "4d", "9s", "Ac", "Jh"]]
BROWSER_NAMES = [
    ["8 of spades", "4 of diamonds", "9 of spades", "Ace of clubs", "Jack of hearts"],
    ["8 of hearts", "4 of diamonds", "9 of spades", "Ace of clubs", "Jack of hearts"],
]


def requires_paired_review_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 21)


def verify_native_identity(report: dict[str, Any], sdk: int, html_sha: str, apk_sha: str,
                           previous_apk_sha: str) -> None:
    require(report.get("schemaVersion") == 1 and report.get("androidApi") == sdk and
            report.get("avd") == NATIVE_AVDS[sdk] and isinstance(report.get("webView"), str) and
            bool(report["webView"].strip()) and report.get("networkOffline") is True and report.get("compactCssWidth") == 320 and
            report.get("predecessorApkSha256") == previous_apk_sha and
            report.get("installedApkSha256") == apk_sha and report.get("packagedHtmlSha256") == html_sha and
            report.get("runnerSha256") == digest((QA / PAIRED_REVIEW_NATIVE_RUNNER).read_bytes()) and
            report.get("touchInputSourceSha256") == digest((QA / "android/NativeTapSequence.java").read_bytes()) and
            report.get("oracleSourceSha256") == digest((QA / "ev/draw-oracle.cpp").read_bytes()) and
            is_digest(report.get("touchHelperJarSha256")),
            f"Paired-review evidence must identify Android API {sdk}, both APKs, exact HTML, and trusted touch and EV sources.")


def native_pair_predecessor(version: str) -> tuple[str, str, str, int]:
    if requires_update_info_results(version):
        return UPDATE_INFO_PREDECESSOR_VERSION, UPDATE_INFO_PREDECESSOR_APK, UPDATE_INFO_PREDECESSOR_HTML, 2
    if requires_android_updater_results(version):
        return ANDROID_UPDATER_PREDECESSOR_VERSION, ANDROID_UPDATER_PREDECESSOR_APK, ANDROID_UPDATER_PREDECESSOR_HTML, 2
    if requires_automatic_update_results(version):
        return AUTOMATIC_UPDATE_PREDECESSOR_VERSION, AUTOMATIC_UPDATE_PREDECESSOR_APK, AUTOMATIC_UPDATE_PREDECESSOR_HTML, 2
    if requires_offline_web_app_results(version):
        return OFFLINE_WEB_APP_PREDECESSOR_VERSION, OFFLINE_WEB_APP_PREDECESSOR_APK, OFFLINE_WEB_APP_PREDECESSOR_HTML, 2
    if requires_legacy_viewport_results(version):
        return LEGACY_VIEWPORT_PREDECESSOR_VERSION, LEGACY_VIEWPORT_PREDECESSOR_APK, LEGACY_VIEWPORT_PREDECESSOR_HTML, 2
    if requires_ios_audio_results(version):
        return IOS_AUDIO_PREDECESSOR_VERSION, IOS_AUDIO_PREDECESSOR_APK, IOS_AUDIO_PREDECESSOR_HTML, 2
    if requires_paytable_layout_results(version):
        return PAYTABLE_PREDECESSOR_VERSION, PAYTABLE_PREDECESSOR_APK, PAYTABLE_PREDECESSOR_HTML, 2
    if requires_hold_volume_results(version):
        return HOLD_VOLUME_PREDECESSOR_VERSION, HOLD_VOLUME_PREDECESSOR_APK, HOLD_VOLUME_PREDECESSOR_HTML, 2
    return PAIRED_REVIEW_PREDECESSOR_VERSION, PAIRED_REVIEW_PREDECESSOR_APK, PAIRED_REVIEW_PREDECESSOR_HTML, 0


def verify_upgrade(baseline: Any, upgrade: Any, sdk: int, predecessor: tuple[str, str, str, int]) -> None:
    previous_version, previous_apk, previous_html, card_groups = predecessor
    require(isinstance(baseline, dict) and baseline.get("originalHandGroups") == card_groups and
            baseline.get("apkSha256") == previous_apk and baseline.get("htmlSha256") == previous_html,
            f"The Android API {sdk} published {previous_version} paired comparison must show {card_groups} original card groups.")
    verify_tap(baseline.get("oldReviewTap"), f"open the published {previous_version} Pair comparison")
    require(isinstance(upgrade, dict) and is_digest(upgrade.get("beforeInstallSaveSha256")) and
            all(upgrade.get(name) == upgrade["beforeInstallSaveSha256"] for name in (
                "afterInstallSaveSha256", "afterColdLaunchSaveSha256", "afterReviewBackSaveSha256",
            )) and type(upgrade.get("priorGradedHands")) is int and upgrade["priorGradedHands"] > 0 and
            type(upgrade.get("priorMistakes")) is int and upgrade["priorMistakes"] > 0,
            f"The Android API {sdk} paired review must preserve {previous_version} practice bytes through install, launch, and review.")


def card_labels(cards: list[int]) -> list[str]:
    ranks = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King", "Ace")
    suits = ("spades", "hearts", "diamonds", "clubs")
    return [f"{ranks[card // 4]} of {suits[card % 4]}" for card in cards]


def selection_markers(selected: int, best: int) -> list[str]:
    marks = ("", "Held", "Missed", "Extra")
    slots = [(bool(selected & (1 << index)), bool(best & (1 << index))) for index in range(5)]
    return [marks[1 if chosen and optimal else 2 if optimal else 3 if chosen else 0] for chosen, optimal in slots]


def verify_native_pair_hands(fresh: Any, sdk: int) -> list[dict[str, Any]]:
    require(isinstance(fresh, dict) and fresh.get("noPairReviewBeforeB") is True and
            fresh.get("lockedAColdRestoredExactly") is True and fresh.get("gradeDelta") == 2 and
            fresh.get("firstHoldMask") == 17 and fresh.get("handBHoldMask") == 7 and
            isinstance(fresh.get("hands"), list) and len(fresh["hands"]) == 2,
            f"The Android API {sdk} paired flow must keep answers locked until Hand B and score exactly two hands.")
    before, after = fresh.get("gradeBefore"), fresh.get("gradeAfter")
    _, lock_up = verify_tap(fresh.get("lockA"), "Lock Hand A")
    advance_down, advance_up = verify_tap(fresh.get("advanceToB"), "advance to Hand B")
    grade_down, _ = verify_tap(fresh.get("gradePairTap"), "Grade Pair")
    require(type(before) is int and before >= 0 and after == before + 2 and
            lock_up < advance_down < advance_up < grade_down,
            f"The Android API {sdk} paired grades must follow separate physical lock, advance, and grade contacts.")
    for hand, label, selection, best, outcome, your_ev, best_ev in zip(
        fresh["hands"], HAND_LABELS, (17, 7), (15, 7), ("incorrect", "correct"),
        (5080 / 3243, 6955 / 1081), (300 / 47, 6955 / 1081), strict=True,
    ):
        require(isinstance(hand, dict) and valid_hand(hand.get("cards")) and
                hand.get("userMask") == selection and hand.get("bestMask") == best and hand.get("outcome") == outcome and
                all(is_ev(hand.get(name)) and abs(hand[name] - expected) <= 1e-6 for name, expected in (
                    ("yourCredits", your_ev), ("expectedYourCredits", your_ev),
                    ("bestCredits", best_ev), ("expectedBestCredits", best_ev),
                )), f"The Android API {sdk} Hand {label} must show the known selection outcome and exact EVs.")
    require(fresh["hands"][0]["cards"] != fresh["hands"][1]["cards"],
            f"The Android API {sdk} paired flow must retain two distinct original deals.")
    return fresh["hands"]


def verify_native_review(review: Any, context: str, hands: list[dict[str, Any]], *, enlarged: bool = False) -> None:
    require(isinstance(review, dict) and isinstance(review.get("originals"), dict) and
            review["originals"].keys() == set(HAND_LABELS) and all(valid_hand(cards) for cards in review["originals"].values()) and
            review["originals"]["A"] != review["originals"]["B"] and
            review.get("names") == {label: card_labels(review["originals"][label]) for label in HAND_LABELS},
            f"The {context} review must display both original five-card deals in order.")
    originals = {label: hand["cards"] for label, hand in zip(HAND_LABELS, hands, strict=True)}
    marks = {label: list(filter(None, selection_markers(hand["userMask"], hand["bestMask"])))
             for label, hand in zip(HAND_LABELS, hands, strict=True)}
    require(review["originals"] == originals,
            f"The {context} review must retain both deals from the graded pair.")
    if enlarged:
        a_slots = selection_markers(hands[0]["userMask"], hands[0]["bestMask"])
        a_names = review["names"]["A"]
        differences = {name: sorted(card for card, mark in zip(a_names, a_slots, strict=True) if mark == name)
                       for name in ("Extra", "Missed")}
        require(review.get("markers") == {"A": [], "B": []} and review.get("enlargedDifferences") == differences and
                review.get("whyHeadingReachable") is True,
                f"The {context} review must expose the exact Extra and Missed card names and explanation at doubled text.")
    else:
        require(review.get("markers") == marks and review.get("androidBackSavedPracticeUnchanged") is True,
                f"The {context} review must show correct Held, Extra and Missed markers and preserve practice through Back.")


def verify_native_opener(tap: Any, context: str) -> None:
    verify_tap(tap, context)
    left, top, right, bottom = tap["bounds"]
    require(0 <= left < right <= 640 and 48 <= top < bottom <= 1024 and bottom - top >= 88 and
            tap["label"].casefold() == "review both hands",
            f"{context} must be a fully visible Review both hands control at least 44 dp high.")


def verify_enlarged(enlarged: Any, sdk: int, hands: list[dict[str, Any]]) -> None:
    require(isinstance(enlarged, dict) and enlarged.get("fontScale") == 2.0 and enlarged.get("actionsStacked") is True,
            f"The Android API {sdk} paired review must support doubled text and stacked actions.")
    review, evs, sticky = (enlarged.get(name) for name in (
        "reviewBothHandsBounds", "showHandBEVBounds", "stickyNextPairBounds",
    ))
    require(all(is_box(box) for box in (review, evs, sticky)) and
            abs(review[0] - evs[0]) <= 2 and abs(review[2] - evs[2]) <= 2 and min(review[2] - review[0], evs[2] - evs[0]) >= 500
            and 48 <= review[1] < review[3] <= evs[1] < evs[3] <= sticky[1] and
            review[3] - review[1] >= 88 and evs[3] - evs[1] >= 88 and
            enlarged.get("androidBackSavedPracticeUnchanged") is True and enlarged.get("titleInSeparateRow") is True,
            f"The Android API {sdk} doubled pair actions must occupy separate full-width rows above Next Pair.")
    verify_native_opener(enlarged.get("actualReviewTap"), "Review both hands at 200% text")
    verify_native_review(enlarged.get("review"), f"Android API {sdk} enlarged", hands, enlarged=True)


def collect_native_pair(read: Callable[[str], bytes], sdk: int, html_sha: str, apk_sha: str, *,
                        version: str = "1.8.21") -> dict[str, bytes]:
    root = f"pair-native/api{sdk}"
    path = f"{root}/pair-review-native-result.json"
    evidence = {path: read(path)}
    report = read_json(evidence[path])
    predecessor = native_pair_predecessor(version)
    current_prior = predecessor[3] == 2
    verify_native_identity(report, sdk, html_sha, apk_sha, predecessor[1])
    verify_upgrade(report.get("baseline"), report.get("upgrade"), sdk, predecessor)
    hands = verify_native_pair_hands(report.get("fresh"), sdk)
    if current_prior:
        verify_native_review(report["baseline"].get("review"), f"Android API {sdk} previous saved pair", hands)
        verify_native_opener(report["baseline"].get("oldReviewTap"), f"Android API {sdk} previous saved pair")
    for review, state in ((report["upgrade"].get("review"), "saved pair"), (report["fresh"].get("compactReview"), "compact")):
        verify_native_review(review, f"Android API {sdk} {state}", hands)
        verify_native_opener(review.get("actualReviewTap"), f"Android API {sdk} {state}")
    verify_enlarged(report.get("enlargedText"), sdk, hands)
    for name in ("lastHandAfterAdvance", "finishedQuizArchive"):
        featured = report.get(name)
        require(isinstance(featured, dict) and featured.get("reopenedOffline") is True,
                f"The Android API {sdk} paired reviews must reopen after advancing and after completing the Quiz.")
        verify_native_review(featured, f"Android API {sdk} saved pair recap", hands)
    require(report["finishedQuizArchive"].get("realLastPairGradeDelta") == 2 and
            report["finishedQuizArchive"].get("seededFinalPairIndex") == 10,
            f"The Android API {sdk} archived paired proof must grade its final pair before reopening.")
    screens = report.get("screenshots", {})
    baseline_screen = "baseline-previous-both-hands.png" if current_prior else "baseline-table-only.png"
    screenshots = (baseline_screen, *NATIVE_SCREENSHOTS)
    require(isinstance(screens, dict) and all(is_digest(screens.get(name)) for name in screenshots),
            f"The Android API {sdk} paired-review proof must retain the expected rendered checkpoints.")
    for name in screenshots:
        path = f"{root}/{name}"
        evidence[path] = read(path)
        verify_screen(evidence[path], screens[name], path)
    return evidence


def verify_browser_provenance(provenance: dict[str, Any], results: bytes, profile: str, html_sha: str) -> None:
    sources = {
        "runnerSha256": QA / PAIRED_REVIEW_BROWSER_RUNNER,
        "recapRunnerSha256": QA / QUIZ_RECAP_BROWSER_RUNNER,
        "fixtureSha256": QA.parent / "tests" / QUIZ_RECAP_SUPPLEMENTAL_SUITE,
        "journeysSha256": QA / "visible_journeys.py",
        "planSha256": QA / "visible_plan.py",
    }
    require(provenance.get("schemaVersion") == 1 and provenance.get("profile") == profile and
            provenance.get("htmlSha256") == html_sha and provenance.get("priorHtmlSha256") == PAIRED_REVIEW_PREDECESSOR_HTML and
            provenance.get("resultsSha256") == digest(results) and provenance.get("checkCount") == 4 and
            all(provenance.get(key) == digest(path.read_bytes()) for key, path in sources.items()),
            f"Paired-review browser {profile} evidence must identify the exact HTML, test sources and results.")


def verify_browser_outcome(row: dict[str, Any], case: str, profile: str) -> None:
    observations = row.get("observations", {})
    baseline = profile == "baseline"
    point = observations.get("reviewTouch")
    require(observations.get("originalHands") == BROWSER_DEALS and
            observations.get("playfieldAfterGrade") == BROWSER_DEALS[1] and observations.get("gradeCount") == 2 and
            observations.get("gradesAfterLockA") == 0 and observations.get("antiPeek") is True and
            isinstance(point, list) and len(point) == 2 and all(type(value) in (float, int) for value in point) and
            0 < point[0] < 320 and 0 < point[1] < 488,
            "The paired browser proof must keep results locked until Hand B and open the review with a visible touch.")
    if baseline:
        require(row.get("result") == "FAIL" and row.get("reason") == PAIRED_REVIEW_BASELINE_FAILURE and
                observations.get("directFaceCount") == 0 and observations.get("reviewButton") == "Review pair EVs",
                "Paired browser control must reproduce the missing original card faces on official 1.8.20.")
        return
    require(row.get("result") == "PASS" and observations.get("directFaceCount") == 10 and
            observations.get("reviewButton") == "Review both hands" and all(observations.get(name) is True for name in (
                "originalArtMatched", "keyboardFocusRestored", "reviewAfterReload", "lastHandAfterNextPair", "practiceUnchanged",
            )) and observations.get("compactShowsBothDealsFirstFold") is (case == "compact") and
            observations.get("enlargedHoldDifferencesVisible") is (case == "enlarged"),
            "The paired browser review must show both original deals, preserve practice, and pass compact and enlarged controls.")
    verify_browser_review_rows(observations.get("reviewRows"))


def verify_browser_review_rows(rows: Any) -> None:
    answers = (
        (1, 16, f"{18970/11891:.6f}", f"{8011/3243:.6f}"),
        (24, 24, f"{2641/1081:.6f}", f"{2641/1081:.6f}"),
    )
    expected = [
        {"hand": label, "cards": cards, "selectedMask": selected, "bestMask": best,
         "marks": [mark.casefold() for mark in selection_markers(selected, best)],
         "yourEv": your_ev, "bestEv": best_ev}
        for label, cards, (selected, best, your_ev, best_ev) in zip(HAND_LABELS, BROWSER_NAMES, answers, strict=True)
    ]
    require(rows == expected, "Both paired browser hands must display the exact respective choices, card marks, and EVs.")


def collect_browser_pair(read: Callable[[str], bytes], root: str, profile: str, html_sha: str) -> dict[str, bytes]:
    results, sidecar = (f"{root}/{name}" for name in ("results.json", "results.provenance.json"))
    evidence = {name: read(name) for name in (results, sidecar)}
    verify_browser_provenance(read_json(evidence[sidecar]), evidence[results], profile, html_sha)
    rows = json.loads(evidence[results])
    require(isinstance(rows, list) and len(rows) == 4 and all(isinstance(row, dict) for row in rows),
            f"Paired-review browser {profile} evidence must include four checks.")
    found = set()
    for row in rows:
        engine, case = row.get("engine"), row.get("case")
        require(engine in ("chromium", "webkit") and case in BROWSER_CASES and
                isinstance(row.get("browserVersion"), str) and bool(row["browserVersion"].strip()) and
                row.get("viewport") == {"width": 320, "height": 488} and row.get("fontScale") == BROWSER_CASES[case] and
                isinstance(row.get("htmlLoads"), list) and set(row["htmlLoads"]) == {html_sha},
                f"Paired-review browser {profile} evidence must match the exact HTML, engine, size, and text scale.")
        found.add((engine, case))
        verify_browser_outcome(row, case, profile)
        photos = BROWSER_SCREENS if profile == "baseline" else (*BROWSER_SCREENS, *BROWSER_CANDIDATE_SCREENS)
        screens = row.get("screenshotsSha256", {})
        require(isinstance(screens, dict) and screens.keys() == {f"{engine}-{case}/{name}" for name in photos} and
                all(is_digest(sha) for sha in screens.values()),
                f"Paired-review browser {profile} evidence must include rendered screenshots for {engine} {case}.")
        for name, sha in screens.items():
            path = f"{root}/{name}"
            evidence[path] = read(path)
            verify_screen(evidence[path], sha, path)
    require(found == {(engine, case) for engine in ("chromium", "webkit") for case in BROWSER_CASES},
            f"Paired-review browser {profile} evidence must include each supported case and engine once.")
    return evidence


def paired_review_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str, *,
                           version: str = "1.8.21") -> dict[str, bytes]:
    evidence = collect_browser_pair(read, PAIRED_REVIEW_BASELINE_BROWSER_DIR, "baseline", PAIRED_REVIEW_PREDECESSOR_HTML)
    evidence.update(collect_browser_pair(read, PAIRED_REVIEW_CANDIDATE_BROWSER_DIR, "candidate", html_sha))
    for sdk in (34, 36):
        evidence.update(collect_native_pair(read, sdk, html_sha, apk_sha, version=version))
    return evidence
