# Trainer release checks

Treat every primary action as both a visible control and a working action. A chart with 32 correct rows can still fail the release check if a player cannot find its opener.

## Before publishing

1. Run the full visible-journey check on the exact web HTML and again on the HTML extracted from the signed APK. Keep each `results.json` beside its `results.provenance.json`. The release gate verifies the HTML, runner, case plan, and result hashes and requires every planned Chromium and WebKit case once.
2. Review screenshots of the initial, held, and graded screens. Compare them with the previous release, including the cabinet treatment, title inset, space between the paytable and verdict, size of Draw, readability of the correction, and any overlap with the progress and wager row. Inspect compact and tall portrait screens, short landscape screens, and the sizes immediately around layout changes.
3. Verify that primary controls are fully in view and usable at the tested phone sizes before any automation scrolls. Test visible taps, the lock before grading, chart scrolling, focus return, and the next hand. Exercise ordinary and paired quizzes, empty and populated Replay, and the full Checker deck by touch and keyboard. Check enlarged text when the practice stats and wager are visible together.
4. Run the source test suites and exact EV oracle against both artifacts. Include `tests/test_trainer_recovery.py` for Trainer and Replay hand continuity, completed retests, and payout or log changes. The supplemental runner copies each exact HTML into an isolated source test workspace. To run this one check directly, set `VP_TRAINER_TEST_HTML` to the web file or extracted APK HTML before invoking it.
5. Run `tests/test_web_upgrade.py` from the source workspace with the previous public HTML and candidate HTML as its two arguments. Verify that the same origin retains practice and streaks and that newly graded hands alone contribute to EV accuracy. Use the latest published predecessor for retention. Version 1.8.6 is the separate zoomable control for the pinch check.
6. Install the exact signed candidate over the previous release in an isolated Android emulator. Check held and graded hand recovery, data retention, touch input, and system Back. The bundled source has the setup and input helpers in `qa/NATIVE-ANDROID.md`.
7. Run the installer verification in Chromium and WebKit at compact and standard phone sizes and desktop. Decode both rendered QR codes and compare the actual download with the signed APK. The bundled source has the verification and packaging commands in `qa/PACKAGE.md`.

Record the Android WebView version and inspect the compact native graded screen before any tap. Check the verdict title, Why?, and Show EVs against the verdict border with the known A-versus-K blocker hand at $100 per coin. A control can appear in the native accessibility tree and respond to taps while still being partly clipped.

On the exact signed Android build, send a two-finger spread and pinch through the Android touchscreen input path. Check that the title, card row, and Draw bounds stay fixed in both directions. Tap two cards at once and check that both holds register. Use Why? from a saved grade to check that the explanation opens over the hand, returns to the same position with Android Back and Back to hand, and leaves enlarged system text readable. Use the previous APK as a control when changing gesture handling.

On the browser build, send a two-finger spread and pinch through Chromium's mobile input path on the playfield, settings, the EV chart, and Why. Compare the visual viewport scale and control positions before and after each gesture. Check one-finger scrolling inside Settings and the chart, and two simultaneous card holds. Start with a zoomed tab on the old build and refresh that same tab to the update to verify it restores normal scale. In WebKit, verify the panning policy applies to each scroll surface and that the gesture-event fallback cancels page zoom without suppressing ordinary touch events.

After grading, require the entire short Why above the cards without scrolling the report. Exercise regular Trainer, an ordinary quiz, Cross Trainer, both hands of a paired quiz, Replay, and Checker. Use a short portrait viewport and short landscape, including a high denomination. Open and close the longer review on the same hand and compare the card coordinates and page scroll before and after.

For the cabinet styling, inspect the title, EV and Why, the full five-card row, and the primary action together. The portrait layout must keep the review above the hand and the cards and action near the bottom. Check that each card face stays readable, the held state has a visible label, and the Draw and Deal labels have sufficient contrast against the control. Capture matching old and new portrait views from the exact artifacts and inspect the rendered native screen as well.

For a deck artwork change, decode the full embedded 52-card set from the release HTML and compare it with the checked-in card generator. Verify the ranks and all four suits, including the ace treatments and red and black contrast. Capture the same five-card fixture before and after on a compact and standard phone viewport. Check that the faces fit, all card tap targets work, and the row and action stay in place through grading.

