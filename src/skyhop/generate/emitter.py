import re
from pathlib import Path

import hcl2

from skyhop.mapping.engine import MappedResource, Ref

_PROVISIONER_PATTERN = re.compile(r"(local|remote)-exec", re.IGNORECASE)
_HARD_CODED_PASSWORD_PATTERN = re.compile(r"(?m)^\s*password\s*=")


def emit(mapped_resources: list[MappedResource], out_dir: str | Path) -> list[Path]:
    """Write one .tf file per mapped resource into out_dir, return the paths written."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for mapped in mapped_resources:
        local_name = mapped.source_id.split(".", 1)[1]
        doc = hcl2.Builder()
        doc.block(
            "resource",
            labels=[_quote(mapped.terraform_type), _quote(local_name)],
            **{key: _as_hcl_value(value) for key, value in mapped.attributes.items()},
        )
        text = hcl2.dumps(doc.build())
        # filename keys on terraform_type + local_name, not local_name alone:
        # two different GCP resources (e.g. a subnet and a DNS zone) can share
        # a local name, and local_name-only filenames silently overwrote one.
        path = out_dir / f"{mapped.terraform_type}_{local_name}.tf"
        _assert_safe(text, path)
        path.write_text(text)
        written.append(path)
    return written


def _assert_safe(text: str, path: Path) -> None:
    """goal.md SS13: no local-exec/remote-exec provisioners, no hard-coded secrets."""
    if _PROVISIONER_PATTERN.search(text):
        raise ValueError(f"{path}: local-exec/remote-exec provisioners are never allowed")
    if _HARD_CODED_PASSWORD_PATTERN.search(text):
        raise ValueError(f"{path}: a hard-coded 'password' attribute is never allowed")


def _quote(value: str) -> str:
    """Embed literal quote characters, hcl2's convention for a string literal."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _as_hcl_value(value: object) -> object:
    """A Ref is a raw expression (left as-is); any other string is a literal."""
    if isinstance(value, Ref):
        return str(value)
    if isinstance(value, str):
        return _quote(value)
    return value
