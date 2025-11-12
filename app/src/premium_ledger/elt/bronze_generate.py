import argparse
import hashlib
import json
import os
import random
import uuid
from datetime import date, datetime, timedelta, timezone

import boto3
from botocore.config import Config


def _s3_client():
    endpoint = os.getenv("S3_ENDPOINT", "http://minio:9000")
    region = os.getenv("S3_REGION", "us-east-1")
    access_key = os.getenv("MINIO_ROOT_USER", "admin")
    secret_key = os.getenv("MINIO_ROOT_PASSWORD", "admin123")

    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(s3={"addressing_style": "path"}),
    )


def _to_jsonl_bytes(rows):
    # Encode records as newline-delimited JSON (JSONL)
    lines = [json.dumps(r, separators=(",", ":"), ensure_ascii=False) for r in rows]
    blob = ("\n".join(lines) + "\n").encode("utf-8")
    return blob


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _dt(ts: datetime) -> str:
    # ISO8601 UTC
    return ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def generate_policies(n_policies: int, start: date, rng: random.Random):
    policies = []
    for i in range(n_policies):
        policy_number = f"P{1000 + i}"
        product_code = rng.choice(["TRAVEL", "CAR", "HOME"])
        # Effective within the next 60 days window from start
        eff = start + timedelta(days=rng.randint(0, 30))
        end = eff + timedelta(days=rng.choice([30, 90, 180, 365]))
        currency = rng.choice(["GBP", "EUR", "USD"])
        created_at = datetime.combine(eff, datetime.min.time(), tzinfo=timezone.utc) + timedelta(
            hours=rng.randint(0, 18), minutes=rng.randint(0, 59)
        )
        policies.append(
            {
                "policy_number": policy_number,
                "customer_key": f"CUST-{rng.randrange(100, 999)}{rng.choice('ABCDEF')}",
                "product_code": product_code,
                "policy_effective_date": eff.isoformat(),
                "policy_end_date": end.isoformat(),
                "currency": currency,
                "created_at": _dt(created_at),
            }
        )
    return policies


def generate_transactions(policies, window_start: date, window_end: date, rng: random.Random):
    txns = []
    for p in policies:
        pn = p["policy_number"]
        currency = p["currency"]

        # Always create a NEW txn on effective date if within window
        eff = date.fromisoformat(p["policy_effective_date"])
        created_base = datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))

        def add_txn(txn_type, txn_date, written, fees=0.0, taxes=0.0, discounts=0.0, refund=0.0, created_at=None):
            if txn_date < window_start or txn_date > window_end:
                return
            txns.append(
                {
                    "txn_id": f"T-{uuid.uuid4().hex[:8]}",
                    "policy_number": pn,
                    "txn_type": txn_type,
                    "txn_date": txn_date.isoformat(),
                    "written_gross": round(written, 2),
                    "fees": round(fees, 2),
                    "taxes": round(taxes, 2),
                    "discounts": round(discounts, 2),
                    "refund_gross": round(refund, 2),
                    "currency": currency,
                    "created_at": _dt(created_at or (created_base + timedelta(minutes=rng.randint(1, 120)))),
                }
            )

        # NEW
        if window_start <= eff <= window_end:
            base_premium = rng.choice([80.0, 120.0, 200.0, 350.0])
            taxes = round(base_premium * 0.1, 2)  # simple 10% tax
            add_txn("NEW", eff, written=base_premium, taxes=taxes)

        # Maybe an MTA within window
        if rng.random() < 0.3:
            d = eff + timedelta(days=rng.randint(1, 20))
            delta = rng.choice([10.0, 20.0, 30.0])
            taxes = round(delta * 0.1, 2)
            add_txn("MTA", d, written=delta, taxes=taxes)

        # Maybe a cancellation (negative written + negative taxes)
        if rng.random() < 0.15:
            d = eff + timedelta(days=rng.randint(5, 25))
            # cancel: reverse ~ all written; fake with a typical amount
            amount = rng.choice([80.0, 120.0, 200.0])
            taxes = round(amount * 0.1, 2)
            add_txn("CANCELLATION", d, written=-amount, taxes=-taxes)

            # maybe also a refund event (positive refund_gross)
            if rng.random() < 0.8:
                d2 = d  # same day refund for demo
                add_txn("REFUND", d2, written=0.0, taxes=0.0, refund=round(amount + taxes, 2))

        # Maybe a renewal (outside many windows; included if within)
        if rng.random() < 0.2:
            d = eff.replace(year=eff.year + 1)
            taxes = 10.0
            add_txn("RENEWAL", d, written=120.0, taxes=taxes)

    return txns


