import os
import tempfile
import unittest
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from app import app

brief = {"text": "Please fix mobile checkout."}
call = {"type":"function_call","name":"draft_ticket",
        "arguments":'{"team":"Engineering","summary":"Fix checkout","question":"Which device?"}'}


def model(*calls):
    return httpx.Response(200, json={"status":"completed","output":list(calls)})


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, dict(DB_PATH=tmp.name+"/test.db", APP_TOKEN="a"*32,
                         OPENAI_API_KEY="fake", SLACK_WEBHOOK_URL="https://example.invalid"))
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app, headers={"Authorization":"Bearer "+"a"*32})
        # Patch only the outbound helper, leaving TestClient intact.
        mock = patch("app.httpx.post")
        self.post = mock.start()
        self.addCleanup(mock.stop)
        self.post.return_value = model(call)

    def create(self, query=""):
        return self.api.post("/draft"+query, json=brief)

    def test_auth(self):
        self.assertEqual(TestClient(app).post("/draft",json=brief).status_code,401)
        self.post.assert_not_called()

    def test_invalid(self):
        for result in [model(), model(call,call), model(dict(call,name="publish")),
                       model(dict(call,arguments="{}")),model(dict(call,arguments="bad"))]:
            self.post.return_value = result
            self.assertEqual(self.create().status_code,502)
        self.assertEqual(self.api.get("/pending").json(),[])

    def test_approval(self):
        uid = self.create().json()["id"]
        self.assertEqual(self.post.call_count,1)
        self.post.return_value = httpx.Response(200,request=httpx.Request("POST","https://example.invalid"))
        path = f"/ticket/{uid}/approve"
        self.assertIn("posted",self.api.post(path).json()["status"])
        self.assertEqual(self.api.post(path).status_code,409)
        self.assertEqual(self.post.call_count,2)
        self.assertFalse(self.api.get("/pending").json())

    def test_reject(self):
        uid = self.create().json()["id"]
        self.api.post(f"/ticket/{uid}/reject")
        self.assertEqual(self.post.call_count,1)

    def test_sample(self):
        uid = self.create("?sample=true").json()["id"]
        self.api.post(f"/ticket/{uid}/approve")
        self.post.assert_not_called()

    @patch("app.time.sleep")
    def test_retry(self, sleep):
        self.post.side_effect = [httpx.Response(429),httpx.ReadTimeout("timeout"),model(call)]
        self.assertEqual(self.create().status_code,200)
        self.assertEqual(sleep.call_count,2)

    @patch("app.time.sleep")
    def test_limit(self, sleep):
        self.post.return_value = httpx.Response(503)
        self.assertEqual(self.create().status_code,503)
        self.assertEqual(self.post.call_count,3)

    def test_delivery_error(self):
        uid = self.create().json()["id"]
        self.post.side_effect = httpx.ReadTimeout("timeout")
        self.assertIn("uncertain",self.api.post(f"/ticket/{uid}/approve").json()["status"])
        self.assertEqual(self.post.call_count,2)

    def test_metrics(self):
        self.create("?sample=true")
        for decision in ("reject", "approve"):
            uid = self.create().json()["id"]
            self.post.return_value = httpx.Response(200,request=httpx.Request("POST","https://example.invalid"))
            self.api.post(f"/ticket/{uid}/{decision}")
            self.post.return_value = model(call)
        self.create()
        self.assertEqual(self.api.get("/metrics").json(), {"pending":1,"approve":1,"reject":1})

    def test_missing_key(self):
        del os.environ["OPENAI_API_KEY"]
        self.assertEqual(self.create().status_code,503)
        self.post.assert_not_called()

    def test_invalid_team_or_extra_action(self):
        import json
        for change in ({"team":"CEO"}, {"approve":True}):
            args = json.loads(call["arguments"]) | change
            self.post.return_value = model(dict(call, arguments=json.dumps(args)))
            self.assertEqual(self.create().status_code,502)
        self.assertEqual(self.api.get("/pending").json(), [])

    def test_no_retry_on_invalid_key(self):
        self.post.return_value = httpx.Response(401)
        self.assertEqual(self.create().status_code,502)
        self.assertEqual(self.post.call_count,1)
