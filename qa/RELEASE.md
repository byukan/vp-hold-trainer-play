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

On the exact signed Android build, send a two-finger spread and pinch through the Android touchscreen input path. Check that the title, card row, and Draw bounds stay fixed in both directions. Start in a blank area to check that the hand stays untouched. Start on cards to verify the expected Hold changes, with the grade still pending. Tap two cards at once and check that both holds register. Use Why? from a saved grade to check that the explanation opens over the hand, returns to the same position with Android Back and Back to hand, and leaves enlarged system text readable. Use the previous APK as a control when changing gesture handling.

On the browser build, send a two-finger spread and pinch through Chromium's mobile input path on the playfield, settings, the EV chart, and Why. Compare the visual viewport scale and control positions before and after each gesture. Check one-finger scrolling inside Settings and the chart, and two simultaneous card holds. Start with a zoomed tab on the historical control and refresh that same tab to the update to verify the default restores normal scale. Exercise the browser's optional pinch zoom and verify the preference survives reload. In WebKit, verify the panning policy applies to each scroll surface and that the gesture-event fallback honors the preference without suppressing ordinary touch events.

Test ordinary keyboard traversal and activation, including after turning off the single-key shortcuts. Verify that the shortcut toggle applies immediately and persists through reload and Android reopen. Check all five Hold shortcuts and the chart and bet shortcuts while enabled. Verify modal labels, initial focus, focus containment, Escape or Android Back, and return to the opening control. Inspect the 320-pixel layout and enlarged text as well as full-size play.

After grading, require the entire short Why above the cards without scrolling the report. Exercise regular Trainer, an ordinary quiz, Cross Trainer, both hands of a paired quiz, Replay, and Checker. Use a short portrait viewport and short landscape, including a high denomination. Open and close the longer review on the same hand and compare the card coordinates and page scroll before and after.

For the cabinet styling, inspect the title, EV and Why, the full five-card row, and the primary action together. The portrait layout must keep the review above the hand and the cards and action near the bottom. Check that each card face stays readable, the held state has a visible label, and the Draw and Deal labels have sufficient contrast against the control. Capture matching old and new portrait views from the exact artifacts and inspect the rendered native screen as well.

For card sizing, measure the visible face and tap area separately on the same hand in the previous and current builds. Test a compact and a regular portrait screen, including the outside edges of the first and last cards. Verify that a single tap holds the intended card and that a tap in the space between cards leaves the hand unchanged. Check stable card and Draw positions from Hold through grading, with the EV and short Why visible above the hand. Repeat the inspection in landscape and with enlarged text.

For a deck artwork change, decode the full embedded 52-card set from the release HTML and compare it with the checked-in card generator. Verify the ranks and all four suits, including the ace treatments and red and black contrast. Capture the same five-card fixture before and after on a compact and standard phone viewport. Check that the faces fit, all card tap targets work, and the row and action stay in place through grading.

With an unfinished Quiz saved, confirm the menu offers Resume for that round. Use Resume and verify the original hand, holds, wager, and position. Return to the menu, then tap an available Quiz title. The first selection starts at the first hand with a fresh round. Exercise ordinary, paired, and Cross Trainer selections and verify that a rejected setup preserves the saved round.

Exercise Deal → Hold → Draw and Deal → Draw in a single native touchscreen sequence with no pause between actions. Verify that the first Draw grades the current hand, a repeated tap on a just-graded hand leaves its result visible, and the native compatibility click adds no action. Include a short same-card and Draw-button finger drift, a canceled gesture, and simultaneous card holds. Add the quick sequence to the visible browser checks with the app clock paused so test waits cannot hide an ignored tap.

Send card down → Draw down → card up → Draw up with two simultaneous touchscreen contacts. Run the sequence in both browsers and in the exact signed Android candidate. The same hand must grade on the first Draw, use the committed hold, and increase the practice count exactly once. Signed 1.8.14 provides a passing comparison for the upgrade. Signed 1.8.8 reproduces the historical missed Draw.

