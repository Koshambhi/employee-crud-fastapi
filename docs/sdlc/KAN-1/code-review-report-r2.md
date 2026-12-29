# KAN-1 Code review report, second pass (r2)

Scope: `git diff 9723c2f..HEAD` (commits b723430, e9bdb21): `frontend/script.js`, `index.html`, `style.css`, `accessibility.test.js`. First report (`code-review-report.md`) untouched. `app.py` not changed.

## Test run (real output)
`node frontend/accessibility.test.js` (Node v22.15.0) printed 45 `ok - ...` lines and `All 45 checks passed.`, exit 0.

## Summary
All eight items from the first report (M1-M4, L1-L5, L7) are closed in code. No High findings. The new tests do run the real `script.js` in a fake DOM and are dependency-free and deterministic. They are not tight, though. I applied nine mutations to a copy of the code in the scratchpad. Four survived, and one of those turns the suite into a silent false pass (exit code 0 with no "All N checks passed" line).

Counts: High 0, Medium 2, Low 6.

## 1. Status of first-report findings
| Item | Status | Evidence |
|---|---|---|
| M1 live region display:none, sync clear | CLOSED | `style.css:149-156` `.feedback:empty` is `display:block; height:0; overflow:hidden` and still rendered. `.feedback:empty` (0,2,0) outranks `.feedback` (0,1,0), so margin and padding are zeroed when empty. `script.js:126-134` updates the target in place and clears only the other region. Test `accessibility.test.js:89-93`. Not confirmed with a screen reader. |
| M2 focus loss after failed edit/delete, heading focus | CLOSED | Heading focus removed. `focusRowButton` (`script.js:221-226`) is used on delete failure (`:331`), delete success (`:338`) and edit-load failure (`:305`). The row index is taken before the refresh (`:302`, `:324`). `showFeedback` runs after the focus move (`:338-339`). Tests `:315-344` check object identity of `activeElement`. |
| M3 double submit | CLOSED | `busy` guard (`script.js:229-236`). It is checked at `:254`, `:296`, `:322`. `setBusy(true)` runs synchronously before the first `await` (`:272`). `try/finally` at `:273-292`, `:298-318`, `:326-342` always clears it. Test `:262-275`. Uses `disabled` rather than the suggested `aria-disabled`, so focus restore is needed (see N2). |
| M4 test false assurance | CLOSED | `escapeHtml` removed (`:113`). `showFeedback` is asserted per path (`:100-109`) and by behaviour. innerHTML is restricted to `""` (`:110-114`), and the fake setter also asserts it at `:155`. `role="alert"` is asserted (`:84-88`). Edit and Cancel state is covered (`:276-299`). `submitForm` and `validateForm` are executed. Residual gaps are in section 2. |
| L1 role=alert | CLOSED | `index.html:77` has `role="alert"`; test `:86`. |
| L2 refresh failure swallowed | CLOSED | `loadEmployees({quiet})` returns a boolean (`script.js:187-194`). `REFRESH_FAILED` is appended at `:288`, `:306`, `:332`, `:339`. Test `:345-350` covers the delete path only. Mutation confirmed it fails when removed. |
| L3 non-JSON 2xx on edit | CLOSED | `script.js:300` checks `!result.data`. Test `:351-357`. Residual: see N6. |
| L4 out-of-order refresh | CLOSED in code, untested | `loadSeq` (`script.js:184-190`). Removing the guard still passes all 45 tests. Side effects in N5. |
| L5 422 message | CLOSED | `describe422` (`script.js:136-142`), used at `:154-158`. Test `:358-365`. Injection check in section 3. |
| L7 leftover globals | CLOSED | Only `module.exports = { validateValues }` remains (`script.js:68-70`). No `window.*` exports and no `escapeHtml`. |

## 2. Soundness of `accessibility.test.js`
Good points:
- It runs the real `script.js` through `vm.runInNewContext` (`:206`). The `typeof module` check is false in the vm context, so only the DOM branch runs. The same file is loaded under Node for `validateValues` (`:11`).
- It uses no dependencies (only `fs`, `path`, `assert`, `vm`). Fetch is a pure in-memory async function and there are no real timers or network calls. `tick()` is 8 `setTimeout(0)` yields over microtask-only chains, so it is deterministic.
- Assertions use object identity for `activeElement` and compare exact strings. The focus-then-announce order is checked through a shared `log`.
- Mutations that were caught: removing `preventDefault` (static check at `:72-76`), a PUT/POST body that ignores the form (`:247`), and removing the `REFRESH_FAILED` suffix (L2 test).

