"""Run one local mock worker claim/result over loopback HTTP."""
import argparse
import json
import sys

from ..domain import WorkflowError
from ..lifecycle.domain import validate_timeout
from ..orchestration.domain import validate_key
from .domain import mock_result, validate_duration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("agent")
    parser.add_argument("worker")
    parser.add_argument("claim_key", help="unique key for this claim")
    parser.add_argument("--lease-seconds", type=int, default=60)
    parser.add_argument("--timeout-seconds", type=int, default=300)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        import httpx
    except ImportError:
        print("game-factory: install requirements-api.txt", file=sys.stderr)
        return 2
    try:
        for key in (args.project, args.agent, args.worker, args.claim_key):
            validate_key(key)
        validate_duration(args.lease_seconds)
        validate_timeout(args.timeout_seconds)
        # No custom URL, proxies, redirects, credentials or external calls.
        with httpx.Client(base_url=f"http://127.0.0.1:{args.port}/api/v1",
                          trust_env=False, timeout=15, follow_redirects=False) as client:
            response = client.post("/workers/claim", json={
                "project": args.project, "agent": args.agent, "worker": args.worker,
                "claim_key": args.claim_key, "lease_seconds": args.lease_seconds,
                "timeout_seconds": args.timeout_seconds})
            response.raise_for_status()
            lease = response.json()["lease"]
            if lease is None:
                print(json.dumps({"lease": None}))
                return 0
            outcome, artifact = mock_result(lease["brief"], lease["fixture"], lease["fence"])
            response = client.post(f"/attempts/{lease['attempt_id']}/result", json={
                "worker": args.worker, "fence": lease["fence"], "outcome": outcome,
                "sha256": artifact.sha256 if artifact else None})
            response.raise_for_status()
            print(json.dumps(response.json(), sort_keys=True))
        return 0
    except (WorkflowError, httpx.HTTPError, ValueError, KeyError, TypeError):
        # Any ambiguous transport failure requires inspecting the attempt/job;
        # never silently claim another task or retry an external operation.
        print("game-factory: mock worker request failed; inspect job and lease before retrying", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
