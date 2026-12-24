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

## Cloud database (PostgreSQL)
Set `DATABASE_URL` and the app stores everything in a cloud PostgreSQL database instead of a local SQLite file.
Same code, same tables (`records`, `rejected`); `GET /health` and `GET /stats` show which database is active.

```bash
export DATABASE_URL="postgresql://user:password@host/dbname?sslmode=require"
python app.py
```
Tested: unit tests on SQLite (`test_dedup.py`) and the PostgreSQL code path on a simulated driver (`test_pg_simulated.py`).

## Deploy to the cloud (free tier)
1. **Database:** create a free PostgreSQL project on [Neon](https://neon.com) and copy its connection string.
2. **App:** on [Render](https://render.com) create a *Web Service* from this GitHub repo, runtime **Docker**, and add the environment variable `DATABASE_URL` with the connection string.
3. Open `https://<your-service>.onrender.com/health` – it should answer `{"database":"postgresql","status":"ok"}`.

Docker alone: `docker build -t dedup . && docker run -p 8080:8080 -e DATABASE_URL=... dedup`
(AWS, Azure and Google Cloud Run also work with the included Dockerfile.)
