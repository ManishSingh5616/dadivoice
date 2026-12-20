# -*- coding: utf-8 -*-
"""Step Functions task: transcribe uploaded media using the Groq Whisper API.

Writes transcripts/<recipeId>.json in the Amazon Transcribe schema expected by
analyzer.py so the downstream analysis and frontend stay unchanged.
"""
import json
import logging
import mimetypes
import os
import re
import urllib.error
import urllib.request
import uuid

import common as c

log = logging.getLogger()
log.setLevel(logging.INFO)

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MAX_BYTES = 25 * 1024 * 1024  # Groq free-tier direct upload limit (25 MB)
LANG_MAP = {"hi-IN": "hi", "en-IN": "en", "auto": None}
REV_LANG = {"hindi": "hi-IN", "english": "en-IN", "hi": "hi-IN", "en": "en-IN"}
EXT_MIME = {
    "mp4": "video/mp4",
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "webm": "video/webm",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
}
_PUNCT_TAIL = re.compile(r"^(.*?)([.,?!।॥;:]+)$")
_SENT_END = {".", "?", "!", "।", "॥"}


def _extract_s3_key(media_uri, bucket):
    prefix = f"s3://{bucket}/"
    if media_uri.startswith(prefix):
        return media_uri[len(prefix):]
    if media_uri.startswith("s3://"):
        _, _, rest = media_uri[5:].partition("/")
        return rest
    raise ValueError(f"Invalid mediaUri: {media_uri}")


def _build_multipart(fields, file_field, filename, file_bytes, content_type):
    boundary = f"----DadiVoice{uuid.uuid4().hex}"
    parts = []
    for name, value in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    safe_filename = os.path.basename(filename).replace('"', "_")
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{safe_filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _call_groq(file_path, language):
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY environment variable is not set.")
    model = os.environ.get("GROQ_MODEL", "whisper-large-v3").strip() or "whisper-large-v3"

    size = os.path.getsize(file_path)
    if size > MAX_BYTES:
        mb = size / (1024 * 1024)
        raise RuntimeError(
            f"File is {mb:.1f} MB, above the 25 MB Groq free-tier limit. Trim or compress the clip."
        )

    ext = file_path.rsplit(".", 1)[-1].lower() if "." in file_path else "mp4"
    content_type = EXT_MIME.get(ext) or mimetypes.guess_type(file_path)[0] or "application/octet-stream"

    fields = [
        ("model", model),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
        ("timestamp_granularities[]", "segment"),
    ]
    groq_lang = LANG_MAP.get(language)
    if groq_lang:
        fields.append(("language", groq_lang))

    with open(file_path, "rb") as fh:
        file_bytes = fh.read()

    body, ctype_header = _build_multipart(fields, "file", os.path.basename(file_path), file_bytes, content_type)
    req = urllib.request.Request(
        GROQ_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": ctype_header,
            "Accept": "application/json",
            "User-Agent": "DadiVoice/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=150) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Groq API HTTP {err.code}: {detail}") from err


def _emit_word(items, text, start, end, conf=1.0):
    text = (text or "").strip()
    if not text:
        return
    punct = ""
    m = _PUNCT_TAIL.match(text)
    if m and m.group(1):
        text, punct = m.group(1).strip(), m.group(2)[-1]
    elif text in _SENT_END or text in {",", ";", ":"}:
        items.append({"type": "punctuation", "alternatives": [{"content": text}]})
        return

    if text:
        items.append({
            "type": "pronunciation",
            "start_time": f"{float(start):.3f}",
            "end_time": f"{float(end):.3f}",
            "alternatives": [{"confidence": f"{conf:.4f}", "content": text}],
        })
    if punct:
        items.append({"type": "punctuation", "alternatives": [{"content": punct}]})


def _to_transcribe_schema(groq_data, requested_lang):
    items = []
    words = groq_data.get("words") or []
    segments = groq_data.get("segments") or []

    seg_ends = [
        float(s["end"])
        for s in segments
        if (s.get("text") or "").strip()[-1:] in _SENT_END and "end" in s
    ]
    seg_idx = 0

    if words:
        for i, w in enumerate(words):
            st = float(w.get("start", 0.0))
            en = float(w.get("end", st))
            _emit_word(items, w.get("word", ""), st, en, conf=1.0)
            next_st = float(words[i + 1].get("start", en)) if i + 1 < len(words) else float("inf")
            while seg_idx < len(seg_ends) and seg_ends[seg_idx] <= en + 0.1 and next_st >= seg_ends[seg_idx] - 0.05:
                last_content = (items[-1].get("alternatives") or [{}])[0].get("content") if items else ""
                if items and last_content not in _SENT_END:
                    items.append({"type": "punctuation", "alternatives": [{"content": "।"}]})
                seg_idx += 1
            while seg_idx < len(seg_ends) and next_st >= seg_ends[seg_idx] + 0.5:
                seg_idx += 1
    elif segments:
        for s in segments:
            tokens = (s.get("text") or "").split()
            if not tokens:
                continue
            st = float(s.get("start", 0.0))
            en = float(s.get("end", st + len(tokens) * 0.4))
            step = (en - st) / len(tokens)
            for idx, tok in enumerate(tokens):
                _emit_word(items, tok, st + idx * step, st + (idx + 1) * step, conf=1.0)
            if (s.get("text") or "").strip()[-1:] in _SENT_END:
                last_content = (items[-1].get("alternatives") or [{}])[0].get("content") if items else ""
                if items and last_content not in _SENT_END:
                    items.append({"type": "punctuation", "alternatives": [{"content": "।"}]})

    raw_lang = str(groq_data.get("language") or "").strip().lower()
    lang_code = REV_LANG.get(raw_lang) or (requested_lang if requested_lang in ("hi-IN", "en-IN") else "hi-IN")
    transcript_text = (groq_data.get("text") or "").strip()

    return {
        "results": {
            "language_code": lang_code,
            "transcripts": [{"transcript": transcript_text}],
            "items": items,
        }
    }


def transcribe_handler(event, context):
    rid = event["recipeId"]
    bucket = event["bucket"]
    language = event.get("language", "hi-IN")
    media_uri = event["mediaUri"]
    transcript_key = event["transcriptKey"]

    video_key = _extract_s3_key(media_uri, bucket)
    ext = video_key.rsplit(".", 1)[-1].lower() if "." in video_key else "mp4"
    tmp_path = f"/tmp/{rid}.{ext}"
    try:
        log.info("downloading s3://%s/%s", bucket, video_key)
        c.s3().download_file(bucket, video_key, tmp_path)
        groq_data = _call_groq(tmp_path, language)
        tj = _to_transcribe_schema(groq_data, language)
        c.s3().put_object(
            Bucket=bucket,
            Key=transcript_key,
            Body=json.dumps(tj, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json; charset=utf-8",
        )
        log.info(
            "transcribed %s: lang=%s items=%d chars=%d",
            rid,
            tj["results"]["language_code"],
            len(tj["results"]["items"]),
            len(tj["results"]["transcripts"][0]["transcript"]),
        )
        return {
            "recipeId": rid,
            "transcriptKey": transcript_key,
            "language": tj["results"]["language_code"],
        }
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
