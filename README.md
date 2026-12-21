# CodeAlpha_DataRedundancyRemovalSystem

Cloud-ready system that classifies incoming data as **unique**, **redundant** or **false positive**, and
appends only verified, unique entries to the database.

## How it works
1. **Normalize** – trim/lowercase names, strip phone formatting and country code, collapse Gmail aliases (`j.doe+x@gmail.com` → `jdoe@gmail.com`).
2. **Validate (false-positive detection)** – placeholder names ("test", "asdf"), malformed email, disposable/test domains, bad or repeated-digit phone numbers.
3. **Redundancy check** – SHA-256 fingerprint, same email, same phone, and fuzzy near-duplicate (name similarity ≥ 0.90 + similar email).
4. **Append** – only unique records are inserted. DB `UNIQUE` constraints are a final guard against race conditions.
5. **Audit** – every rejected item is saved in a `rejected` table with the reason and matched record id.

## Run
```bash
pip install -r requirements.txt
python app.py                 # http://localhost:5000
python test_dedup.py          # 6 tests
```

## API
| Method | Path | Purpose |
|---|---|---|
| POST | /records | add one record `{"name","email","phone"}` |
| POST | /records/bulk | add a JSON list (max 5000) |
| GET | /records | stored unique records |
| GET | /rejected | redundant / false-positive audit log |
| GET | /stats | counts |

```bash
curl -X POST localhost:5000/records -H "Content-Type: application/json" \
  -d '{"name":"Asha Rao","email":"asha@corp.in","phone":"9876543210"}'
```

## Deploy to the cloud
- **Docker:** `docker build -t dedup . && docker run -p 8080:8080 dedup`
- **AWS Elastic Beanstalk / EC2, Azure App Service, Google Cloud Run** all work with the included Dockerfile.
- For a managed DB (AWS RDS / Azure SQL / Cloud SQL), replace the `sqlite3` connection in `dedup.py` with a PostgreSQL driver; the SQL and UNIQUE constraints stay the same. Mount a persistent volume if you keep SQLite.
