"""Write the API contract to a path or stdout without starting the app lifespan."""
import argparse
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    args = parser.parse_args()
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["TIDE_AUTH_ENABLED"] = "true"  # Include the optional login endpoints in the client contract.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.main import app

    contract = json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(contract, encoding="utf-8", newline="\n")
    else:
        sys.stdout.buffer.write(contract.encode("utf-8"))


if __name__ == "__main__":
    main()
