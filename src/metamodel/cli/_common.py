from __future__ import annotations

import sys

from metamodel.core.Exceptions import MetamodelError
from metamodel.io.formats import FORMATS_IN, detect_format, loadModel


def add_input(parser, *, name: str = "path") -> None:
    parser.add_argument(name, help="scenario file (json, yaml, graphml, STIX bundle, draw.io) or CSV directory")
    parser.add_argument("--from", dest="input_format", choices=FORMATS_IN, help="input format (default: from the extension)")
    parser.add_argument("--lenient", action="store_true", help="skip unknown types and attributes instead of failing")
    parser.add_argument("--variant", metavar="FILE", help="variant file (YAML or JSON) applied to a JSON or YAML scenario")


def load(args):
    if getattr(args, "variant", None):
        fmt = args.input_format or detect_format(args.path)
        if fmt not in ("json", "yaml"):
            raise ValueError("--variant needs a JSON or YAML scenario.")
        from metamodel.io.variants import loadVariant
        return loadVariant(args.path, args.variant, strict=not args.lenient)
    return loadModel(args.path, args.input_format, strict=not args.lenient)


def fail(message: str, code: int = 2) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


ERRORS = (MetamodelError, OSError, ValueError, TypeError, ImportError, KeyError)