def upload_jsonl_with_meta(s3, bucket: str, prefix: str, rows: list, meta_extra: dict):
    # Build JSONL payload
    blob = _to_jsonl_bytes(rows)
    sha = _sha256_bytes(blob)
    now = datetime.now(tz=timezone.utc)

    # Derive min/max created_at if present
    created_values = []
    for r in rows:
        val = r.get("created_at")
        if val:
            try:
                created_values.append(datetime.fromisoformat(val.replace("Z", "+00:00")))
            except Exception:
                pass

    meta = {
        "row_count": len(rows),
        "sha256": sha,
        "min_created_at": _dt(min(created_values)) if created_values else None,
        "max_created_at": _dt(max(created_values)) if created_values else None,
        "created_at": _dt(now),
    }
    meta.update(meta_extra or {})

    # Upload objects
    s3.put_object(Bucket=bucket, Key=f"{prefix}/part-0000.jsonl", Body=blob, ContentType="application/json")
    s3.put_object(Bucket=bucket, Key=f"{prefix}/_meta.json", Body=json.dumps(meta).encode("utf-8"), ContentType="application/json")

    return sha, meta


def main():
    parser = argparse.ArgumentParser(description="Generate deterministic bronze policies/transactions")
    parser.add_argument("--ingest-date", required=True, help="YYYY-MM-DD (partition value)")
    parser.add_argument("--from", dest="from_date", required=True, help="YYYY-MM-DD (ledger window start)")
    parser.add_argument("--to", dest="to_date", required=True, help="YYYY-MM-DD (ledger window end)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for determinism")
    parser.add_argument("--policies", type=int, default=5, help="Number of policies to generate")
    args = parser.parse_args()

    ingest_date = date.fromisoformat(args.ingest_date)
    window_start = date.fromisoformat(args.from_date)
    window_end = date.fromisoformat(args.to_date)

    rng = random.Random(args.seed)

    policies = generate_policies(args.policies, start=window_start, rng=rng)
    txns = generate_transactions(policies, window_start=window_start, window_end=window_end, rng=rng)

    run_id = uuid.uuid4().hex
    bronze_bucket = os.getenv("S3_BUCKET_BRONZE", "bronze")

    s3 = _s3_client()

    # Upload policies
    pol_prefix = f"policies/ingest_date={ingest_date.isoformat()}/run_id={run_id}"
    pol_sha, pol_meta = upload_jsonl_with_meta(
        s3,
        bucket=bronze_bucket,
        prefix=pol_prefix,
        rows=policies,
        meta_extra={"generator_seed": args.seed, "table": "policies"},
    )

    # Upload transactions
    txn_prefix = f"transactions/ingest_date={ingest_date.isoformat()}/run_id={run_id}"
    txn_sha, txn_meta = upload_jsonl_with_meta(
        s3,
        bucket=bronze_bucket,
        prefix=txn_prefix,
        rows=txns,
        meta_extra={"generator_seed": args.seed, "table": "transactions", "from_date": args.from_date, "to_date": args.to_date},
    )

    print(json.dumps({
        "ok": True,
        "bronze_bucket": bronze_bucket,
        "ingest_date": args.ingest_date,
        "run_id": run_id,
        "counts": {"policies": len(policies), "transactions": len(txns)},
        "shas": {"policies": pol_sha, "transactions": txn_sha},
    }, indent=2))


if __name__ == "__main__":
    main()
