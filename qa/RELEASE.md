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

For the inline paytable, compare 1.8.22 and the exact candidate at the compact and tall portrait sizes, immediately around the new compact cutoff, with enlarged text, and with a split-quad pay schedule. Check the amount and label in each row. Use the sheet opener in both layouts. Verify the normal card faces, their targets, and Draw keep their size, and use a first-fold tap through Hold, Draw, EVs, and the next Deal. Keep the exact browser results and both native runtime comparisons in the release evidence. Very short, wide, compact Quiz and Replay, and enlarged-text screens retain the full paytable sheet.

For the cabinet styling, inspect the title, EV and Why, the full five-card row, and the primary action together. The portrait layout must keep the review above the hand and the cards and action near the bottom. Check that each card face stays readable, the held state has a visible label, and the Draw and Deal labels have sufficient contrast against the control. Capture matching old and new portrait views from the exact artifacts and inspect the rendered native screen as well.

For card sizing, measure the visible face and tap slot separately on the same hand in the previous and current builds. Test a compact and a regular portrait screen, including the outside edges of the first and last cards. Verify single taps and check that each internal gap belongs to the preceding slot, up to the next face's leading edge. Check stable card and Draw positions from Hold through grading, with the EV and short Why visible above the hand. Repeat the inspection in landscape and with enlarged text.

On the exact 1.8.18 control and candidate, compare the same five-card layouts on compact and tall phones. Measure visible card faces, tap targets, and Draw. Require a modest upward move in tall portrait with the card and control sizes preserved. Inspect the bottom spacing and first fold before any automated scroll. Exercise Hold, Draw, and an immediate new Deal at the lifted coordinates. Include the viewport boundary, landscape, and text enlargement.

Hold and release a card by tap, swipe re-entry, and keyboard. Check that committed changes play two distinct cues through the app's audio output and that lifting without a state change stays silent. Turn sound off in Settings and repeat the actions. Check that muted gestures still change the correct Hold and that the preference survives reload.

For the louder Hold release, run `node tests/test_hold_gesture.cjs` against the published 1.8.21 HTML, the exact release HTML, and the HTML extracted from the signed APK. The 1.8.21 control must report `Hold needs a stronger cue with room below full-scale output`. Both current copies must pass. Check the exact source difference and keep the measured signal report if available. On a quick swipe across five cards, all five holds and cues must register with at least 5 dB of signal headroom.

Grade a known hand, immediately tap Deal, and open Last Hand from the new hand. Check the original five cards, the player's hold, the best hold, and the EV and Why against the completed grade. Dismiss with the visible control, Escape, and Android Back where available. The current cards, Hold selections, wager, and progress must remain in place. Reopen offline or reload and check the saved review and active hand. Test the dialog by keyboard and with compact and enlarged text.

For iPhone audio, verify distinct first-touch Hold, Release and Draw feedback and exactly one grade. Use real host-browser audio in Chromium and WebKit and compare the exact released and candidate HTML in the activation-policy model. Preserve mute, the selected card on gesture cancellation, and quiet cancellation with no stale feedback. Exercise the first valid touch after an interrupted context and after returning to a suspended context. Keep the exact 1.8.23 silent-Hold control, candidate results, and rendered evidence. Record iPhone hardware checks separately.

For the offline web app, open the exact candidate online, verify the installed worker controls the trainer, and confirm the offline-ready Settings status. Close the browser, cut off the test server, and cold-open the same origin from persistent storage. Check visible cards, Hold, Draw, Deal, and saved practice. Verify that failed refresh keeps the last working shell, reconnect can update it, and neither installation pages, external responses, nor practice data enter the shell cache. Check both the historical no-worker control and the exact candidate. Android stays offline from its bundled HTML and does not register the worker.

For automatic Home Screen updates, use the exact 1.8.26 app and worker as the historical control. Verify the candidate checks when returning to the app and only applies a confirmed stored update when it can restore practice safely. Exercise a held hand that is already saved, new input during the check, an in-flight touch, an active and intermediate graded Quiz, and a failed update. Verify the single automatic navigation and exact restored practice, settings, hand and grade count. Preserve the inactive Android path and the existing offline and worker-scope checks.

For Android updates, verify the exact feed against the packaged APK and the public readback. Test the signed updater through an isolated app process on API 34 and 36. Verify newer valid package identity, production signing identity, same app data after install, and the actual Android permission and install prompts. Reject malformed feeds, inappropriate redirect hosts, incomplete or altered downloads, non-newer builds, wrong package or signer, and canceled or failed installation. A prompt must wait until the current practice is saved and an update boundary is safe. Record when Android asks for an explicit confirmation.

