import base64
import decimal
import json
import os
import re

import boto3
from botocore.config import Config

REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"
TABLE_NAME = os.environ.get("TABLE_NAME", "")
BUCKET = os.environ.get("BUCKET_NAME", "")

_s3 = None
_table = None


def s3():
    """Regional endpoint + SigV4 so presigned URLs work from the browser (no redirect, no CORS surprise)."""
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=REGION, endpoint_url=f"https://s3.{REGION}.amazonaws.com",
                           config=Config(signature_version="s3v4"))
    return _s3


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE_NAME)
    return _table


def to_ddb(obj):
    return json.loads(json.dumps(obj), parse_float=decimal.Decimal)


def _dec(o):
    if isinstance(o, decimal.Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(f"not serialisable: {type(o)}")


def resp(status, data):
    return {"statusCode": status, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(data, default=_dec, ensure_ascii=False)}


def parse_body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(name):
    return (_SAFE.sub("_", name or "video.mp4")[-80:]) or "video.mp4"


def presign_get(key, seconds=3600):
    return s3().generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=seconds)


def presign_put(key, content_type, seconds=900):
    return s3().generate_presigned_url(
        "put_object", Params={"Bucket": BUCKET, "Key": key, "ContentType": content_type}, ExpiresIn=seconds)
