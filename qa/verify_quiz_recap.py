"""Validate Quiz recap evidence for a web and Android release."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from verify_practice_feedback import is_box, is_digest, require, verify_screen


QA = Path(__file__).resolve().parent
QUIZ_RECAP_BASELINE_VERSION = "1.8.19"
QUIZ_RECAP_BASELINE_COMMIT = "e30d039ec1e99e4d4fc73cefb2f128c345d6a39c"
QUIZ_RECAP_BASELINE_HTML = "5bcd27a56615d0b94cf8153fc9c3a3fcd6fd292d80f1feaa632a285125289043"
QUIZ_RECAP_BASELINE_APK = "628067b63e1abd920a59f1c61383f7c8298ebfab6497270ac6878f7b13685e29"
QUIZ_RECAP_NATIVE_PREDECESSOR = (QUIZ_RECAP_BASELINE_VERSION, QUIZ_RECAP_BASELINE_APK)
QUIZ_RECAP_SUPPLEMENTAL_SUITE = "test_quiz_recap.py"
QUIZ_RECAP_BROWSER_RUNNER = "audit_quiz_recap_browser.py"
QUIZ_RECAP_NATIVE_RUNNER = "android/audit_native_quiz_recap.py"
QUIZ_RECAP_BASELINE_BROWSER_DIR = "quiz-recap-browser-baseline"
QUIZ_RECAP_CANDIDATE_BROWSER_DIR = "quiz-recap-browser-candidate"
QUIZ_RECAP_BASELINE_FAILURE = "Completed quiz has no Review hands action."
QUIZ_RECAP_BROWSER_CASES = {
    "ordinary-compact": (320, 488, 1),
    "paired": (390, 844, 1),
    "legacy-upgrade": (390, 844, 1),
    "enlarged-finish": (320, 488, 2),
}
BROWSER_PRE_REVIEW_SCREENS = {
    "ordinary-compact": (),
    "paired": ("locked-a.png",),
    "legacy-upgrade": ("paused-1.8.19.png",),
    "enlarged-finish": ("finish-action.png",),
}
BROWSER_REVIEW_SCREENS = {
    "ordinary-compact": ("recap-list.png", "recap-hand.png", "archived-wager.png"),
    "paired": ("recap-pair.png",),
    "legacy-upgrade": ("partial-recap.png",),
    "enlarged-finish": ("recap-list.png", "recap-hand.png", "recap-why.png"),
}
NATIVE_AVDS = {34: "VP189Audit", 36: "VP1812Api36"}
NATIVE_SCREENSHOTS = (
    "baseline-paused-quiz.png",
    "candidate-resumed-exact-held-hand.png",
    "candidate-round-completion.png",
    "candidate-review-menu.png",
    "candidate-review-hand.png",
    "candidate-reopened-archived-review.png",
    "candidate-large-first-finish-touch.png",
    "candidate-large-new-review-touch.png",
    "candidate-large-why.png",
    "candidate-large-back-to-score.png",
)


def requires_quiz_recap_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 20)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def read_json(data: bytes) -> dict[str, Any]:
    report = json.loads(data)
    require(isinstance(report, dict), "The Quiz recap evidence must contain a JSON object.")
    return report


def verify_native_identity(report: dict[str, Any], sdk: int, apk_sha: str, html_sha: str,
                           predecessor_apk_sha: str) -> None:
    require(report.get("schemaVersion") == 1 and report.get("androidApi") == sdk and
            report.get("avd") == NATIVE_AVDS[sdk] and isinstance(report.get("webView"), str) and
            bool(report["webView"].strip()) and report.get("networkOffline") is True and report.get("compactCssWidth") == 320 and
            report.get("predecessorApkSha256") == predecessor_apk_sha and
            report.get("installedApkSha256") == apk_sha and report.get("packagedHtmlSha256") == html_sha and
            report.get("runnerSha256") == digest((QA / QUIZ_RECAP_NATIVE_RUNNER).read_bytes()) and
            report.get("touchInputSourceSha256") == digest((QA / "android/NativeTapSequence.java").read_bytes()) and
            report.get("oracleSourceSha256") == digest((QA / "ev/draw-oracle.cpp").read_bytes()) and
            is_digest(report.get("touchHelperJarSha256")),
            f"Quiz recap evidence must identify Android API {sdk}, the exact APK and HTML, and its trusted touch and EV sources.")


def int_between(value: Any, lower: int, upper: int) -> bool:
    return type(value) is int and lower <= value <= upper


def valid_hand(cards: Any) -> bool:
    return (isinstance(cards, list) and len(cards) == 5 and all(int_between(card, 0, 51) for card in cards) and
            len(set(cards)) == 5)


def verify_tap(tap: Any, action: str) -> tuple[int, int]:
    require(isinstance(tap, dict) and is_box(tap.get("bounds")) and isinstance(tap.get("trace"), str) and
            isinstance(tap.get("label"), str) and bool(tap["label"].strip()),
            f"Quiz recap must record a visible Android touchscreen tap for {action}.")
    match = re.fullmatch(r"tap (\d+) (\d+) down=(\d+) up=(\d+)", tap["trace"].strip())
    require(match is not None, f"Quiz recap must record the Android contact timestamps for {action}.")
    x, y, down, up = map(int, match.groups())
    left, top, right, bottom = tap["bounds"]
    require(left <= x < right and top <= y < bottom and 0 < down < up and
            down == tap.get("downUptimeMs") and up == tap.get("upUptimeMs"),
            f"Quiz recap touchscreen input for {action} must hit its recorded control.")
    return down, up


def verify_upgrade(upgrade: Any, sdk: int, predecessor_version: str) -> None:
    require(isinstance(upgrade, dict) and is_digest(upgrade.get("preInstallSaveSha256")) and
            upgrade["preInstallSaveSha256"] == upgrade.get("postInstallSaveSha256") == upgrade.get("postLaunchSaveSha256") and
            is_digest(upgrade.get("historyBeforeResumeSha256")) and
            upgrade["historyBeforeResumeSha256"] == upgrade.get("historyAfterResumeSha256") and
            upgrade.get("packId") == "middle_holds" and upgrade.get("coins") == 6 and
            upgrade.get("gameId") == "stp_jacks" and upgrade.get("heldMaskBefore") == 4 and
            upgrade["heldMaskBefore"] == upgrade.get("heldMaskAfter") and valid_hand(upgrade.get("handBefore")) and
            upgrade["handBefore"] == upgrade.get("handAfter") and
            type(upgrade.get("priorGradedHands")) is int and upgrade["priorGradedHands"] > 0 and
            type(upgrade.get("priorMistakes")) is int and upgrade["priorMistakes"] > 0 and
            upgrade["priorGradedHands"] == upgrade.get("postResumeGradedHands") and
            upgrade["priorMistakes"] == upgrade.get("postResumeMistakes"),
            f"The API {sdk} Quiz recap update must preserve actual {predecessor_version} practice bytes, history and the paused held hand.")
    verify_tap(upgrade.get("nativeResumeTap"), "Resume Middle Holds")


def is_ev(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= 500000


def verify_round_hand(hand: Any, index: int, grade_count: int) -> float:
    grade_labels = {"correct": "correct", "close": "close miss", "incorrect": "incorrect"}
    require(isinstance(hand, dict) and hand.get("handIndex") == index and valid_hand(hand.get("cards")) and
            int_between(hand.get("chosenMask"), 0, 31) and int_between(hand.get("bestMask"), 0, 31) and
            hand.get("gradeBefore") == grade_count and hand.get("gradeAfter") == grade_count + 1 and
            hand.get("outcome") in grade_labels and isinstance(hand.get("visibleGrade"), str) and
            hand["visibleGrade"].casefold().startswith(grade_labels[hand["outcome"]]),
            f"Quiz round hand {index + 1} must grade a real five-card selection exactly once.")
    for actual in ("yourCredits", "bestCredits"):
        expected = "expected" + actual[0].upper() + actual[1:]
        require(is_ev(hand.get(actual)) and is_ev(hand.get(expected)) and abs(hand[actual] - hand[expected]) <= 1e-6,
                f"Quiz round hand {index + 1} must display its independently enumerated EV.")
    _, grade_up = verify_tap(hand.get("gradeTap"), f"Draw on quiz hand {index + 1}")
    advance_down, _ = verify_tap(hand.get("advanceTap"), f"advance after quiz hand {index + 1}")
    require(grade_up < advance_down and hand["gradeTap"]["label"].casefold() == "draw" and
            hand["advanceTap"]["label"].casefold() in {"deal", "finish quiz"},
            f"Quiz round hand {index + 1} must advance only on a new Deal or Finish touch after Draw.")
    loss = hand["bestCredits"] - hand["yourCredits"]
    require(loss >= -1e-6, f"Quiz round hand {index + 1} cannot score above its best hold.")
    return max(loss, 0)


def accuracy_percentage(value: Any) -> float:
    if isinstance(value, str):
        require(re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?%", value.strip()) is not None,
                "Quiz recap must show an explicit EV accuracy percentage.")
        return float(value.strip().removesuffix("%"))
    require(type(value) in (int, float) and 0 <= value <= 100, "Quiz recap must record weighted EV accuracy.")
    return float(value)


def verify_native_round(round_: Any, upgrade: dict[str, Any], sdk: int) -> set[int]:
    require(isinstance(round_, dict) and round_.get("total") == 9 and isinstance(round_.get("hands"), list) and
            len(round_["hands"]) == 9,
            f"The Android API {sdk} Quiz recap proof must exercise all nine Royal Jacks hands.")
    hands = round_["hands"]
    first = hands[0].get("gradeBefore")
    require(type(first) is int and first > 0 and hands[0].get("cards") == upgrade["handAfter"] and
            hands[0].get("chosenMask") == upgrade["heldMaskAfter"],
            f"The Android API {sdk} Quiz recap must grade the paused hand and its restored hold first.")
    losses = [verify_round_hand(hand, index, first + index) for index, hand in enumerate(hands)]
    your_ev = sum(hand["yourCredits"] for hand in hands)
    best_ev = sum(hand["bestCredits"] for hand in hands)
    require(best_ev > 0 and max(losses) > 0 and is_ev(round_.get("evLostCredits")) and
            abs(round_["evLostCredits"] - sum(losses)) <= 1e-6 and
            abs(accuracy_percentage(round_.get("expectedEvAccuracy")) - your_ev / best_ev * 100) <= 1e-6 and
            abs(accuracy_percentage(round_.get("displayedEvAccuracy")) - your_ev / best_ev * 100) <= 0.0051 and
            round_.get("exactHolds") == sum(hand["outcome"] == "correct" for hand in hands),
            f"The Android API {sdk} Quiz recap score must match the grades and EV-weighted accuracy for the whole round.")
    verify_tap(round_.get("completionReviewTap"), "Review hands from the Quiz score")
    maximum = max(losses)
    return {index for index, loss in enumerate(losses, start=1) if maximum - loss <= 1e-8}


def verify_native_review(review: Any, top_hands: set[int], sdk: int) -> None:
    require(isinstance(review, dict) and review.get("highestMissFirst") is True and
            review.get("reviewedHand") in top_hands and all(review.get(name) is True for name in (
                "wholeSaveUnchangedDuringReview", "nativeBackRestoredCompletion", "reopenedOffline",
            )) and review.get("dealtCardsShown") == 5 and
            is_digest(review.get("practiceSha256BeforeReview")) and
            review["practiceSha256BeforeReview"] == review.get("practiceSha256AfterReview") and
            is_box(review.get("allHandsBounds")) and is_box(review.get("closeReviewBounds")) and
            review["allHandsBounds"][2] <= review["closeReviewBounds"][0],
            f"The Android API {sdk} Quiz recap must show the largest EV loss first and preserve practice through Back and reopen.")
    verify_tap(review.get("allHandsTap"), "All hands")
    verify_tap(review.get("nativeDetailTap"), "review a graded hand")
    verify_tap(review.get("reopenedArchiveTap"), "reopen the last Quiz review offline")


def verify_enlarged_review(enlarged: Any, sdk: int) -> None:
    require(isinstance(enlarged, dict) and enlarged.get("fontScale") == 2.0 and enlarged.get("gradeDelta") == 0 and
            all(enlarged.get(name) is True for name in (
                "finishedWithoutModal", "reachedWhyByNativeScroll", "backReturnedToScore",
            )) and is_digest(enlarged.get("startingCheckpointSha256")) and
            is_digest(enlarged.get("recordedLastGradeSaveSha256")) and
            is_digest(enlarged.get("practiceSha256BeforeReview")) and
            enlarged["practiceSha256BeforeReview"] == enlarged.get("practiceSha256AfterReview"),
            f"At 200% Android API {sdk} Quiz Finish must keep the score visible and leave grading and practice unchanged.")
    finish_down, finish_up = verify_tap(enlarged.get("finishTap"), "finish the Quiz at 200%")
    review_down, review_up = verify_tap(enlarged.get("freshReviewTap"), "open Quiz review at 200%")
    require(finish_down < finish_up < review_down < review_up and
            enlarged["finishTap"]["label"].casefold() in {"deal", "finish quiz"} and
            enlarged["freshReviewTap"]["label"].casefold() == "review hands",
            f"Android API {sdk} Quiz review must follow a separate touchscreen contact after Finish.")
    title, all_hands, close = (enlarged.get(name) for name in ("titleBounds", "allHandsBounds", "closeReviewBounds"))
    require(enlarged.get("titleInSeparateRow") is True and all(is_box(box) for box in (title, all_hands, close)) and
            title[3] <= min(all_hands[1], close[1]) and all_hands[2] <= close[0] and
            min(all_hands[3], close[3]) - max(all_hands[1], close[1]) >= 88,
            f"The Android API {sdk} enlarged Quiz review title must stay above two separately reachable controls.")


def collect_native_quiz(read: Callable[[str], bytes], sdk: int, html_sha: str, apk_sha: str, *,
                        predecessor: tuple[str, str] = QUIZ_RECAP_NATIVE_PREDECESSOR) -> dict[str, bytes]:
    root = f"quiz-native/api{sdk}"
    path = f"{root}/quiz-recap-native-result.json"
    evidence = {path: read(path)}
    report = read_json(evidence[path])
    predecessor_version, predecessor_apk_sha = predecessor
    verify_native_identity(report, sdk, apk_sha, html_sha, predecessor_apk_sha)
    verify_upgrade(report.get("upgrade"), sdk, predecessor_version)
    top_hands = verify_native_round(report.get("round"), report["upgrade"], sdk)
    verify_native_review(report.get("review"), top_hands, sdk)
    verify_enlarged_review(report.get("enlargedText"), sdk)
    screenshots = report.get("screenshots", {})
    require(isinstance(screenshots, dict) and set(NATIVE_SCREENSHOTS) <= screenshots.keys() and
            all(is_digest(screenshots[name]) for name in NATIVE_SCREENSHOTS),
            f"Quiz recap on Android API {sdk} must include the required rendered checkpoints.")
    for name in NATIVE_SCREENSHOTS:
        path = f"{root}/{name}"
        evidence[path] = read(path)
        verify_screen(evidence[path], screenshots[name], path)
    return evidence


def verify_browser_provenance(provenance: dict[str, Any], results: bytes, profile: str, html_sha: str) -> None:
    sources = {
        "runnerSha256": QA / QUIZ_RECAP_BROWSER_RUNNER,
        "fixtureSha256": QA.parent / "tests" / QUIZ_RECAP_SUPPLEMENTAL_SUITE,
        "journeysSha256": QA / "visible_journeys.py",
        "planSha256": QA / "visible_plan.py",
    }
    require(provenance.get("schemaVersion") == 1 and provenance.get("profile") == profile and
            provenance.get("htmlSha256") == html_sha and provenance.get("priorHtmlSha256") == QUIZ_RECAP_BASELINE_HTML and
            provenance.get("resultsSha256") == digest(results) and
            provenance.get("checkCount") == 2 * len(QUIZ_RECAP_BROWSER_CASES) and
            all(provenance.get(key) == digest(path.read_bytes()) for key, path in sources.items()),
            f"The Quiz recap browser {profile} proof must identify exact HTML, runner, test fixtures, and results.")


def verify_browser_case_identity(row: dict[str, Any], profile: str) -> tuple[str, str]:
    engine, case = row.get("engine"), row.get("case")
    require(engine in ("chromium", "webkit") and case in QUIZ_RECAP_BROWSER_CASES and
            isinstance(row.get("browserVersion"), str) and bool(row["browserVersion"].strip()),
            f"The Quiz recap browser {profile} proof must name the supported engine and reviewed scenario.")
    width, height, scale = QUIZ_RECAP_BROWSER_CASES[case]
    require(row.get("viewport") == {"width": width, "height": height} and row.get("fontScale") == scale,
            f"The Quiz recap browser {profile} proof must use the planned mobile size and text scale.")
    if profile == "baseline":
        require(row.get("result") == "FAIL" and row.get("reason") == QUIZ_RECAP_BASELINE_FAILURE,
                "The published 1.8.19 browser control must reproduce the missing Review hands action.")
    else:
        require(row.get("result") == "PASS", "Every exact candidate Quiz recap browser case must pass.")
    return engine, case


def pointer_downs(events: Any) -> list[list[str]]:
    require(isinstance(events, list) and all(isinstance(event, list) and len(event) == 2 for event in events),
            "Quiz recap browser evidence must record trusted touchscreen events.")
    return [event for event in events if event[0] == "pointerdown"]


def verify_browser_completion(row: dict[str, Any], case: str, html_sha: str, profile: str) -> dict[str, Any]:
    loads = row.get("htmlLoads")
    require(isinstance(loads, list) and bool(loads) and loads[-1] == html_sha and
            (loads[0] == QUIZ_RECAP_BASELINE_HTML if case == "legacy-upgrade" else set(loads) == {html_sha}) and
            all(value in (html_sha, QUIZ_RECAP_BASELINE_HTML) for value in loads),
            "Quiz recap browser proof must load the exact HTML throughout each reported sequence.")
    observations = row.get("observations")
    total = 22 if case == "paired" else 9
    score = observations.get("completedScore", "") if isinstance(observations, dict) else ""
    require(isinstance(observations, dict) and observations.get("gradeCount") == total and
            isinstance(score, str) and re.fullmatch(rf"\d+/{total}", score) is not None and
            (case == "paired" or score == "7/9") and observations.get("finishedWithoutOpeningReview") is True and
            observations.get("reviewAvailable") is (profile == "candidate") and
            pointer_downs(observations.get("finishPresses")) == [["pointerdown", "checkBtn"]],
            "A single browser Finish touch must preserve exactly one completed Quiz score and leave its review closed.")
    return observations


def verify_browser_review_observations(case: str, observations: dict[str, Any]) -> None:
    require(observations.get("practiceUnchanged") is True,
            "Opening, returning from, and reopening the Quiz review must preserve browser practice.")
    if case == "ordinary-compact":
        losses = observations.get("lossCredits")
        expected = [84480 / 16215 - 205 / 47, 1280 / 178365]
        require(accuracy_percentage(observations.get("accuracy")) == 98.3 and observations.get("reviewedHands") == 9 and
                observations.get("lossOrder") == [2, 1] and isinstance(losses, list) and len(losses) == 2 and
                all(is_ev(loss) and abs(loss - ev) <= 0.0000006 for loss, ev in zip(losses, expected, strict=True)) and
                observations.get("originalWager") == "Royal Caribbean STP Jacks · 6 coins" and
                observations.get("currentGame") == "job_9_5" and observations.get("focusRestored") is True,
                "The ordinary Quiz recap must retain all nine hands, original wager, and the two EV losses in order.")
    elif case == "paired":
        require(observations.get("antiPeek") is True and observations.get("gradesAfterLockA") == 0 and
                observations.get("reviewedPairs") == 11 and observations.get("pairCardCounts") == [5, 5],
                "The paired Quiz must prevent peeking before Hand B and include both hands for all 11 reviewed pairs.")
    elif case == "legacy-upgrade":
        require(observations.get("previousGradeCount") == 8 and observations.get("reviewedHands") == 1 and
                observations.get("reviewedHand") == 9 and observations.get("accuracy") == "—" and
                observations.get("priorPracticeUnchangedOnReload") is True,
                "The legacy Quiz must keep its existing score and review only the recorded ninth hand.")
    else:
        require(observations.get("freshReviewPress") is True and
                pointer_downs(observations.get("reviewPresses")) == [
                    ["pointerdown", "checkBtn"], ["pointerdown", "quizReviewBtn"],
                ], "At 200% browser text, Quiz Finish and Review must use two separate trusted touch contacts.")
        title_rects = [["Quiz", 1], ["review", 1]]
        require(observations.get("listTitleWordRects") == title_rects and
                observations.get("detailTitleWordRects") == title_rects,
                "At 200% browser text, Quiz review titles must render every word without breaking it.")


def collect_browser_quiz(read: Callable[[str], bytes], root: str, profile: str, html_sha: str) -> dict[str, bytes]:
    results, sidecar = (f"{root}/{name}" for name in ("results.json", "results.provenance.json"))
    evidence = {name: read(name) for name in (results, sidecar)}
    verify_browser_provenance(read_json(evidence[sidecar]), evidence[results], profile, html_sha)
    rows = json.loads(evidence[results])
    require(isinstance(rows, list) and len(rows) == 2 * len(QUIZ_RECAP_BROWSER_CASES) and
            all(isinstance(row, dict) for row in rows), f"The Quiz recap browser {profile} proof must cover eight tests.")
    found = set()
    for row in rows:
        engine, case = verify_browser_case_identity(row, profile)
        found.add((engine, case))
        observations = verify_browser_completion(row, case, html_sha, profile)
        photos = ("completed.png", *BROWSER_PRE_REVIEW_SCREENS[case])
        if profile == "candidate":
            verify_browser_review_observations(case, observations)
            photos += BROWSER_REVIEW_SCREENS[case]
        screenshots = row.get("screenshotsSha256", {})
        require(isinstance(screenshots, dict) and screenshots.keys() == {f"{engine}-{case}/{name}" for name in photos} and
                all(is_digest(sha) for sha in screenshots.values()),
                f"The Quiz recap browser {profile} proof must retain rendered screens for {engine} {case}.")
        for filename, sha in screenshots.items():
            path = f"{root}/{filename}"
            evidence[path] = read(path)
            verify_screen(evidence[path], sha, path)
    require(found == {(engine, case) for engine in ("chromium", "webkit") for case in QUIZ_RECAP_BROWSER_CASES},
            f"The Quiz recap browser {profile} proof must include each case in each browser exactly once.")
    return evidence


def quiz_recap_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str, *,
                        native_predecessor: tuple[str, str] = QUIZ_RECAP_NATIVE_PREDECESSOR) -> dict[str, bytes]:
    evidence = collect_browser_quiz(read, QUIZ_RECAP_BASELINE_BROWSER_DIR, "baseline", QUIZ_RECAP_BASELINE_HTML)
    evidence.update(collect_browser_quiz(read, QUIZ_RECAP_CANDIDATE_BROWSER_DIR, "candidate", html_sha))
    for sdk in (34, 36):
        evidence.update(collect_native_quiz(read, sdk, html_sha, apk_sha, predecessor=native_predecessor))
    return evidence