For About and updates, compare the exact 1.8.28 Menu with the candidate in compact and tall portrait. Verify readable installed version, last check and status, a large manual check button, focus containment and restoration, and one network check across duplicate taps. Verify offline, failed, current, and update-ready responses. Keep the verified offline availability visible while a later refresh is pending. With a held hand or a Menu open, the check must report availability while reload and installation remain deferred. Verify Android manual retry after both Later and genuine system Cancel. Use Android Back to close the Menu and check that the pending prompt appears without another interaction. During play, wait for the active hand to save before showing the installer.

For older WebView, reproduce the blank cards and Draw underneath the mode tabs on the exact 1.8.24 control. Render the fixed hand in the same stock Android WebView 91 guest and in the Chromium and WebKit compatibility model. Check painted card faces, actual Hold, Draw and Deal touches, retained and newly graded practice, and the paytable and EV sheets. Compare exact unmodified modern layouts with 1.8.24 and keep their measured bounds and screenshots. For exceptionally short screens, all five cards and Draw must fit together in the playable region after scrolling.

For a deck artwork change, decode the full embedded 52-card set from the release HTML and compare it with the checked-in card generator. Verify the ranks and all four suits, including the ace treatments and red and black contrast. Capture the same five-card fixture before and after on a compact and standard phone viewport. Check that the faces fit, all card tap targets work, and the row and action stay in place through grading.

With an unfinished Quiz saved, confirm the menu offers Resume for that round. Use Resume and verify the original hand, holds, wager, and position. Return to the menu, then tap an available Quiz title. The first selection starts at the first hand with a fresh round. Exercise ordinary, paired, and Cross Trainer selections and verify that a rejected setup preserves the saved round.

Complete an ordinary six-coin Royal Caribbean STP Jacks quiz and compare each grade with the independent EV oracle. Check the exact Hold score and the EV-weighted round accuracy. Review all nine hands and verify that the largest EV loss appears first. Change the active game and reopen the review to verify its original wager and EVs. Complete a paired quiz and verify Hand A stays locked without revealing grades or a review before grading Hand B. In the same browser origin, resume a round saved by the published 1.8.19 app. Keep its score and show the available hand in the partial recap.

At 200% system text, tap Finish through the recorded touchscreen coordinates and verify that the completed score stays visible. A fresh tap must open Review hands. Scroll to Why and return with Escape or Android Back. On both Android runtimes, install the candidate over the current signed predecessor with nonempty practice and a paused held hand. Check the practice file immediately after installation, then open the held hand, finish the round, and reopen its review after an offline restart. Require the focused browser receipts and both native Quiz recap receipts in the guarded package.

For a paired review, lock Hand A and confirm there are no grades or review controls. Advance to Hand B and verify the answers stay hidden until Grade Pair. Choose a known wrong hold for A and the best hold for B, then confirm the result names both outcomes. On compact portrait, tap the fully visible Review both hands control and measure a target height of at least 44 CSS pixels. Verify the original five cards for each hand, Your hold, Best hold, both exact EVs, and Held, Extra, and Missed marks. At doubled text, check separate full-width Review and Show Hand B EVs actions and readable Extra and Missed card names.

Keep the current grade and practice through closing, cold reopening, and advancing to the next pair. Open Last hand and verify it still shows both original deals. Complete a paired quiz and reopen its archived review. For the native paired checks, install the candidate over the public 1.8.28 app with a saved graded pair on Android API 34 and 36. Compare the raw practice save at installation, cold launch, and after closing the review. Run the full Quiz recap tests on both exact HTML copies.

Exercise Deal → Hold → Draw and Deal → Draw in a single native touchscreen sequence with no pause between actions. Verify that Draw grades the current hand once. As soon as the result and Deal button are visible, begin a separate tap and confirm that the next hand appears ready to Draw. Check that a compatibility click from the Draw contact and the release of a stale contact that began before grading leave the finished hand in place. Include a short same-card and Draw-button finger drift, a canceled gesture, and simultaneous card holds.

