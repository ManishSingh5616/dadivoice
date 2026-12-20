"""Optional: let a Bedrock model rewrite each step as a clear English instruction.

Off by default. Set the BedrockModelId parameter at deploy time to turn it on
(use a model your account already has access to). Any failure falls back to the
plain transcript, so the app always works without it. The model never touches
the cue flags or the verified amounts.
"""
import json
import logging
import os

import boto3

log = logging.getLogger()
PROMPT = (
    "You get steps auto-extracted from a Hindi/Hinglish home-cooking video. Rewrite each step as one short, "
    "clear English instruction for a first-time cook. Rules: keep the order; do NOT invent amounts, times or "
    "ingredients; if the cook was vague (for example 'thoda sa', 'itna', 'jab tak ...'), keep that wording in "
    "quotes. Also give a short dish title if you can tell what is being cooked, else an empty string. "
    'Reply with JSON only: {"title": "...", "steps": [{"n": 1, "instruction": "..."}]}.\n\nSTEPS:\n'
)


def refine(steps):
    model = os.environ.get("BEDROCK_MODEL_ID", "").strip()
    if not model or not steps:
        return None
    try:
        client = boto3.client("bedrock-runtime")
        slim = [{"n": s["n"], "text": s["text"], "ingredients": s["ingredients"], "quantities": s["quantities"]}
                for s in steps]
        out = client.converse(
            modelId=model,
            messages=[{"role": "user", "content": [{"text": PROMPT + json.dumps(slim, ensure_ascii=False)}]}],
            inferenceConfig={"maxTokens": 2500, "temperature": 0.2},
        )
        text = out["output"]["message"]["content"][0]["text"]
        data = json.loads(text[text.index("{"): text.rindex("}") + 1])
        mapping = {int(x["n"]): str(x["instruction"]).strip() for x in data.get("steps", []) if x.get("instruction")}
        if not mapping:
            return None
        return {"title": str(data.get("title") or "").strip(), "instructions": mapping}
    except Exception:  # noqa: BLE001 - optional feature must never break the pipeline
        log.exception("Bedrock refinement failed; continuing without it")
        return None
