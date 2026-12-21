import os, tempfile, unittest
from app import create_app


class DedupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.client = create_app(os.path.join(self.tmp, "t.db")).test_client()

    def post(self, **rec):
        return self.client.post("/records", json=rec).get_json()

    def test_unique_then_exact_duplicate(self):
        self.assertEqual(self.post(name="Asha Rao", email="asha@corp.in", phone="9876543210")["status"], "unique")
        r = self.post(name="Asha Rao", email="asha@corp.in", phone="9876543210")
        self.assertEqual((r["status"], r["reason"]), ("redundant", "exact duplicate"))

    def test_formatting_variants_are_caught(self):
        self.post(name="Ravi Kumar", email="ravi@corp.in", phone="9876500001")
        r = self.post(name="  RAVI   kumar ", email="RAVI@corp.in", phone="+91 98765-00001")
        self.assertEqual(r["status"], "redundant")

    def test_gmail_alias(self):
        self.post(name="John Doe", email="johndoe@gmail.com")
        self.assertEqual(self.post(name="J Doe", email="john.doe+news@gmail.com")["status"], "redundant")

    def test_near_duplicate_name(self):
        self.post(name="Priyanka Sharma", email="priyanka.sharma@x.in", phone="9000000001")
        r = self.post(name="Priyanka Sharmaa", email="priyanka.sharmaa@y.in", phone="9000000002")
        self.assertEqual(r["status"], "redundant")

    def test_false_positives(self):
        for rec in [dict(name="test", email="a@b.co"), dict(name="Sam", email="not-an-email"),
                    dict(name="Sam Lee", email="s@example.com"), dict(name="Sam Lee", email="s@x.io", phone="1111111111")]:
            self.assertEqual(self.post(**rec)["status"], "false_positive", rec)

    def test_bulk_and_stats(self):
        data = [dict(name="A One", email="a1@x.io"), dict(name="A One", email="a1@x.io"), dict(name="x", email="bad")]
        s = self.client.post("/records/bulk", json=data).get_json()["summary"]
        self.assertEqual(s, {"unique": 1, "redundant": 1, "false_positive": 1})
        self.assertEqual(len(self.client.get("/records").get_json()), 1)


if __name__ == "__main__":
    unittest.main()
