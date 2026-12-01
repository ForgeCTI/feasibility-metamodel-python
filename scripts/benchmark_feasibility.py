"""Run-times of the feasibility evaluation on synthetic instances of growing size.

Each synthetic instance replicates k times the defended environment of a case study, i.e. its
a-priori instance-specific entities (organization, infrastructure, nodes, users, accounts, ...) and
the local vulnerabilities, with their relationships; the threat (actor, steps, TTPs, tools) and the
generic concepts are not replicated. The evaluation of every threat step is timed.

    python scripts/benchmark_feasibility.py --backend falkordb --sizes 1 10 100
    python scripts/benchmark_feasibility.py --backend neo4j --password secret --sizes 1 10 100 1000
"""
from __future__ import annotations

import argparse
import copy
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from metamodel.feasibility import evaluateFeasibility, loadPatterns  # noqa: E402
from metamodel.feasibility.backends import falkordbRunner, loadModel, neo4jRunner, withoutInferred  # noqa: E402
from metamodel.io.serialization import data_to_model  # noqa: E402
from metamodel.io.variants import applyVariantData  # noqa: E402

CASES = ["motivating_example", "cs1", "cs2", "cs3", "cs4", "cs5"]
LOCAL_POSTERIORI = {"HumanVulnerability", "ConfigVulnerability"}


def replicate(data: dict, k: int) -> dict:
    """Scenario data with the defended environment replicated k times (copy i > 0 gets ids '<id>~i')."""
    model = data_to_model(data).model
    local = {e.id for e in model.entities if type(e).knowledge_class == "system" or e.type in LOCAL_POSTERIORI}
    out = copy.deepcopy(data)
    for i in range(1, k):
        rename = lambda ref: f"{ref}~{i}" if ref in local else ref  # noqa: E731
        for e in data["entities"]:
            if e["id"] in local:
                out["entities"].append({**e, "id": rename(e["id"]), "name": f"{e['name']} ({i})"})
        for j, r in enumerate(data["relationships"]):
            if r["source"] in local or r["target"] in local:
                copy_r = {**r, "source": rename(r["source"]), "target": rename(r["target"])}
                copy_r.pop("id", None)
                if "privilege_level" in r:
                    copy_r["privilege_level"] = rename(r["privilege_level"])
                out["relationships"].append(copy_r)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--sizes", type=int, nargs="+", default=[1, 10, 100])
    p.add_argument("--cases", nargs="+", default=CASES, choices=CASES)
    p.add_argument("--backend", choices=["neo4j", "falkordb"], default="falkordb")
    p.add_argument("--uri", default="neo4j://localhost:7687")
    p.add_argument("--user", default="neo4j")
    p.add_argument("--password", default="password")
    p.add_argument("--falkordb-path", default=str(ROOT / "case_studies" / "output" / "benchmark.db"))
    p.add_argument("-o", "--output", help="CSV file for the results")
    args = p.parse_args(argv)

    rows = []
    for case in args.cases:
        folder = ROOT / "case_studies" / case
        patterns = loadPatterns(folder / "feasibility.yaml")
        for variant in (False, True):
            data = yaml.safe_load((folder / "scenario.yaml").read_text())
            if variant:
                data = applyVariantData(data, yaml.safe_load((folder / "variant.yaml").read_text()))
            completeness = list((data.get("metadata") or {}).get("completeness") or [])
            for k in args.sizes:
                model = data_to_model(replicate(data, k)).model
                withoutInferred(model, patterns)
                if args.backend == "falkordb":
                    Path(args.falkordb_path).parent.mkdir(parents=True, exist_ok=True)
                    ctx = falkordbRunner(args.falkordb_path, graph=f"bench_{case}_{variant}_{k}")
                else:
                    ctx = neo4jRunner(args.uri, args.user, args.password)
                with ctx as runner:
                    loadModel(runner, model, clear=True)
                    start = time.perf_counter()
                    results = evaluateFeasibility(runner, patterns, completeness)
                    elapsed = time.perf_counter() - start
                    queries = sum(len(r.queries) for r in results)
                row = {"case": case, "variant": variant, "k": k, "nodes": len(model.entities),
                       "edges": len(model.relationships), "steps": len(results), "queries": queries,
                       "seconds": round(elapsed, 3),
                       "outcomes": " ".join(f"{r.step}:{r.outcome.label[0] if r.outcome is not None else '-'}" for r in results)}
                rows.append(row)
                print(f"{case:18} {'variant ' if variant else 'original'} k={k:<5} nodes={row['nodes']:<6} "
                      f"edges={row['edges']:<6} queries={queries:<4} {elapsed:8.3f}s  {row['outcomes']}", flush=True)
    if args.output:
        with open(args.output, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())