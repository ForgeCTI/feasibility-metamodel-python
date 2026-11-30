"""Evaluate the feasibility of the threat steps of a case study with Cypher queries.

For each threat step, in a topological order of followedBy, the script runs:
1. the match of the precondition pattern in the instance graph G (feasibility.yaml);
2. the negative patterns N(x) on the entities of the matches (a control whose type counters the
   TTP protects x);
3. if no unblocked match exists, the match of the pattern relaxed for an extension G+ of G with
   facts whose types are not declared complete (undetermined outcome).
Outcomes are combined with those of the steps in D_P (Kleene logic) and compared with the outcomes
reported in the paper.

    python case_studies/check_feasibility.py cs1 --load                # load, then evaluate
    python case_studies/check_feasibility.py cs1 --variant --load --show-queries
    python case_studies/check_feasibility.py all --load --backend falkordb
"""
from __future__ import annotations

import json

import yaml

from _common import HERE, cases, instance, parser, runner
from metamodel.feasibility import evaluateFeasibility
from metamodel.feasibility.backends import loadModel


def main(argv=None) -> int:
    p = parser(__doc__.splitlines()[0])
    p.add_argument("--load", action="store_true", help="load the case study first (replaces the graph)")
    p.add_argument("--write", action="store_true",
                   help="write the outcomes and the inferred edges of feasible steps into the graph")
    p.add_argument("--show-queries", action="store_true", help="print the Cypher queries and their parameters")
    p.add_argument("--json", action="store_true", help="print the results as JSON")
    args = p.parse_args(argv)
    if args.case == "all" and args.backend == "neo4j":
        raise SystemExit("Neo4j holds one case study at a time: choose a case, or use --backend falkordb.")

    mismatches = 0
    report = {}
    for case in cases(args):
        model, patterns, completeness = instance(case, args.variant)
        expected = (yaml.safe_load((HERE / case / "feasibility.yaml").read_text()).get("expected") or {})
        expected = expected.get("variant" if args.variant else "scenario", {})
        with runner(args, case) as r:
            if args.load:
                loadModel(r, model, clear=True)
            results = evaluateFeasibility(r, patterns, completeness, write=args.write)
        title = f"{case}{' (variant)' if args.variant else ''}"
        report[title] = [{"step": x.step, "ttp": x.ttp, "outcome": x.outcome.label if x.outcome is not None else None,
                          "expected": expected.get(x.step), "reason": x.reason, "matches": x.matches,
                          "blocked_by": x.blocked, "missing": x.missing} for x in results]
        if args.json:
            continue
        print(f"\n{title} - declared complete: {', '.join(completeness) or 'none'}")
        for x in results:
            outcome = x.outcome.label if x.outcome is not None else "no pattern"
            ok = expected.get(x.step) in (None, outcome)
            mismatches += not ok
            print(f"  {x.step:4} {x.ttp or '':10} {outcome:13} {'' if ok else '!= paper: ' + expected[x.step]}")
            if x.matches and x.outcome is not None and x.outcome.label == "feasible":
                print(f"       match: {x.matches[0]}" + (f" (+{len(x.matches) - 1})" if len(x.matches) > 1 else ""))
            if x.blocked:
                print(f"       blocked by: {', '.join(sorted({b['control'] for b in x.blocked}))}")
            if x.missing:
                print(f"       facts to collect (G+): {', '.join(x.missing)}")
            if x.reason:
                print(f"       {x.reason}")
            if args.show_queries:
                for purpose, query, params in x.queries:
                    print(f"       -- {purpose} {json.dumps(params)}\n" + "\n".join("       " + line for line in query.splitlines()))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"\n{mismatches} outcome(s) differ from the paper.")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
