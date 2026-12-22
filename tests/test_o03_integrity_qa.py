"""O03 regression QA: never retry uncertain mutations, and fail closed on forged readbacks."""
import unittest
from copy import deepcopy
import test_studio
from test_studio import uid, feature_payload, BUDGET
from studio import project_features


class O03IntegrityQA(unittest.TestCase):
    setUp = test_studio.StudioTest.setUp
    tearDown = test_studio.StudioTest.tearDown
    grant = test_studio.StudioTest.grant
    request = test_studio.StudioTest.request

    def test_readback_rejects_wrong_remote_owner(self):
        payload = feature_payload(self.fake.oid, self.fake.owner, self.fake.sha, -3)
        with self.assertRaises(ValueError):
            project_features(payload, self.fake.oid, self.fake.sha, uid())

    def test_readback_rejects_ambiguous_metrics(self):
        payload = feature_payload(self.fake.oid, self.fake.owner, self.fake.sha, -3)
        duplicate = deepcopy(payload["features"][0])
        duplicate["id"] = uid()
        duplicate["numeric_value"] = -9
        payload["features"].append(duplicate)
        with self.assertRaises(ValueError):
            project_features(payload, self.fake.oid, self.fake.sha, self.fake.owner)

    def test_readback_does_not_store_private_fields(self):
        payload = feature_payload(self.fake.oid, self.fake.owner, self.fake.sha, -3)
        payload["object"]["signed_url"] = "PRIVATE_SIGNED_URL"
        payload["features"][0]["payload"]["transcript"] = "PRIVATE_TRANSCRIPT"
        result = project_features(payload, self.fake.oid, self.fake.sha, self.fake.owner)
        self.assertNotIn("PRIVATE_SIGNED_URL", str(result))
        self.assertNotIn("PRIVATE_TRANSCRIPT", str(result))
        self.assertNotIn(self.fake.owner, str(result))

    def test_failed_mutation_cannot_be_retried_after_restart(self):
        self.grant(True)
        request = self.request("VOICE_MUSICALIZE")
        self.fake.fail = True
        with self.assertRaises(RuntimeError):
            self.st.run(request, self.fake, True, True,budget=BUDGET)
        from studio import Studio
        fresh = Studio(self.h, self.p)
        before = len(self.fake.calls)
        with self.assertRaises(ValueError):
            fresh.run(request, self.fake, True, True,budget=BUDGET)
        self.assertEqual(before, len(self.fake.calls))

    def test_revoked_production_never_calls_remote(self):
        self.grant(True)
        request = self.request("VOICE_MUSICALIZE")
        self.v.decide(self.rid, "production", "withdraw", "revoked synthetic consent")
        with self.assertRaises(PermissionError):
            self.st.run(request, self.fake, True, True,budget=BUDGET)
        self.assertFalse(self.fake.calls)

    def test_analyze_response_requires_exact_checksum(self):
        self.grant()
        request = self.request("ANALYZE")
        original = self.fake.call
        def forged(tool, args):
            if tool == "studio_analyze":
                self.fake.calls.append((tool, args))
                return {"result": {"ok": True, "objectId": self.fake.oid, "checksumSha256": "0" * 64}}
            return original(tool, args)
        self.fake.call = forged
        with self.assertRaises(ValueError):
            self.st.run(request, self.fake, True,budget=BUDGET)
        self.assertEqual(self.st.get(request)["state"], "RECONCILIATION_REQUIRED")
        self.assertNotIn("TECHNICAL_READBACK", [x["kind"] for x in self.st.get(request)["events"]])

    def test_budget_missing_or_exceeded_blocks_every_remote_call(self):
        self.grant(True)
        request=self.request("VOICE_MUSICALIZE")
        with self.assertRaises(PermissionError):self.st.run(request,self.fake,True,True)
        with self.assertRaises(PermissionError):self.st.run(request,self.fake,True,True,budget={**BUDGET,"estimated_minor":1})
        self.assertEqual(self.fake.calls,[])
        result=self.st.run(request,self.fake,True,True,budget=BUDGET)
        event=next(e for e in result["events"] if e["kind"]=="MUTATION_REQUESTED")
        self.assertFalse(event["data"]["budget"]["remote_cap_enforced"])

    def test_acknowledged_attempt_mismatch_and_source_change(self):
        self.grant(True)
        req=self.request("ANALYZE")
        original=self.fake.call
        def wrong_attempt(tool,args):
            if tool=="studio_analyze":
                return {"result":{"ok":True,"objectId":self.fake.oid,"checksumSha256":self.fake.sha,"idempotencyKey":"unrelated"}}
            return original(tool,args)
        self.fake.call=wrong_attempt
        with self.assertRaises(ValueError):self.st.run(req,self.fake,True,budget=BUDGET)
        self.assertEqual(self.st.get(req)["state"],"RECONCILIATION_REQUIRED")
        self.fake.call=original
        req=self.request("VOICE_MUSICALIZE")
        def changed_source(tool,args):
            result=original(tool,args)
            if tool=="studio_produce":self.fake.wrong_hash=True
            return result
        self.fake.call=changed_source
        with self.assertRaises(ValueError):self.st.run(req,self.fake,True,True,budget=BUDGET)
        self.assertEqual(self.st.get(req)["state"],"RECONCILIATION_REQUIRED")

    def test_agent_cannot_execute_and_revoked_principal_cannot_read(self):
        self.grant()
        req=self.request("OBSERVE")
        agent=self.auth.authenticate(self.auth.login("test","synthetic long password","agent"),"agent")
        from studio import Studio
        with self.assertRaises(PermissionError):Studio(self.h,agent).run(req,self.fake)
        self.auth.logout(self.p)
        with self.assertRaises(PermissionError):self.st.get(req)


if __name__ == "__main__":
    unittest.main()