**T1 (Medium). A broken in-flight guard makes the suite exit 0 without finishing** (`accessibility.test.js:262-275`, `:367-382`).
Mutation: delete `if (busy) return;` from `script.js`. In the M3 test, the second `await fire("submit")` posts to the gated fake fetch and never resolves, because the gate is only released after that await. The event loop drains, the async IIFE never settles, and Node exits 0. I verified this: the output ends at `ok - AC3: failed add shows error feedback...`, `exit=0`, and there is no "All N checks passed" line. A CI or pipeline step that checks only the exit code reports a pass for the exact regression M3 was meant to guard against.
Fix: add a timeout and an incomplete-run check.
```js
const withTimeout = (p, ms, name) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error(`timeout: ${name}`)), ms))]);
// in the runner: await withTimeout(t.fn(), 2000, t.name);
let finished = false; // set to true after the final console.log
process.on("exit", (c) => { if (c === 0 && !finished) { console.error("Test run did not complete"); process.exitCode = 1; } });
```
In the M3 test, do not await the second submit before `release()`. Start it, `release()`, then await both, and assert one POST.

**T2 (Medium). Mutations that survive (behaviour with no test).** Each of these still prints `All 45 checks passed.`:
| Mutation | Where | Impact |
|---|---|---|
| Remove `if (seq !== loadSeq) return true;` | `script.js:190` | Stale-response guard (L4) is untested. |
| Remove the `submitBtn.focus()` restore in `finally` | `script.js:291` | No test checks focus after a submit. Keyboard users lose their place after a disabled-button cycle. |
| Remove the blur validation or the input re-validation | `script.js:352-357` | Inline-validation behaviour is untested (the listeners are registered but never fired). |
| Add `visibility: hidden` to `.feedback:empty` | `style.css:155` | This removes the region from the accessibility tree (the M1 failure) and the regex only forbids `display:none`. |
Fix:
```js
// css check: also forbid visibility:hidden and display:none on .feedback rules
assert.ok(!/display\s*:\s*none|visibility\s*:\s*hidden/.test(m[2]));
// behaviour: blur an invalid field, then input a valid value
atest("blur validates, input clears the error", async () => {
  const e = makeEnv([]); await tick(); e.fill({ age: "5" });
  await e.$("age").fire("blur"); assert.strictEqual(e.$("age").getAttribute("aria-invalid"), "true");
  e.fill({ age: "30" }); await e.$("age").fire("input");
  assert.strictEqual(e.$("age").getAttribute("aria-invalid"), null);
});
// focus restore: in the M3 test, set doc.activeElement = submit-btn before submit, assert it after
// stale guard: gate two GET /employees calls, resolve them in reverse order, assert the newer data is rendered
```

**T3 (Low). Fake DOM limits.**
- `disabled` is not modelled. Listeners still fire on a disabled button, so the test proves only the JS `busy` flag, not the real browser behaviour of a disabled focused button.
- `validity.badInput` is always false, so the DOM path for "Enter a valid number" is never executed (unit-tested only).
- The fake event's `preventDefault` is a no-op and is not recorded. `preventDefault` is covered only by a regex over a slice, which would also match a comment.
- `focus()` ignores hidden or disabled targets.
- The fake DELETE returns 200 for a missing id, unlike the real 404.
- The static regex checks at `:100-109` are brittle (they pin exact template strings) and duplicate the behavioural tests. Consider dropping the string-pinning ones.
Fix for preventDefault: `fire(t){ const ev={defaultPrevented:false, preventDefault(){this.defaultPrevented=true;}}; ... }` and assert it in the invalid-submit test.