With an unfinished Quiz saved, confirm the menu offers Resume for that round. Use Resume and verify the original hand, holds, wager, and position. Return to the menu, then tap an available Quiz title. The first selection starts at the first hand with a fresh round. Exercise ordinary, paired, and Cross Trainer selections and verify that a rejected setup preserves the saved round.

Exercise Deal → Hold → Draw and Deal → Draw in a single native touchscreen sequence with no pause between actions. Verify that the first Draw grades the current hand, a repeated tap on a just-graded hand leaves its result visible, and the native compatibility click adds no action. Include a short same-card and Draw-button finger drift, a canceled gesture, and simultaneous card holds. Add the quick sequence to the visible browser checks with the app clock paused so test waits cannot hide an ignored tap.

Send card down → Draw down → card up → Draw up with two simultaneous touchscreen contacts. Run the sequence in both browsers and in the exact signed Android candidate. The same hand must grade on the first Draw, use the committed hold, and increase the practice count exactly once. Signed 1.8.11 provides a passing comparison for the upgrade. Signed 1.8.8 reproduces the historical missed Draw for testing changes to the gesture regression.

Start taps just inside a card and Draw and release a few pixels into the neighboring space. Both should register once. Tap the visible HELD label to release that card. Verify a wider movement or a release over another card cannot trigger an unintended selection. Run those checks against the browser and the exact signed APK.

Before publishing an Android APK, run the release gate as shown below. It requires the full visible journeys and exact artifact evidence for overlapping touches, native taps and retention, pinch protection, compact Quiz review, enlarged system text, and direct Quiz selection with a separate Resume path.

Keep a graded 5♣ J♥ Q♥ K♠ A♥ fixture from the previous signed APK. After an in-place update, check that its grade is preserved, Why? shows the three-to-a-royal rule and +4.116559 credits per hand, and a discard-all answer shows its own 5.556733-credit loss. Check the buttons and explanation on the rendered Android screen.

Playwright’s standard visibility check and automatic scroll on `Locator.tap()` are useful for behavior tests. For the first-screen checks below, the runner measures viewport exposure, checks the actual hit point, and taps those coordinates. [Visibility checks](https://playwright.dev/docs/actionability#visible) · [Tap behavior](https://playwright.dev/docs/api/class-locator#locator-tap)

```sh
evidence=/path/to/test-evidence
candidate=/path/to/candidate/index.html
apk=/path/to/signed-release.apk
mkdir -p "$evidence"
uv run --python 3.12 --with playwright==1.58.0 playwright install chromium webkit firefox
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.6/index.html -o "$evidence/zoomable-1.8.6.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py "$candidate" --evidence "$evidence/web-ui"
uv run --python 3.12 --with playwright==1.58.0 python qa/verify_web_pinch.py \
  --baseline "$evidence/zoomable-1.8.6.html" --candidate "$candidate" --evidence "$evidence/web-pinch"
unzip -p "$apk" assets/index.html > "$evidence/apk-index.html"
cmp "$candidate" "$evidence/apk-index.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/apk-index.html" --evidence "$evidence/packaged-ui"
uv run --python 3.12 python qa/verify_android_release.py \
  "$apk" "$evidence/apk-index.html" "$evidence/packaged-ui/results.json" "$evidence/native/native-tap-result.json" \
  --edge-results "$evidence/native/native-edge-result.json" \
  --native-overlap-results "$evidence/native/native-overlap-result.json" \
  --web-pinch-results "$evidence/web-pinch/web-pinch-result.json" \
  --native-pinch-results "$evidence/native/native-pinch-result.json" \
  --native-review-results "$evidence/native/native-review-result.json" \
  --native-enlarged-results "$evidence/native/native-enlarged-result.json" \
  --native-quiz-start-results "$evidence/native/native-quiz-start-result.json"
```

The runner exits nonzero if an expected action is absent, clipped, obscured, cropped, or fails its journey. The pinch gate pins the 1.8.6 control SHA-256 `4a31ea89a60aa4f7be7f6a9a71929bce29aa844b6ba4a47f46a8befd1cf923d4`. The signed Android 1.8.0 release and the browser commit `f5c070c` provide additional known-failing fixtures for older controls.

## After publishing

Compare the HTML from the public Pages URL with the tested web file. Re-run the full visible journeys on the public URL and inspect the screenshots. Verify both QR codes on the public installer page and compare the downloaded public APK with the tested signed file. Record the results for each delivery surface.
