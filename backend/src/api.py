"""HTTP handlers (API Gateway HTTP API, payload v2)."""
import json
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError

import common as c

LANGS = {"hi-IN", "en-IN", "auto"}
ALLOWED_EXT = {
    "mp4": "video/mp4",
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "webm": "video/webm",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
}


def _item(rid):
    return c.table().get_item(Key={"recipeId": rid}).get("Item")


def _view(item):
    out = {k: v for k, v in item.items() if k not in ("videoKey", "transcriptKey")}
    frames, times = item.get("frames") or {}, item.get("frameTimes") or {}
    flags = []
    for f in item.get("flags") or []:
        f = dict(f)
        if f["id"] in frames:
            f["frameUrl"] = c.presign_get(frames[f["id"]])
        if f["id"] in times:
            f["frameAt"] = times[f["id"]]
        flags.append(f)
    out["flags"] = flags
    if item.get("videoKey"):
        out["videoUrl"] = c.presign_get(item["videoKey"])
    return out


def create_recipe(event, context):
    body = c.parse_body(event)
    language = body.get("language", "hi-IN")
    if language not in LANGS:
        return c.resp(400, {"error": "Unsupported language."})
    filename = c.safe_name(body.get("filename"))
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXT:
        return c.resp(400, {"error": "Please upload MP4, M4A, MP3, WAV, WebM, OGG or FLAC. Convert .mov files to MP4 first."})
    ctype = body.get("contentType") or ALLOWED_EXT[ext]
    if not (ctype.startswith("video/") or ctype.startswith("audio/")):
        return c.resp(400, {"error": "Content type must be video/* or audio/*."})
    rid = uuid.uuid4().hex[:16]
    key = f"uploads/{rid}/{filename}"
    c.table().put_item(Item={
        "recipeId": rid, "title": (body.get("title") or "Untitled recipe")[:80], "language": language,
        "status": "CREATED", "videoKey": key, "createdAt": int(time.time()),
    })
    return c.resp(200, {"recipeId": rid, "uploadUrl": c.presign_put(key, ctype), "contentType": ctype})


def start_recipe(event, context):
    rid = event["pathParameters"]["id"]
    item = _item(rid)
    if not item:
        return c.resp(404, {"error": "Recipe not found."})
    if item["status"] != "CREATED":
        return c.resp(200, _view(item))
    try:
        c.s3().head_object(Bucket=c.BUCKET, Key=item["videoKey"])
    except ClientError:
        return c.resp(400, {"error": "The video has not finished uploading."})
    payload = {
        "recipeId": rid, "bucket": c.BUCKET, "language": item["language"], "jobName": f"dadi-{rid}",
        "mediaUri": f"s3://{c.BUCKET}/{item['videoKey']}", "transcriptKey": f"transcripts/{rid}.json",
    }
    boto3.client("stepfunctions", region_name=c.REGION).start_execution(
        stateMachineArn=os.environ["STATE_MACHINE_ARN"], name=rid, input=json.dumps(payload))
    c.table().update_item(Key={"recipeId": rid}, UpdateExpression="SET #s = :s",
                          ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": "QUEUED"})
    item["status"] = "QUEUED"
    return c.resp(200, _view(item))


def get_recipe(event, context):
    item = _item(event["pathParameters"]["id"])
    return c.resp(200, _view(item)) if item else c.resp(404, {"error": "Recipe not found."})


def list_recipes(event, context):
    items = c.table().scan(Limit=100).get("Items", [])
    items.sort(key=lambda i: i.get("createdAt", 0), reverse=True)
    slim = [{k: i.get(k) for k in ("recipeId", "title", "status", "createdAt", "language", "stats")} for i in items[:12]]
    return c.resp(200, {"recipes": slim})


def _ready_flag(event):
    rid = event["pathParameters"]["id"]
    item = _item(rid)
    if not item:
        return None, None, c.resp(404, {"error": "Recipe not found."})
    if item.get("status") != "READY":
        return None, None, c.resp(409, {"error": "Recipe is not ready yet."})
    return rid, item, None


def save_answer(event, context):
    rid, item, err = _ready_flag(event)
    if err:
        return err
    body = c.parse_body(event)
    fid, answer = str(body.get("flagId", "")), str(body.get("answer", "")).strip()[:200]
    if fid not in {f["id"] for f in item.get("flags") or []}:
        return c.resp(400, {"error": "Unknown cue."})
    if answer:
        c.table().update_item(Key={"recipeId": rid}, UpdateExpression="SET answers.#f = :a",
                              ExpressionAttributeNames={"#f": fid}, ExpressionAttributeValues={":a": answer})
    else:
        c.table().update_item(Key={"recipeId": rid}, UpdateExpression="REMOVE answers.#f",
                              ExpressionAttributeNames={"#f": fid})
    return c.resp(200, {"ok": True})


def frame_upload_url(event, context):
    rid, item, err = _ready_flag(event)
    if err:
        return err
    fid = event["pathParameters"]["flagId"]
    if fid not in {f["id"] for f in item.get("flags") or []}:
        return c.resp(400, {"error": "Unknown cue."})
    try:
        at = float(c.parse_body(event).get("frameAt", 0))
    except (TypeError, ValueError):
        at = 0.0
    key = f"frames/{rid}/{fid}-{int(time.time() * 1000)}.jpg"
    c.table().update_item(
        Key={"recipeId": rid}, UpdateExpression="SET frames.#f = :k, frameTimes.#f = :t",
        ExpressionAttributeNames={"#f": fid}, ExpressionAttributeValues={":k": key, ":t": c.to_ddb(round(at, 2))})
    return c.resp(200, {"uploadUrl": c.presign_put(key, "image/jpeg"), "key": key})
