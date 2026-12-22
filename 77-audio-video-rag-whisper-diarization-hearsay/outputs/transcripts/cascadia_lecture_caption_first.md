---
title: Cascadia University Lecture: Forced Alignment & Word Timestamps
source: cascadia_lecture_clip.mp4
ingest_mode: caption_first_vtt
---

# Cascadia University Lecture: Forced Alignment & Word Timestamps

- **[00:00]** Prof. Lin: Standard Whisper segments span ten to thirty seconds, which is too coarse when a student wants to jump to a single formula explanation.
- **[00:08]** Prof. Lin: Forced alignment models like WhisperX use a phoneme recognition network to snap every spoken word to millisecond boundaries.
- **[00:17]** Prof. Lin: Even without external phoneme weights, faster whisper can extract cross attention word timestamps directly during beam search on CPU.
- **[00:26]** Prof. Lin: Combine those timestamps with voice activity detection, and you eliminate hallucinated phrases during long classroom silences.
