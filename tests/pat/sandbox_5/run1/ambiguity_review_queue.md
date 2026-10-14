# A3 Identity — Run 1 — ambiguity review queue

Items A3 cannot resolve from metadata alone. Nothing here is merged.

```csv
queue_id,media_id_a,media_id_b,question,evidence_needed,priority
arq-001,xm_fix_0014a,xm_fix_0018a,"Is the embedded clip an excerpt of the interview video?","SHA-256 of both after download; duration comparison; human review of overlap",high
arq-002,xm_fix_0021a,xm_fix_0018a,"Is the short clip an excerpt of the interview video?","SHA-256 after download; duration comparison",high
arq-003,xm_fix_0014a,xm_fix_0021a,"Are the two clips the same excerpt reposted?","SHA-256 after download",medium
arq-004,xm_fix_0002a,xm_fix_0006a,"Do the two video posts carry the same underlying content?","SHA-256 after download; title/text similarity explicitly insufficient",low
```

Policy reminder attached to each item: excerpts are never collapsed into full
episodes; candidate matches are never merged on title alone. Until the evidence
above exists, all listed pairs remain distinct occurrences.
