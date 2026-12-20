# -*- coding: utf-8 -*-
"""Smoke test of the HTTP handlers + analysis task against mocked AWS (needs: pip install moto)."""
import json, os, sys, unittest
os.environ.update(AWS_DEFAULT_REGION="us-east-1", AWS_REGION="us-east-1", AWS_ACCESS_KEY_ID="x",
                  AWS_SECRET_ACCESS_KEY="x", TABLE_NAME="recipes", BUCKET_NAME="dadi-test",
                  STATE_MACHINE_ARN="arn:aws:states:us-east-1:123456789012:stateMachine:x")
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src")); sys.path.insert(0, HERE)
try:
    import boto3
    from moto import mock_aws
except ImportError:  # pragma: no cover
    mock_aws = None


@unittest.skipUnless(mock_aws, "moto not installed")
class ApiTests(unittest.TestCase):
    def test_full_flow(self):
        with mock_aws():
            boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="dadi-test")
            boto3.resource("dynamodb", region_name="us-east-1").create_table(
                TableName="recipes", BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[{"AttributeName": "recipeId", "AttributeType": "S"}],
                KeySchema=[{"AttributeName": "recipeId", "KeyType": "HASH"}])
            import api, pipeline, common
            from sample_data import make_transcribe
            ev = lambda body=None, **p: {"body": json.dumps(body) if body is not None else None, "pathParameters": p}

            bad = api.create_recipe(ev({"filename": "clip.mov", "language": "hi-IN"}), None)
            self.assertEqual(bad["statusCode"], 400)

            r = api.create_recipe(ev({"title": "Gajar halwa", "filename": "dadi.mp4", "language": "hi-IN"}), None)
            self.assertEqual(r["statusCode"], 200)
            created = json.loads(r["body"]); rid = created["recipeId"]
            self.assertIn("X-Amz-Signature", created["uploadUrl"])

            # pretend the upload + Transcribe both happened
            common.s3().put_object(Bucket="dadi-test", Key=f"uploads/{rid}/dadi.mp4", Body=b"x")
            common.s3().put_object(Bucket="dadi-test", Key=f"transcripts/{rid}.json",
                                   Body=json.dumps(make_transcribe(), ensure_ascii=False).encode())
            out = pipeline.analyze_handler({"recipeId": rid, "bucket": "dadi-test", "language": "hi-IN",
                                            "transcriptKey": f"transcripts/{rid}.json"}, None)
            self.assertEqual(out["stats"]["flags"], 8)

            got = json.loads(api.get_recipe(ev(id=rid), None)["body"])
            self.assertEqual(got["status"], "READY"); self.assertEqual(len(got["flags"]), 8)
            self.assertIn("videoUrl", got); self.assertNotIn("videoKey", got)

            fid = got["flags"][0]["id"]
            u = json.loads(api.frame_upload_url(ev({"frameAt": 8.4}, id=rid, flagId=fid), None)["body"])
            self.assertIn("frames/", u["key"])
            self.assertEqual(api.save_answer(ev({"flagId": fid, "answer": "1 tbsp"}, id=rid), None)["statusCode"], 200)
            self.assertEqual(api.save_answer(ev({"flagId": "nope", "answer": "x"}, id=rid), None)["statusCode"], 400)

            got = json.loads(api.get_recipe(ev(id=rid), None)["body"])
            f0 = got["flags"][0]
            self.assertEqual(got["answers"][fid], "1 tbsp"); self.assertIn("frameUrl", f0); self.assertEqual(f0["frameAt"], 8.4)

            api.save_answer(ev({"flagId": fid, "answer": ""}, id=rid), None)      # clearing an answer
            self.assertNotIn(fid, json.loads(api.get_recipe(ev(id=rid), None)["body"])["answers"])
            self.assertEqual(len(json.loads(api.list_recipes({}, None)["body"])["recipes"]), 1)


if __name__ == "__main__":
    unittest.main()