Start a touch just inside a card and check its Hold indicator before lifting. A drag starting in a gutter must leave the hand alone. Tap the visible HELD label to release that card. Verify that a Draw press released a few pixels beyond the button can still grade once, and that a release over a card or a canceled Draw leaves the grade pending. Run these checks on the browser and the exact signed APK.

Enable Android gesture navigation on the isolated emulator. Start a real edge swipe inside the first card on the signed published predecessor and verify the existing edge protection. On the candidate, start at both screen edges beside the cards and verify the swipe changes the cards it touches while the trainer stays open. Start a matching swipe outside the row and verify Android still navigates back. Compare corresponding card bounds at the same display size. Before publishing, run the release gate below. It requires the full visible journeys and exact artifact evidence for native gestures, overlapping touches, practice retention, pinch protection, compact Quiz review, enlarged system text, keyboard preferences, and direct Quiz selection with a separate Resume path. [Android gesture navigation guidance](https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav)

## Hold interaction cases

The Hold state changes as a finger lands on a card. Each card visited by a stroke changes once across all overlapping contacts until the last finger lifts. That includes cards crossed between movement samples. A new stroke can reverse the previous selection. An individual tap or keyboard action also changes a card. Published video poker instructions document press-and-drag for both Hold and Unhold. Accessible dragging guidance calls for a single-pointer alternative. [Atlantic Lottery's Ultimate X instructions](https://www.alc.ca/content/dam/alc/images/casino/ultimate-x-poker-triple-play/Ultimate%20X%20Poker%20Triple%20Play%20-%20How%20to%20Play%20-%20English.pdf#page=3) · [W3C dragging movements](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html)

| Start and actions | Expected visible and saved state |
| --- | --- |
| With no holds, press the first and fifth cards together and move both fingers inward across their neighboring cards. Try both lift orders. | The first and fifth cards hold on contact. The second and fourth cards join them during the drag. All four remain held through each lift and the center card stays unheld. |
| With only the fifth card held, swipe across the second and third cards, lift, and swipe back over both cards. | The first stroke holds both cards. The new stroke releases both and leaves the fifth card held. Draw grades that selection once. |
| Hold the first and third cards, then drag from the first card across the fourth and retrace without lifting. | The first and third are released and the second and fourth are held. Retracing keeps that result. |
| With no holds, start a two-contact drag and lift one finger while the other continues across cards already crossed by the first. | The gesture continues after the first lift. Each new card changes once and a visit from the remaining finger preserves any card already changed. |
| Tap the first and fifth cards, then start a separate drag over the three interior cards. | All five are held, including the two selected before the drag. A reload restores that selection. |
| Start in a blank area and pinch or spread, then repeat with both contacts starting on cards while browser zoom is locked. | Blank-area input leaves the hand unchanged. Deliberate card strokes change their crossed cards. The viewport stays fixed and the hand remains ready for Draw. |
| Enable browser zoom. Complete one Hold stroke, then start another on a card and add a finger above the row for a native pinch. | The viewport scale increases and the interrupted stroke restores the earlier Hold selection. Verify this even when the browser delivers the scale change without a cancellation event. |

Reproduce the known 1.8.15 failures for two-finger movement and a repeated swipe before certifying a fix. Keep browser result provenance, the measured Android checkpoints at API 34 and 36, and the candidate's final grade count. Require the expected selection mismatch at the designated checkpoint. Compare the authored assertions against the user actions independently. Exercise the browser or Android input path in the regression. Treat an altered expected output or missing runtime as a guard failure even with freshly calculated archive hashes. [Playwright testing guidance](https://playwright.dev/docs/best-practices) · [GitHub reviewing AI-generated code](https://docs.github.com/en/copilot/tutorials/review-ai-generated-code)

Keep a graded 5♣ J♥ Q♥ K♠ A♥ fixture from the previous signed APK. After an in-place update, check that its grade is preserved, Why? shows the three-to-a-royal rule and +4.116559 credits per hand, and a discard-all answer shows its own 5.556733-credit loss. Check the buttons and explanation on the rendered Android screen.

Playwright’s standard visibility check and automatic scroll on `Locator.tap()` are useful for behavior tests. For the first-screen checks below, the runner measures viewport exposure, checks the actual hit point, and taps those coordinates. [Visibility checks](https://playwright.dev/docs/actionability#visible) · [Tap behavior](https://playwright.dev/docs/api/class-locator#locator-tap)

```sh
evidence=/path/to/test-evidence
candidate=/path/to/candidate/index.html
apk=/path/to/signed-release.apk
axe=/path/to/axe-core-4.14.1/axe.min.js
mkdir -p "$evidence"
uv run --python 3.12 --with playwright==1.58.0 playwright install chromium webkit firefox
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.6/index.html -o "$evidence/zoomable-1.8.6.html"
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.15/index.html -o "$evidence/hold-baseline-1.8.15.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/hold-baseline-1.8.15.html" --hold-gesture-baseline --evidence "$evidence/web-gesture-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py "$candidate" --evidence "$evidence/web-ui"
uv run --python 3.12 --with playwright==1.58.0 python qa/verify_web_pinch.py \
  --baseline "$evidence/zoomable-1.8.6.html" --candidate "$candidate" --evidence "$evidence/web-pinch"
unzip -p "$apk" assets/index.html > "$evidence/apk-index.html"
cmp "$candidate" "$evidence/apk-index.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/apk-index.html" --evidence "$evidence/packaged-ui"
uv run --python 3.12 --with playwright==1.58.0 python qa/accessibility_audit.py \
  "$candidate" --axe "$axe" --allow-tested-viewport-lock --evidence "$evidence/accessibility"
uv run --python 3.12 python qa/verify_android_release.py \
  "$apk" "$evidence/apk-index.html" "$evidence/packaged-ui/results.json" "$evidence/native/native-tap-result.json" \
  --edge-results "$evidence/native/native-edge-result.json" \
  --native-overlap-results "$evidence/native/native-overlap-result.json" \
  --native-gesture-results "$evidence/native/native-gesture-result.json" \
  --browser-hold-gesture-baseline "$evidence/web-gesture-baseline/results.json" \
  --native-stroke-results "$evidence/native/native-stroke-result.json" \
  --native-stroke-baseline "$evidence/native/baseline-stroke-result.json" \
  --native-api36-stroke-results "$evidence/native/api36-evidence/native-stroke-result.json" \
  --native-api36-stroke-baseline "$evidence/native/api36-evidence/baseline-stroke-result.json" \
  --web-pinch-results "$evidence/web-pinch/web-pinch-result.json" \
  --native-pinch-results "$evidence/native/native-pinch-result.json" \
  --native-review-results "$evidence/native/native-review-result.json" \
  --native-enlarged-results "$evidence/native/native-enlarged-result.json" \
  --native-quiz-start-results "$evidence/native/native-quiz-start-result.json" \
  --native-a11y-preferences-results "$evidence/native/native-a11y-preferences-result.json" \
  --accessibility-results "$evidence/accessibility/accessibility-audit.json"
```

The focused 1.8.15 browser control is expected to exit with status 1 and write four observed failures plus provenance. Continue the commands after recording that status. The release gate checks the exact reasons and HTML hash. The full candidate runs require zero failures. The pinch gate pins the 1.8.6 control SHA-256 `4a31ea89a60aa4f7be7f6a9a71929bce29aa844b6ba4a47f46a8befd1cf923d4`. The signed Android 1.8.0 release and the browser commit `f5c070c` provide additional known-failing fixtures for older controls.

The axe audit retains the raw `meta-viewport` finding in default locked views. The supported release policy requires clean zoom-enabled scans at both phone sizes in both engines, plus the actual zoom and keyboard preference checks on both exact HTML copies. Review manual findings with rendered evidence and record the coverage in the release report.

## After publishing

Compare the HTML from the public Pages URL with the tested web file. Re-run the full visible journeys on the public URL and inspect the screenshots. Verify both QR codes on the public installer page and compare the downloaded public APK with the tested signed file. Record the results for each delivery surface.
