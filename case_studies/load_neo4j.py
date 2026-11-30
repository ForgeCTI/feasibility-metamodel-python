"""Load a case study (optionally with its variant) into Neo4j.

The instance is loaded as the input of the evaluation: the edges from the threat steps to local
entities, which the evaluation infers, are left out (check_feasibility.py --write adds them back).
Neo4j holds one case study at a time: the Entity nodes of the database are replaced.

    python case_studies/load_neo4j.py cs1 --uri bolt://localhost:7687 --user neo4j --password secret
    python case_studies/load_neo4j.py cs1 --variant
    python case_studies/load_neo4j.py all --backend falkordb      # embedded FalkorDB Lite, no server
"""
from __future__ import annotations

from _common import cases, instance, parser, runner
from metamodel.feasibility.backends import loadModel


def main(argv=None) -> int:
    args = parser(__doc__.splitlines()[0]).parse_args(argv)
    if args.case == "all" and args.backend == "neo4j":
        raise SystemExit("Neo4j holds one case study at a time: choose a case, or use --backend falkordb.")
    for case in cases(args):
        model, _, completeness = instance(case, args.variant)
        with runner(args, case) as r:
            counts = loadModel(r, model, clear=True)
        print(f"{case}{' (variant)' if args.variant else ''}: loaded {counts['nodes']} nodes and "
              f"{counts['relationships']} relationships; declared complete: {', '.join(completeness) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
