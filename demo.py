"""Measure service availability during a single pod replacement on local kind."""
import argparse
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib import error, request

NAMESPACE = "spam-inference"
CONTEXT = "kind-spam-inference"
KUBECTL = ["kubectl", "--context", CONTEXT, "-n", NAMESPACE]


def kubectl(*args):
    return subprocess.check_output([*KUBECTL, *args], text=True).strip()


def ready_pods():
    pods = json.loads(kubectl("get", "pods", "-l", "app=classifier", "-o", "json"))
    return sorted(
        pod["metadata"]["name"] for pod in pods["items"]
        if not pod["metadata"].get("deletionTimestamp")
        and any(condition["type"] == "Ready" and condition["status"] == "True"
                for condition in pod["status"].get("conditions", []))
    )


def traffic(seconds, invalid):
    """Runs inside a temporary pod so the client survives the server's deletion."""
    payload = json.dumps({"text": "" if invalid else "See you at dinner"}).encode()
    req = request.Request("http://classifier:8000/predict", data=payload,
                          headers={"Content-Type": "application/json"})
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        started = time.monotonic()
        try:
            with request.urlopen(req, timeout=1) as response:
                success = json.load(response)["label"] in {"ham", "spam"}
        except (OSError, ValueError, KeyError):
            success = False
        print("ok" if success else "failed", flush=True)
        time.sleep(max(0, 0.1 - (time.monotonic() - started)))


def run(invalid):
    original = ready_pods()
    if len(original) != 2:
        raise SystemExit("Expected two ready classifier pods. Run ./deploy.sh first.")
    client = "probe-" + uuid.uuid4().hex[:8]
    kubectl("run", client, "--image=spam-inference:local", "--image-pull-policy=Never",
            "--restart=Never", "--command", "--", "sleep", "180")
    try:
        kubectl("wait", "--for=condition=Ready", "pod/" + client, "--timeout=60s")
        code = Path(__file__).read_text()
        args = [*KUBECTL, "exec", "-i", client, "--", "python", "-", "--client"]
        if invalid:
            args.append("--invalid")
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as process:
            process.stdin.write(code)
            process.stdin.close()
            first = process.stdout.readline().strip()
            if first != ("failed" if invalid else "ok"):
                raise RuntimeError("Unexpected initial response. Check the service.")
            if not invalid:
                time.sleep(5)
                started = time.monotonic()
                kubectl("delete", "pod", original[0], "--wait=false")
                while time.monotonic() - started < 60:
                    current = ready_pods()
                    if len(current) == 2 and original[0] not in current:
                        print(f"Two ready replicas restored in {time.monotonic() - started:.2f}s")
                        break
                    time.sleep(0.25)
                else:
                    raise TimeoutError("No replacement became ready within 60 seconds")
            results = [first, *process.stdout.read().splitlines()]
            if process.wait():
                raise RuntimeError("Traffic generator failed")
            print(f"Requests: {len(results)} | Failed: {results.count('failed')}")
    finally:
        kubectl("delete", "pod", client, "--wait=false", "--ignore-not-found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--invalid", action="store_true", help="Send invalid inputs to test the alert")
    parser.add_argument("--client", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.client:
        traffic(40 if args.invalid else 30, args.invalid)
    else:
        run(args.invalid)
