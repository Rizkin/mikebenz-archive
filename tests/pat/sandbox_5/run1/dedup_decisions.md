# A3 Identity — Run 1 — dedup decisions (fixture kit)

Identity key: (platform, platform_media_id, attachment_index) per occurrence.
Rule basis: occurrence-level provenance; platform IDs + attachment index as identity;
SHA-256 only after download (none downloaded in fixtures); candidate matches never
merged on title alone; excerpts never collapsed into full episodes.

```csv
decision_id,media_id_a,media_id_b,decision,decided_by,rationale
dd-001,xm_fix_0002a,xm_fix_0006a,distinct,a3,"Different platform_media_id on different posts; both are videos with video-related text but title/text similarity is never merge grounds; no SHA-256 available pre-download"
dd-002,xm_fix_0010a,xm_fix_0010b,distinct,a3,"Same post x_fix_0010 but attachment_index 0 vs 1; attachment index is part of identity so these are separate occurrences"
dd-003,xm_fix_0010a,xm_fix_0010c,distinct,a3,"Same post, attachment_index 0 vs 2, video vs image; distinct identity keys"
dd-004,xm_fix_0010b,xm_fix_0010c,distinct,a3,"Same post, attachment_index 1 vs 2; distinct identity keys"
dd-005,xm_fix_0014a,xm_fix_0018a,ambiguous,a3,"x_fix_0014 is an embedded clip and x_fix_0018 an interview video; clip may be an excerpt of the interview; cannot resolve without duration/SHA-256; excerpt must not be collapsed into full episode"
dd-006,xm_fix_0021a,xm_fix_0018a,ambiguous,a3,"x_fix_0021 is a short clip that may excerpt the x_fix_0018 interview; unresolved without content evidence"
dd-007,xm_fix_0014a,xm_fix_0021a,ambiguous,a3,"Two short clips on different posts; possibly the same excerpt reposted; unresolved without SHA-256"
dd-008,xm_fix_0020a,xm_fix_0018a,distinct,a3,"Different platform_media_id; x_fix_0020 is subscriber-only; no candidate-match signal beyond both being videos"
dd-009,xm_fix_0029a,xm_fix_0010c,distinct,a3,"Only two image attachments in the fixture set; different platform_media_id on different posts; distinct occurrences"
dd-010,xm_fix_0002a,xm_fix_0014a,distinct,a3,"Both have transcript segments (asr vs caption) but transcript presence is not identity; different platform_media_id; distinct"
```

Occurrence inventory: 10 media occurrences across 8 posts (x_fix_0002, 0006, 0010 x3,
0014, 0018, 0020, 0021, 0029). No identity-key collisions in the fixture set.
Transcript segments attach to occurrences via media_id; origin (asr vs caption)
preserved as-is. The ASR-error name "Mike Bends" in xm_fix_0002a seq 1/4 is an A6
correction-overlay matter, not an identity merge signal.
