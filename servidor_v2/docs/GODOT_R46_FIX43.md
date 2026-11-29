# Fix4.3 — independent startup preparation and F10 diagnostics

Run 46290874735: 47 successful jobs, eight modern Windows native failures and final delivery skipped. Each modern log failed the existing F10 collapse assertion. Fix4.2's active-gate branch set row 1 visible irrespective of F10 and returned before updating other diagnostics.

Fix the production adapters, not the assertion: show the countdown on the compact caption, render diagnostics normally, and make all four diagnostic rows depend only on F10. Keep the skip button independent, no focus stealing, and refresh immediately on F9 or button activation. Continue to release on readiness, timeout or failure without stopping the preparation worker. Keep the exact Fix4.2 bridge hashes for recovery. Legacy 1.x/2.x already renders diagnostics independently and is unchanged.

Extend the existing native fixtures after their original input/layout tests: force an incomplete progress state with the real installed adapter, exercise F10 expansion and collapse during a pause, F9, the native skip-button signal, initial readiness before full inventory, timeout, fail-open and preservation of an unrelated game pause. Do not change inference counts, model or memory expectations, original executable/PCK guards or the release gate. All 19 families remain in the same mandatory workflow.
