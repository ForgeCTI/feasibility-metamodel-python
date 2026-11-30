"""Shared command-line handling of the case-study scripts."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))  # run from a clone without installing the package

from metamodel.feasibility import loadPatterns  # noqa: E402
from metamodel.feasibility.backends import falkordbRunner, neo4jRunner, withoutInferred  # noqa: E402
from metamodel.io.variants import loadVariant  # noqa: E402
from metamodel.io.yamlParser import loadYamlScenario  # noqa: E402

CASES = ["motivating_example", "cs1", "cs2", "cs3", "cs4", "cs5"]


def parser(description: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=description)
    p.add_argument("case", choices=CASES + ["all"], help="case study (folder name), or all")
    p.add_argument("--variant", action="store_true", help="apply the variant of the case study (variant.yaml)")
    db = p.add_argument_group("database")
    db.add_argument("--backend", choices=["neo4j", "falkordb"], default="neo4j",
                    help="neo4j (default) or falkordb, i.e. embedded FalkorDB Lite (pip install falkordblite)")
    db.add_argument("--uri", default=os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    db.add_argument("--user", default=os.environ.get("NEO4J_USER", "neo4j"))
    db.add_argument("--password", default=os.environ.get("NEO4J_PASSWORD", "password"))
    db.add_argument("--database", default=os.environ.get("NEO4J_DATABASE"), help="Neo4j database (default: the server's)")
    db.add_argument("--falkordb-path", default=str(HERE / "output" / "falkordb.db"), help="FalkorDB Lite database file")
    return p


def cases(args) -> list[str]:
    return CASES if args.case == "all" else [args.case]


def instance(case: str, variant: bool):
    """Model of a case study (with its variant) as input of the evaluation, i.e. without the
    edges that the evaluation infers, and its completeness set C."""
    folder = HERE / case
    model = (loadVariant(folder / "scenario.yaml", folder / "variant.yaml") if variant
             else loadYamlScenario(folder / "scenario.yaml"))
    patterns = loadPatterns(folder / "feasibility.yaml")
    withoutInferred(model, patterns)
    return model, patterns, list(model.metadata.get("completeness") or [])


def runner(args, case: str):
    """Runner on the database: one Neo4j database, or one FalkorDB graph per case study."""
    if args.backend == "falkordb":
        Path(args.falkordb_path).parent.mkdir(parents=True, exist_ok=True)
        return falkordbRunner(args.falkordb_path, graph=case)
    return neo4jRunner(args.uri, args.user, args.password, args.database)
