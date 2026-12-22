"""O03 regression QA: never retry uncertain mutations, and fail closed on forged readbacks."""
import unittest
from copy import deepcopy
from test_studio import StudioTest, uid, feature_payload, object_payload
from studio import project_features, verify_object


class O03IntegrityQA(StudioTest):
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
            self.st.run(request, self.fake, True, True)
        from studio import Studio
        fresh = Studio(self.h, self.p)
        before = len(self.fake.calls)
        with self.assertRaises(ValueError):
            fresh.run(request, self.fake, True, True)
        self.assertEqual(before, len(self.fake.calls))

    def test_revoked_production_never_calls_remote(self):
        self.grant(True)
        request = self.request("VOICE_MUSICALIZE")
        self.v.decide(self.rid, "production", "withdraw", "revoked synthetic consent")
        with self.assertRaises(PermissionError):
            self.st.run(request, self.fake, True, True)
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
            self.st.run(request, self.fake, True)
        self.assertEqual(self.st.get(request)["state"], "RECONCILIATION_REQUIRED")
        self.assertNotIn("TECHNICAL_READBACK", [x["kind"] for x in self.st.get(request)["events"]])


if __name__ == "__main__":
    unittest.main()
