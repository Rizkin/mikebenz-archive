# ffprobe verification of synthetic fixture clips

Generated locally with ffmpeg lavfi sources (no network). Verified with
`ffprobe -v error -print_format json -show_format -show_streams <file>`.
JSON below is trimmed to the fields the archive pipeline consumes.

## fixtures/media/tone_440hz_3s.mp4

```json
{
  "format": {
    "filename": "fixtures/media/tone_440hz_3s.mp4",
    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    "duration": "3.000000",
    "size": "25823",
    "bit_rate": "68861"
  },
  "streams": [
    {
      "index": 0,
      "codec_name": "aac",
      "codec_type": "audio",
      "r_frame_rate": "0/0",
      "sample_rate": "44100",
      "channels": 1,
      "duration": "3.000000"
    }
  ]
}
```

## fixtures/media/testsrc_320x180_3s.mp4

```json
{
  "format": {
    "filename": "fixtures/media/testsrc_320x180_3s.mp4",
    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    "duration": "3.000000",
    "size": "38491",
    "bit_rate": "102642"
  },
  "streams": [
    {
      "index": 0,
      "codec_name": "h264",
      "codec_type": "video",
      "width": 320,
      "height": 180,
      "pix_fmt": "yuv420p",
      "r_frame_rate": "15/1",
      "duration": "3.000000"
    },
    {
      "index": 1,
      "codec_name": "aac",
      "codec_type": "audio",
      "r_frame_rate": "0/0",
      "sample_rate": "44100",
      "channels": 1,
      "duration": "3.000000"
    }
  ]
}
```
