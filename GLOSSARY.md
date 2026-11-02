# Mike Benz Archive

An archive of Mike Benz's X and Rumble posts and the video attached to them, kept as transcripts, with a knowledge graph derived from those transcripts.

## Language

**Post**:
An X page or Rumble listing that carries zero or more Media items.
_Avoid_: Link, tweet

**Media item**:
One video attached to a Post. A Rumble channel entry is a Media item with no Post.
_Avoid_: Video, item, link

**Transcript**:
The single active text of a Media item's speech. Its origin is either caption (from the platform) or ASR (speech recognition), and a re-run supersedes the older one.
_Avoid_: Captions, subtitles, ASR output

**Subscriber post**:
A Post that needs the operator's login to view. The term is about access only, never priority.
_Avoid_: Paid post, premium post

**Discovered**:
Seen in a harvest. Applies to Posts and Media items alike, and is the first state of a Media item.
_Avoid_: Observed

**Same talk**:
A dedup decision joining Media items that are copies of one talk across platforms. The Knowledge graph counts a Same talk once.
_Avoid_: Duplicate, mirror

**Transcribed**:
A Media item that holds an active Transcript. This is the archive's completion count; no video file is kept.
_Avoid_: Archived, downloaded

**Chunk**:
A contiguous slice of a Transcript that is sent to a model for extraction.
_Avoid_: Window

**Entity**:
A person, organization or concept in the merged knowledge graph, resolved across Chunks and Media items.
_Avoid_: Node, mention

**Relationship**:
A typed link between two Entities, backed by evidence quotes from Chunks.
_Avoid_: Edge, link

**Knowledge graph**:
The Entities and Relationships merged across all Chunks. It is derived data and is rebuilt on every merge.
_Avoid_: Relationship map, global graph

**Provider**:
A subscription model service (Kimi or GLM) that Chunks and clusters are sent to. A Provider that refuses a piece of work on safety grounds is never asked for it again.
_Avoid_: Model, backend, worker

**Pass**:
One Provider's attempt at one topic cluster of Transcripts, ending ok, failed or refused.
_Avoid_: Run, job
