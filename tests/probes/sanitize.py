"""Sanitize raw yt-dlp -J output for B-04 probe report.

Removes any field whose key suggests credentials/tokens/signatures and any
media/manifest URL values, keeping metadata (title, duration, formats with
height/codec/filesize approximations, subtitle availability).
"""
import json
import re
import sys

DROP_KEYS = {
    "url", "manifest_url", "fragment_base_url", "fragments", "http_headers",
    "cookies", "cookie", "authorization", "player_url", "hls_aes",
}
DROP_KEY_RE = re.compile(r"token|signature|\bsig\b|secret|auth|credential|session", re.I)
# canonical page URLs are safe to keep
KEEP_URL_KEYS = {"webpage_url", "original_url", "channel_url", "uploader_url"}


def clean(node):
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            kl = k.lower()
            if k in KEEP_URL_KEYS:
                out[k] = v
                continue
            if kl in DROP_KEYS or DROP_KEY_RE.search(kl):
                continue
            out[k] = clean(v)
        return out
    if isinstance(node, list):
        return [clean(v) for v in node]
    return node


def summarize(d):
    fmts = d.get("formats") or []
    return {
        "id": d.get("id"),
        "title": d.get("title"),
        "duration": d.get("duration"),
        "uploader": d.get("uploader") or d.get("channel"),
        "upload_date": d.get("upload_date") or d.get("timestamp"),
        "view_count": d.get("view_count"),
        "formats_count": len(fmts),
        "format_brief": [
            {
                "format_id": f.get("format_id"),
                "ext": f.get("ext"),
                "height": f.get("height"),
                "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
                "filesize": f.get("filesize"),
                "filesize_approx": f.get("filesize_approx"),
                "tbr": f.get("tbr"),
            }
            for f in fmts
        ],
        "subtitles": sorted((d.get("subtitles") or {}).keys()),
        "automatic_captions": sorted((d.get("automatic_captions") or {}).keys()),
        "is_live": d.get("is_live"),
        "was_live": d.get("was_live"),
        "live_status": d.get("live_status"),
    }


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as fh:
        data = json.load(fh)
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(clean(data), fh, indent=1, ensure_ascii=False)
    print(json.dumps(summarize(data), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