**T4 (Low). Weak assertions.** The PUT test (`:300-308`) does not assert the body (for example `position: "Lead"`). The L3 test asserts `cancel-btn.hidden === true`, which is already true at start (vacuous, the message assertion before it carries the test). The L2 test covers only the delete path, not add or update. The innerHTML regex at `:111` misses `outerHTML` and `insertAdjacentHTML` (the fake El has neither, so a use would throw and fail anyway).

## 3. New-bug check on the fixes
Checked and fine:
- In-flight guard on error paths: every exit goes through `finally` (`script.js:289`, `:316`, `:340`). `request` cannot throw (fetch and `res.json` are wrapped). A throw in `loadEmployees` or `resetForm` still resets `busy`, `disabled` and `aria-busy`. The early `return` inside `try` also runs `finally`. The `confirm` cancel path returns before `setBusy`. No stuck state found.
- Validation failure in `submitForm` returns before `setBusy` (`:255`), so the button is never disabled with no way back.
- 422 injection: the server text (`d.loc`, `d.msg`) is only placed in a template string and assigned via `textContent` (`script.js:133`). The only `innerHTML` assignment is `""` (`:196`). A null element in `detail` throws inside the `try` (`:156`) and falls back to the generic message. At most 3 items are shown. No injection path found. Note that the fake `textContent` cannot show markup parsing, so the guarantee rests on the code reading plus the `innerHTML` setter assertion.
- `aria-busy` and `disabled` are both cleaned up in `setBusy(false)` (`:233-235`). The test confirms this at `:273-274`.

New findings:

**N1 (Low). Delete success with a failed refresh focuses the deleted row** (`script.js:336-339`). When `ok` is false the table is unchanged, `focusRowButton(idx)` lands on the deleted row's Delete button, and activating it gives a 404. The message does say the list could not be refreshed, so this is mitigated. Fix: `if (ok) focusRowButton(idx, "delete-btn"); else byId("feedback").focus?.()` or leave focus on the current button.

**N2 (Low). `disabled` on the focused submit button** (`script.js:233`, `:291`). Disabling the focused button can drop focus or leave the screen reader on a dimmed button (browser-dependent). The `finally` restore only runs when `hadFocus` or focus is on `body`. With Enter pressed in an input, focus stays on the input, which is fine. Using `aria-disabled="true"` (as suggested in the first report) avoids all of this. `aria-busy` on a button has little screen-reader effect. Not verified in a browser.

**N3 (Low). Focus is moved to the submit button when `activeElement` is `body`** (`script.js:291`). After a mouse click on a row's Edit, then a submit that fails, focus can be pulled to the submit button. This is arguably desired. Note it as a behaviour choice.

**N4 (Low). Silent ignore while busy** (`script.js:296`, `:322`). Clicking Edit or Delete during an in-flight request does nothing and says nothing. Fix: show a short "Please wait" in `#feedback`, or set `aria-disabled` on the row buttons.

**N5 (Low). Stale `loadEmployees` returns `true`** (`script.js:190`). The older call reports success without rendering. If the newer refresh then fails, the table stays old but the older caller reported `ok`. Callers also compute focus from the old table (`:336-338`), and a later render can drop the focused button. Fix: return `null` for superseded calls and have callers skip focus restore and the REFRESH_FAILED text in that case, or await a shared in-flight promise.

**N6 (Low). Partial edit response** (`script.js:309-313`). `byId(f).value = emp[f]` writes the string "undefined" if the field is missing, and non-object data (array, string) passes the `!result.data` check. Fix: `if (!result.data || typeof result.data !== "object" || result.data.id == null)`, and use `emp[f] ?? ""`.

## Not verified
- No browser run. I did not check real focus behaviour of a disabled focused button, tab order, Enter/Space, the `confirm()` dialog, or the visual look of the zero-height regions.
- No screen reader (NVDA, JAWS, VoiceOver). I did not confirm that live-region announcements now fire (M1), that role=alert plus aria-live=assertive does not double-announce, or that an identical repeated success message is announced.
- No axe or Lighthouse run and no contrast measurement.
- The fake DOM is an approximation. It was not compared against jsdom or a real browser.
- The server was not started. API error paths were exercised only through the fake fetch.
- Mutation testing was done by hand on a scratchpad copy (nine mutations), not with a tool. The repository files were not changed.
