"""Validate the iPhone sound recovery release and its exact production control."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path

from verify_legacy_viewport import requires_legacy_viewport_regression_results


IOS_AUDIO_RELEASE = "1.8.24"
IOS_AUDIO_PREDECESSOR_VERSION = "1.8.23"
IOS_AUDIO_PREDECESSOR_COMMIT = "d720fc92e3de5933c1ecedde62f4cc7f44243b25"
IOS_AUDIO_PREDECESSOR_HTML = "96eded820ecadfb3827c32700786b76bf5bda0878eede6f7aa84fb4ac32db8a5"
IOS_AUDIO_PREDECESSOR_APK = "443fc4f02d7961765fe4c48e3fc47b4cb7405ee388bb40dab371a2d9e5fce783"
IOS_AUDIO_NATIVE_PREDECESSOR = (IOS_AUDIO_PREDECESSOR_VERSION, IOS_AUDIO_PREDECESSOR_APK)
IOS_AUDIO_RUNNER = "audit_ios_audio.py"
IOS_AUDIO_EVIDENCE = "ios-audio"
IOS_AUDIO_BASELINE_EVIDENCE = "ios-audio-baseline"

QA = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n"
HOST_AUDIO_CASES = ("native-tap-audio", "native-muted")
MODEL_FAILURES = {
    "model-first-touch": "cold-touch-hold-silent",
    "model-interrupted": "interrupted-touch-hold-silent",
    "model-suspended": "suspended-touch-hold-silent",
}
MODEL_CASES = (*MODEL_FAILURES, "model-muted")
ENGINES = ("webkit", "chromium")
EXPECTED_CASES = {
    (engine, name) for engine in ENGINES for name in (*HOST_AUDIO_CASES, *MODEL_CASES)
} | {("chromium", "model-cancel")}


def require(condition: bool, explanation: str) -> None:
    if not condition:
        raise ValueError(explanation)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_ios_audio_results(version: str) -> bool:
    return version == IOS_AUDIO_RELEASE


def requires_ios_audio_regression_results(version: str) -> bool:
    return requires_ios_audio_results(version) or requires_legacy_viewport_regression_results(version)


def verify_ios_audio_predecessor(commit: str, html: bytes) -> None:
    require(commit == IOS_AUDIO_PREDECESSOR_COMMIT and digest(html) == IOS_AUDIO_PREDECESSOR_HTML,
            "The iPhone audio gate must use the exact published 1.8.23 predecessor.")


def definition(html: bytes, name: bytes) -> bytes:
    start = b"    function " + name + b"("
    require(html.count(start) == 1, "The trainer source must contain one definition for each tone function.")
    body, delimiter, _ = html.split(start, 1)[1].partition(b"\n    }\n")
    require(bool(delimiter), "The trainer source must contain a complete tone function.")
    return start + body + delimiter


def tone_source(html: bytes) -> bytes:
    sound = definition(html, b"playSound")
    marker = b'      try {\n        if (kind === "correct")'
    require(sound.count(marker) == 1, "The trainer source must contain the complete waveform case definitions.")
    waveform_cases = marker + sound.split(marker, 1)[1]
    return definition(html, b"playTone") + waveform_cases


def verify_tones_retained(previous: bytes, candidate: bytes) -> str:
    before, current = tone_source(previous), tone_source(candidate)
    require(before == current, "The iPhone routing fix must preserve the published tone and waveform definitions.")
    return digest(current)


def verify_expected_silence(observed: dict, check: str) -> None:
    state = "interrupted" if check == "model-interrupted" else "suspended"
    notes = observed.get("notes", [])
    contacts = observed.get("contacts", [])
    require(isinstance(notes, list) and any(
        isinstance(note, dict) and note.get("frequency") == 850 and note.get("peak") == 0 and
        note.get("startState") == state and note.get("finalState") == state for note in notes
    ) and isinstance(contacts, list) and any(
        isinstance(contact, dict) and contact.get("type") == "pointerup" and
        contact.get("trusted") is True and contact.get("authorized") is True for contact in contacts
    ), "The iPhone audio baseline must capture a trusted release and a silent Hold in the expected context state.")


def verify_recovered_audio(observed: dict, check: str) -> None:
    state = check.removeprefix("model-")
    frequencies = observed.get("frequencies")
    require(frequencies in ([160, 1500, 1100, 850, 540], [160, 659.25, 1318.5, 850, 540]) and
            observed.get("trustedTouch") is True and observed.get("modeledState") == state and
            observed.get("modeledPageReturn") is (state == "suspended"),
            "The iPhone audio proof must recover both Hold and Release after the modeled context change.")


def verify_success(observed: dict, check: str) -> None:
    require(type(observed.get("grades")) is int and observed["grades"] == 1,
            "The iPhone audio proof must grade the original hand exactly once.")
    if check in ("model-interrupted", "model-suspended"):
        verify_recovered_audio(observed, check)
    elif check == "model-cancel":
        require(observed.get("trustedCancel") is True and observed.get("canceledContactKeptHold") is True and
                observed.get("frequencies") == [160],
                "A canceled iPhone contact must preserve the Hold and release no stale sound.")
    else:
        expected = 2 if check in HOST_AUDIO_CASES else 3
        require(type(observed.get("trustedCardTaps")) is int and observed["trustedCardTaps"] == expected,
                "The iPhone audio proof must use the expected trusted touches.")
        if check.endswith("muted"):
            require(observed.get("muteKept") is True and observed.get("frequencies") == [],
                    "The iPhone audio proof must preserve mute through Hold, Release and Draw.")
        else:
            peak = observed.get("minimumSignalPeak")
            require(observed.get("frequencies") == [850, 540, 160] and type(peak) in (float, int) and .025 < peak <= 1,
                    "The iPhone audio proof must produce distinct Hold, Release and Draw cues in order.")


def verify_check(check: dict, profile: str) -> None:
    name = check["id"]
    expected_mode = "host-web-audio" if name in HOST_AUDIO_CASES else "activation-model"
    observed = check.get("observed")
    require(check.get("mode") == expected_mode and isinstance(observed, dict),
            "Keep actual browser audio evidence separate from the activation model.")
    if profile == "baseline" and name in MODEL_FAILURES:
        require(check.get("result") == "FAIL" and check.get("error") == MODEL_FAILURES[name],
                "The exact 1.8.23 iPhone audio baseline must reproduce the expected silent Hold cases.")
        verify_expected_silence(observed, name)
    else:
        require(check.get("result") == "PASS", f"The iPhone audio check {check['engine']} {name} must pass.")
        verify_success(observed, name)


def verify_report(report: dict, profile: str, html_sha: str, runner_sha: str) -> None:
    browsers = report.get("browsers", {})
    checks = report.get("checks", [])
    require(report.get("schemaVersion") == 1 and report.get("profile") == profile and
            report.get("htmlSha256") == html_sha and report.get("runnerSha256") == runner_sha and
            isinstance(browsers, dict) and browsers.keys() == set(ENGINES) and
            all(isinstance(version, str) and bool(version.strip()) for version in browsers.values()),
            "The iPhone audio proof must identify the exact HTML, test runner, and both browser engines.")
    require(isinstance(checks, list) and len(checks) == len(EXPECTED_CASES) and
            all(isinstance(check, dict) for check in checks) and
            {(check.get("engine"), check.get("id")) for check in checks} == EXPECTED_CASES,
            "The iPhone audio proof must include every required host-audio and modeled-activation check.")


def add_screenshot(read: Callable[[str], bytes], directory: str, check: dict, evidence: dict[str, bytes]) -> None:
    name = f"{check['engine']}-{check['id']}.png"
    path = f"{directory}/{name}"
    require(check.get("screenshot") == name, "The iPhone audio proof must name each rendered checkpoint.")
    content = read(path)
    require(content.startswith(PNG) and digest(content) == check.get("screenshotSha256"),
            f"iPhone audio screenshot {path} must match its recorded PNG.")
    evidence[path] = content


def ios_audio_evidence(read: Callable[[str], bytes], candidate_html_sha: str, *,
                       candidate_worker_sha: str | None = None) -> dict[str, bytes]:
    evidence = {}
    runner_sha = digest((QA / IOS_AUDIO_RUNNER).read_bytes())
    test_versions = []
    for profile, directory, html_sha in (
        ("baseline", IOS_AUDIO_BASELINE_EVIDENCE, IOS_AUDIO_PREDECESSOR_HTML),
        ("candidate", IOS_AUDIO_EVIDENCE, candidate_html_sha),
    ):
        path = f"{directory}/results.json"
        evidence[path] = read(path)
        report = json.loads(evidence[path])
        verify_report(report, profile, html_sha, runner_sha)
        if candidate_worker_sha is not None:
            expected_worker = candidate_worker_sha if profile == "candidate" else None
            require(report.get("transport") == "loopback" and "workerSha256" in report and
                    report["workerSha256"] == expected_worker,
                    "The iPhone audio comparison must use the exact candidate worker on the controlled web origin.")
        test_versions.append(report["browsers"])
        for check in report["checks"]:
            if candidate_worker_sha is not None:
                require(check.get("serviceWorkerReady") is (profile == "candidate"),
                        "The candidate iPhone audio test must use the active worker.")
            verify_check(check, profile)
            add_screenshot(read, directory, check, evidence)
    require(test_versions[0] == test_versions[1], "iPhone audio comparisons must run in the same browser versions.")
    return evidence
