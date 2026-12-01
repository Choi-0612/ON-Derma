import argparse
import json
from pathlib import Path

from ai.pipeline import Pipeline
from backend.config import settings
from backend.db import make_database
from backend.schemas import Profile


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("profile", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    profile = Profile.model_validate_json(args.profile.read_text())
    factory = make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite")
    result = Pipeline(factory).run(profile, lambda phase: print(phase, flush=True))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text)

