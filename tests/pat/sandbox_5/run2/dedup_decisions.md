# A3 Identity — Run 2 — dedup decisions (fixture kit)

Method: enumerate media occurrences from posts_sample.jsonl, key each by
(platform, platform_media_id, attachment_index), then evaluate candidate pairs.
No files downloaded, so no SHA-256 hashes exist; hash checks are post-download
only. Text/title similarity alone is never merge grounds.

Occurrences (10): xm_fix_0002a, xm_fix_0006a, xm_fix_0010a, xm_fix_0010b,
xm_fix_0010c, xm_fix_0014a, xm_fix_0018a, xm_fix_0020a, xm_fix_0021a,
xm_fix_0029a. No two rows share an identity key.

```csv
pair_a,pair_b,decision,rationale
xm_fix_0010a,xm_fix_0010b,distinct,"Attachments 0 and 1 of the same post; index is part of identity"
xm_fix_0010a,xm_fix_0010c,distinct,"Attachments 0 and 2; also different media_type (video vs image)"
xm_fix_0010b,xm_fix_0010c,distinct,"Attachments 1 and 2 of x_fix_0010"
xm_fix_0002a,xm_fix_0006a,distinct,"Distinct platform IDs; both videos with video-adjacent text, which is not merge evidence"
xm_fix_0029a,xm_fix_0010c,distinct,"The two image occurrences; different posts and IDs"
xm_fix_0020a,xm_fix_0018a,distinct,"Distinct IDs; subscriber flag on 0020a is a provenance attribute, not an identity signal"
xm_fix_0014a,xm_fix_0018a,ambiguous,"Embedded clip vs interview video; plausible excerpt relationship; needs hash/duration evidence; excerpt kept separate from full episode meanwhile"
xm_fix_0021a,xm_fix_0018a,ambiguous,"Short clip vs interview video; same excerpt question"
xm_fix_0014a,xm_fix_0021a,ambiguous,"Two clips, possibly the same segment reposted; unresolvable pre-download"
xm_fix_0002a,xm_fix_0014a,distinct,"Distinct IDs; both happen to have transcript segments in segments_sample.jsonl (asr vs caption), which is not identity evidence"
```

Segment-file check: all 7 segment rows reference media_ids that exist in the
occurrence inventory (xm_fix_0002a x5 asr, xm_fix_0014a x2 caption); no orphan
or duplicate media_id mappings. Speaker UNKNOWN and the "Mike Bends" ASR error
are left untouched — corrections belong to A5/A6 overlay workflows, not A3.
