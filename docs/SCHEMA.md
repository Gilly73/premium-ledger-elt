# Premium Ledger ELT — Schema & Lake Layout (v1)

This document defines the **data contracts** and **lake layout** for the project.
It’s source-of-truth for columns, types, signs, and where files live in MinIO.

---

## Buckets & Stages

- **bronze/** — *raw truth, immutable*
  - Format: **JSON Lines** (`.jsonl`)
  - Example:
    - `bronze/policies/ingest_date=YYYY-MM-DD/run_id=<uuid>/part-0000.jsonl`
    - `bronze/transactions/ingest_date=YYYY-MM-DD/run_id=<uuid>/part-0000.jsonl`
    - Sidecar: `_meta.json` → `{ row_count, sha256, min_created_at, max_created_at, generator_seed }`

- **silver/** — *cleaned, typed tables*
  - Format: **Parquet**
  - Example:
    - `silver/policies/ingest_date=YYYY-MM-DD/policies.parquet`
    - `silver/transactions/ingest_date=YYYY-MM-DD/transactions.parquet`

- **gold/** — *curated, business-ready outputs*
  - Format: **Parquet + CSV** (+ `_meta.json`)
  - Example:
    - `gold/job_id=pl-YYYYMMDD_YYYYMMDD-v1/premium_ledger.parquet`
    - `gold/job_id=pl-YYYYMMDD_YYYYMMDD-v1/premium_ledger.csv`
    - `gold/job_id=pl-YYYYMMDD_YYYYMMDD-v1/_meta.json`

> Glossary: **txn = transaction**.

---

## Source Tables (→ silver)

### `policies`  *(one row per policy)*

| Column                  | Type                | Rules / Meaning                                      |
|-------------------------|---------------------|------------------------------------------------------|
| `policy_number`         | string              | **PK**, not null, e.g., `P1001`.                     |
| `customer_key`          | string              | Anonymised customer ID (no PII), not null.           |
| `product_code`          | string              | e.g., `TRAVEL`, `CAR`, not null.                     |
| `policy_effective_date` | date                | Coverage start, not null.                            |
| `policy_end_date`       | date                | Coverage end, not null.                              |
| `currency`              | enum: GBP/EUR/USD   | Pricing currency, not null.                          |
| `created_at`            | timestamp           | Source creation time, not null.                      |

---

### `transactions`  *(one row per policy + transaction event)*

| Column        | Type                | Rules / Meaning                                                                 |
|---------------|---------------------|----------------------------------------------------------------------------------|
| `txn_id`      | string              | Unique per policy, not null, e.g., `T-0001`.                                    |
| `policy_number`| string             | FK to `policies.policy_number`, not null.                                       |
| `txn_type`    | enum                | One of **NEW, RENEWAL, MTA, CANCELLATION, REFUND**, not null.                   |
| `txn_date`    | date                | Ledger filter uses this, not null.                                              |
| `written_gross`| decimal(12,2)      | **Positive** for sales; **negative** for cancellations; not null.               |
| `fees`        | decimal(12,2)       | Defaults 0.00.                                                                  |
| `taxes`       | decimal(12,2)       | Defaults 0.00.                                                                  |
| `discounts`   | decimal(12,2)       | **Positive** number that reduces net; defaults 0.00.                            |
| `refund_gross`| decimal(12,2)       | **Positive** refund amount; defaults 0.00.                                      |
| `currency`    | enum: GBP/EUR/USD   | Not null.                                                                       |
| `created_at`  | timestamp           | Source creation time, not null.                                                 |

> Sign convention (important):
> - CANCELLATION rows: `written_gross` typically **negative**, `taxes` negative as appropriate.
> - Refunds: use `refund_gross` (**positive**) rather than negative written.

---

## Curated Output (→ gold)

### `premium_ledger`  *(one row per policy + transaction)*

| Column           | Type           | Rules / Meaning                                                                   |
|------------------|----------------|-----------------------------------------------------------------------------------|
| `job_id`         | string         | Idempotent run key, e.g., `pl-20240101_20240131-v1`.                              |
| `ledger_date`    | date           | Equals `txn_date`.                                                                |
| `policy_number`  | string         | From join.                                                                        |
| `product_code`   | string         | From policies.                                                                    |
| `txn_id`         | string         | From transactions.                                                                |
| `txn_type`       | enum           | From transactions.                                                                |
| `currency`       | enum           | From transactions.                                                                |
| `written_gross`  | decimal(12,2)  | From transactions.                                                                |
| `fees`           | decimal(12,2)  | From transactions.                                                                |
| `taxes`          | decimal(12,2)  | From transactions.                                                                |
| `discounts`      | decimal(12,2)  | From transactions.                                                                |
| `refund_gross`   | decimal(12,2)  | From transactions.                                                                |
| `fx_rate_to_gbp` | decimal(12,6)  | 1.0 for GBP in v1; fixed lookup for others.                                       |
| `net_written`    | decimal(12,2)  | **Formula:** `written_gross - discounts + fees + taxes - refund_gross`.           |
| `source_hash`    | string         | Hash/fingerprint of contributing bronze files.                                    |
| `created_at`     | timestamp      | From source (or transform timestamp).                                             |

---

## Job Identity & Idempotency

- **Key:** `(from_date, to_date)` normalized → `YYYYMMDD_YYYYMMDD`
- **job_id:** `pl-<from>_<to>-v1` (e.g., `pl-20240101_20240131-v1`)
- Write to a **temp** location, then **atomically move** to the final `gold/job_id=...` path to avoid partial outputs.

---

## Minimal Examples (human-readable)

**bronze/transactions … part-0000.jsonl**
```json
{"txn_id":"T-0001","policy_number":"P1001","txn_type":"NEW","txn_date":"2024-01-01","written_gross":120.00,"fees":0,"taxes":12.00,"discounts":0,"refund_gross":0,"currency":"GBP","created_at":"2024-01-01T09:01:00Z"}
{"txn_id":"T-0002","policy_number":"P1001","txn_type":"CANCELLATION","txn_date":"2024-01-10","written_gross":-120.00,"fees":0,"taxes":-12.00,"discounts":0,"refund_gross":0,"currency":"GBP","created_at":"2024-01-10T12:00:00Z"}