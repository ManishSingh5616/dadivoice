"""Step Functions task: analyse the finished Transcribe job and store the step card."""
import json
import logging
import time

import analyzer
import common as c
import llm

log = logging.getLogger()
log.setLevel(logging.INFO)


def analyze_handler(event, context):
    rid = event["recipeId"]
    obj = c.s3().get_object(Bucket=event["bucket"], Key=event["transcriptKey"])
    transcript_json = json.loads(obj["Body"].read())
    result = analyzer.analyze(transcript_json, language=event.get("language"))

    refined = llm.refine(result["steps"])
    title = None
    if refined:
        for s in result["steps"]:
            s["instruction"] = refined["instructions"].get(s["n"], s["instruction"])
        title = refined["title"] or None

    names = {"#s": "status"}
    values = {
        ":s": "READY", ":t": result["transcript"], ":st": result["steps"], ":fl": result["flags"],
        ":sf": result["safety"], ":ss": result["stats"], ":e": {}, ":dl": result["language"] or "",
        ":rl": bool(refined), ":u": int(time.time()),
    }
    expr = ("SET #s=:s, transcript=:t, steps=:st, flags=:fl, safety=:sf, stats=:ss, frames=:e, answers=:e, "
            "frameTimes=:e, detectedLanguage=:dl, refinedByLlm=:rl, updatedAt=:u")
    if title:
        expr += ", suggestedTitle=:sg"
        values[":sg"] = title
    c.table().update_item(Key={"recipeId": rid}, UpdateExpression=expr, ExpressionAttributeNames=names,
                          ExpressionAttributeValues=c.to_ddb(values))
    log.info("analysed %s: %s", rid, result["stats"])
    return {"recipeId": rid, "stats": result["stats"]}