Run the fresh Draw → Deal sequence with touch, mouse and a new keyboard press in both browsers. Pause the app clock for the focused comparison so waiting in the test cannot hide a time-based guard. The released 1.8.17 control leaves Deal visible after all six new activations. The candidate must begin an ungraded hand immediately and retain the single recorded grade. The native comparison uses real touchscreen events on API 34 and 36. Keep the exact published 1.8.17 native tap receipt as the record of the former rapid repeat-tap behavior. [Pointer Events input model](https://www.w3.org/TR/pointerevents/)

Send card down → Draw down → card up → Draw up with two simultaneous touchscreen contacts. Run the sequence in both browsers and in the exact signed Android candidate. The same hand must grade on the first Draw, use the committed hold, and increase the practice count exactly once. Signed 1.8.14 provides a passing comparison for the upgrade. Signed 1.8.8 reproduces the historical missed Draw.

Start a touch just inside a card and check its Hold indicator before lifting. Verify that an internal gap can start a swipe and that a touch starting above the row leaves the hand alone even if the finger crosses cards later. Tap the visible HELD label to release that card. Verify that a Draw press released a few pixels beyond the button can still grade once, and that a release over a card or a canceled Draw leaves the grade pending. Run these checks on the browser and the exact signed APK.

Enable Android gesture navigation on the isolated emulator. Start a real edge swipe inside the first card on the signed published predecessor and verify the existing edge protection. On the candidate, start at both screen edges beside the cards and verify the swipe changes the cards it touches while the trainer stays open. Start a matching swipe outside the row and verify Android still navigates back. Compare corresponding card bounds at the same display size. Before publishing, run the release gate below. It requires the full visible journeys and exact artifact evidence for native gestures, overlapping touches, practice retention, pinch protection, compact Quiz review, enlarged system text, keyboard preferences, and direct Quiz selection with a separate Resume path. [Android gesture navigation guidance](https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav)

## Hold interaction cases

The Hold state changes as a finger lands in a card slot. Each contact keeps its own last slot. Entering a different slot toggles that card, including when the contact returns through cards it visited earlier. A second contact can toggle a card while the first is still down. These selection rules were observed in Perfect Draw 2.10.0 from Google Play. Individual taps and keyboard actions remain available. [Perfect Draw on Google Play](https://play.google.com/store/apps/details?id=com.playsmarterloseless.perfectdrawvideopokercoach) · [W3C dragging movements](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html)

A swipe activates after horizontal motion exceeds eight CSS pixels. After activation, the horizontal coordinate chooses the slot even if the contact rises above the row. Lifting a finger only ends its contact. When the endpoint arrives only with lift-off, it leaves the existing selection in place.

| Start and actions | Expected visible and saved state |
| --- | --- |
| With no holds, press the first and fifth cards together and move both fingers inward across their neighboring cards. Try both lift orders. | The first and fifth cards hold on contact. The second and fourth cards join them during the drag. All four remain held through each lift and the center card stays unheld. |
| With only the fifth card held, swipe across the second and third cards, lift, and swipe back over both cards. | The first stroke holds both cards. The new stroke releases both and leaves the fifth card held. Draw grades that selection once. |
| Hold the first and third cards, then drag from the first card across the fourth and retrace without lifting. | The outward path leaves the second and fourth held. The return path toggles the third, second, and first again, ending with the first, third, and fourth held. |
| With no holds, press the first and fifth cards, then move inward to the second and fourth. Lift the first finger and move the other across the third to the second. | The four initial selections stay held through the first lift. The surviving contact holds the third and releases the previously selected second, ending with the first, third, fourth, and fifth held. |
| With no holds, begin two contacts on the second card. Lift the first and slide the other into the third. | The first contact holds the second card and the second contact releases it. The surviving contact holds the third. |
| Tap the first and fifth cards, then start a separate drag over the three interior cards. | All five are held, including the two selected before the drag. A reload restores that selection. |
| Start in a blank area and pinch or spread, then repeat with both contacts starting on cards while browser zoom is locked. | Blank-area input leaves the hand unchanged. Deliberate card strokes change their crossed cards. The viewport stays fixed and the hand remains ready for Draw. |
| Enable browser zoom. Complete one Hold stroke, then start another on a card and add a finger above the row for a native pinch. | The viewport scale increases and the interrupted stroke restores the earlier Hold selection. Verify this even when the browser delivers the scale change without a cancellation event. |

Preserve the exact historical reports bundled in 1.8.16 for the published 1.8.15 gesture failures and their fix. Use a fresh 1.8.16 control for the now superseded once-per-stroke behavior, and compare the new checkpoints in Chromium, WebKit, and Android API 34 and 36. Bind the reports to the exact artifacts, with a single grade for the retained selection. The gate rejects an altered outcome or missing runtime even with freshly calculated archive hashes. [Playwright testing guidance](https://playwright.dev/docs/best-practices) · [GitHub reviewing AI-generated code](https://docs.github.com/en/copilot/tutorials/review-ai-generated-code)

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
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.16/index.html -o "$evidence/hold-baseline-1.8.16.html"
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.17/index.html -o "$evidence/deal-baseline-1.8.17.html"
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.18/index.html -o "$evidence/practice-baseline-1.8.18.html"
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.19/index.html -o "$evidence/quiz-baseline-1.8.19.html"
curl -fsSL https://raw.githubusercontent.com/byukan/vp-hold-trainer-play/v1.8.20/index.html -o "$evidence/paired-baseline-1.8.20.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/hold-baseline-1.8.16.html" --browser-selection-parity-baseline --evidence "$evidence/web-selection-parity-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/deal-baseline-1.8.17.html" --rapid-deal-baseline --evidence "$evidence/web-rapid-deal-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/practice-baseline-1.8.18.html" --finish-three-baseline --evidence "$evidence/web-finish-three-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/audit_quiz_recap_browser.py \
  "$evidence/quiz-baseline-1.8.19.html" --predecessor "$evidence/quiz-baseline-1.8.19.html" \
  --profile baseline --evidence "$evidence/quiz-recap-browser-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/audit_quiz_recap_browser.py \
  "$candidate" --predecessor "$evidence/quiz-baseline-1.8.19.html" \
  --profile candidate --evidence "$evidence/quiz-recap-browser-candidate"
uv run --python 3.12 --with playwright==1.58.0 python qa/audit_paired_browser.py \
  "$evidence/paired-baseline-1.8.20.html" --profile baseline --evidence "$evidence/paired-browser-baseline"
uv run --python 3.12 --with playwright==1.58.0 python qa/audit_paired_browser.py \
  "$candidate" --profile candidate --evidence "$evidence/paired-browser-candidate"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py "$candidate" --evidence "$evidence/web-ui"
uv run --python 3.12 --with playwright==1.58.0 python qa/verify_web_pinch.py \
  --baseline "$evidence/zoomable-1.8.6.html" --candidate "$candidate" --evidence "$evidence/web-pinch"
unzip -p "$apk" assets/index.html > "$evidence/apk-index.html"
cmp "$candidate" "$evidence/apk-index.html"
uv run --python 3.12 --with playwright==1.58.0 python qa/visible_journeys.py \
  "$evidence/apk-index.html" --evidence "$evidence/packaged-ui"
uv run --python 3.12 --with playwright==1.58.0 python qa/accessibility_audit.py \
  "$candidate" --axe "$axe" --allow-tested-viewport-lock --evidence "$evidence/accessibility"
```

Each focused control is expected to exit with status 1 and save provenance. The 1.8.16 Hold and 1.8.17 Deal controls record six expected failures each. The 1.8.18 control records 14 failures covering the former layout, missing Last Hand, and identical audio cues. Continue after recording those results. The full candidate runs require zero failures. The packager invokes the Android release gate with both candidate browser reports, the current Android evidence, and the pinned historical receipts. The pinch gate pins the 1.8.6 control SHA-256 `4a31ea89a60aa4f7be7f6a9a71929bce29aa844b6ba4a47f46a8befd1cf923d4`. The signed Android 1.8.0 release and the browser commit `f5c070c` provide additional known-failing fixtures for older controls. [Packaging commands](PACKAGE.md)

The 1.8.19 Quiz recap control records eight completed Quiz journeys that reach the scorecard with no Review hands action. The focused candidate run requires all eight to pass. The supplemental Quiz recap matrix also runs on both exact HTML copies.

The 1.8.20 paired control returns status 1 with four expected failures. In each, the original pair is graded and the comparison opens with zero dealt card faces. The candidate must pass all four paired journeys in Chromium and WebKit, and the signed APK must pass the native paired proof on both Android runtimes.

The axe audit retains the raw `meta-viewport` finding in default locked views. The supported release policy requires clean zoom-enabled scans at both phone sizes in both engines, plus the actual zoom and keyboard preference checks on both exact HTML copies. Review manual findings with rendered evidence and record the coverage in the release report.

## After publishing

Compare the HTML from the public Pages URL with the tested web file. Re-run the full visible journeys on the public URL and inspect the screenshots. Verify both QR codes on the public installer page and compare the downloaded public APK with the tested signed file. Record the results for each delivery surface.
