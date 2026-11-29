# Fix4.3 — fixture composition correction

Run 46292343438: 55/56 jobs passed. All eight modern family export jobs and all classic/legacy native jobs passed. The final full package job 141441781898 stopped before the genuine-OPUS R3 fixture was exported, with `RuntimeError: R1 fixture changed: Time.get_ticks_msec()+60000`. The new independent gate regression introduced another use of the same clock expression.

Parameterize the dialogue deadline at the source fixture generator: 60 seconds for deterministic acceptance, 180 seconds for genuine OPUS, and keep the independent HUD timer unchanged. Keep strict unique anchors for all other transformations. Add an early unit test that composes the actual standard, mixed, real and classic fixtures on both operating systems. Preserve the original assertions and the full package release gate.

No production adapter, model, installer, memory format, or other engine code is changed by this QA correction. The final package must still complete all mandatory tests before publication.
