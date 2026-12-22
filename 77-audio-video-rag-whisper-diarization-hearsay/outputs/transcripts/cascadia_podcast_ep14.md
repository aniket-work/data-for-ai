---
id: cascadia_podcast_ep14
title: Cascadia Soundworks Podcast Ep 14: Indexing Audio for RAG
source_type: podcast
media_file: cascadia_podcast_ep14.wav
duration_sec: 60.282
speakers: Devon Brooks, Maya Chen
---

# Cascadia Soundworks Podcast Ep 14: Indexing Audio for RAG

- **[00:00] Maya Chen:** Welcome back to Cascadia SoundWorks Engineering.
- **[00:03] Maya Chen:** Today we are unpacking how we turned 40 hours of internal podcasts into a searchable knowledge base.
- **[00:10] Devon Brooks:** Our biggest bottleneck at launch was transcription speed.
- **[00:14] Devon Brooks:** Original whisper on a standard CPU node took almost as long as the recording itself.
- **[00:20] Maya Chen:** Moving to faster whisper with 8 -bit integer quantization on C Translate 2 cut our CPU latency by roughly 4 times with virtually identical word error rate.
- **[00:31] Devon Brooks:** Once we paired word level timestamps with hybrid search, engineers could click a timestamp citation and jump straight to the exact sentence in the audio.
- **[00:40] Maya Chen:** And for YouTube talks that already publish clean captions, using a caption first pipeline like hearsay avoids running local inference altogether.
- **[00:49] Devon Brooks:** Exactly.
- **[00:51] Devon Brooks:** Only fall back to local whisper transcription when captions are missing or corrupted.
- **[00:57] Devon Brooks:** That keeps our nightly ingest budget tiny.
