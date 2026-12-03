"""mapgen command line.

    python -m mapgen generate --from <map|folder|list.txt> [--size] [--players] [--underground]
                              [--water] [--factions] [--seed] --out out.h3m [--template-out t.h3t]
    python -m mapgen profile  <maps...> [--out profile.json]
    python -m mapgen validate <maps...> [--generated]
    python -m mapgen metrics  <maps...> [--check]
    python -m mapgen template <file.h3t...> [--roundtrip] [--show]
"""
import sys

COMMANDS = {
    "generate": "mapgen.generate",
    "profile": "mapgen.profile",
    "validate": "mapgen.validate",
    "metrics": "mapgen.metrics",
    "template": "mapgen.template",
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    import importlib
    mod = importlib.import_module(COMMANDS[argv[0]])
    return mod.main(argv[1:])


if __name__ == "__main__":
    sys.exit(main())
