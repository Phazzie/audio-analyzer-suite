#!/usr/bin/env python3
"""Plan or (only with --go) create the parallel bake-off pods.

Default mode is plan-only: it prints the table, live stock if requested,
and the commands each pod would run. It does not call the create-pod API
and it does not spend money.

Pass --go to actually create Community Cloud pods in parallel. That starts
billing. This script will still not start the bake-off itself; it leaves
each pod running a keep-alive and prints the command to start work.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PODS = json.loads((HERE / "pods.json").read_text())
CATALOG_URL = "https://api.runpod.io/v2/catalog/gpus?include=AVAILABILITY&product=POD"
GRAPHQL = "https://api.runpod.io/graphql"
IMAGE = os.environ.get(
    "BAKEOFF_IMAGE",
    "runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04",
)


def api_key() -> str:
    key = os.environ.get("RUNPOD_API_KEY")
    if not key:
        sys.exit("RUNPOD_API_KEY is not set")
    return key


def get_json(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {api_key()}", "User-Agent": "bakeoff-launcher", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read())


def gql(query: str, variables: dict | None = None) -> dict:
    body = {"query": query}
    if variables:
        body["variables"] = variables
    req = urllib.request.Request(
        GRAPHQL,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {api_key()}",
            "Content-Type": "application/json",
            "User-Agent": "bakeoff-launcher",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "body": e.read().decode("utf-8", "replace")}


def load_catalog() -> dict[str, dict]:
    data = get_json(CATALOG_URL)
    out = {}
    for g in data.get("gpus") or []:
        out[g["id"]] = g
    return out


def live(g: dict) -> tuple[str, bool, bool, float | None, float | None]:
    price = g.get("price") or {}
    return (
        (g.get("availability") or "NONE").upper(),
        bool(g.get("community")),
        bool(g.get("secure")),
        price.get("community"),
        price.get("secure"),
    )


def pick_card(pod: dict, catalog: dict[str, dict] | None) -> tuple[dict, str]:
    """Prefer in-stock Community cards from gpu_pref, then Secure fallbacks."""
    if not catalog:
        return pod["gpu_pref"][0], "no live catalog; using first preference"

    def try_list(entries, cloud: str):
        for pref in entries:
            g = catalog.get(pref["id"])
            if not g:
                continue
            avail, comm, sec, cprice, sprice = live(g)
            if avail == "NONE":
                continue
            if cloud == "COMMUNITY" and comm:
                return {
                    **pref,
                    "cloud": "COMMUNITY",
                    "live_availability": avail,
                    "live_community_price": cprice,
                    "community_price": cprice if cprice is not None else pref.get("community_price"),
                }, f"live Community stock={avail}"
            if cloud == "SECURE" and sec:
                return {
                    **pref,
                    "cloud": "SECURE",
                    "live_availability": avail,
                    "secure_price": sprice,
                    "community_price": sprice if sprice is not None else pref.get("secure_price"),
                }, f"Community prefs were out; live Secure stock={avail} at ${sprice}/hr"
        return None

    picked = try_list(pod["gpu_pref"], "COMMUNITY")
    if picked:
        return picked
    picked = try_list(pod.get("secure_fallback") or [], "SECURE")
    if picked:
        return picked
    # last resort: any in-stock Secure version of a listed Community pref
    picked = try_list(pod["gpu_pref"], "SECURE")
    if picked:
        return picked
    pref = pod["gpu_pref"][0]
    g = catalog.get(pref["id"]) or {}
    return pref, (
        f"WARNING: no listed card is in stock; first choice {pref['name']} "
        f"has availability={(g.get('availability') or 'unknown')} community={g.get('community')}; create may fail"
    )


def print_plan(catalog: dict[str, dict] | None):
    totals = PODS["totals"]
    prev = PODS["previous_2pod_secure"]
    print("Parallel bake-off plan (Community Cloud, no shared volume)")
    print(f"Prices/stock pulled in pods.json at {PODS['meta']['prices_retrieved']}")
    print()
    print(f"{'pod':<24} {'card (primary)':<28} {'$/hr':>6} {'DL GB':>7} {'minutes':>11} {'cost $':>11}")
    print("-" * 96)
    for pod in PODS["pods"]:
        pref, reason = pick_card(pod, catalog)
        price = pref.get("live_community_price") or pref.get("secure_price") or pref.get("community_price") or 0
        mins = f"{pod['minutes']['total'][0]}-{pod['minutes']['total'][1]}"
        cost = f"{pod['cost_usd'][0]:.2f}-{pod['cost_usd'][1]:.2f}"
        label = f"{pref['name']} {pref['memory_gb']}GB"
        print(f"{pod['id']:<24} {label:<28} {float(price):6.2f} {pod['download_gb']:7.2f} {mins:>11} {cost:>11}")
        if catalog:
            print(f"{'':24}  {reason}")
    print("-" * 96)
    print(f"{'WALL CLOCK (max)':<24} {'':<28} {'':>6} {'':>7} {totals['wall_clock_min'][0]}-{totals['wall_clock_min'][1]} min")
    print(f"{'TOTAL COST (sum)':<24} {'':<28} {'':>6} {'':>7} {'':>11} ${totals['cost_usd'][0]:.2f}-{totals['cost_usd'][1]:.2f}")
    print()
    print(f"Previous 2-pod Secure + volume: {prev['wall_clock_min'][0]}-{prev['wall_clock_min'][1]} min wall-clock, ${prev['cost_usd'][0]:.2f}-${prev['cost_usd'][1]:.2f} plus ${prev['volume_usd_per_month_500gb']}/mo storage.")
    print()
    print("Each pod would run (after you log in or start it by hand):")
    for pod in PODS["pods"]:
        tools = " ".join(pod["tools"])
        print(f"  [{pod['id']}]")
        print(f"    python3 download_weights.py --only {tools}")
        print(f"    bash pods/install_pod.sh {pod['id']}")
        print(f"    python3 run_bakeoff.py --only {tools} --songs $SONGS --out /workspace/out --sync-dest $SYNC_DEST")
    print("  Then on the box: python3 tools/checklist.py and tools/bounce.py over the gathered out/ folder.")


def pod_create_payload(pod: dict, gpu_type_id: str, cloud: str = "COMMUNITY") -> dict:
    cloud = (cloud or "COMMUNITY").upper()
    if cloud not in {"COMMUNITY", "SECURE", "ALL"}:
        cloud = "COMMUNITY"
    return {
        "cloudType": cloud,
        "gpuCount": 1,
        "gpuTypeId": gpu_type_id,
        "name": pod["name"],
        "imageName": IMAGE,
        "containerDiskInGb": 20,
        "volumeInGb": int(pod["disk_gb"]),
        "minVcpuCount": 6,
        "minMemoryInGb": 30,
        "ports": "8888/http,22/tcp",
        "volumeMountPath": "/workspace",
        "startSsh": True,
        "dockerArgs": "bash -lc 'sleep infinity'",
        "env": [
            {"key": "POD_ID", "value": pod["id"]},
            {"key": "BAKEOFF_TOOLS", "value": " ".join(pod["tools"])},
            {"key": "DATA_ROOT", "value": "/workspace"},
            {"key": "MODEL_ROOT", "value": "/workspace/models"},
            {"key": "CODE_ROOT", "value": "/workspace/code"},
            {"key": "VENV_ROOT", "value": "/workspace/venvs"},
            {"key": "OUT_ROOT", "value": "/workspace/out"},
            {"key": "UV_CACHE_DIR", "value": "/workspace/uv-cache"},
        ],
    }


MUTATION = """
mutation Launch($input: PodFindAndDeployOnDemandInput!) {
  podFindAndDeployOnDemand(input: $input) {
    id
    name
    desiredStatus
    imageName
    machine { gpuDisplayName podHostId }
  }
}
"""


def create_one(pod: dict, catalog: dict[str, dict] | None) -> dict:
    pref, reason = pick_card(pod, catalog)
    payload = pod_create_payload(pod, pref["id"], pref.get("cloud") or "COMMUNITY")
    result = gql(MUTATION, {"input": payload})
    return {"pod_id": pod["id"], "gpu": pref, "reason": reason, "payload": payload, "api": result}


def main():
    ap = argparse.ArgumentParser(description="Plan (default) or create (--go) bake-off pods")
    ap.add_argument("--go", action="store_true", help="ACTUALLY create pods and start billing. Default is plan-only.")
    ap.add_argument("--check-stock", action="store_true", help="Pull live Community/Secure stock from the catalog")
    ap.add_argument("--only", nargs="*", help="Only these pod ids")
    args = ap.parse_args()

    catalog = None
    if args.check_stock or args.go:
        try:
            catalog = load_catalog()
            print(f"Live catalog: {len(catalog)} GPU types")
        except Exception as e:
            print(f"WARNING: could not pull live catalog ({e}). Using stored prices.")

    only = set(args.only or [])
    if only:
        PODS["pods"][:] = [p for p in PODS["pods"] if p["id"] in only]

    print_plan(catalog)

    if not args.go:
        print("\nNo pods created. Re-run with --go to create them (this will spend money).")
        return 0

    print("\n--go set: creating Community pods in parallel. This starts billing.")
    # Do not put HF_TOKEN into the GraphQL payload unless the operator exports BAKEOFF_PASS_TOKEN=1
    created = []
    with ThreadPoolExecutor(max_workers=len(PODS["pods"]) or 1) as ex:
        futs = [ex.submit(create_one, pod, catalog) for pod in PODS["pods"]]
        for f in as_completed(futs):
            row = f.result()
            created.append(row)
            api = row["api"]
            data = (api.get("data") or {}).get("podFindAndDeployOnDemand") if isinstance(api, dict) else None
            if data and data.get("id"):
                print(f"CREATED {row['pod_id']}: {data['id']} on {row['gpu']['name']}")
            else:
                print(f"FAILED {row['pod_id']}: {json.dumps(api)[:500]}")
    out = ROOT / "research" / "launch_result.json"
    # strip nothing secret; payload has no token by default
    out.write_text(json.dumps(created, indent=2, default=str))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
