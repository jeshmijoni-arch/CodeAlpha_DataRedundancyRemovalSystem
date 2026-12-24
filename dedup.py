"""Core engine: validate, classify and store records without redundancy."""
import hashlib
import json
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

from database import Database

EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")
JUNK_NAMES = {"test", "asdf", "qwerty", "xxx", "unknown", "na", "n/a", "none", "null", "abc"}
JUNK_DOMAINS = {"example.com", "test.com", "mailinator.com", "tempmail.com", "fake.com"}
FUZZY_THRESHOLD = 0.90

def normalize(rec: dict) -> dict:
    name = re.sub(r"\s+", " ", str(rec.get("name", "")).strip().lower())
    email = str(rec.get("email", "")).strip().lower()
    phone = re.sub(r"\D", "", str(rec.get("phone", "") or ""))
    if len(phone) > 10:
        phone = phone[-10:]  # drop country code
    if EMAIL_RE.match(email) and email.endswith(("@gmail.com", "@googlemail.com")):
        local, _ = email.split("@")
        email = local.split("+")[0].replace(".", "") + "@gmail.com"
    return {"name": name, "email": email, "phone": phone}


def validate(n: dict) -> list:
    """Return a list of reasons why the record is a false positive (empty = valid)."""
    problems = []
    if len(n["name"]) < 2 or n["name"] in JUNK_NAMES or not re.search(r"[a-z]", n["name"]):
        problems.append("invalid or placeholder name")
    if not EMAIL_RE.match(n["email"]):
        problems.append("malformed email")
    elif n["email"].split("@")[1] in JUNK_DOMAINS:
        problems.append("disposable/test email domain")
    if n["phone"] and len(n["phone"]) != 10:
        problems.append("phone must have 10 digits")
    if n["phone"] and len(set(n["phone"])) == 1:
        problems.append("phone is a repeated-digit placeholder")
    return problems


def fingerprint(n: dict) -> str:
    return hashlib.sha256(f"{n['name']}|{n['email']}|{n['phone']}".encode()).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RedundancyFilter:
    def __init__(self, db_path="records.db"):
        self.db = Database(db_path)

    def _reject(self, s, rec, status, reason, matched_id=None):
        s.insert("INSERT INTO rejected(payload,status,reason,matched_id,created_at) VALUES(?,?,?,?,?)",
                 (json.dumps(rec, default=str), status, reason, matched_id, _now()))
        return {"status": status, "reason": reason, "matched_id": matched_id}

    def submit(self, rec: dict) -> dict:
        """Classify one record as unique / redundant / false_positive and store only unique ones."""
        n = normalize(rec)
        with self.db.session() as s:
            problems = validate(n)
            if problems:
                return self._reject(s, rec, "false_positive", "; ".join(problems))

            fp = fingerprint(n)
            row = s.run("SELECT id FROM records WHERE fingerprint=?", (fp,))
            if row:
                return self._reject(s, rec, "redundant", "exact duplicate", row[0]["id"])
            row = s.run("SELECT id FROM records WHERE email_norm=?", (n["email"],))
            if row:
                return self._reject(s, rec, "redundant", "email already exists", row[0]["id"])
            if n["phone"]:
                row = s.run("SELECT id FROM records WHERE phone_norm=?", (n["phone"],))
                if row:
                    return self._reject(s, rec, "redundant", "phone already exists", row[0]["id"])

            # near-duplicate: very similar name + similar email local part
            local = n["email"].split("@")[0]
            for cand in s.run("SELECT id,name_norm,email_norm FROM records WHERE substr(name_norm,1,1)=?",
                              (n["name"][0],)):
                name_sim = SequenceMatcher(None, n["name"], cand["name_norm"]).ratio()
                mail_sim = SequenceMatcher(None, local, cand["email_norm"].split("@")[0]).ratio()
                if name_sim >= FUZZY_THRESHOLD and mail_sim >= 0.8:
                    return self._reject(s, rec, "redundant",
                                        f"near-duplicate (name {name_sim:.2f}, email {mail_sim:.2f})", cand["id"])

            try:  # UNIQUE constraints are the final safety net against race conditions
                new_id = s.insert(
                    "INSERT INTO records(name,email,phone,name_norm,email_norm,phone_norm,fingerprint,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (rec["name"].strip(), rec["email"].strip(), rec.get("phone"), n["name"], n["email"],
                     n["phone"] or None, fp, _now()))
            except self.db.IntegrityError:
                s.rollback()  # PostgreSQL aborts the transaction after an error
                return self._reject(s, rec, "redundant", "blocked by database unique constraint")
            return {"status": "unique", "reason": "verified and stored", "record_id": new_id}

    def all_records(self):
        with self.db.session() as s:
            return s.run("SELECT id,name,email,phone,created_at FROM records ORDER BY id")

    def rejected(self):
        with self.db.session() as s:
            return s.run("SELECT * FROM rejected ORDER BY id DESC")

    def stats(self):
        with self.db.session() as s:
            out = {"database": self.db.kind,
                   "stored_unique": s.run("SELECT COUNT(*) AS n FROM records")[0]["n"]}
            for r in s.run("SELECT status, COUNT(*) AS n FROM rejected GROUP BY status"):
                out[r["status"]] = r["n"]
            out.setdefault("redundant", 0)
            out.setdefault("false_positive", 0)
            return out
