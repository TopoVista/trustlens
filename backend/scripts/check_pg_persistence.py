"""Opt-in real PostgreSQL acceptance harness; ONLY fresh local synthetic data.

Usage from backend/: python -m scripts.check_pg_persistence --pg-bin PATH
Optional --pg-share PATH points initdb to matching PostgreSQL shared files.
Requires local PostgreSQL binaries and the project's development dependencies.
This never accepts a database URL or uses an existing cluster.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile


def child_env():
    return {k: v for k, v in os.environ.items() if k not in
            {"DATABASE_URL", "OPENAI_API_KEY", "JWT_SECRET", "JWT_ISSUER", "JWT_AUTHORIZED_PARTIES", "JWT_AUDIENCE"}}


def run_checks(port, fixture, *, seed=False, pg_ctl=None):
    # Hard-coded loopback-only fixture; do not accept external credentials.
    os.environ["DATABASE_URL"] = f"postgresql://fixture_admin@127.0.0.1:{port}/postgres?sslmode=disable"
    os.environ["AUTH_MODE"] = "dev"
    os.environ["TRUSTLENS_DB_PATH"] = str(fixture / "no-local-default.db")
    os.environ["OPENAI_API_KEY"] = "synthetic-inert"
    from app.knowledge import db, user_storage
    from app.knowledge.review_receipt import receipt_matches
    from app.models import embeddings, nli
    from app.main import app
    from fastapi.testclient import TestClient

    user_storage.USERS_ROOT_DIR = fixture / "no-local-users"
    def forbid(*_args, **_kwargs): raise AssertionError("Provider attempted")
    embeddings.OpenAI = forbid
    embeddings.EmbeddingService._openai_embed = forbid
    nli.OpenAI = forbid
    initialized = []
    apply_schema = db._apply_schema
    def count_initialize(conn):
        initialized.append(True)
        return apply_schema(conn)
    db._apply_schema = count_initialize

    alice = {"x-user-id": "synthetic_pg_alice"}
    bob = {"x-user-id": "synthetic_pg_bob"}
    query = {"query": "What is the difference in reimbursement limit between QA policy v1 and QA policy v2?"}
    state_path = fixture / "synthetic-expected.json"

    def verify(client, expected=None):
        ready = client.get("/health/ready")
        assert ready.status_code == 200 and ready.json()["storage_backend"] == "postgres"
        w = client.get("/api/workspaces", headers=alice)
        assert w.status_code == 200 and isinstance(w.json()[0]["created_at"], str)
        ws = w.json()[0]["id"]
        base = f"/api/workspaces/{ws}"
        docs = client.get(base + "/documents", headers=alice).json()
        rules = client.get(base + "/rules", headers=alice).json()
        assert len(docs) == 2 and {d["title"] for d in docs} == {"QA policy v1", "QA policy v2"}
        assert len(rules) == 1 and isinstance(rules[0]["created_at"], str)
        for path in ("documents", "health", "rules", "entities", "discoveries", "timeline", "graph"):
            assert client.get(base + "/" + path, headers=alice).status_code == 200, path
            assert client.get(base + "/" + path, headers=bob).status_code == 404, path
        receipts = []
        for path in ("query-local", "query-local/stream"):
            result = client.post(base + "/" + path, headers=alice, json=query)
            assert result.status_code == 200, result.text
            data = result.json() if path == "query-local" else json.loads(next(
                block.split("data: ", 1)[1] for block in result.text.split("\n\n") if block.startswith("event: result")))
            assert data["intent"] == "COMPARISON_QUERY"
            assert data["retrieval_mode"] == "LOCAL_HASH_V1"
            assert any("$100 per trip" in pair["claim_a"] + pair["claim_b"] and "$150 per trip" in pair["claim_a"] + pair["claim_b"]
                       for pair in data["contradictions"])
            assert receipt_matches(data["review_receipt"])
            receipts.append(data["review_receipt"]["sha256"])
            assert client.post(base + "/" + path, headers=bob, json=query).status_code == 404
        assert receipts[0] == receipts[1]
        stats = client.get("/api/me/storage", headers=alice).json()
        assert stats["storage_backend"] == "postgres" and stats["durable"] is True
        assert stats["byte_metrics_available"] is False and stats["document_count"] == 2
        assert client.get("/api/me/storage", headers=bob).json()["document_count"] == 0
        assert not (fixture / "no-local-default.db").exists() and not user_storage.USERS_ROOT_DIR.exists()
        observed = {"workspace": ws, "docs": sorted(d["id"] for d in docs), "receipt": receipts[0]}
        if expected is not None: assert observed == expected
        print("PASS two source IDs, timestamp strings, rule, graph/health/timeline, comparison and exact receipts, owner-separated API, managed labels", flush=True)
        return observed

    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 54444), raise_server_exceptions=True) as client:
        if seed:
            # First new owner, before any other private action.
            result = client.get("/api/workspaces", headers=alice)
            assert result.status_code == 200 and isinstance(result.json()[0]["created_at"], str)
            ws = result.json()[0]["id"]
            base = f"/api/workspaces/{ws}"
            for title, amount, date in [("QA policy v1", 100, "2026-01-01"), ("QA policy v2", 150, "2026-02-01")]:
                data = {"title": title, "raw_content": f"Synthetic QA policy dated {date}. The reimbursement limit is ${amount} per trip. The approval officer is the Finance Manager.", "authority_level": "HIGH"}
                ingested = client.post(base + "/documents", headers=alice, json=data)
                assert ingested.status_code == 200 and ingested.json()["ingestion_status"] == "READY"
            rule = client.post(base + "/rules", headers=alice, json={"rule_type": "constraint", "rule_key": "source", "rule_value": "Review report"})
            assert rule.status_code == 200 and isinstance(rule.json()["created_at"], str)
            expected = verify(client)
            state_path.write_text(json.dumps(expected))
            # Several users and readiness calls still touch shared DDL once.
            assert initialized == [True]
            print("PASS one shared initialization in the initial backend process", flush=True)

            assert pg_ctl is not None
            cluster = fixture / "data"
            subprocess.run([str(pg_ctl), "-D", str(cluster), "-m", "fast", "-w", "stop"], check=True, stdout=subprocess.DEVNULL)
            assert client.get("/health").status_code == 200
            ready = client.get("/health/ready")
            assert ready.status_code == 503 and ready.json()["database"] is False
            requests = [
                ("GET", "/api/workspaces", None), ("GET", "/api/me/storage", None),
                ("GET", base + "/documents", None), ("GET", base + "/rules", None),
                ("POST", "/api/workspaces", {"name": "must not create"}),
                ("POST", base + "/documents", {"title": "must not create", "raw_content": "synthetic"}),
                ("POST", base + "/rules", {"rule_type":"constraint", "rule_key":"x", "rule_value":"x"}),
                ("POST", base + "/query-local", query), ("POST", base + "/query-local/stream", query),
            ]
            for method, path, data in requests:
                response = client.request(method, path, headers=alice, json=data)
                assert response.status_code == 503 and response.json()["code"] == "WORKSPACE_STORAGE_UNAVAILABLE", (method, path, response.text)
                assert "postgresql://" not in response.text and str(port) not in response.text
            assert not user_storage.USERS_ROOT_DIR.exists() and not (fixture/"no-local-default.db").exists()
            print("PASS DB unavailable: readiness 503, nine private routes sanitized 503, no SQLite fallback", flush=True)
            start_database(pg_ctl, fixture, port)
            verify(client, expected)
            assert initialized == [True]
            print("PASS same backend after database restart; no extra DDL, no duplicate or uncertain writes", flush=True)
        else:
            verify(client, json.loads(state_path.read_text()))
            assert initialized == [True]
            print("PASS new backend process after restart, same stable receipt and source IDs", flush=True)


def start_database(pg_ctl, fixture, port):
    subprocess.run([
        str(pg_ctl), "-D", str(fixture/"data"), "-l", str(fixture/"postgres.log"),
        "-o", f"-h 127.0.0.1 -p {port} -c unix_socket_directories=''", "-w", "start",
    ], check=True, stdout=subprocess.DEVNULL)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pg-bin",type=Path)
    parser.add_argument("--pg-share",type=Path)
    parser.add_argument("--verify-child",nargs=2,metavar=("PORT","FIXTURE"))
    args=parser.parse_args()
    if any(os.getenv(k) for k in ("DATABASE_URL","OPENAI_API_KEY","JWT_SECRET")):
        raise SystemExit("Unset database/provider/auth credentials before running the synthetic harness.")
    if args.verify_child:
        port, fixture=args.verify_child
        # Child accepts only an existing harness temporary-directory marker on
        # loopback, never arbitrary database connection information.
        fixture=Path(fixture)
        if not fixture.name.startswith("trustlens-pg-fixture-") or not (fixture/"synthetic-expected.json").is_file():
            raise SystemExit("Expected a local synthetic harness fixture.")
        run_checks(int(port),fixture)
        return
    if not args.pg_bin: parser.error("--pg-bin REQUIRED")
    pg_bin=args.pg_bin.resolve()
    pg_ctl=pg_bin/"pg_ctl"
    initdb=pg_bin/"initdb"
    with tempfile.TemporaryDirectory(prefix="trustlens-pg-fixture-") as work:
        fixture=Path(work)
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1",0))
            port=reservation.getsockname()[1]
        command=[str(initdb),"-D",str(fixture/"data"),"-U","fixture_admin","-A","trust","--no-locale","-E","UTF8"]
        if args.pg_share: command.extend(["-L",str(args.pg_share.resolve())])
        subprocess.run(command,check=True,stdout=subprocess.DEVNULL)
        try:
            start_database(pg_ctl,fixture,port)
            run_checks(port,fixture,seed=True,pg_ctl=pg_ctl)
            subprocess.run([sys.executable,"-m","scripts.check_pg_persistence","--verify-child",str(port),str(fixture)],
                           check=True,env=child_env())
        finally:
            subprocess.run([str(pg_ctl),"-D",str(fixture/"data"),"-m","fast","-w","stop"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)

if __name__=="__main__":main()
