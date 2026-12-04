# Unity RA08 Fix8 investigation

Baseline: 2abbb591fa01cf4385306f0022e90c3120e6ae5c (Fix7).

Owner-reported observations: capture maxima 365556, 366831 and 374127 microseconds, not a measured average; initial plans contain no units. The currently mounted diagnostic archive was reopened and confirms Unity RA 0.8.7, an empty initial plan and the first maximum. Duplicate archive names do not establish that every uploaded session was separately inspected.

The reviewed code performs repeated global input enumeration and reflection/type discovery on the Unity main thread, outside interruptible loops. Fix7's cooperative budget is not a guarantee against a single expensive call. Investigation targets incremental discovery, cached API bindings, retained pending presentation and preparation of actual dialogue fields. No source, dialogue, font, save, credential or private path from the owner's game belongs in this repository.

The currently supplied beta resources have stripped type trees and TextAssets containing scripts/metadata. A supplied assembly list includes Fungus. A reader must not treat arbitrary binary strings or executable scripts as dialogue. Runtime integration can only prefetch explicitly recognized text fields; unseen scenes and unsupported frameworks must remain honestly reported.

This document records the investigation, not a completed fix or a performance acceptance result. No new executable is approved by this commit.
