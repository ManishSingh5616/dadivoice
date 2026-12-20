# DadiVoice Recipe Agent (AWS Winter Hacks)

Upload a video of someone cooking. DadiVoice transcribes the Hindi with Amazon Transcribe, finds every cue a
microphone cannot measure ("thoda sa", "itna", "jab tak ... na ho jaye", "ek chammach"), captures the matching frame
from the video, and asks a person to pin each cue down. The result is a first-timer-safe checklist.

## How it works
1. Browser uploads the video straight to S3 (presigned URL) and calls `POST /recipes/{id}/start`.
2. A Step Functions workflow calls Transcribe (directly through the SDK integration), waits, then runs the Analyze Lambda.
3. `analyzer.py` splits the transcript into steps, detects fuzzy cues (Hindi, Hinglish, English), picks a timestamp for each.
4. The browser captures the frame at each timestamp from the video and uploads it to S3.
5. The person verifies each cue (frame + question + options). Answers are saved in DynamoDB and appear in the cooking checklist.

AWS services: S3, Transcribe, Step Functions, Lambda, API Gateway (HTTP API), DynamoDB, Amplify (hosting), SAM (deploy).
Bedrock is optional and off by default.

## Deploy (about 15 minutes)
Prerequisites: an AWS account, AWS CLI configured (`aws configure`), SAM CLI, Python 3.12 (only for tests).

```bash
sam build
sam deploy --guided        # stack name: dadivoice, region: ap-south-1 (Mumbai), accept the other defaults
```
Copy the `ApiUrl` output. Then host the `frontend/` folder:
- Amplify Console > Create new app > Deploy without Git > drag in `dadivoice-frontend.zip` (index.html must be at the root of the zip).
- Open the Amplify URL, click "Set API address" (top right), paste `ApiUrl`.

Optional hardening: redeploy with `sam deploy --parameter-overrides AllowedOrigin=https://YOUR-AMPLIFY-URL`.
Optional LLM step: `--parameter-overrides BedrockModelId=<a model ID your account has access to>`.

## Before the first real run
- Set an AWS Budget alert (for example $5). Everything here is pay-per-use and small, but set it anyway.
- Test with a short MP4 (under 2 minutes) of clear Hindi speech first.
- iPhone .mov files are not supported by Transcribe. Convert to MP4 (H.264) before uploading.

## Run the tests locally
```bash
cd backend && python -m unittest discover -s tests -v      # analyzer + API smoke test (needs: pip install moto boto3)
python tools/make_demo.py                                    # regenerates frontend/demo.json (run from the project root)
```
You can also open `frontend/index.html` through any static server and click "Sample recipe" with no AWS at all.

## Troubleshooting
- Upload fails with a CORS or 403 error: the bucket CORS comes from the template. Redeploy, and make sure the API address has no trailing path.
- Status becomes FAILED: open Step Functions > your state machine > the execution. Usually an unsupported file type or a language the region does not support. Try `us-east-1`.
- Hindi transcript is poor: record closer to the speaker, reduce kitchen noise, or choose "English (India)" for Hinglish.
- No frames appear: the browser must be able to play the video (Chrome + H.264 MP4). HEVC phone videos may not decode.
- Access denied from Transcribe to S3: add a bucket policy for the Transcribe service principal, or check the state machine role.

## Honest limits (say these in the demo, judges like it)
- Frame capture happens in the browser while the page is open (keeps the stack simple and avoids shipping ffmpeg).
- The API has no login. Throttling is on, but do not share the URL widely. Add Cognito for production.
- Amounts offered as options are approximate. Always ask the cook when you can.
- The cue detector is rule-based (Hindi, Hinglish, English). It is fast and explainable but will miss phrases not in `lexicon.py`.
