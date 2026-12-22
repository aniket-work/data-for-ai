---
id: cascadia_design_review
title: Cascadia Architecture Design Review: Diarization & Compliance
source_type: meeting
media_file: cascadia_design_review.wav
duration_sec: 58.986
speakers: Elena Ortiz, Marcus Patel, Priya Nair
---

# Cascadia Architecture Design Review: Diarization & Compliance

- **[00:00] Elena Ortiz:** Let us review the two compliance blockers before we ship speaker diurization for our customer advisory meetings.
- **[00:07] Marcus Patel:** First, check the model license.
- **[00:10] Marcus Patel:** Gated diurization weights like pionote require accepting hugging face terms and reviewing commercial usage permissions.
- **[00:18] Priya Nair:** Second,
- **[00:19] Priya Nair:** verify content rights.
- **[00:21] Priya Nair:** Every meeting needs recorded participant consent,
- **[00:24] Priya Nair:** an external podcasts or lectures need clear permission before indexing.
- **[00:30] Priya Nair:** Good cat.
- **[00:31] Elena Ortiz:** For our open source demo and offline workstations, we can run acoustic embedding clustering locally with zero gated tokens.
- **[00:39] Marcus Patel:** Agreed.
- **[00:41] Marcus Patel:** Let us also store speaker attribution alongside minute and second timestamps inside plain markdown so any retrieval engine can ingest it.
- **[00:50] Priya Nair:** That gives our legal team an auditable trail from every generated answer back to the exact speaker and second in the original recording.
