from pathlib import Path

import yaml

PRESETS = Path(__file__).parent / "presets"


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_target_config(ref: str | Path) -> dict:
    """A path to a YAML file, or the name of a built-in preset. A file may set
    `preset: compass` and override only what differs."""
    path = Path(ref)
    if not path.exists():
        path = PRESETS / f"{ref}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"no target config or preset named {ref!r}")
    cfg = yaml.safe_load(path.read_text())
    if preset := cfg.pop("preset", None):
        cfg = _merge(load_target_config(preset), cfg)
    cfg["_dir"] = str(path.parent) if path.parent != PRESETS else "."
    return cfg
