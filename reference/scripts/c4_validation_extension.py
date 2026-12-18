"""Additive, bounded full-domain execution evidence for the accepted C4 circuit.

The extension consumes the immutable C4 producer and never changes its circuit,
budgets, frozen authority, or canonical artifacts.  A bit-sliced permutation
executor evaluates the admitted X/CX/CCX-derived tuple program over a bounded
lane set while retaining actual query-span observations for every lane.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import platform
import re
import shutil
import stat
import sys
import tempfile
import time
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Iterable, Iterator, Sequence

from scripts import b2_exact_maxima_chain as b2
from scripts import c3_reversible_reuse as c3
from scripts import c4_local_maximum as c4
from scripts import c2_structured_arithmetic as c2


SCHEMA_VERSION = "c4-validation-extension-v1"
POLICIES = tuple(c3.POLICIES)
MAX_IDENTITIES = 3_300
MAX_POINTS_PER_LANE = 256
MAX_GATE_LANE_STEPS = 12_000_000_000
MAX_PROOF_GATE_VISITS = 1_000_000_000
MAX_OUTPUT_BYTES = 2 * 1024 * 1024 * 1024
MAX_SERIALIZED_BUFFER_BYTES = 8 * 1024 * 1024
A3_MEMORY_CAP_BYTES = 4 * 1024 * 1024 * 1024
A3_HOST_RESERVE_BYTES = 2 * 1024 * 1024 * 1024
_NUMERIC_CONTRACT_VERSION = "c4-support-query-physical-ranges-v1"
CANONICAL_MANIFEST = Path("artifacts/c4_validation_extension.json")
CANONICAL_SHARDS = Path("artifacts/c4_validation_extension")
CANONICAL_MARKDOWN = Path("c4_validation_extension.md")
SOURCE_BINDINGS = (
    "scripts/c4_validation_extension.py",
    "scripts/c4_extension_authority.py",
    "tests/test_c4_validation_extension.py",
)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                      allow_nan=False) + "\n"


def _json_line(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                       sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def _assert_text(data: bytes, label: str) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{label} must be UTF-8 without BOM")
    if b"\r" in data or not data.endswith(b"\n") or data.endswith(b"\n\n"):
        raise ValueError(f"{label} must use LF and exactly one final newline")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} must be valid UTF-8") from exc


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _source_binding_paths() -> tuple[str, ...]:
    names = set(SOURCE_BINDINGS)
    names.update(c4._C4_SOURCE_BINDINGS)
    names.update(c3._C3_SOURCE_BINDINGS)
    names.update(("artifacts/c3_reversible_reuse.json", "c3_reversible_reuse.md"))
    return tuple(sorted(names, key=lambda name: name.encode("utf-8")))


def _reject_linked_source_paths(root: Path) -> None:
    """Check lexical source components before any resolve/open/hash operation."""
    lexical_root = Path(os.path.abspath(Path(root)))
    root_metadata = lexical_root.lstat()
    if (stat.S_ISLNK(root_metadata.st_mode)
            or getattr(root_metadata, "st_file_attributes", 0) & 0x400
            or not stat.S_ISDIR(root_metadata.st_mode)):
        raise ValueError("repository root must be an unlinked directory before source validation")
    for name in _source_binding_paths():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"source binding is not a confined relative path: {name}")
        current = lexical_root
        for index, part in enumerate(relative.parts):
            current = current / part
            metadata = current.lstat()
            if (stat.S_ISLNK(metadata.st_mode)
                    or getattr(metadata, "st_file_attributes", 0) & 0x400):
                raise ValueError(f"source binding contains a link/reparse component: {name}")
            is_leaf = index == len(relative.parts) - 1
            if is_leaf and not stat.S_ISREG(metadata.st_mode):
                raise ValueError(f"source binding is not a regular file: {name}")
            if not is_leaf and not stat.S_ISDIR(metadata.st_mode):
                raise ValueError(f"source binding ancestor is not a directory: {name}")


def _strict_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{label} must be a strict integer")
    return value


def _root(root: Path) -> Path:
    lexical_root = Path(os.path.abspath(Path(root)))
    module_origin = Path(os.path.abspath(__file__))
    expected_origin = lexical_root / SOURCE_BINDINGS[0]
    spec_origin = getattr(globals().get("__spec__"), "origin", None)
    # Reject external/shadow roots before resolving or traversing any candidate path.
    if os.path.normcase(str(lexical_root)) != os.path.normcase(str(module_origin.parent.parent)):
        raise ValueError("extension root must be the project containing its canonical module")
    if (not isinstance(spec_origin, str)
            or os.path.normcase(str(module_origin)) != os.path.normcase(str(expected_origin))
            or os.path.normcase(os.path.abspath(spec_origin)) != os.path.normcase(str(expected_origin))):
        raise ValueError("extension must run from its canonical repository module")
    _reject_linked_source_paths(lexical_root)
    resolved = c4._require_c4_repository_root(lexical_root)
    if os.path.normcase(str(lexical_root)) != os.path.normcase(str(resolved)):
        raise ValueError("repository root must use its canonical lexical path")
    _reject_linked_source_paths(resolved)
    if module_origin.resolve() != expected_origin.resolve():
        raise ValueError("extension module source resolves outside its canonical repository path")
    return resolved


def _validate_module_origins(root: Path) -> dict[str, dict[str, str]]:
    """Reject any loaded project module whose file/origin is shadowed or linked."""
    inventory: dict[str, dict[str, str]] = {}
    for loaded_name, module in sorted(sys.modules.items(), key=lambda item: item[0].encode("utf-8")):
        if module is None:
            continue
        spec = getattr(module, "__spec__", None)
        name = loaded_name
        if loaded_name == "__main__" and getattr(spec, "name", None) == "scripts.c4_validation_extension":
            name = "scripts.c4_validation_extension"
        if not (name == "scripts" or name.startswith("scripts.")):
            continue
        raw_file = getattr(module, "__file__", None)
        raw_spec = getattr(spec, "origin", None)
        if raw_file is None and raw_spec in (None, "namespace"):
            continue
        if not isinstance(raw_file, str) or not isinstance(raw_spec, str):
            raise ValueError(f"loaded project module {name} lacks a concrete file and spec origin")
        lexical_file = Path(os.path.abspath(raw_file))
        lexical_spec = Path(os.path.abspath(raw_spec))
        if os.path.normcase(str(lexical_file)) != os.path.normcase(str(lexical_spec)):
            raise ValueError(f"loaded project module {name} file/spec origin mismatch")
        try:
            relative = lexical_file.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"loaded project module {name} shadows its source outside the repository") from exc
        suffix = name.split(".")[1:]
        module_stem = root / "scripts" / Path(*suffix) if suffix else root / "scripts"
        permitted_sources = {module_stem.with_suffix(".py"), module_stem / "__init__.py"}
        if lexical_file not in permitted_sources:
            raise ValueError(f"loaded project module {name} does not map to its exact canonical source name")
        current = root
        for part in relative.parts:
            current = current / part
            if current.exists() or current.is_symlink():
                metadata = current.lstat()
                if (stat.S_ISLNK(metadata.st_mode)
                        or getattr(metadata, "st_file_attributes", 0) & 0x400):
                    raise ValueError(f"loaded project module {name} path contains a link/reparse point")
        resolved_file = lexical_file.resolve()
        if resolved_file != lexical_file or not resolved_file.is_file():
            raise ValueError(f"loaded project module {name} does not resolve to a regular in-repository source")
        inventory[name] = {"path": relative.as_posix(), "sha256": _file_sha256(resolved_file)}
    required = {
        "scripts.c2_structured_arithmetic", "scripts.c3_reversible_reuse",
        "scripts.c4_local_maximum", "scripts.b2_exact_maxima_chain",
        "scripts.c4_validation_extension", "scripts.c4_extension_authority",
    }
    if not required.issubset(inventory):
        raise ValueError("one or more required C2/C3/C4/B2/extension modules are not loaded from the project")
    return inventory


def _safe_project_path(root: Path, path: Path, *, allow_tmp: bool = False) -> Path:
    raw_parts = Path(path).parts
    if ".." in raw_parts:
        raise ValueError("extension output path must not contain parent traversal")
    requested = Path(os.path.abspath(path if path.is_absolute() else root / path))
    try:
        lexical_relative = requested.relative_to(root)
    except ValueError as exc:
        raise ValueError("extension output path lexically escapes the repository") from exc
    current = root
    for part in lexical_relative.parts:
        current = current / part
        if current.exists() or current.is_symlink():
            metadata = current.lstat()
            if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & 0x400:
                raise ValueError(f"extension output path contains a link/reparse point: {current}")
    resolved = requested.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("extension output path escapes the repository") from exc
    shard_file = (relative.parent == CANONICAL_SHARDS
                  and relative.name.endswith(".jsonl")
                  and re.fullmatch(r"[A-Za-z0-9_-]+\.jsonl", relative.name) is not None)
    allowed = relative in (CANONICAL_MANIFEST, CANONICAL_MARKDOWN, CANONICAL_SHARDS) or shard_file
    if (relative.parts[:2] == ("artifacts", "c4_validation_extension")
            and len(relative.parts) == 3 and relative.name.endswith(".jsonl")
            and re.fullmatch(r"[A-Za-z0-9_-]+\.jsonl", relative.name) is not None):
        allowed = True
    if (allow_tmp and relative.parts[:1] == ("tmp",) and len(relative.parts) >= 2
            and relative.parts[1].startswith("c4_ext_")
            and all(part not in ("", ".", "..") for part in relative.parts[2:])):
        allowed = True
    if requested.exists() and not requested.is_dir() and requested.lstat().st_nlink > 1:
        raise ValueError("extension output destination has multiple hard links")
    if not allowed:
        raise ValueError("extension output must be canonical or under tmp/c4_ext_*")
    return resolved


def _validate_tmp_root(root: Path) -> Path:
    """Require the repository tmp directory and every existing ancestor to be unlinked."""
    requested = root / "tmp"
    current = root
    for part in ("tmp",):
        current = current / part
        if current.exists() or current.is_symlink():
            metadata = current.lstat()
            if (stat.S_ISLNK(metadata.st_mode)
                    or getattr(metadata, "st_file_attributes", 0) & 0x400):
                raise ValueError("extension requires an unlinked repository tmp directory")
    if not requested.is_dir() or requested.resolve(strict=True) != requested:
        raise ValueError("extension requires the repository's existing unlinked tmp directory")
    return requested


def _validate_owned_stage(root: Path, stage_dir: Path) -> Path:
    stage = _safe_project_path(root, Path(stage_dir), allow_tmp=True)
    relative = stage.relative_to(root)
    if (len(relative.parts) != 3 or relative.parts[0] != "tmp"
            or not relative.parts[1].startswith("c4_ext_") or relative.parts[2] != "stage"):
        raise ValueError("extension staging must be beneath a fresh owned tmp/c4_ext_* directory")
    _validate_tmp_root(root)
    owner = stage.parent
    if not owner.exists() or not owner.is_dir():
        raise ValueError("extension staging owner must already exist as a real tmp directory")
    owner_metadata = owner.lstat()
    if (stat.S_ISLNK(owner_metadata.st_mode)
            or getattr(owner_metadata, "st_file_attributes", 0) & 0x400):
        raise ValueError("extension staging owner must not be linked or reparseable")
    if any(child != stage for child in owner.iterdir()):
        raise ValueError("extension staging owner must be fresh and contain no unrelated entries")
    if stage.exists():
        if not stage.is_dir():
            raise ValueError("extension staging path must be a directory")
        if any(stage.iterdir()):
            raise ValueError("extension staging directory must be fresh and empty")
    return stage


def _accepted_c4(root: Path) -> tuple[dict[str, Any], dict[str, Any], bytes, bytes]:
    """Check real frozen/C3/C4 authority before any corpus execution or write."""
    _, frozen = c4._accepted_authority(root)
    json_path, markdown_path = root / "artifacts/c4_local_maximum.json", root / "c4_local_maximum.md"
    before = (json_path.stat().st_mtime_ns, markdown_path.stat().st_mtime_ns)
    c4_json, c4_markdown = json_path.read_bytes(), markdown_path.read_bytes()
    accepted_c4 = c4._validate_stored_pair(c4_json, c4_markdown, root)
    if (json_path.stat().st_mtime_ns, markdown_path.stat().st_mtime_ns) != before:
        raise ValueError("accepted C4 authority validation changed canonical mtimes")
    return accepted_c4, frozen, c4_json, c4_markdown


def _validate_live_authority(root: Path) -> dict[str, Any]:
    """Validate immutable authority before creating any extension-owned staging."""
    source_before = _source_hashes(root)
    parse_start = _process_peak_bytes()
    accepted, _frozen, c4_json, c4_markdown = _accepted_c4(root)
    parse_peak = _process_peak_bytes()
    if _source_hashes(root) != source_before:
        raise ValueError("extension/upstream source bindings changed during live authority validation")
    proof_schemas = {
        "dense_and_transpilation_proofs": accepted.get("dense_and_transpilation_proofs"),
        "coherent_full_wrapper_proof": accepted.get("coherent_full_wrapper_proof"),
    }
    if any(type(value) is not dict for value in proof_schemas.values()):
        raise ValueError("accepted C4 authority lacks required proof output schemas")
    result = {
        "accepted_authority": {
            "c4_status": accepted.get("status"),
            "c4_json_sha256": _sha256(c4_json),
            "c4_markdown_sha256": _sha256(c4_markdown),
            "c3_authority": accepted.get("accepted_C3_artifacts"),
            "frozen_A7_context": accepted.get("frozen_A7_context"),
        },
        "source_sha256_before": source_before,
        "proof_schemas": proof_schemas,
        "authority_parse_start_peak_bytes": parse_start,
        "authority_parse_peak_bytes": parse_peak,
    }
    del accepted, _frozen, c4_json, c4_markdown
    return result


def _source_hashes(root: Path) -> dict[str, str]:
    _reject_linked_source_paths(root)
    hashes = dict(c4._source_hashes(root))
    for name in SOURCE_BINDINGS:
        hashes[name] = _file_sha256(root / name)
    return dict(sorted(hashes.items(), key=lambda item: item[0].encode("utf-8")))


def _process_peak_bytes() -> int:
    """Read this process's OS peak; fail closed if the pinned host cannot report it."""
    if os.name == "nt":
        import ctypes

        class _ProcessMemoryCountersEx(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t),
            ]

        counters = _ProcessMemoryCountersEx()
        counters.cb = ctypes.sizeof(counters)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_current_process = kernel32.GetCurrentProcess
        get_current_process.argtypes = []
        get_current_process.restype = ctypes.c_void_p
        get_process_memory_info = psapi.GetProcessMemoryInfo
        get_process_memory_info.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_ProcessMemoryCountersEx), ctypes.c_ulong,
        ]
        get_process_memory_info.restype = ctypes.c_int
        ok = psapi.GetProcessMemoryInfo(
            get_current_process(), ctypes.byref(counters), counters.cb,
        )
        if not ok:
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
        return int(max(counters.PeakWorkingSetSize, counters.PeakPagefileUsage))
    try:
        import resource
    except ImportError as exc:
        raise RuntimeError("process peak memory is unavailable on this host") from exc
    raw = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return raw if sys.platform == "darwin" else raw * 1024


def _lexically_within_path(candidate: str, parent: str) -> bool:
    """Return lexical containment without resolving or statting either path."""
    candidate_norm = os.path.normcase(os.path.abspath(candidate))
    parent_norm = os.path.normcase(os.path.abspath(parent))
    try:
        return os.path.commonpath((candidate_norm, parent_norm)) == parent_norm
    except ValueError:
        return False


def _reject_unbound_loaded_origins_before_runtime_walk(root: Path) -> None:
    """Reject obviously out-of-scope loaded origins before C4 scans runtime trees.

    This preflight is intentionally metadata-only: it examines strings already
    present on ``sys.modules`` objects and uses lexical path normalization only.
    In particular, it rejects the base interpreter's excluded
    ``Lib/site-packages`` subtree before the inherited C4 walker can even lstat
    that directory. Exact selected-file membership is checked after C4 returns
    the bound runtime manifest.
    """
    repository_root = os.path.abspath(os.fspath(root))
    venv_root = os.path.abspath(sys.prefix)
    base_root = os.path.abspath(sys.base_prefix)
    excluded_base_packages = os.path.join(base_root, "Lib", "site-packages")
    candidate_roots = (repository_root, venv_root, base_root)

    for name, module in sorted(sys.modules.items(), key=lambda item: item[0].encode("utf-8")):
        if module is None:
            continue
        spec = getattr(module, "__spec__", None)
        origins = (
            ("__file__", getattr(module, "__file__", None)),
            ("__spec__.origin", getattr(spec, "origin", None)),
        )
        for label, raw_origin in origins:
            if raw_origin in (None, "built-in", "frozen", "namespace"):
                continue
            if not isinstance(raw_origin, str):
                raise ValueError(
                    f"imported module {name} has a non-string {label} outside the exact bound project/runtime file set"
                )
            lexical_origin = os.path.abspath(raw_origin)
            if _lexically_within_path(lexical_origin, excluded_base_packages):
                raise ValueError(
                    f"imported module {name} originates outside the exact bound project/runtime file set"
                )
            if not any(_lexically_within_path(lexical_origin, candidate)
                       for candidate in candidate_roots):
                raise ValueError(
                    f"imported module {name} originates outside the exact bound project/runtime file set"
                )


def _runtime_inventory(root: Path) -> dict[str, Any]:
    _reject_unbound_loaded_origins_before_runtime_walk(root)
    # Platform inspection can lazily import the host text codec. Capture it
    # before enumerating modules so this inventory includes its own dependencies.
    platform_metadata = {
        "system": platform.system(), "release": platform.release(),
        "version": platform.version(), "machine": platform.machine(),
        "architecture": platform.architecture()[0],
    }
    runtime = c4._runtime_tree_binding(root)
    modules = _validate_module_origins(root)
    repository_root = root.resolve(strict=True)
    venv_root = (root / ".venv-a3").resolve(strict=True)
    base_root = Path(runtime["base_runtime"]["base_prefix"]).resolve(strict=True)
    selected_runtime_paths: dict[str, Path] = {}
    for row in runtime["file_manifest"]:
        relative = Path(row["path"])
        if relative.parts[:1] == (".venv-a3",):
            selected = repository_root.joinpath(*relative.parts)
        elif relative.parts[:1] == ("base_runtime",):
            selected = base_root.joinpath(*relative.parts[1:])
        else:
            raise ValueError("C4 runtime manifest contains an unsupported selected path")
        selected_runtime_paths[os.path.normcase(str(selected))] = selected
    imported = []
    loaded_native = []
    seen_origins: set[tuple[str, str]] = set()
    for name, module in sorted(sys.modules.items(), key=lambda item: item[0].encode("utf-8")):
        if module is None:
            continue
        spec = getattr(module, "__spec__", None)
        raw = getattr(module, "__file__", None) or getattr(spec, "origin", None)
        if raw is None or raw in ("built-in", "frozen", "namespace"):
            continue
        if not isinstance(raw, str):
            raise ValueError(f"imported module {name} has a non-string source origin")
        lexical = Path(os.path.abspath(raw))
        origin_key = (name, os.path.normcase(str(lexical)))
        if origin_key in seen_origins:
            continue
        seen_origins.add(origin_key)
        repository_module = lexical == repository_root or repository_root in lexical.parents
        selected_runtime_path = selected_runtime_paths.get(os.path.normcase(str(lexical)))
        if not repository_module and selected_runtime_path is None:
            raise ValueError(f"imported module {name} originates outside the exact bound project/runtime file set")
        if repository_module:
            permitted_root = repository_root
            relative = lexical.relative_to(repository_root)
        else:
            permitted_root = venv_root if lexical == venv_root or venv_root in lexical.parents else base_root
            relative = lexical.relative_to(permitted_root)
        current = permitted_root
        for part in relative.parts:
            current = current / part
            if current.exists() or current.is_symlink():
                metadata = current.lstat()
                if (stat.S_ISLNK(metadata.st_mode)
                        or getattr(metadata, "st_file_attributes", 0) & 0x400):
                    raise ValueError(f"imported module {name} path contains a link/reparse point")
        resolved = lexical.resolve(strict=True)
        if resolved != lexical or not resolved.is_file():
            raise ValueError(f"imported module {name} does not resolve to a regular bound source")
        prefix = ("repository" if repository_module else
                  "venv" if permitted_root == venv_root else "base_runtime")
        imported.append({
            "name": name, "path_scope": prefix, "path": relative.as_posix(),
            "sha256": _file_sha256(resolved),
        })
        if resolved.suffix.casefold() in (".pyd", ".dll", ".so", ".dylib"):
            selected_row = None
            for row in runtime["file_manifest"]:
                parts = Path(row["path"]).parts
                if parts[:1] == (".venv-a3",):
                    selected = repository_root.joinpath(*parts)
                elif parts[:1] == ("base_runtime",):
                    selected = base_root.joinpath(*parts[1:])
                else:
                    continue
                if os.path.normcase(str(selected)) == os.path.normcase(str(resolved)):
                    selected_row = row
                    break
            if selected_row is None:
                raise ValueError(f"loaded native module {name} is not an exact selected runtime file")
            loaded_native.append({
                "name": name, "path_scope": prefix, "path": relative.as_posix(),
                "size_bytes": selected_row["size_bytes"],
                "sha256": selected_row["sha256"],
            })
    return {
        "runtime_tree_binding": runtime,
        "loaded_project_modules": modules,
        "loaded_imported_modules": imported,
        "loaded_native_module_metadata": loaded_native,
        "python": {
            "implementation": sys.implementation.name,
            "version": sys.version,
            "executable": str(Path(sys.executable).resolve().relative_to((root / ".venv-a3").resolve())),
            "prefix": str(Path(sys.prefix).resolve().relative_to(root.resolve())),
            "base_prefix": str(Path(sys.base_prefix).resolve()),
        },
        "platform": platform_metadata,
        "boundary": (
            "The selected .venv-a3 and C4-approved base CPython file tree are byte-bound. OS/driver/system DLLs and the native loader search state are metadata only and are not traversed or hashed."
        ),
        "recreation_inputs": {
            "requirements_files": [
                name for name in ("environment_spec.json", "requirements-a3.txt")
                if (root / name).is_file()
            ],
            "recipe": (
                "Use the already-provisioned .venv-a3 only; verify its exact globally sorted file manifest against runtime_tree_binding. "
                "environment_spec.json and requirements-a3.txt, when present, are descriptive inputs only. No installation, lockfile, "
                "container, or reproducible OS image is claimed."
            ),
        },
    }


def _validate_output_paths(root: Path, manifest_path: Path,
                           markdown_path: Path, shard_dir: Path) -> tuple[Path, Path, Path]:
    manifest = _safe_project_path(root, manifest_path, allow_tmp=True)
    markdown = _safe_project_path(root, markdown_path, allow_tmp=True)
    shards = _safe_project_path(root, shard_dir, allow_tmp=True)
    canonical_manifest = (root / CANONICAL_MANIFEST).resolve()
    canonical_markdown = (root / CANONICAL_MARKDOWN).resolve()
    canonical_shards = (root / CANONICAL_SHARDS).resolve()
    def canonical_or_tmp(path: Path, canonical: Path) -> bool:
        if path == canonical:
            return True
        try:
            relative = path.relative_to(root)
        except ValueError:
            return False
        return (len(relative.parts) >= 2 and relative.parts[0] == "tmp"
                and relative.parts[1].startswith("c4_ext_"))
    if not canonical_or_tmp(manifest, canonical_manifest):
        raise ValueError("manifest role must use the canonical manifest or an owned tmp/c4_ext_* path")
    if not canonical_or_tmp(markdown, canonical_markdown):
        raise ValueError("Markdown role must use the canonical report or an owned tmp/c4_ext_* path")
    if not canonical_or_tmp(shards, canonical_shards):
        raise ValueError("shard-directory role must use the canonical directory or an owned tmp/c4_ext_* path")
    roles = [manifest, markdown, shards]
    noncanonical = [path for path, canonical in zip(
        roles, (canonical_manifest, canonical_markdown, canonical_shards)
    ) if path != canonical]
    if noncanonical:
        roots = {(path.relative_to(root).parts[:2]) for path in noncanonical}
        if len(roots) != 1 or len(noncanonical) != 3:
            raise ValueError("all three noncanonical output roles must share one owned tmp/c4_ext_* directory")
        if any(path.relative_to(root).parts[1] != next(iter(roots))[1] for path in noncanonical):
            raise ValueError("temporary output roles must share one unique c4_ext_* owner directory")
    if len({manifest, markdown, shards}) != 3:
        raise ValueError("extension manifest, Markdown, and shard directory paths must be distinct roles")
    if manifest == shards or markdown == shards or shards in (manifest.parents if manifest.parent else ()):
        raise ValueError("extension shard directory collides with an output file path")
    if manifest in shards.parents or markdown in shards.parents:
        raise ValueError("extension output file is an ancestor of the shard directory")
    if shards in markdown.parents:
        raise ValueError("extension Markdown file must not be nested under the shard directory")
    if manifest == markdown or manifest in markdown.parents or markdown in manifest.parents:
        raise ValueError("extension manifest and Markdown paths collide")
    if manifest.exists() and manifest.is_dir() or markdown.exists() and markdown.is_dir():
        raise ValueError("extension manifest and Markdown destinations must be regular files")
    if shards.exists() and not shards.is_dir():
        raise ValueError("extension shard destination must be a directory")
    return manifest, markdown, shards


def _program_admit(program: Any, num_qubits: Any, label: str) -> dict[str, int]:
    """Strictly validate every admitted native permutation tuple up front."""
    width = _strict_int(num_qubits, f"{label} qubit count")
    if not 1 <= width <= 1024 or type(program) is not list:
        raise ValueError(f"{label} is outside the existing C4 program/qubit bounds")
    if len(program) > c4.MAX_C4_GATE_COUNT:
        raise ValueError(f"{label} exceeds the unchanged per-circuit C4 gate cap")
    controls_total = 0
    for index, operation in enumerate(program):
        if type(operation) is not tuple or len(operation) != 3:
            raise TypeError(f"{label}[{index}] must be an admitted (mask, desired, target) tuple")
        mask, desired, target = operation
        if any(type(part) is not int for part in operation):
            raise TypeError(f"{label}[{index}] tuple fields must be strict integers")
        if (mask < 0 or desired < 0 or target <= 0 or target & (target - 1)
                or mask >> width or desired & ~mask or target >> width or mask & target):
            raise ValueError(f"{label}[{index}] has invalid controls or target")
        controls_total += max(1, mask.bit_count())
    return {"gate_count": len(program), "control_tests": controls_total,
            "num_qubits": width}


def _assert_output_target_independent(
    forward_program: Sequence[tuple[int, int, int]],
    inverse_program: Sequence[tuple[int, int, int]],
    output_positions: Sequence[int], label: str,
) -> None:
    positions = list(output_positions)
    if (not positions or any(type(position) is not int or position < 0 for position in positions)
            or len(positions) != len(set(positions))):
        raise ValueError(f"{label} output-target register mapping is empty or duplicated")
    output_mask = 0
    for position in positions:
        output_mask |= 1 << position
    for direction, program in (("forward", forward_program), ("inverse", inverse_program)):
        for ordinal, (mask, _desired, _target) in enumerate(program):
            if mask & output_mask:
                raise ValueError(
                    f"{label} {direction} gate {ordinal} uses an arbitrary output-target bit as a control"
                )


def _basis_lanes(bases: Sequence[int], num_qubits: int) -> list[int]:
    if not bases or len(bases) > MAX_POINTS_PER_LANE:
        raise ValueError("bit-sliced lanes must contain 1..256 complete basis states")
    lane_mask = (1 << len(bases)) - 1
    qubits = [0] * num_qubits
    for lane, basis in enumerate(bases):
        _strict_int(basis, "basis")
        if basis < 0 or basis >> num_qubits:
            raise ValueError("basis state exceeds the admitted qubit width")
        lane_bit = 1 << lane
        remaining = basis
        while remaining:
            bit = remaining & -remaining
            qubits[bit.bit_length() - 1] |= lane_bit
            remaining ^= bit
    if any(value & ~lane_mask for value in qubits):
        raise ValueError("lane initialization produced an out-of-domain bit")
    return qubits


def _run_lane_range(state: list[int], program: Sequence[tuple[int, int, int]],
                    start: int, end: int, lane_mask: int) -> None:
    for index in range(start, end):
        mask, desired, target = program[index]
        active = lane_mask
        controls = mask
        while controls and active:
            bit = controls & -controls
            lanes = state[bit.bit_length() - 1]
            active &= lanes if desired & bit else ~lanes
            controls ^= bit
        target_index = target.bit_length() - 1
        state[target_index] ^= active


def execute_lanes(program: Sequence[tuple[int, int, int]], bases: Sequence[int],
                  num_qubits: int, *, validate: bool = True) -> list[int]:
    """Execute the actual admitted permutation tuple program over basis lanes."""
    if validate:
        _program_admit(program, num_qubits, "bit-sliced program")
    state = _basis_lanes(bases, num_qubits)
    lane_mask = (1 << len(bases)) - 1
    _run_lane_range(state, program, 0, len(program), lane_mask)
    return [_basis_for_lane(state, lane) for lane in range(len(bases))]


def _basis_for_lane(state: Sequence[int], lane: int) -> int:
    lane_bit = 1 << lane
    return sum((lane_bit & value != 0) << index for index, value in enumerate(state))


def _lane_value(state: Sequence[int], lane: int, positions: Sequence[int]) -> int:
    lane_bit = 1 << lane
    return sum(((state[position] & lane_bit) != 0) << bit
               for bit, position in enumerate(positions))


def _extract_lane_bits(state: Sequence[int], positions: Sequence[int], lane_count: int) -> list[int]:
    return [_lane_value(state, lane, positions) for lane in range(lane_count)]


def _put_register(basis: int, positions: Sequence[int], value: int) -> int:
    if type(value) is not int or value < 0 or value >= (1 << len(positions)):
        raise ValueError("register value does not fit the actual allocated width")
    for bit, position in enumerate(positions):
        basis |= ((value >> bit) & 1) << position
    return basis


def _register(basis: int, positions: Sequence[int]) -> int:
    return sum(((basis >> position) & 1) << bit for bit, position in enumerate(positions))


def _same_ints(actual: Sequence[int], expected: Sequence[int], label: str) -> None:
    if len(actual) != len(expected):
        raise ValueError(f"{label} lane count differs")
    for lane, (left, right) in enumerate(zip(actual, expected)):
        if left != right:
            raise ValueError(f"{label} differs on lane {lane}: {left} != {right}")


def _group_key(declaration: dict[str, Any]) -> tuple[Any, ...]:
    return (tuple(tuple(row) for row in declaration["image"]), declaration["bit_depth"],
            declaration["j_max"], tuple(declaration["lambda_rational"]))


def _all_groups(root: Path) -> list[dict[str, Any]]:
    primary, supplementary = c4._case_declarations(root)
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for declaration in primary + supplementary:
        grouped[_group_key(declaration)].append(declaration)
    groups: list[dict[str, Any]] = []
    for key in sorted(grouped, key=lambda item: json.dumps(item, separators=(",", ":"))):
        declarations = sorted(grouped[key], key=lambda row: row["case_id"].encode("utf-8"))
        base = declarations[0]
        for policy in POLICIES:
            matching = [row for row in declarations if row["policy"] == policy]
            source_ids = sorted({row["case_id"] for row in matching}, key=lambda text: text.encode("utf-8"))
            if source_ids:
                case_id = source_ids[0]
            else:
                case_id = f"EXT_{base['case_id']}_{policy}_ALL_ENCODED"
            registered: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
            for declaration in declarations:
                for coordinate, point in declaration.get("registered_points", {}).items():
                    key_point = tuple(coordinate) if isinstance(coordinate, (list, tuple)) else coordinate
                    if type(key_point) is not tuple or len(key_point) != 2:
                        raise ValueError("registered C4 point identity is malformed")
                    registered[key_point].append({
                        "source_case_id": declaration["case_id"],
                        "fixture_id": declaration.get("fixture_id"),
                        "point_id": point.get("point_id"), "point": point,
                    })
            groups.append({
                "case_id": case_id, "image": base["image"],
                "bit_depth": base["bit_depth"], "j_max": base["j_max"],
                "lambda_rational": list(base["lambda_rational"]), "policy": policy,
                "source_case_ids": source_ids,
                "all_source_case_ids": [row["case_id"] for row in declarations],
                "source_scopes": sorted({row["scope"] for row in declarations},
                                         key=lambda value: value.encode("utf-8")),
                "reference_config": base.get("reference_config", {}),
                "registered_points": registered,
            })
    if len(grouped) != 49 or len(groups) != 147:
        raise ValueError(f"C4 declarations expand to {len(grouped)} configurations/{len(groups)} policy groups, expected 49/147")
    return groups


def _liveness(bundle: dict[str, Any]) -> dict[str, Any]:
    """Measure whole-register and workspace-only actual top-level intervals."""
    circuit = bundle["circuit"]
    intervals: list[dict[str, Any]] = []
    register_rows: list[dict[str, Any]] = []
    index_to_register: dict[int, int] = {}
    workspace = set(bundle["register_indices"]["workspace"])
    total = 0
    for register_index, register in enumerate(circuit.qregs):
        positions = [circuit.find_bit(qubit).index for qubit in register]
        for position in positions:
            if position in index_to_register:
                raise ValueError("actual C4 register layout assigns one qubit more than once")
            index_to_register[position] = register_index
        register_rows.append({"register": register, "positions": positions,
                              "first": len(circuit.data), "last": -1})
        count = len(positions)
        total += count
    if set(index_to_register) != set(range(circuit.num_qubits)):
        raise ValueError("C4 register map does not cover each allocated qubit exactly once")
    for instruction_index, instruction in enumerate(circuit.data):
        touched = {index_to_register[circuit.find_bit(qubit).index]
                   for qubit in instruction.qubits}
        for register_index in touched:
            row = register_rows[register_index]
            row["first"] = min(row["first"], instruction_index)
            row["last"] = instruction_index
    all_deltas: dict[int, int] = defaultdict(int)
    workspace_deltas: dict[int, int] = defaultdict(int)
    workspace_total = 0
    for row in register_rows:
        register = row["register"]
        positions = row["positions"]
        start = row["first"] if row["last"] >= 0 else 0
        end = row["last"] + 1 if row["last"] >= 0 else 0
        all_deltas[start] += len(positions)
        all_deltas[end] -= len(positions)
        workspace_positions = [position for position in positions if position in workspace]
        workspace_total += len(workspace_positions)
        if workspace_positions:
            if len(workspace_positions) != len(positions):
                raise ValueError("actual C4 Qiskit register mixes protected and workspace qubits")
            workspace_deltas[start] += len(workspace_positions)
            workspace_deltas[end] -= len(workspace_positions)
        intervals.append({"name": register.name, "size": len(positions),
                          "qubit_indices": positions, "first_instruction": start,
                          "last_instruction_exclusive": end,
                          "workspace_qubits": len(workspace_positions)})
    def peak_for(deltas: dict[int, int]) -> tuple[int, int]:
        live = peak = peak_at = 0
        for index in sorted(deltas):
            live += deltas[index]
            if live > peak:
                peak, peak_at = live, index
        return peak, peak_at
    peak, peak_at = peak_for(all_deltas)
    workspace_peak, workspace_peak_at = peak_for(workspace_deltas)
    if total != circuit.num_qubits:
        raise ValueError("C4 register liveness map does not cover all allocated qubits")
    allocated_workspace = bundle["resources"]["allocated_workspace_qubits"]
    if workspace_total != allocated_workspace or workspace_peak > allocated_workspace:
        raise ValueError("workspace-only logical liveness differs from actual C4 workspace allocation")
    return {
        "definition": "Each actual Qiskit register is live from its first through last top-level C4 circuit instruction; this is a structural interval model, not physical deallocation.",
        "register_intervals": intervals,
        "allocated_logical_qubits": total,
        "structural_peak_live_logical_qubits": peak,
        "structural_peak_instruction": peak_at,
        "workspace_definition": "Workspace is exactly the actual C4 register_indices.workspace set, excluding base_row, base_column, and local_maxima. Complete Qiskit register intervals are used because actual registers are not mixed between protected and workspace indices.",
        "allocated_workspace_qubits": workspace_total,
        "structural_peak_live_workspace_qubits": workspace_peak,
        "structural_peak_workspace_instruction": workspace_peak_at,
        "all_allocated_qubits_charged_at_once_upper_bound": total,
        "all_workspace_qubits_charged_at_once_upper_bound": workspace_total,
        "hardware_live_range": "UNKNOWN; no allocation/deallocation or device evidence",
    }


def _bind_local_registers(bundle: dict[str, Any]) -> dict[str, Any]:
    """Resolve actual appended C4 registers by Qiskit identity and global index."""
    circuit = bundle["circuit"]
    c3_width = bundle["resources"]["c3_num_qubits"]
    maxima = set(bundle["register_indices"]["local_maxima"])
    workspace = set(bundle["register_indices"]["workspace"])
    registers: dict[str, list[int]] = {}
    local_workspace: list[int] = []
    for register in circuit.qregs:
        positions = [circuit.find_bit(qubit).index for qubit in register]
        if any(position < c3_width for position in positions):
            if any(position >= c3_width for position in positions):
                raise ValueError("C4 Qiskit register crosses the actual C3/local allocation boundary")
            continue
        name = register.name
        if name in registers:
            raise ValueError("C4 appended Qiskit register names are not unique")
        registers[name] = positions
        local_workspace.extend(position for position in positions if position not in maxima)
    required = ("central_mag", "neighbour_mag", "threshold_flag", "ge_flag",
                "gt_flag", "conjunction")
    if not set(required).issubset(registers):
        raise ValueError("actual appended C4 register map omits a magnitude/comparator register")
    if set(local_workspace) != (workspace - set(range(c3_width))):
        raise ValueError("appended C4 local workspace differs from its actual register allocation")
    bundle["_local_registers"] = {
        **{name: registers[name] for name in required},
        "workspace": sorted(local_workspace),
    }
    return bundle["_local_registers"]


def _stage_spans(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """Reconstruct C4 stage boundaries from its measured block ledger.

    C4's own builder proves that its flattened gate count is exactly the C3
    forward program, the ordered magnitude/threshold/comparator/CCX calls
    below, and the C3 inverse program.  These offsets therefore identify real
    boundaries of the already-admitted wrapper, without allocating diagnostic
    snapshot registers.
    """
    program = bundle["primitive_program"]
    c3_forward = bundle["c3_metrics"]["forward"]["primitive_gate_count"]
    c3_inverse = bundle["c3_metrics"]["inverse"]["primitive_gate_count"]
    c3_forward_program = bundle["c3_bundle"]["primitive_program"]
    c3_inverse_program = bundle["c3_bundle"]["inverse_program"]
    if (c3_forward != len(c3_forward_program)
            or program[:c3_forward] != c3_forward_program):
        raise ValueError("C4 stage prefix does not match the actual admitted C3 forward program")
    if (c3_inverse != len(c3_inverse_program)
            or program[-c3_inverse:] != c3_inverse_program):
        raise ValueError("C4 stage suffix does not match the actual admitted C3 inverse program")
    stages = [{"name": "c3_responses_ready", "start": 0, "end": c3_forward,
               "capture": "signed_responses"}]
    cursor = c3_forward
    output_bit = 0
    for j in range(1, bundle["j_max"] + 1):
        for orientation in ("H", "V"):
            costs = bundle["resources"]["resource_attribution"]["by_scale"][str(j)][orientation]["actual_block_primitive_costs"]
            calls = (
                ("center_magnitude", costs["magnitude"], "center"),
                ("threshold_flag", costs["threshold"], "threshold"),
                ("negative_magnitude", costs["magnitude"], "negative_magnitude"),
                ("negative_ge_flag", costs["GE"], "negative"),
                ("negative_magnitude_uncompute", costs["magnitude"], None),
                ("positive_magnitude", costs["magnitude"], "positive_magnitude"),
                ("positive_gt_flag", costs["GT"], "positive"),
                ("conjunction_compute", costs["CCX"], "conjunction"),
                ("maxima_xor", costs["CCX"], "maximum"),
                ("conjunction_uncompute", costs["CCX"], None),
                ("positive_gt_uncompute", costs["GT"], None),
                ("positive_magnitude_uncompute", costs["magnitude"], None),
                ("negative_magnitude_recompute", costs["magnitude"], None),
                ("negative_ge_uncompute", costs["GE"], None),
                ("negative_magnitude_uncompute_final", costs["magnitude"], None),
                ("threshold_flag_uncompute", costs["threshold"], None),
                ("center_magnitude_uncompute", costs["magnitude"], None),
            )
            for name, width, capture in calls:
                if type(width) is not int or width < 0:
                    raise ValueError("C4 measured local block cost is malformed")
                start, end = cursor, cursor + width
                stage = {"name": f"{orientation}_J{j}_{name}",
                               "start": start, "end": end, "capture": capture,
                               "orientation": orientation, "scale": j}
                if capture == "maximum":
                    stage["output_bit"] = output_bit
                    output_bit += 1
                if name == "center_magnitude_uncompute":
                    stage["capture"] = "local_workspace_restored"
                stages.append(stage)
                cursor = end
    local_end = len(program) - c3_inverse
    if cursor != local_end:
        raise ValueError(f"measured C4 stage spans end at {cursor}, C3 inverse begins at {local_end}")
    stages.append({"name": "c3_workspace_uncomputed", "start": cursor,
                   "end": len(program), "capture": "final_clean_state"})
    if stages[0]["start"] != 0 or stages[-1]["end"] != len(program):
        raise ValueError("C4 actual stage spans do not cover the complete flattened wrapper")
    if any(left["end"] != right["start"] for left, right in zip(stages, stages[1:])):
        raise ValueError("C4 actual stage spans contain a gap or overlap")
    return stages


def _point_id(row: int, column: int) -> str:
    return f"r{row:03d}c{column:03d}"


def _addresses(row_width: int, column_width: int) -> list[tuple[int, int]]:
    if not (1 <= row_width <= 8 and 1 <= column_width <= 8):
        raise ValueError("encoded address widths are outside the declared one-byte coordinates")
    return [(row, column) for row in range(1 << row_width)
            for column in range(1 << column_width)]


def _initial_basis(register_indices: dict[str, Any], row: int, column: int,
                   target: int = 0) -> int:
    basis = 0
    basis = _put_register(basis, register_indices["base_row"], row)
    basis = _put_register(basis, register_indices["base_column"], column)
    if "local_maxima" in register_indices:
        basis = _put_register(basis, register_indices["local_maxima"], target)
    return basis


def _reference_for_group(group: dict[str, Any]) -> dict[str, Any]:
    config = group.get("reference_config") or {}
    coverage = config.get("coverage", (1, 1))
    return b2.exact_maxima_chain(
        group["image"], group["bit_depth"], group["j_max"],
        group["lambda_rational"][0], group["lambda_rational"][1],
        config.get("weight_family", "UNIFORM"), coverage[0], coverage[1],
        config.get("sign_policy", "OFF"), config.get("fine_floor", "OFF"),
    )


def _point_reference(group: dict[str, Any], reference: dict[str, Any], row: int,
                      column: int) -> dict[str, Any]:
    valid = row < len(group["image"]) and column < len(group["image"][0])
    direct, endpoint_sums, direct_responses = c3._direct_c3_samples(
        group["image"], group["bit_depth"], group["j_max"], row, column,
    )
    signed: dict[str, int] = {}
    magnitudes: dict[str, dict[str, int]] = {}
    decisions: dict[str, dict[str, int]] = {}
    thresholds: dict[str, int] = {}
    maxima: list[int] = []
    for j in range(1, group["j_max"] + 1):
        for orientation in ("H", "V"):
            center_id = f"{orientation}_CENTER_J{j}"
            direct_signed = direct_responses[center_id]["signed_mathematical"]
            expected_signed = (reference["responses"][j][orientation]["signed_response"][row][column]
                               if valid else 0)
            if direct_signed != expected_signed:
                raise ValueError("independent reflected C3 arithmetic and B2 signed response differ")
            signed[center_id] = direct_signed
            center = (reference["responses"][j][orientation]["magnitude"][row][column]
                      if valid else 0)
            node = reference["per_scale"][j][orientation]
            negative = node["negative_neighbour_magnitude"][row][column] if valid else 0
            positive = node["positive_neighbour_magnitude"][row][column] if valid else 0
            threshold = node["threshold_pass"][row][column] if valid else 0
            maximum = node["local_maximum"][row][column] if valid else 0
            threshold_value = reference["configuration"]["thresholds"][j]
            flags = {"threshold": threshold, "ge": int(center >= negative),
                     "gt": int(center > positive)}
            if maximum != int(all(flags.values())):
                raise ValueError("independent B2 flags do not reproduce the local maximum")
            magnitudes[f"{orientation}_J{j}"] = {
                "center": center, "negative": negative, "positive": positive,
            }
            decisions[f"{orientation}_J{j}"] = flags | {"maximum": maximum}
            thresholds[f"{orientation}_J{j}"] = threshold_value
            maxima.append(maximum)
    return {
        "valid": valid, "direct_samples": direct, "endpoint_sums": endpoint_sums,
        "direct_responses": direct_responses, "signed_responses": signed,
        "magnitudes": magnitudes, "decisions": decisions, "thresholds": thresholds,
        "maxima_bits": sum(value << index for index, value in enumerate(maxima)),
    }


def _numeric_contract_schema() -> dict[str, Any]:
    """Shared persisted rules; case-specific values live in compact envelopes."""
    return {
        "version": _NUMERIC_CONTRACT_VERSION,
        "integer_type": "strict_python_int_excluding_bool",
        "unknown_numeric_paths": "signed_int64",
        "support_top_level_keys": [
            "actual_load_event_id", "actual_load_query_ordinal", "actual_load_stage",
            "actual_load_target_register_indices", "actual_load_target_slot", "atom",
            "endpoint", "evidence_kind", "expected_raw_coordinate",
            "expected_reflected_coordinate", "half", "identity", "identity_ordinal",
            "independent_expected_value", "occurrence", "occurrence_ordinal",
            "orientation", "point_id", "probe", "raw_displacement", "raw_offset_index",
            "record_type", "sample_index", "scale", "support_offset", "valid_base",
        ],
        "query_top_level_keys": [
            "address_after", "address_before", "event_id", "evidence_kind", "identity",
            "identity_ordinal", "independent_expected_query_value", "observed_value",
            "point_id", "query_ordinal", "raw_displacement", "raw_offset_index",
            "record_type", "role", "span", "target_after", "target_before",
            "target_register_indices",
        ],
        "support_nullable_paths": [["expected_reflected_coordinate"]],
        "query_nullable_paths": [["address_before", "validity"],
                                 ["address_after", "validity"]],
        "support_fixed_string_metadata_fields": ["half"],
        "support_fixed_integer_metadata_fields": sorted(_FIXED_NUMERIC_METADATA_FIELDS["support"]),
        "query_fixed_integer_metadata_fields": sorted(_FIXED_NUMERIC_METADATA_FIELDS["query"]),
        "enforcement": (
            "exact admitted keys/list sizes/metadata; physical integer ranges; strict types; address, "
            "reflection and XOR invariants; row-byte validation before stream.write"
        ),
    }


def _deep_object_graph_bytes(value: Any, seen: set[int] | None = None) -> int:
    """Measure retained Python objects for the existing engineering estimate."""
    visited = set() if seen is None else seen
    identity = id(value)
    if identity in visited:
        return 0
    visited.add(identity)
    total = sys.getsizeof(value)
    if isinstance(value, Mapping):
        if isinstance(value, type(MappingProxyType({}))):
            # MappingProxyType reports only the proxy object; its frozen backing
            # dict is also retained by the execution context.
            total += sys.getsizeof(dict(value))
        total += sum(_deep_object_graph_bytes(key, visited)
                     + _deep_object_graph_bytes(item, visited)
                     for key, item in value.items())
    elif isinstance(value, (list, tuple, set, frozenset)):
        total += sum(_deep_object_graph_bytes(item, visited) for item in value)
    elif isinstance(value, _ValidatedNumericContract):
        total += sum(_deep_object_graph_bytes(getattr(value, name), visited)
                     for name in value.__slots__)
    return total


def _freeze_contract_value(value: Any) -> Any:
    """Detach and recursively freeze a validated numeric-contract definition."""
    if isinstance(value, Mapping):
        # The proxy owns this freshly-created backing dictionary, so mutations
        # to the caller's original definition cannot change an admitted rule.
        return MappingProxyType({
            _freeze_contract_value(key): _freeze_contract_value(item)
            for key, item in value.items()
        })
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_contract_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_contract_value(item) for item in value)
    return value


def _numeric_contract_schema_digest() -> str:
    return _sha256(_canonical_json(_numeric_contract_schema()).encode("utf-8"))


def _numeric_contract_digest(contract: dict[str, Any]) -> str:
    try:
        ranges = [
            {"path": list(path), "minimum": interval[0], "maximum": interval[1]}
            for path, interval in sorted(contract["integer_ranges"].items(), key=lambda item: repr(item[0]))
        ]
        material = {
            "version": contract["version"], "record_type": contract["record_type"],
            "case_id": contract["case_id"], "policy": contract["policy"],
            "shape": contract["shape"], "integer_ranges": ranges,
            "fixed_integer_paths": [list(path) for path in sorted(contract["fixed_integer_paths"], key=repr)],
            "nullable_paths": [list(path) for path in sorted(contract["nullable_paths"], key=repr)],
            "geometry": contract["geometry"], "row_upper_bytes": contract["row_upper_bytes"],
        }
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("support/query numeric contract is malformed") from exc
    return _sha256(_canonical_json(material).encode("utf-8"))


def _contract_integer_paths(value: Any, path: tuple[Any, ...] = ()) -> set[tuple[Any, ...]]:
    if type(value) is bool:
        return set()
    if type(value) is int:
        return {path}
    if isinstance(value, Mapping):
        return set().union(*(
            _contract_integer_paths(child, path + (key,)) for key, child in value.items()
        )) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*(
            _contract_integer_paths(child, path + (index,)) for index, child in enumerate(value)
        )) if value else set()
    return set()


def _expected_numeric_ranges(record_type: str, template: dict[str, Any],
                             geometry: dict[str, Any]) -> dict[tuple[Any, ...], tuple[int, int]]:
    row_max = (1 << geometry["row_width"]) - 1
    column_max = (1 << geometry["column_width"]) - 1
    if record_type == "support":
        displacement = template["raw_displacement"]
        ranges = {
            ("identity_ordinal",): (0, geometry["point_count"] - 1),
            ("identity", 0): (0, row_max), ("identity", 1): (0, column_max),
            ("expected_raw_coordinate", 0): (displacement[0], row_max + displacement[0]),
            ("expected_raw_coordinate", 1): (displacement[1], column_max + displacement[1]),
            ("independent_expected_value",): (0, (1 << geometry["bit_depth"]) - 1),
        }
        if type(template["expected_reflected_coordinate"]) is list:
            ranges[("expected_reflected_coordinate", 0)] = (0, geometry["height"] - 1)
            ranges[("expected_reflected_coordinate", 1)] = (0, geometry["width"] - 1)
        return ranges
    if record_type == "query":
        value_max = (1 << geometry["bit_depth"]) - 1
        ranges = {
            ("identity_ordinal",): (0, geometry["point_count"] - 1),
            ("identity", 0): (0, row_max), ("identity", 1): (0, column_max),
            ("address_before", "row"): (0, geometry["height"] - 1),
            ("address_before", "column"): (0, geometry["width"] - 1),
            ("address_after", "row"): (0, geometry["height"] - 1),
            ("address_after", "column"): (0, geometry["width"] - 1),
            ("target_before",): (0, value_max), ("target_after",): (0, value_max),
            ("observed_value",): (0, value_max),
            ("independent_expected_query_value",): (0, value_max),
        }
        if type(template["address_before"]["validity"]) is int:
            ranges[("address_before", "validity")] = (0, 1)
            ranges[("address_after", "validity")] = (0, 1)
        return ranges
    raise ValueError("numeric contract requests ranges for an unsupported record type")


_FIXED_NUMERIC_METADATA_FIELDS = {
    "support": frozenset({
        "occurrence_ordinal", "scale", "sample_index", "support_offset",
        "raw_offset_index", "raw_displacement", "actual_load_query_ordinal",
        "actual_load_target_register_indices", "actual_load_target_slot",
    }),
    "query": frozenset({
        "query_ordinal", "raw_offset_index", "raw_displacement", "span",
        "target_register_indices",
    }),
}


def _known_fixed_integer_paths(record_type: str, template: Any) -> frozenset[tuple[Any, ...]]:
    """Return only numeric leaves whose named fields are admitted event metadata."""
    if record_type not in _FIXED_NUMERIC_METADATA_FIELDS:
        raise ValueError("fixed numeric metadata requested for an unsupported record type")
    known_fields = _FIXED_NUMERIC_METADATA_FIELDS[record_type]
    integer_paths = _contract_integer_paths(template)
    return frozenset(path for path in integer_paths
                     if path and type(path[0]) is str and path[0] in known_fields)


def _validate_fixed_numeric_metadata_shape(record_type: str,
                                           shape: dict[str, Any],
                                           geometry: dict[str, Any]) -> None:
    scalar_fields = ({"occurrence_ordinal", "scale", "sample_index",
                      "raw_offset_index", "actual_load_query_ordinal"}
                     if record_type == "support"
                     else {"query_ordinal", "raw_offset_index"})
    if any(type(shape[name]) is not int for name in scalar_fields):
        raise ValueError(f"{record_type} fixed numeric event metadata must use strict integers")
    sequence_fields = ({"support_offset", "raw_displacement", "actual_load_target_register_indices"}
                       if record_type == "support"
                       else {"raw_displacement", "span", "target_register_indices"})
    for name in sequence_fields:
        value = shape[name]
        expected_length = geometry["bit_depth"] if name.endswith("register_indices") else 2
        if (type(value) is not list or len(value) != expected_length
                or any(type(item) is not int for item in value)):
            raise ValueError(f"{record_type} fixed numeric field {name!r} has invalid strict integer shape")
    if record_type == "support" and shape["actual_load_target_slot"] is not None:
        if type(shape["actual_load_target_slot"]) is not int:
            raise ValueError("support fixed numeric load slot must be a strict integer or null")


def _contract_bound_tree(value: Any, ranges: dict[tuple[Any, ...], tuple[int, int]],
                         fixed_paths: frozenset[tuple[Any, ...]],
                         nullable_paths: frozenset[tuple[Any, ...]],
                         path: tuple[Any, ...] = ()) -> Any:
    if path in nullable_paths:
        candidate = _contract_bound_tree(value, ranges, fixed_paths, frozenset(), path)
        return None if len(_json_line(None)) > len(_json_line(candidate)) else candidate
    if type(value) is bool:
        return False
    if type(value) is int:
        if path in fixed_paths:
            return value
        low, high = ranges.get(path, (_MIN_JSON_INT, _MAX_JSON_INT))
        return max((low, high), key=lambda endpoint: (len(str(endpoint)), endpoint))
    if isinstance(value, Mapping):
        return {key: _contract_bound_tree(child, ranges, fixed_paths, nullable_paths, path + (key,))
                for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_contract_bound_tree(child, ranges, fixed_paths, nullable_paths, path + (index,))
                for index, child in enumerate(value)]
    return value


def _new_numeric_contract(record_type: str, group: dict[str, Any], template: dict[str, Any],
                          overrides: dict[tuple[Any, ...], tuple[int, int]],
                          nullable_paths: frozenset[tuple[Any, ...]],
                          geometry: dict[str, Any]) -> dict[str, Any]:
    if record_type not in ("support", "query") or template.get("record_type") != record_type:
        raise ValueError("numeric contract builder received an unsupported record schema")
    ranges = _expected_numeric_ranges(record_type, template, geometry)
    if overrides != ranges:
        raise ValueError("numeric contract builder ranges differ from the admitted physical schema")
    integer_paths = _contract_integer_paths(template)
    fixed_paths = _known_fixed_integer_paths(record_type, template)
    if set(ranges) & set(fixed_paths):
        raise ValueError("numeric contract physical ranges overlap fixed event metadata")
    row_upper = len(_json_line(_contract_bound_tree(template, ranges, fixed_paths, nullable_paths)))
    if row_upper > MAX_SERIALIZED_BUFFER_BYTES:
        raise ValueError(f"{record_type} schema-derived row bound {row_upper} exceeds the 8 MiB buffer")
    contract = {
        "version": _NUMERIC_CONTRACT_VERSION, "record_type": record_type,
        "case_id": group["case_id"], "policy": group["policy"], "shape": template,
        "integer_ranges": ranges, "fixed_integer_paths": fixed_paths,
        "nullable_paths": nullable_paths,
        "geometry": geometry, "row_upper_bytes": row_upper,
    }
    contract["contract_sha256"] = _numeric_contract_digest(contract)
    return contract


def _numeric_contract_context(group: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    row_width = len(bundle["register_indices"]["base_row"])
    column_width = len(bundle["register_indices"]["base_column"])
    c3_bundle = bundle["c3_bundle"]
    return {
        "height": len(group["image"]), "width": len(group["image"][0]),
        "bit_depth": group["bit_depth"], "row_width": row_width,
        "column_width": column_width,
        "point_count": (1 << row_width) * (1 << column_width),
        "trace_gate_count": len(c3_bundle["primitive_program"]),
        "c3_num_qubits": c3_bundle["circuit"].num_qubits,
        "query_event_count": len(c3_bundle["query_events"]),
        "support_occurrence_count": len(c3_bundle["schedule"]["occurrences"]),
        "raw_offset_count": len(c3_bundle["schedule"]["unique_raw_offsets"]),
        "validity_register_present": bool(c3_bundle["register_indices"]["validity"]),
    }


def _support_row_contract(group: dict[str, Any], preflight: dict[str, Any],
                          bundle: dict[str, Any], occurrence_index: int,
                          occurrence: dict[str, Any], link: dict[str, Any]) -> dict[str, Any]:
    geometry = _numeric_contract_context(group, bundle)
    sample_count = len(bundle["c3_bundle"]["schedule"]["occurrences"])
    if type(occurrence_index) is not int or not 0 <= occurrence_index < sample_count:
        raise ValueError("support occurrence ordinal is outside its admitted schedule")
    row_max, column_max = (1 << geometry["row_width"]) - 1, (1 << geometry["column_width"]) - 1
    displacement = list(occurrence["raw_displacement"])
    sample = {
        "raw_coordinate": [row_max + displacement[0], column_max + displacement[1]],
        "reflected_coordinate": [geometry["height"] - 1, geometry["width"] - 1],
        "value": (1 << geometry["bit_depth"]) - 1, "valid_base": True,
    }
    template = _support_record(
        geometry["point_count"] - 1, row_max, column_max,
        occurrence_index, occurrence, sample, link,
    )
    ranges = {
        ("identity_ordinal",): (0, geometry["point_count"] - 1),
        ("identity", 0): (0, row_max), ("identity", 1): (0, column_max),
        ("expected_raw_coordinate", 0): (displacement[0], row_max + displacement[0]),
        ("expected_raw_coordinate", 1): (displacement[1], column_max + displacement[1]),
        ("expected_reflected_coordinate", 0): (0, geometry["height"] - 1),
        ("expected_reflected_coordinate", 1): (0, geometry["width"] - 1),
        ("independent_expected_value",): (0, (1 << geometry["bit_depth"]) - 1),
    }
    return _new_numeric_contract(
        "support", group, template, ranges,
        frozenset({("expected_reflected_coordinate",)}), geometry,
    )


def _query_row_contract(group: dict[str, Any], preflight: dict[str, Any],
                        bundle: dict[str, Any], event_ordinal: int,
                        event: dict[str, Any]) -> dict[str, Any]:
    geometry = _numeric_contract_context(group, bundle)
    if type(event_ordinal) is not int or not 0 <= event_ordinal < geometry["query_event_count"]:
        raise ValueError("query event ordinal is outside its admitted ledger")
    span = bundle["c3_metrics"]["forward"]["query_spans"][event_ordinal]
    start, end, _identity, role = span
    _address_positions, target_positions = _query_event_qargs(bundle, event)
    if len(target_positions) != geometry["bit_depth"]:
        raise ValueError("actual C3 query target width differs from the admitted pixel bit depth")
    validity = 1 if geometry["validity_register_present"] else None
    address = {"row": geometry["height"] - 1, "column": geometry["width"] - 1,
               "validity": validity}
    row_max, column_max = (1 << geometry["row_width"]) - 1, (1 << geometry["column_width"]) - 1
    value_max = (1 << geometry["bit_depth"]) - 1
    template = {
        "record_type": "query", "identity_ordinal": geometry["point_count"] - 1,
        "identity": [row_max, column_max], "point_id": _point_id(row_max, column_max),
        "query_ordinal": event_ordinal, "event_id": event["event_id"],
        "raw_offset_index": event["raw_offset_index"],
        "raw_displacement": list(event["raw_displacement"]), "span": [start, end],
        "role": role, "address_before": address, "address_after": dict(address),
        "target_register_indices": target_positions, "target_before": value_max,
        "target_after": value_max, "observed_value": value_max,
        "independent_expected_query_value": value_max,
        "evidence_kind": "actual_admitted_c3_query_span",
    }
    ranges = {
        ("identity_ordinal",): (0, geometry["point_count"] - 1),
        ("identity", 0): (0, row_max), ("identity", 1): (0, column_max),
        ("address_before", "row"): (0, geometry["height"] - 1),
        ("address_before", "column"): (0, geometry["width"] - 1),
        ("address_after", "row"): (0, geometry["height"] - 1),
        ("address_after", "column"): (0, geometry["width"] - 1),
        ("target_before",): (0, value_max), ("target_after",): (0, value_max),
        ("observed_value",): (0, value_max),
        ("independent_expected_query_value",): (0, value_max),
    }
    if geometry["validity_register_present"]:
        ranges[("address_before", "validity")] = (0, 1)
        ranges[("address_after", "validity")] = (0, 1)
    nullable_paths = (frozenset({("address_before", "validity"),
                                 ("address_after", "validity")})
                      if not geometry["validity_register_present"] else frozenset())
    return _new_numeric_contract("query", group, template, ranges, nullable_paths, geometry)


def _build_numeric_contracts(group: dict[str, Any], preflight: dict[str, Any],
                             bundle: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    occurrences = bundle["c3_bundle"]["schedule"]["occurrences"]
    links = _support_load_event_map(bundle)
    support = [
        _support_row_contract(group, preflight, bundle, ordinal, occurrence,
                              links[occurrence["occurrence_id"]])
        for ordinal, occurrence in enumerate(occurrences)
    ]
    events = bundle["c3_bundle"]["query_events"]
    query = [_query_row_contract(group, preflight, bundle, ordinal, event)
             for ordinal, event in enumerate(events)]
    structure = {
        "case_id": group["case_id"], "policy": group["policy"],
        "geometry": _numeric_contract_context(group, bundle),
        "c3_register_indices": bundle["c3_bundle"]["register_indices"],
        "c4_address_register_indices": {
            "base_row": bundle["register_indices"]["base_row"],
            "base_column": bundle["register_indices"]["base_column"],
        },
        "support_contract_sha256_in_schedule_order": [
            contract["contract_sha256"] for contract in support
        ],
        "query_contract_sha256_in_event_order": [
            contract["contract_sha256"] for contract in query
        ],
    }
    digest = _sha256(_canonical_json(structure).encode("utf-8"))
    return support, query, digest


def _admit_numeric_contracts(group: dict[str, Any], preflight: dict[str, Any],
                             bundle: dict[str, Any],
                             expected: dict[str, Any] | None = None
                             ) -> tuple[list[_ValidatedNumericContract],
                                        list[_ValidatedNumericContract], dict[str, Any]]:
    """Build and seal the per-occurrence/event rules once, before shard writes."""
    support_definitions, query_definitions, structure_sha256 = _build_numeric_contracts(
        group, preflight, bundle,
    )
    support_contexts = [_ValidatedNumericContract(definition, group)
                        for definition in support_definitions]
    query_contexts = [_ValidatedNumericContract(definition, group)
                     for definition in query_definitions]
    admission_peak_bytes = _deep_object_graph_bytes((
        support_definitions, query_definitions, support_contexts, query_contexts,
    ))
    retained_bytes = _deep_object_graph_bytes((support_contexts, query_contexts))
    if not support_definitions or not query_definitions:
        raise ValueError("actual C3 structure produced an empty support/query numeric contract set")
    support_bounds = [definition["row_upper_bytes"] for definition in support_definitions]
    query_bounds = [definition["row_upper_bytes"] for definition in query_definitions]
    summary = {
        "version": _NUMERIC_CONTRACT_VERSION,
        "schema_sha256": _numeric_contract_schema_digest(),
        "structure_sha256": structure_sha256,
        "geometry": support_definitions[0]["geometry"],
        "support_occurrence_count": len(support_definitions),
        "support_row_upper_bytes_per_identity": sum(support_bounds),
        "support_max_row_upper_bytes": max(support_bounds),
        "query_event_count": len(query_definitions),
        "query_row_upper_bytes_per_identity": sum(query_bounds),
        "query_max_row_upper_bytes": max(query_bounds),
        "admission_peak_object_graph_bytes": admission_peak_bytes,
        "retained_object_graph_bytes": retained_bytes,
    }
    if expected is not None:
        stable_keys = (
            "version", "schema_sha256", "structure_sha256", "geometry",
            "support_occurrence_count", "support_row_upper_bytes_per_identity",
            "support_max_row_upper_bytes", "query_event_count",
            "query_row_upper_bytes_per_identity", "query_max_row_upper_bytes",
        )
        if any(summary[key] != expected.get(key) for key in stable_keys):
            raise ValueError("actual support/query numeric contracts differ from the preflight envelope")
        if (admission_peak_bytes > expected.get("admission_peak_object_graph_bytes", -1)
                or retained_bytes > expected.get("retained_object_graph_bytes", -1)):
            raise MemoryError("actual sealed numeric-contract object graph exceeds its preflight measurement")
    return support_contexts, query_contexts, summary


def _validate_contract_shape(value: Any, template: Any, contract: dict[str, Any],
                             path: tuple[Any, ...] = ()) -> None:
    if path in contract["nullable_paths"] and value is None:
        return
    record_type = contract["record_type"]
    if type(template) is bool:
        if type(value) is not bool:
            raise ValueError(f"{record_type} row field {path!r} must be a strict boolean")
    elif type(template) is int:
        if type(value) is not int:
            raise ValueError(f"{record_type} row field {path!r} must be a strict integer")
        if path in contract["integer_ranges"]:
            low, high = contract["integer_ranges"][path]
            if not low <= value <= high:
                raise ValueError(f"{record_type} row field {path!r} is outside admitted range [{low}, {high}]")
        elif path in contract["fixed_integer_paths"]:
            if value != template:
                raise ValueError(f"{record_type} row field {path!r} differs from admitted integer metadata")
        elif value < _MIN_JSON_INT or value > _MAX_JSON_INT:
            raise ValueError(f"{record_type} row field {path!r} is outside signed-int64 bounds")
    elif template is None:
        if value is not None:
            raise ValueError(f"{record_type} row field {path!r} must remain null under admitted layout")
    elif type(template) is str:
        if type(value) is not str:
            raise ValueError(f"{record_type} row field {path!r} must be a string")
        if path != ("point_id",) and value != template:
            raise ValueError(f"{record_type} row field {path!r} differs from admitted metadata")
    elif isinstance(template, Mapping):
        if type(value) is not dict or set(value) != set(template):
            raise ValueError(f"{record_type} row has changed exact keys at {path!r}")
        for key, child in template.items():
            _validate_contract_shape(value[key], child, contract, path + (key,))
    elif isinstance(template, (list, tuple)):
        if type(value) is not list or len(value) != len(template):
            raise ValueError(f"{record_type} row has changed list shape/cardinality at {path!r}")
        for index, child in enumerate(template):
            _validate_contract_shape(value[index], child, contract, path + (index,))
    else:
        raise ValueError(f"{record_type} contract contains an unsupported schema leaf at {path!r}")


def _validate_numeric_contract_field_types(record_type: str, shape: dict[str, Any],
                                         geometry: dict[str, Any]) -> None:
    """Check the declared schema independently of a caller's template values."""
    if record_type == "support":
        strings = {"record_type", "point_id", "occurrence", "endpoint", "orientation",
                   "probe", "half", "evidence_kind", "actual_load_event_id", "actual_load_stage"}
        integers = {"identity_ordinal", "occurrence_ordinal", "scale", "sample_index",
                    "raw_offset_index", "independent_expected_value", "actual_load_query_ordinal"}
        pairs = {"identity", "support_offset", "raw_displacement",
                 "expected_raw_coordinate", "expected_reflected_coordinate"}
        register_field = "actual_load_target_register_indices"
    else:
        strings = {"record_type", "point_id", "event_id", "role", "evidence_kind"}
        integers = {"identity_ordinal", "query_ordinal", "raw_offset_index", "target_before",
                    "target_after", "observed_value", "independent_expected_query_value"}
        pairs = {"identity", "raw_displacement", "span"}
        register_field = "target_register_indices"

    def require(valid: bool, field: str) -> None:
        if not valid:
            raise ValueError(f"{record_type} canonical contract field type is invalid: {field}")

    for name in strings:
        require(type(shape[name]) is str, name)
    for name in integers:
        require(type(shape[name]) is int, name)
    for name in pairs | {register_field}:
        value = shape[name]
        width = geometry["bit_depth"] if name == register_field else 2
        require(type(value) is list and len(value) == width
                and all(type(item) is int for item in value), name)
    if record_type == "support":
        require(type(shape["valid_base"]) is bool, "valid_base")
        require(shape["half"] in ("NEGATIVE", "POSITIVE"), "half")
        require(shape["atom"] is None or type(shape["atom"]) is str, "atom")
        require(shape["actual_load_target_slot"] is None
                or type(shape["actual_load_target_slot"]) is int, "actual_load_target_slot")
    else:
        for name in ("address_before", "address_after"):
            state = shape[name]
            require(type(state["row"]) is int and type(state["column"]) is int, name)
            require((type(state["validity"]) is int
                     if geometry["validity_register_present"] else state["validity"] is None),
                    name + ".validity")


def _validate_numeric_contract_definition(contract: dict[str, Any],
                                          group: dict[str, Any]) -> None:
    """Validate definition consistency; the digest is not executable authority.

    Production builds definitions from the actual circuit and compares their
    envelope in _admit_numeric_contracts before _execute_group writes any rows.
    This private utility also accepts caller-supplied definitions for diagnostics.
    """
    required = {
        "version", "record_type", "case_id", "policy", "shape", "integer_ranges",
        "fixed_integer_paths", "nullable_paths", "geometry", "row_upper_bytes",
        "contract_sha256",
    }
    if type(contract) is not dict or set(contract) != required:
        raise ValueError("support/query numeric contract is malformed or has changed exact keys")
    if (contract["version"] != _NUMERIC_CONTRACT_VERSION
            or contract["record_type"] not in ("support", "query")
            or type(contract["shape"]) is not dict
            or contract["shape"].get("record_type") != contract["record_type"]
            or contract["case_id"] != group.get("case_id")
            or contract["policy"] != group.get("policy")):
        raise ValueError("support/query numeric contract is not bound to the admitted case and record type")
    shape = contract["shape"]
    schema = _numeric_contract_schema()
    top_level_key = "support_top_level_keys" if contract["record_type"] == "support" else "query_top_level_keys"
    if set(shape) != set(schema[top_level_key]):
        raise ValueError("support/query contract shape differs from the canonical exact-key schema")
    if contract["record_type"] == "query":
        for state_name in ("address_before", "address_after"):
            if type(shape[state_name]) is not dict or set(shape[state_name]) != {"row", "column", "validity"}:
                raise ValueError("query contract address schema has changed exact nested keys")
        if any(type(shape[name]) is not list or len(shape[name]) != 2
               for name in ("identity", "raw_displacement", "span")):
            raise ValueError("query contract has a malformed required list cardinality")
    else:
        if any(type(shape[name]) is not list or len(shape[name]) != 2
               for name in ("identity", "support_offset", "raw_displacement", "expected_raw_coordinate",
                            "expected_reflected_coordinate")):
            raise ValueError("support contract has a malformed required list cardinality")
    geometry = contract["geometry"]
    geometry_keys = {
        "height", "width", "bit_depth", "row_width", "column_width", "point_count",
        "trace_gate_count", "c3_num_qubits", "query_event_count", "support_occurrence_count",
        "raw_offset_count", "validity_register_present",
    }
    if type(geometry) is not dict or set(geometry) != geometry_keys:
        raise ValueError("support/query contract geometry is malformed")
    int_geometry = geometry_keys - {"validity_register_present"}
    if (any(type(geometry[key]) is not int for key in int_geometry)
            or type(geometry["validity_register_present"]) is not bool):
        raise ValueError("support/query contract geometry has invalid strict types")
    if (geometry["height"] != len(group["image"])
            or geometry["width"] != len(group["image"][0])
            or geometry["bit_depth"] != group["bit_depth"]
            or geometry["row_width"] != max(1, (geometry["height"] - 1).bit_length())
            or geometry["column_width"] != max(1, (geometry["width"] - 1).bit_length())
            or not 1 <= geometry["row_width"] <= 8
            or not 1 <= geometry["column_width"] <= 8
            or geometry["point_count"] != (1 << geometry["row_width"]) * (1 << geometry["column_width"])
            or geometry["trace_gate_count"] < 0 or geometry["c3_num_qubits"] < 1
            or geometry["query_event_count"] < 1 or geometry["support_occurrence_count"] < 1
            or geometry["raw_offset_count"] < 1):
        raise ValueError("support/query contract geometry differs from admitted image/register bounds")
    _validate_numeric_contract_field_types(contract["record_type"], shape, geometry)
    _validate_fixed_numeric_metadata_shape(contract["record_type"], shape, geometry)
    if contract["record_type"] == "query":
        if len(shape["target_register_indices"]) != geometry["bit_depth"]:
            raise ValueError("query contract target qarg width differs from admitted pixel bit depth")
    else:
        if len(shape["actual_load_target_register_indices"]) != geometry["bit_depth"]:
            raise ValueError("support contract load target qarg width differs from admitted pixel bit depth")
    if any(type(position) is not int or not 0 <= position < geometry["c3_num_qubits"]
           for position in (shape["target_register_indices"] if contract["record_type"] == "query"
                            else shape["actual_load_target_register_indices"])):
        raise ValueError("support/query contract contains a target qarg outside the actual C3 circuit")
    if contract["record_type"] == "query":
        if type(shape["span"][0]) is not int or type(shape["span"][1]) is not int:
            raise ValueError("query contract span endpoints must be strict integers")
        if not 0 <= shape["span"][0] <= shape["span"][1] <= geometry["trace_gate_count"]:
            raise ValueError("query contract span is outside the admitted C3 trace gate count")
    expected_nullable = (
        frozenset({("expected_reflected_coordinate",)})
        if contract["record_type"] == "support"
        else (frozenset({("address_before", "validity"),
                         ("address_after", "validity")})
              if not geometry["validity_register_present"] else frozenset())
    )
    if type(contract["nullable_paths"]) is not frozenset or contract["nullable_paths"] != expected_nullable:
        raise ValueError("support/query contract nullable paths differ from the canonical schema")
    if type(contract["integer_ranges"]) is not dict or type(contract["fixed_integer_paths"]) is not frozenset:
        raise ValueError("support/query contract range/fixed-path tables have invalid types")
    expected_ranges = _expected_numeric_ranges(contract["record_type"], shape, geometry)
    integer_paths = _contract_integer_paths(shape)
    if not set(expected_ranges).issubset(integer_paths):
        raise ValueError("support/query contract physical range path has a non-integer schema leaf")
    for path, interval in contract["integer_ranges"].items():
        if (type(path) is not tuple or not path or type(interval) is not tuple or len(interval) != 2
                or any(type(part) not in (str, int) for part in path)
                or any(type(bound) is not int for bound in interval)
                or interval[0] > interval[1]
                or interval[0] < _MIN_JSON_INT or interval[1] > _MAX_JSON_INT):
            raise ValueError("support/query contract contains malformed/out-of-int64 range endpoints")
    if contract["integer_ranges"] != expected_ranges:
        raise ValueError("support/query contract physical range table differs from admitted schema/geometry")
    expected_fixed = _known_fixed_integer_paths(contract["record_type"], shape)
    for path in contract["fixed_integer_paths"]:
        if (type(path) is not tuple or not path or path not in integer_paths
                or any(type(part) not in (str, int) for part in path)):
            raise ValueError("support/query contract contains an unknown fixed integer path")
    if contract["fixed_integer_paths"] != expected_fixed:
        raise ValueError("support/query contract fixed integer paths differ from declared event metadata")
    if (type(contract["row_upper_bytes"]) is not int
            or not 1 <= contract["row_upper_bytes"] <= MAX_SERIALIZED_BUFFER_BYTES):
        raise ValueError("support/query numeric contract has an invalid schema-derived row bound")
    if _numeric_contract_digest(contract) != contract["contract_sha256"]:
        raise ValueError("support/query numeric contract digest mismatch")
    recomputed_bound = len(_json_line(_contract_bound_tree(
        shape, contract["integer_ranges"], contract["fixed_integer_paths"],
        contract["nullable_paths"],
    )))
    if recomputed_bound != contract["row_upper_bytes"]:
        raise ValueError("support/query numeric contract row bound differs from its schema/domain derivation")


class _ValidatedNumericContract:
    __slots__ = ("_definition", "case_id", "policy", "record_type")

    def __init__(self, definition: dict[str, Any], group: dict[str, Any]) -> None:
        _validate_numeric_contract_definition(definition, group)
        object.__setattr__(self, "_definition", _freeze_contract_value(definition))
        object.__setattr__(self, "case_id", group["case_id"])
        object.__setattr__(self, "policy", group["policy"])
        object.__setattr__(self, "record_type", definition["record_type"])

    @property
    def definition(self) -> Mapping[str, Any]:
        return self._definition

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("validated numeric contract contexts are immutable")


def _validate_numeric_record_contract(record: dict[str, Any],
                                      contract: dict[str, Any] | _ValidatedNumericContract,
                                      group: dict[str, Any]) -> None:
    if isinstance(contract, _ValidatedNumericContract):
        if contract.case_id != group.get("case_id") or contract.policy != group.get("policy"):
            raise ValueError("validated numeric contract context differs from the executing case")
        definition = contract.definition
    else:
        _validate_numeric_contract_definition(contract, group)
        definition = contract
    contract = definition
    if type(record) is not dict or record.get("record_type") != contract["record_type"]:
        raise ValueError("support/query numeric contract record type mismatch")
    _validate_contract_shape(record, contract["shape"], contract)
    geometry = contract["geometry"]
    row, column = record["identity"]
    expected_identity_ordinal = row * (1 << geometry["column_width"]) + column
    if record["identity_ordinal"] != expected_identity_ordinal:
        raise ValueError(
            "support/query row identity_ordinal differs from row-major encoded address binding"
        )
    if record["point_id"] != _point_id(row, column):
        raise ValueError(f"{contract['record_type']} row point_id differs from its encoded address")
    displacement = record["raw_displacement"]
    valid_base = row < geometry["height"] and column < geometry["width"]
    if contract["record_type"] == "support":
        raw = [row + displacement[0], column + displacement[1]]
        if record["valid_base"] is not valid_base or record["expected_raw_coordinate"] != raw:
            raise ValueError("support row raw coordinate/validity differs from its admitted displacement")
        reflected = ([c3.b1.reflect_index(raw[0], geometry["height"]),
                      c3.b1.reflect_index(raw[1], geometry["width"])] if valid_base else None)
        if record["expected_reflected_coordinate"] != reflected:
            raise ValueError("support row reflected coordinate differs from admitted image-boundary arithmetic")
        expected_value = group["image"][reflected[0]][reflected[1]] if valid_base else 0
        if record["independent_expected_value"] != expected_value:
            raise ValueError("support row direct value differs from admitted reflected image arithmetic")
    else:
        before, after = record["address_before"], record["address_after"]
        expected_address = {
            "row": c3.b1.reflect_index(row + displacement[0], geometry["height"]),
            "column": c3.b1.reflect_index(column + displacement[1], geometry["width"]),
            "validity": int(valid_base) if geometry["validity_register_present"] else None,
        }
        if before != expected_address or after != expected_address:
            raise ValueError("query row address pre/post state differs from admitted reflection and validity")
        if list(record["span"]) != list(contract["shape"]["span"]):
            raise ValueError("query row compiled span differs from the exact admitted event ledger span")
        expected_value = group["image"][expected_address["row"]][expected_address["column"]] if valid_base else 0
        if (record["independent_expected_query_value"] != expected_value
                or record["observed_value"] != expected_value
                or record["target_after"] != (record["target_before"] ^ expected_value)
                or record["observed_value"] != (record["target_before"] ^ record["target_after"])):
            raise ValueError("query row target XOR/value differs from admitted reflected image arithmetic")


def _write_record(stream: Any, record: dict[str, Any], *,
                  contract: dict[str, Any] | _ValidatedNumericContract | None = None,
                  group: dict[str, Any] | None = None) -> int:
    record_type = record.get("record_type") if type(record) is dict else None
    if record_type in ("support", "query"):
        if contract is None or group is None:
            raise ValueError(f"{record_type} row lacks its admitted numeric contract before write")
        _validate_numeric_record_contract(record, contract, group)
    elif contract is not None or group is not None:
        raise ValueError("numeric support/query contract was supplied for a non-support/query record")
    data = _json_line(record)
    if len(data) > MAX_SERIALIZED_BUFFER_BYTES:
        raise ValueError(
            f"serialized JSONL row {len(data)} exceeds the separately bounded 8 MiB byte buffer"
        )
    row_upper = (contract.definition["row_upper_bytes"]
                 if isinstance(contract, _ValidatedNumericContract)
                 else contract["row_upper_bytes"] if contract is not None else None)
    if record_type in ("support", "query") and len(data) > row_upper:
        raise ValueError(
            f"serialized {record_type} row {len(data)} exceeds admitted row bound {row_upper}"
        )
    stream.write(data)
    return len(data)


def _emit_support_rows(stream: Any, group: dict[str, Any], bundle: dict[str, Any],
                       addresses: list[tuple[int, int]], point_refs: list[dict[str, Any]],
                       *, lane_offset: int = 0,
                       load_links: dict[str, dict[str, Any]] | None = None,
                       support_contracts: Sequence[dict[str, Any] | _ValidatedNumericContract] | None = None) -> int:
    occurrences = bundle["c3_bundle"]["schedule"]["occurrences"]
    if support_contracts is None:
        local_preflight = {"support_sample_count_per_identity": len(occurrences)}
        support_contracts = [
            _support_row_contract(group, local_preflight, bundle, ordinal, occurrence,
                                  (load_links or _support_load_event_map(bundle))[occurrence["occurrence_id"]])
            for ordinal, occurrence in enumerate(occurrences)
        ]
    if len(support_contracts) != len(occurrences):
        raise ValueError("support numeric contract count differs from the admitted C3 occurrence schedule")
    if load_links is None:
        load_links = _support_load_event_map(bundle)
    total_bytes = 0
    for lane, ((row, column), expected) in enumerate(zip(addresses, point_refs)):
        direct = expected["direct_samples"]
        seen: set[tuple[str, int]] = set()
        for occurrence_index, occurrence in enumerate(occurrences):
            key = (occurrence["endpoint_id"], occurrence["sample_index"])
            sample = direct.get(key)
            if sample is None or key in seen:
                raise ValueError("actual C3 schedule differs from independently enumerated raw support")
            seen.add(key)
            for field in ("orientation", "probe", "scale", "half", "sample_index",
                          "support_offset", "raw_displacement"):
                wanted = sample[field]
                observed = occurrence[field]
                if isinstance(wanted, tuple):
                    wanted = list(wanted)
                if isinstance(observed, tuple):
                    observed = list(observed)
                if wanted != observed:
                    raise ValueError(f"actual C3 support schedule differs on {field}")
            raw_offsets = bundle["c3_bundle"]["schedule"]["unique_raw_offsets"]
            try:
                expected_offset_index = raw_offsets.index(list(sample["raw_displacement"]))
            except ValueError as exc:
                raise ValueError("independent raw displacement is absent from the actual unique-offset ledger") from exc
            if occurrence["raw_offset_index"] != expected_offset_index:
                raise ValueError("actual C3 raw-offset index differs from independent displacement lookup")
            if load_links is None or occurrence["occurrence_id"] not in load_links:
                raise ValueError("support occurrence lacks its actual admitted C3 load-event link")
            link = load_links[occurrence["occurrence_id"]]
            record = _support_record(lane_offset + lane, row, column, occurrence_index,
                                     occurrence, sample, link)
            total_bytes += _write_record(
                stream, record, contract=support_contracts[occurrence_index], group=group,
            )
        if len(seen) != len(direct) or len(seen) != len(occurrences):
            raise ValueError("complete C3 raw support occurrence domain was not emitted")
        # The large per-point support map is discarded immediately after its
        # rows have been streamed; only response summaries survive execution.
        expected.pop("direct_samples", None)
    return total_bytes


def _support_record(identity_ordinal: int, row: int, column: int,
                    occurrence_ordinal: int, occurrence: dict[str, Any],
                    sample: dict[str, Any], link: dict[str, Any]) -> dict[str, Any]:
    return {
        "record_type": "support", "identity_ordinal": identity_ordinal,
        "identity": [row, column], "point_id": _point_id(row, column),
        "occurrence_ordinal": occurrence_ordinal,
        "occurrence": occurrence["occurrence_id"],
        "endpoint": occurrence["endpoint_id"],
        "orientation": occurrence["orientation"], "probe": occurrence["probe"],
        "scale": occurrence["scale"], "half": occurrence["half"],
        "sample_index": occurrence["sample_index"],
        "support_offset": list(occurrence["support_offset"]),
        "raw_offset_index": occurrence["raw_offset_index"],
        "raw_displacement": list(occurrence["raw_displacement"]),
        "expected_raw_coordinate": (None if sample["raw_coordinate"] is None
                                     else list(sample["raw_coordinate"])),
        "expected_reflected_coordinate": (None if sample["reflected_coordinate"] is None
                                           else list(sample["reflected_coordinate"])),
        "independent_expected_value": sample["value"],
        "evidence_kind": "independent_direct_c1_arithmetic",
        "valid_base": sample["valid_base"],
        "atom": occurrence.get("atom_id"),
        "actual_load_event_id": link["event_id"],
        "actual_load_query_ordinal": link["query_ordinal"],
        "actual_load_stage": link["stage"],
        "actual_load_target_register_indices": link["target_register_indices"],
        "actual_load_target_slot": link["target_slot"],
    }


def _query_event_ledger(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """Bind immutable C3 event metadata and actual circuit operands once per shard."""
    ledger: list[dict[str, Any]] = []
    events = bundle["c3_bundle"]["query_events"]
    spans = bundle["c3_metrics"]["forward"]["query_spans"]
    if len(events) != len(spans):
        raise ValueError("actual C3 event ledger and compiled spans disagree")
    for ordinal, (event, span) in enumerate(zip(events, spans)):
        address_positions, target_positions = _query_event_qargs(bundle, event)
        ledger.append({
            "query_ordinal": ordinal,
            "event_id": event["event_id"],
            "kind": event["kind"], "stage": event["stage"],
            "pair_id": event["pair_id"],
            "raw_offset_index": event["raw_offset_index"],
            "raw_displacement": list(event["raw_displacement"]),
            "endpoint_consumers": event["endpoint_consumers"],
            "consumer_class": event["consumer_class"],
            "instruction_index": event["instruction_index"],
            "compiled_span": list(span),
            "address_register_indices": address_positions,
            "target_register_indices": target_positions,
            "target_slot": (event["raw_offset_index"] %
                            bundle["c3_bundle"]["layout"]["admission_upper_bounds"]["cache_tile_slots"]
                            if bundle["policy"] == "CACHE_INTENSITIES" else None),
        })
    return ledger


def _support_load_event_map(bundle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Link every schedule occurrence to its unique forward LOAD event."""
    occurrences = bundle["c3_bundle"]["schedule"]["occurrences"]
    events = bundle["c3_bundle"]["query_events"]
    policy = bundle["policy"]
    loads = [(ordinal, event) for ordinal, event in enumerate(events)
             if event["kind"] == "load" and (
                 (policy == "RECOMPUTE" and event["stage"] == "sample")
                 or (policy == "CACHE_INTENSITIES" and event["stage"] == "tile_load")
                 or (policy == "REUSE_PARTIAL_SUMS" and event["stage"] == "atom_build"))]
    by_offset: dict[int, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for ordinal, event in loads:
        by_offset[event["raw_offset_index"]].append((ordinal, event))
    atom_for_offset = {
        offset: atom["atom_id"]
        for atom in bundle["c3_bundle"]["schedule"]["atoms"]
        for offset in atom["offset_indices"]
    }
    consumed: dict[int, int] = defaultdict(int)
    result: dict[str, dict[str, Any]] = {}
    for occurrence in occurrences:
        offset = occurrence["raw_offset_index"]
        candidates = by_offset.get(offset, [])
        if not candidates:
            raise ValueError("actual query ledger omits a required support offset load")
        if policy == "RECOMPUTE":
            # RECOMPUTE emits one load per occurrence, ordered by the full schedule.
            ordinal, event = candidates[consumed[offset]]
            consumer = event["endpoint_consumers"]
            if (len(consumer) != 1
                    or consumer[0]["endpoint_id"] != occurrence["endpoint_id"]
                    or consumer[0]["orientation"] != occurrence["orientation"]
                    or consumer[0]["probe"] != occurrence["probe"]
                    or consumer[0]["scale"] != occurrence["scale"]
                    or consumer[0]["half"] != occurrence["half"]):
                raise ValueError("RECOMPUTE query load does not belong to its ordered support occurrence")
            consumed[offset] += 1
        else:
            if len(candidates) != 1:
                raise ValueError("shared C3 policy does not have one unique load event per raw offset")
            ordinal, event = candidates[0]
            if policy == "REUSE_PARTIAL_SUMS" and atom_for_offset.get(offset) != occurrence["atom_id"]:
                raise ValueError("partial-sum support link crosses its admitted actual atom build")
        address_positions, target_positions = _query_event_qargs(bundle, event)
        result[occurrence["occurrence_id"]] = {
            "event_id": event["event_id"], "query_ordinal": ordinal,
            "stage": event["stage"], "kind": event["kind"],
            "raw_offset_index": offset,
            "address_register_indices": address_positions,
            "target_register_indices": target_positions,
            "target_slot": (offset % bundle["c3_bundle"]["layout"]["admission_upper_bounds"]["cache_tile_slots"]
                            if policy == "CACHE_INTENSITIES" else None),
        }
    if len(result) != len(occurrences):
        raise ValueError("actual support occurrence to query event map is incomplete")
    if policy == "RECOMPUTE" and sum(consumed.values()) != len(loads):
        raise ValueError("RECOMPUTE query ledger contains unlinked occurrence loads")
    return result


def _query_event_qargs(bundle: dict[str, Any], event: dict[str, Any]) -> tuple[list[int], list[int]]:
    circuit = bundle["c3_bundle"]["circuit"]
    index = event.get("instruction_index")
    if type(index) is not int or not 0 <= index < len(circuit.data):
        raise ValueError("C3 actual query event has an invalid instruction index")
    instruction = circuit.data[index]
    operation = instruction.operation
    token = (str(getattr(operation, "name", "")) + " "
             + str(getattr(operation, "label", ""))).upper()
    if "O_I" not in token:
        raise ValueError("C3 event instruction is not the actual labelled image query")
    qargs = [circuit.find_bit(qubit).index for qubit in instruction.qubits]
    registers = bundle["c3_bundle"]["register_indices"]
    address = (registers["reflected_row"] + registers["reflected_column"]
               + registers["validity"])
    expected_target = registers["pixel"]
    if bundle["policy"] == "CACHE_INTENSITIES":
        bit_depth = bundle["bit_depth"]
        slots = bundle["c3_bundle"]["layout"]["admission_upper_bounds"]["cache_tile_slots"]
        slot = event["raw_offset_index"] % slots
        expected_target = registers["cache_tile"][slot * bit_depth:(slot + 1) * bit_depth]
    if qargs != address + expected_target:
        raise ValueError("C3 actual query operands differ from the admitted address/value registers")
    return address, expected_target


def _trace_query_lanes(stream: Any, group: dict[str, Any], bundle: dict[str, Any],
                       addresses: list[tuple[int, int]], *,
                       query_contracts: Sequence[dict[str, Any] | _ValidatedNumericContract] | None = None
                       ) -> tuple[list[int], int]:
    c3_bundle = bundle["c3_bundle"]
    program = c3_bundle["primitive_program"]
    width = c3_bundle["circuit"].num_qubits
    admission = _program_admit(program, width, group["case_id"] + " actual C3 trace")
    indices = c3_bundle["register_indices"]
    bases = [_initial_basis(indices, row, column) for row, column in addresses]
    lane_state = _basis_lanes(bases, width)
    lane_mask = (1 << len(addresses)) - 1
    spans = [tuple(span) for span in bundle["c3_metrics"]["forward"]["query_spans"]]
    events = c3_bundle["query_events"]
    if len(spans) != len(events):
        raise ValueError("actual C3 event ledger and query spans differ")
    admitted_preflight = group.get("_preflight")
    if (type(admitted_preflight) is dict
            and len(spans) != admitted_preflight.get("c3_query_event_count_per_identity")):
        raise ValueError("actual C3 event ledger and query spans differ from preflight")
    if query_contracts is None:
        local_preflight = {"support_sample_count_per_identity": len(bundle["c3_bundle"]["schedule"]["occurrences"])}
        query_contracts = [
            _query_row_contract(group, local_preflight, bundle, ordinal, event)
            for ordinal, event in enumerate(events)
        ]
    if len(query_contracts) != len(events):
        raise ValueError("query numeric contract count differs from the admitted C3 event ledger")
    if admission["gate_count"] != (admitted_preflight or {}).get("c3_trace_gate_count", admission["gate_count"]):
        raise ValueError("actual C3 query-trace program changed after preflight")
    address_count = (len(indices["reflected_row"]) + len(indices["reflected_column"])
                     + len(indices["validity"]))
    n_row, n_column = len(indices["reflected_row"]), len(indices["reflected_column"])
    cursor = 0
    total_bytes = 0
    for ordinal, (event, span) in enumerate(zip(events, spans)):
        start, end, identity, role = span
        expected_role = "loads" if event["kind"] == "load" else "unloads"
        if (type(start) is not int or type(end) is not int or start < cursor
                or end < start or end > len(program) or role != expected_role):
            raise ValueError("actual C3 query span is out of order or mislabeled")
        if event.get("compiled_span") != [start, end]:
            raise ValueError("actual C3 query span differs from its event ledger binding")
        _run_lane_range(lane_state, program, cursor, start, lane_mask)
        address_positions, target_positions = _query_event_qargs(bundle, event)
        before_rows = []
        for lane, (row, column) in enumerate(addresses):
            before_address = {
                "row": _lane_value(lane_state, lane, address_positions[:n_row]),
                "column": _lane_value(lane_state, lane, address_positions[n_row:n_row + n_column]),
                "validity": (_lane_value(lane_state, lane, address_positions[n_row + n_column:])
                             if indices["validity"] else None),
            }
            valid = row < len(group["image"]) and column < len(group["image"][0])
            displacement = event["raw_displacement"]
            expected_address = {
                "row": c3.b1.reflect_index(row + displacement[0], len(group["image"])),
                "column": c3.b1.reflect_index(column + displacement[1], len(group["image"][0])),
                "validity": int(valid) if indices["validity"] else None,
            }
            if before_address != expected_address:
                raise ValueError("actual query pre-state differs from independently reflected raw displacement")
            target_before = _lane_value(lane_state, lane, target_positions)
            before_rows.append((before_address, target_before, valid))
        _run_lane_range(lane_state, program, start, end, lane_mask)
        for lane, ((row, column), (before_address, target_before, valid)) in enumerate(zip(addresses, before_rows)):
            address_after = {
                "row": _lane_value(lane_state, lane, address_positions[:n_row]),
                "column": _lane_value(lane_state, lane, address_positions[n_row:n_row + n_column]),
                "validity": (_lane_value(lane_state, lane, address_positions[n_row + n_column:])
                             if indices["validity"] else None),
            }
            target_after = _lane_value(lane_state, lane, target_positions)
            expected_value = (group["image"][before_address["row"]][before_address["column"]]
                              if valid else 0)
            if address_after != before_address or target_after != (target_before ^ expected_value):
                raise ValueError("actual query transition differs from reflected image value XOR")
            record = {
                "record_type": "query", "identity_ordinal": lane,
                "identity": [row, column], "point_id": _point_id(row, column),
                "query_ordinal": ordinal, "event_id": event["event_id"],
                "raw_offset_index": event["raw_offset_index"],
                "raw_displacement": list(event["raw_displacement"]),
                "span": [start, end], "role": role,
                "address_before": before_address, "address_after": address_after,
                "target_register_indices": target_positions,
                "target_before": target_before, "target_after": target_after,
                "observed_value": target_before ^ target_after,
                "independent_expected_query_value": expected_value,
                "evidence_kind": "actual_admitted_c3_query_span",
            }
            total_bytes += _write_record(
                stream, record, contract=query_contracts[ordinal], group=group,
            )
        cursor = end
    _run_lane_range(lane_state, program, cursor, len(program), lane_mask)
    return [_basis_for_lane(lane_state, lane) for lane in range(len(addresses))], total_bytes


def _basis_hex(basis: int, width: int) -> str:
    return format(basis, f"0{(width + 3) // 4}x")


def _actual_registers(bundle: dict[str, Any], basis: int) -> dict[str, Any]:
    c3_indices = bundle["c3_bundle"]["register_indices"]
    return {
        "base_row": _register(basis, bundle["register_indices"]["base_row"]),
        "base_column": _register(basis, bundle["register_indices"]["base_column"]),
        "endpoint_sums": {name: _register(basis, bits)
                          for name, bits in c3_indices["endpoint_sums"].items()},
        "signed_responses": {name: _register(basis, bits)
                             for name, bits in c3_indices["signed_responses"].items()},
        "central_magnitude": _register(basis, bundle["_local_registers"]["central_mag"]),
        "neighbour_magnitude": _register(basis, bundle["_local_registers"]["neighbour_mag"]),
        "threshold_flag": _register(basis, bundle["_local_registers"]["threshold_flag"]),
        "ge_flag": _register(basis, bundle["_local_registers"]["ge_flag"]),
        "gt_flag": _register(basis, bundle["_local_registers"]["gt_flag"]),
        "conjunction": _register(basis, bundle["_local_registers"]["conjunction"]),
        "local_maxima": _register(basis, bundle["register_indices"]["local_maxima"]),
    }


def _register_positions(value: Any) -> list[int]:
    if type(value) is int:
        return [value]
    if isinstance(value, dict):
        return [position for item in value.values() for position in _register_positions(item)]
    if isinstance(value, (list, tuple)):
        return [position for item in value for position in _register_positions(item)]
    raise ValueError("actual register-index tree contains an unsupported value")


def _stage_execute_lanes(group: dict[str, Any], bundle: dict[str, Any],
                         addresses: list[tuple[int, int]], point_refs: list[dict[str, Any]],
                         query_final: list[int], *,
                         capture_sink: Callable[[dict[str, Any]], None] | None = None
                         ) -> tuple[list[dict[str, Any]], dict[tuple[int, int], tuple[int, ...]]]:
    circuit = bundle["circuit"]
    indices = bundle["register_indices"]
    c3_indices = bundle["c3_bundle"]["register_indices"]
    width = circuit.num_qubits
    output_mask = (1 << len(indices["local_maxima"])) - 1
    initial_targets = [((ordinal * 0x9E37 + 0x51 + group["j_max"]) & output_mask)
                       for ordinal in range(len(addresses))]
    initial = [_initial_basis(indices, row, column, target)
               for (row, column), target in zip(addresses, initial_targets)]
    for lane, query_basis in enumerate(query_final):
        expected_c3 = c3._expected_register_basis(
            bundle["c3_bundle"], addresses[lane][0], addresses[lane][1],
            point_refs[lane]["endpoint_sums"], point_refs[lane]["direct_responses"],
        )
        if query_basis != expected_c3:
            raise ValueError("actual full query trace output differs from independent C3 register arithmetic")
    forward_program, inverse_program = bundle["primitive_program"], bundle["inverse_primitive_program"]
    forward_admission = _program_admit(forward_program, width, group["case_id"] + " C4 clean forward")
    inverse_admission = _program_admit(inverse_program, width, group["case_id"] + " C4 clean inverse")
    preflight = group["_preflight"]
    if (forward_admission["gate_count"] != preflight["primitive_gate_count"]
            or inverse_admission["gate_count"] != preflight["inverse_primitive_gate_count"]):
        raise ValueError("C4 actual admitted program changed after complete preflight")
    state = _basis_lanes(initial, width)
    lane_mask = (1 << len(addresses)) - 1
    captures: list[dict[str, Any]] = []
    last_capture_name: str | None = None
    local_indices = bundle["_local_registers"]["workspace"]
    for stage in preflight["stage_spans"]:
        _run_lane_range(state, forward_program, stage["start"], stage["end"], lane_mask)
        capture = stage["capture"]
        if capture == "signed_responses":
            for lane, point_ref in enumerate(point_refs):
                actual = _basis_for_lane(state, lane)
                expected = c3._expected_register_basis(
                    bundle["c3_bundle"], addresses[lane][0], addresses[lane][1],
                    point_ref["endpoint_sums"], point_ref["direct_responses"],
                )
                expected = _put_register(expected, indices["local_maxima"], initial_targets[lane])
                if actual != expected:
                    raise ValueError("actual C3 response stage differs from full direct arithmetic and target preservation")
        elif capture in ("center", "threshold", "negative_magnitude", "negative"):
            orientation, scale = stage["orientation"], stage["scale"]
            decision_key = f"{orientation}_J{scale}"
            for lane, point_ref in enumerate(point_refs):
                actual = _actual_registers(bundle, _basis_for_lane(state, lane))
                wanted = point_ref["magnitudes"][decision_key]
                flags = point_ref["decisions"][decision_key]
                if capture == "center" and actual["central_magnitude"] != wanted["center"]:
                    raise ValueError("actual C4 center magnitude stage differs from B2")
                if capture == "threshold" and (
                        actual["central_magnitude"] != wanted["center"]
                        or actual["threshold_flag"] != flags["threshold"]):
                    raise ValueError("actual C4 threshold comparator output differs from B2")
                if capture == "negative_magnitude" and (
                        actual["central_magnitude"] != wanted["center"]
                        or actual["neighbour_magnitude"] != wanted["negative"]):
                    raise ValueError("actual C4 negative-neighbour magnitude stage differs from B2")
                if capture == "negative" and (
                        actual["central_magnitude"] != wanted["center"]
                        or actual["neighbour_magnitude"] != wanted["negative"]
                        or actual["threshold_flag"] != flags["threshold"]
                        or actual["ge_flag"] != flags["ge"]):
                    raise ValueError("actual C4 negative-neighbour magnitude/comparator stage differs from B2")
        elif capture in ("positive_magnitude", "positive"):
            decision_key = f"{stage['orientation']}_J{stage['scale']}"
            for lane, point_ref in enumerate(point_refs):
                actual = _actual_registers(bundle, _basis_for_lane(state, lane))
                wanted = point_ref["magnitudes"][decision_key]
                flags = point_ref["decisions"][decision_key]
                if capture == "positive_magnitude" and (
                        actual["central_magnitude"] != wanted["center"]
                        or actual["neighbour_magnitude"] != wanted["positive"]):
                    raise ValueError("actual C4 positive-neighbour magnitude stage differs from B2")
                if capture == "positive" and (
                        actual["central_magnitude"] != wanted["center"]
                        or actual["neighbour_magnitude"] != wanted["positive"]
                        or actual["threshold_flag"] != flags["threshold"]
                        or actual["gt_flag"] != flags["gt"]):
                    raise ValueError("actual C4 positive-neighbour magnitude/comparator stage differs from B2")
        elif capture == "conjunction":
            for lane, point_ref in enumerate(point_refs):
                actual = _actual_registers(bundle, _basis_for_lane(state, lane))
                decision_key = f"{stage['orientation']}_J{stage['scale']}"
                flags = point_ref["decisions"][decision_key]
                if actual["conjunction"] != (flags["threshold"] & flags["ge"]):
                    raise ValueError("actual C4 conjunction compute differs from threshold AND GE")
        elif capture == "maximum":
            output_bit = stage["output_bit"]
            decision_key = f"{stage['orientation']}_J{stage['scale']}"
            for lane, (point_ref, target) in enumerate(zip(point_refs, initial_targets)):
                actual = _actual_registers(bundle, _basis_for_lane(state, lane))
                expected_bit = point_ref["decisions"][decision_key]["maximum"]
                expected_target = target ^ (expected_bit << output_bit)
                if actual["local_maxima"] & (1 << output_bit) != expected_target & (1 << output_bit):
                    raise ValueError("actual C4 maxima XOR stage does not toggle the arbitrary target by the predicate")
        elif capture == "local_workspace_restored":
            for lane in range(len(addresses)):
                basis = _basis_for_lane(state, lane)
                if any((basis >> position) & 1 for position in local_indices):
                    raise ValueError("actual C4 local magnitude/comparator workspace failed zero restoration")
        elif capture == "final_clean_state":
            pass
        elif capture is None:
            continue
        else:
            raise ValueError(f"unknown actual C4 stage capture {capture!r}")
        if capture in ("signed_responses", "center", "threshold", "negative_magnitude",
                       "negative", "positive_magnitude", "positive", "conjunction", "maximum",
                       "local_workspace_restored", "final_clean_state"):
            rows = []
            for lane, ((row, column), point_ref) in enumerate(zip(addresses, point_refs)):
                basis = _basis_for_lane(state, lane)
                actual_registers = _actual_registers(bundle, basis)
                if capture == "final_clean_state":
                    expected_c3 = _initial_basis(c3_indices, row, column)
                else:
                    expected_c3 = c3._expected_register_basis(
                        bundle["c3_bundle"], row, column,
                        point_ref["endpoint_sums"], point_ref["direct_responses"],
                    )
                if basis & ((1 << bundle["resources"]["c3_num_qubits"]) - 1) != expected_c3:
                    raise ValueError("actual C4 local stage changed its complete C3 response registers")
                if capture == "signed_responses":
                    observed_registers = actual_registers
                else:
                    observed_registers = {
                        name: actual_registers[name]
                        for name in ("base_row", "base_column", "central_magnitude",
                                     "neighbour_magnitude", "threshold_flag", "ge_flag",
                                     "gt_flag", "conjunction", "local_maxima")
                    }
                    observed_registers["local_workspace_nonzero_indices"] = [
                        position for position in local_indices if (basis >> position) & 1
                    ]
                c3_state = basis & ((1 << bundle["resources"]["c3_num_qubits"]) - 1)
                record = {
                    "record_type": "stage", "stage": stage["name"],
                    "capture": capture,
                    "identity_ordinal": lane,
                    "identity": [row, column], "point_id": _point_id(row, column),
                    "c3_response_state_sha256": _sha256(
                        c3_state.to_bytes((bundle["resources"]["c3_num_qubits"] + 7) // 8, "little")
                    ),
                    "registers": observed_registers,
                }
                if stage.get("orientation") is not None:
                    record["orientation"] = stage["orientation"]
                    record["scale"] = stage["scale"]
                if capture in ("center", "threshold", "negative_magnitude", "negative",
                               "positive_magnitude", "positive", "conjunction"):
                    decision_key = f"{stage['orientation']}_J{stage['scale']}"
                    record["expected"] = {
                        "magnitudes": point_ref["magnitudes"][decision_key],
                        "flags": point_ref["decisions"][decision_key],
                        "threshold_value": point_ref["thresholds"][decision_key],
                    }
                elif capture == "maximum":
                    record["output_bit"] = stage["output_bit"]
                    record["expected_predicate_bit"] = point_ref["decisions"][
                        f"{stage['orientation']}_J{stage['scale']}"]["maximum"]
                elif capture == "local_workspace_restored":
                    record["local_workspace_zero"] = True
                    record["local_workspace_qubit_count"] = len(local_indices)
                elif capture == "final_clean_state":
                    c3_workspace = [
                        position
                        for name, value in c3_indices.items()
                        if name not in ("base_row", "base_column")
                        for position in _register_positions(value)
                    ]
                    if len(set(c3_workspace)) != len(c3_workspace):
                        raise ValueError("C3 workspace register map assigns a qubit more than once")
                    c3_nonzero = [position for position in c3_workspace if (basis >> position) & 1]
                    if c3_nonzero:
                        raise ValueError("actual final C4 cleanup left C3 workspace bits nonzero")
                    record["c3_workspace_zero"] = True
                    record["c3_workspace_qubit_count"] = len(c3_workspace)
                    record["c3_workspace_nonzero_indices"] = c3_nonzero
                rows.append(record)
            stage_capture = {"stage": stage["name"], "lanes": rows}
            last_capture_name = stage["name"]
            if capture_sink is None:
                captures.append(stage_capture)
            else:
                capture_sink(stage_capture)
    forward_final = [_basis_for_lane(state, lane) for lane in range(len(addresses))]
    results: list[dict[str, Any]] = []
    compact_outputs: dict[tuple[int, int], tuple[int, ...]] = {}
    for lane, ((row, column), point_ref, target, final) in enumerate(
            zip(addresses, point_refs, initial_targets, forward_final)):
        maxima = _register(final, indices["local_maxima"])
        expected_output = target ^ point_ref["maxima_bits"]
        if maxima != expected_output:
            raise ValueError("actual clean C4 forward output differs from B2 for complete maxima register")
        if (_register(final, indices["base_row"]) != row
                or _register(final, indices["base_column"]) != column):
            raise ValueError("actual clean C4 forward changed the full encoded address")
        if any((final >> position) & 1 for position in indices["workspace"]):
            raise ValueError("actual clean C4 forward did not uncompute all allocated workspace")
        compact_outputs[(row, column)] = tuple(
            ((maxima >> output_bit) & 1) ^ ((target >> output_bit) & 1)
            for output_bit in range(len(indices["local_maxima"]))
        )
        expected_basis = _initial_basis(indices, row, column, expected_output)
        if final != expected_basis:
            raise ValueError("actual clean C4 complete basis differs from exact address/output-only basis")

    forward_then_inverse = execute_lanes(inverse_program, forward_final, width, validate=False)
    inverse_first = execute_lanes(inverse_program, initial, width, validate=False)
    inverse_then_forward = execute_lanes(forward_program, inverse_first, width, validate=False)
    for lane, initial_basis in enumerate(initial):
        if forward_then_inverse[lane] != initial_basis:
            raise ValueError("actual C4 forward-then-inverse failed complete-basis identity")
        if inverse_then_forward[lane] != initial_basis:
            raise ValueError("actual C4 inverse-then-forward failed complete-basis identity")
    if last_capture_name != "c3_workspace_uncomputed":
        raise ValueError("stage checkpoints omit the actual final C3 cleanup boundary")
    for lane, point_ref in enumerate(point_refs):
        point_ref["_actual"] = {
            "identity_ordinal": lane,
            "initial_basis_hex": _basis_hex(initial[lane], width),
            "forward_basis_hex": _basis_hex(forward_final[lane], width),
            "forward_inverse_basis_hex": _basis_hex(forward_then_inverse[lane], width),
            "inverse_first_basis_hex": _basis_hex(inverse_first[lane], width),
            "inverse_forward_basis_hex": _basis_hex(inverse_then_forward[lane], width),
            "arbitrary_target_before": initial_targets[lane],
            "actual_maxima_register_after": _register(forward_final[lane], indices["local_maxima"]),
            "address_preserved": True, "workspace_zero": True,
            "forward_then_inverse_restored": True,
            "inverse_then_forward_restored": True,
            "complete_forward_output_equal": True,
        }
    return captures, compact_outputs


def _case_header(group: dict[str, Any], preflight: dict[str, Any],
                 bundle: dict[str, Any]) -> dict[str, Any]:
    height, width = len(group["image"]), len(group["image"][0])
    row_width, column_width = preflight["row_width"], preflight["column_width"]
    encoded_rows, encoded_columns = 1 << row_width, 1 << column_width
    padding = [[row, column]
               for row in range(encoded_rows) for column in range(encoded_columns)
               if row >= height or column >= width]
    return {
        "record_type": "shard_header", "schema_version": SCHEMA_VERSION,
        "case_id": group["case_id"], "policy": group["policy"],
        "source_case_ids": group["source_case_ids"],
        "all_source_case_ids": group["all_source_case_ids"],
        "source_scopes": group["source_scopes"],
        "configuration": {
            "image": group["image"], "height": height, "width": width,
            "bit_depth": group["bit_depth"], "j_max": group["j_max"],
            "lambda_rational": group["lambda_rational"],
        },
        "domain": {
            "row_width_bits": row_width, "column_width_bits": column_width,
            "encoded_row_values": [0, encoded_rows],
            "encoded_column_values": [0, encoded_columns],
            "encoded_identity_count": preflight["point_count"],
            "valid_identity_count": height * width,
            "padded_invalid_identity_count": len(padding),
            "padded_invalid_identities": padding,
            "registered_obligation_coordinates": [
                list(point) for point in sorted(group["registered_points"])
            ],
            "validity_predicate": "row < height AND column < width",
            "identity_order": "row-major, all encoded register states including padding",
        },
        "resource_structure": {
            "num_qubits": preflight["num_qubits"],
            "c3_num_qubits": preflight["c3_num_qubits"],
            "forward_primitive_gate_count": preflight["primitive_gate_count"],
            "inverse_primitive_gate_count": preflight["inverse_primitive_gate_count"],
            "c3_trace_gate_count": preflight["c3_trace_gate_count"],
            "support_sample_count_per_identity": preflight["support_sample_count_per_identity"],
            "query_event_count_per_identity": preflight["c3_query_event_count_per_identity"],
            "resources": bundle["resources"],
            "register_layout": bundle["circuit_register_layout"],
            "register_indices": bundle["register_indices"],
            "c3_register_indices": bundle["c3_bundle"]["register_indices"],
            "support_query_numeric_contract": preflight["numeric_contract"],
            "liveness": preflight["liveness"],
            "stage_spans": preflight["stage_spans"],
        },
        "support_occurrence_count": preflight["support_sample_count_per_identity"],
        "support_value_evidence": "Expected coordinate/value fields in support rows come from independent direct C1 arithmetic; actual observed values are joined by actual_load_event_id to query rows by (identity_ordinal,event_id).",
        "query_event_ledger": _query_event_ledger(bundle),
    }


def _identity_record(group: dict[str, Any], ordinal: int, row: int, column: int,
                     point_ref: dict[str, Any]) -> dict[str, Any]:
    return {
        "record_type": "identity", "identity_ordinal": ordinal,
        "identity": [row, column], "point_id": _point_id(row, column),
        "valid_base": point_ref["valid"],
        "independent_expected": {
            "endpoint_sums": point_ref["endpoint_sums"],
            "direct_signed_responses": point_ref["direct_responses"],
            "signed_responses": point_ref["signed_responses"],
            "magnitudes": point_ref["magnitudes"],
            "comparisons_and_maxima": point_ref["decisions"],
            "threshold_values": point_ref["thresholds"],
            "maxima_bits": point_ref["maxima_bits"],
            "oracle": "accepted B2 exact_maxima_chain and independent C3 direct integer sums",
        },
        "actual_execution": point_ref["_actual"],
    }


def _execute_group(group: dict[str, Any], preflight: dict[str, Any],
                   stream: Any) -> dict[str, Any]:
    """Execute one fully preflighted image/config/policy across all encoded lanes."""
    if (preflight.get("case_id") != group.get("case_id")
            or preflight.get("policy") != group.get("policy")):
        raise ValueError("C4 execution group does not match its admitted preflight identity")
    if "_preflight" in group and group["_preflight"] != preflight:
        raise ValueError(f"{group['case_id']} caller-supplied preflight metadata differs from admitted structure")
    bundle = c4.build_local_max_circuit(
        group["image"], group["bit_depth"], group["j_max"],
        tuple(group["lambda_rational"]), group["policy"], include_diagnostics=False,
    )
    _bind_local_registers(bundle)
    if (bundle["circuit"].num_qubits != preflight["num_qubits"]
            or len(bundle["primitive_program"]) != preflight["primitive_gate_count"]
            or len(bundle["inverse_primitive_program"]) != preflight["inverse_primitive_gate_count"]
            or _stage_spans(bundle) != preflight["stage_spans"]
            or _liveness(bundle) != preflight["liveness"]):
        raise ValueError(f"{group['case_id']} actual C4 structure changed after global preflight")
    execution_group = dict(group)
    execution_group["_preflight"] = preflight
    addresses = _addresses(preflight["row_width"], preflight["column_width"])
    if len(addresses) != preflight["point_count"]:
        raise ValueError("actual register-derived address domain differs from preflight")
    links = _support_load_event_map(bundle)
    event_ledger = _query_event_ledger(bundle)
    if len(links) != preflight["support_sample_count_per_identity"]:
        raise ValueError("actual C3 support to load-event mapping differs from preflight")
    support_contracts, query_contracts, _numeric_summary = _admit_numeric_contracts(
        execution_group, preflight, bundle, preflight.get("numeric_contract"),
    )
    header = _case_header(execution_group, preflight, bundle)
    total_bytes = _write_record(stream, header)
    reference = _reference_for_group(execution_group)
    point_refs: list[dict[str, Any]] = []
    for ordinal, (row, column) in enumerate(addresses):
        point_ref = _point_reference(group, reference, row, column)
        total_bytes += _emit_support_rows(
            stream, execution_group, bundle, [(row, column)], [point_ref],
            lane_offset=ordinal, load_links=links,
            support_contracts=support_contracts,
        )
        # Raw support is already persisted as rows. Retain only the compact
        # direct-response and B2 fields needed for later actual-stage checks.
        point_refs.append(point_ref)
    query_final, query_bytes = _trace_query_lanes(
        stream, execution_group, bundle, addresses, query_contracts=query_contracts,
    )
    total_bytes += query_bytes
    capture_count = 0

    def write_stage(stage_capture: dict[str, Any]) -> None:
        nonlocal total_bytes, capture_count
        for record in stage_capture["lanes"]:
            total_bytes += _write_record(stream, record)
            capture_count += 1

    _, compact_outputs = _stage_execute_lanes(
        execution_group, bundle, addresses, point_refs, query_final, capture_sink=write_stage,
    )
    for ordinal, ((row, column), point_ref) in enumerate(zip(addresses, point_refs)):
        total_bytes += _write_record(
            stream, _identity_record(execution_group, ordinal, row, column, point_ref),
        )
    expected_stage_records = preflight["stage_capture_count"] * preflight["point_count"]
    if capture_count != expected_stage_records:
        raise ValueError(
            f"actual C4 stage capture count {capture_count} differs from preflight {expected_stage_records}"
        )
    if len(compact_outputs) != len(addresses):
        raise ValueError("actual C4 output predicate map omits encoded identities")
    expected_rows = []
    expected_digest = hashlib.sha256()
    for (row, column), point_ref in zip(addresses, point_refs):
        expected = tuple(
            (point_ref["maxima_bits"] >> bit) & 1
            for bit in range(2 * group["j_max"])
        )
        if compact_outputs[(row, column)] != expected:
            raise ValueError("actual full-domain C4 output predicates differ from independent B2 expectations")
        expected_rows.append([row, column, list(expected)])
    expected_digest.update(_canonical_json(expected_rows).encode("utf-8"))
    if total_bytes > preflight["record_bounds"]["serialized_output_upper_bytes"]:
        raise ValueError(
            f"actual shard bytes {total_bytes} exceed schema-derived case bound "
            f"{preflight['record_bounds']['serialized_output_upper_bytes']}"
        )
    return {
        "case_id": group["case_id"], "policy": group["policy"],
        "identity_count": len(addresses), "support_row_count": len(addresses) * len(links),
        "query_event_count": len(addresses) * len(event_ledger),
        "stage_capture_count": capture_count, "serialized_bytes": total_bytes,
        "compact_outputs": compact_outputs,
        "actual_predicate_sha256": _basis_output_digest(compact_outputs),
        "independent_expected_predicate_sha256": expected_digest.hexdigest(),
    }


def _preflight_group(group: dict[str, Any]) -> dict[str, Any]:
    bundle = c4.build_local_max_circuit(
        group["image"], group["bit_depth"], group["j_max"],
        tuple(group["lambda_rational"]), group["policy"], include_diagnostics=False,
    )
    _bind_local_registers(bundle)
    indices = bundle["register_indices"]
    row_width, col_width = len(indices["base_row"]), len(indices["base_column"])
    if not 1 <= row_width <= 8 or not 1 <= col_width <= 8:
        raise ValueError(f"{group['case_id']} actual C4 address registers exceed extension bounds")
    point_count = (1 << row_width) * (1 << col_width)
    if point_count > MAX_POINTS_PER_LANE:
        raise ValueError(f"{group['case_id']} has {point_count} encoded identities, over 256-lane bound")
    if bundle["resources"]["num_qubits"] > 1024:
        raise ValueError(f"{group['case_id']} exceeds the unchanged C4 1024-qubit cap")
    if bundle["resources"]["primitive_gate_count"] > c4.MAX_C4_GATE_COUNT:
        raise ValueError(f"{group['case_id']} exceeds the unchanged C4 gate cap")
    forward = _program_admit(bundle["primitive_program"], bundle["circuit"].num_qubits,
                             group["case_id"] + " forward")
    inverse = _program_admit(bundle["inverse_primitive_program"], bundle["circuit"].num_qubits,
                             group["case_id"] + " inverse")
    _assert_output_target_independent(
        bundle["primitive_program"], bundle["inverse_primitive_program"],
        bundle["register_indices"]["local_maxima"], group["case_id"],
    )
    c3_program = _program_admit(bundle["c3_bundle"]["primitive_program"],
                                bundle["c3_bundle"]["circuit"].num_qubits,
                                group["case_id"] + " actual C3 query trace")
    c3_metrics = bundle["c3_metrics"]["forward"]
    query_count = len(c3_metrics["query_spans"])
    if query_count != len(bundle["c3_bundle"]["query_events"]):
        raise ValueError(f"{group['case_id']} actual C3 event and span counts differ")
    sample_count = len(bundle["c3_bundle"]["schedule"]["occurrences"])
    if sample_count < 1 or query_count < 1:
        raise ValueError(f"{group['case_id']} C3 actual query/sample structure is inconsistent")
    stages = _stage_spans(bundle)
    capture_names = {
        "signed_responses", "center", "threshold", "negative_magnitude", "negative",
        "positive_magnitude", "positive", "conjunction", "maximum",
        "local_workspace_restored", "final_clean_state",
    }
    stage_capture_count = sum(stage["capture"] in capture_names for stage in stages)
    row = {
        "case_id": group["case_id"], "policy": group["policy"],
        "point_count": point_count, "row_width": row_width, "column_width": col_width,
        "num_qubits": bundle["resources"]["num_qubits"],
        "c3_num_qubits": bundle["resources"]["c3_num_qubits"],
        "primitive_gate_count": len(bundle["primitive_program"]),
        "inverse_primitive_gate_count": len(bundle["inverse_primitive_program"]),
        "diagnostic_gate_count": None,
        "c3_trace_gate_count": len(bundle["c3_bundle"]["primitive_program"]),
        "c3_query_event_count_per_identity": query_count,
        "support_sample_count_per_identity": sample_count,
        "lane_gate_steps": point_count * (
            c3_program["gate_count"]
            + 2 * forward["gate_count"] + 2 * inverse["gate_count"]
        ),
        "program_gate_visits": (
            c3_program["gate_count"]
            + 2 * forward["gate_count"] + 2 * inverse["gate_count"]
        ),
        "output_target_control_independence": True,
        "c3_spans": query_count,
        "layout": bundle["circuit_register_layout"],
        "stage_spans": stages,
        "stage_capture_count": stage_capture_count,
        "liveness": _liveness(bundle),
        "c3_schedule_occurrence_ids": [row["occurrence_id"]
                                         for row in bundle["c3_bundle"]["schedule"]["occurrences"]],
        "resources": bundle["resources"],
    }
    row["record_bounds"] = _record_schema_bounds(group, row, bundle)
    row["working_set_bound_bytes"] = _working_set_bound(group, row, bundle)
    return row


_MAX_JSON_INT = (1 << 63) - 1
_MIN_JSON_INT = -(1 << 63)
_WIDE_COHERENT_STATE_FIELDS = (
    "normalized_complex_initial_state",
    "expected_full_output_state",
    "observed_full_output_state",
    "observed_inverse_after_forward_state",
    "observed_forward_after_inverse_state",
)
_WIDE_COHERENT_BASIS_PREFIX = (
    "compositional_and_dense_proofs", "coherent_full_wrapper",
)


def _coherent_basis_path_widths(proofs_template: dict[str, Any],
                                admitted_qubits: int) -> dict[tuple[Any, ...], int]:
    """Whitelist only accepted C4 sparse coherent-state basis leaves at actual width."""
    if type(proofs_template) is not dict or type(admitted_qubits) is not int:
        raise TypeError("coherent proof template and admitted qubit width must be strict values")
    if not 1 <= admitted_qubits <= 1024:
        raise ValueError("coherent proof basis width exceeds the unchanged C4 qubit cap")
    coherent = proofs_template.get("coherent_full_wrapper")
    if type(coherent) is not dict or coherent.get("num_qubits") != admitted_qubits:
        raise ValueError("accepted coherent proof width does not match the freshly admitted C4 wrapper")
    paths: dict[tuple[Any, ...], int] = {}
    basis_limit = 1 << admitted_qubits
    for state_name in _WIDE_COHERENT_STATE_FIELDS:
        rows = coherent.get(state_name)
        if type(rows) not in (list, tuple) or not rows:
            raise ValueError(f"accepted coherent proof state {state_name!r} has an invalid sparse-row schema")
        previous_basis = -1
        for row_index, row in enumerate(rows):
            if type(row) is not dict or set(row) != {"basis", "amplitude"}:
                raise ValueError(f"accepted coherent proof state {state_name!r} has a noncanonical sparse row")
            basis = row["basis"]
            if type(basis) is not int or not 0 <= basis < basis_limit:
                raise ValueError(f"accepted coherent proof basis at {state_name}[{row_index}] exceeds admitted width")
            if basis <= previous_basis:
                raise ValueError(f"accepted coherent proof state {state_name!r} is not strictly basis-sorted")
            previous_basis = basis
            amplitude = row["amplitude"]
            if (type(amplitude) not in (list, tuple) or len(amplitude) != 2
                    or any(type(component) not in (int, float) or not math.isfinite(component)
                           for component in amplitude)):
                raise ValueError(f"accepted coherent proof state {state_name!r} has an invalid amplitude pair")
            paths[_WIDE_COHERENT_BASIS_PREFIX + (state_name, row_index, "basis")] = admitted_qubits
    return paths


def _json_bound_tree(value: Any, *,
                     wide_integer_paths: dict[tuple[Any, ...], int] | None = None) -> Any:
    """Replace JSON leaves with schema maxima; only exact coherent basis paths may exceed int64."""
    paths = {} if wide_integer_paths is None else dict(wide_integer_paths)
    for path, width in paths.items():
        if (type(path) is not tuple or len(path) != 5
                or path[:2] != _WIDE_COHERENT_BASIS_PREFIX
                or path[2] not in _WIDE_COHERENT_STATE_FIELDS
                or type(path[3]) is not int or path[3] < 0 or path[4] != "basis"
                or type(width) is not int or not 1 <= width <= 1024):
            raise ValueError("wide integer schema contains a path outside the admitted coherent basis fields")
    used_paths: set[tuple[Any, ...]] = set()

    def visit(item: Any, path: tuple[Any, ...]) -> Any:
        if type(item) is bool:
            # JSON false is one byte longer than true, so it is the universal
            # boolean leaf for serialized-size admission only.
            return False
        if type(item) is int:
            if path in paths:
                width = paths[path]
                if not 0 <= item < (1 << width):
                    raise ValueError(f"coherent sparse basis integer at {path!r} exceeds admitted qubit width {width}")
                used_paths.add(path)
                return (1 << width) - 1
            if item < _MIN_JSON_INT or item > _MAX_JSON_INT:
                raise ValueError(f"schema bound found integer outside signed 64-bit range: {item}")
            # The signed minimum is 20 characters, covering both signs of every
            # admitted int64. Never infer the actual output value from this tree.
            return _MIN_JSON_INT
        if type(item) is float:
            if not math.isfinite(item):
                raise ValueError("schema bound cannot serialize a non-finite floating-point value")
            return -sys.float_info.max
        if isinstance(item, dict):
            return {key: visit(child, path + (key,)) for key, child in item.items()}
        if isinstance(item, (list, tuple)):
            return [visit(child, path + (index,)) for index, child in enumerate(item)]
        return item

    bounded = visit(value, ())
    unused = set(paths) - used_paths
    if unused:
        raise ValueError(f"wide coherent basis schema paths are absent from the sized tree: {sorted(unused)!r}")
    return bounded


def _schema_row_bytes(record: dict[str, Any]) -> int:
    return len(_json_line(_json_bound_tree(record)))


def _record_schema_bounds(group: dict[str, Any], preflight: dict[str, Any],
                          bundle: dict[str, Any]) -> dict[str, Any]:
    """Bound each JSONL schema by its exact shape and admitted numeric domain."""
    row_width, column_width = preflight["row_width"], preflight["column_width"]
    max_row, max_column = (1 << row_width) - 1, (1 << column_width) - 1
    max_identity = preflight["point_count"] - 1
    max_image_value = max(max(values) for values in group["image"])
    support_contracts, query_contracts, numeric_summary = _admit_numeric_contracts(
        group, preflight, bundle,
    )
    preflight["numeric_contract"] = numeric_summary
    support_row_bounds = [contract.definition["row_upper_bytes"]
                          for contract in support_contracts]
    query_row_bounds = [contract.definition["row_upper_bytes"]
                        for contract in query_contracts]
    if len(support_row_bounds) != preflight["support_sample_count_per_identity"]:
        raise ValueError("support row schema does not account for every admitted occurrence")
    if len(query_row_bounds) != preflight["c3_query_event_count_per_identity"]:
        raise ValueError("query row schema does not account for every admitted event")
    del support_contracts, query_contracts
    header = _case_header(group, preflight, bundle)
    header_bytes = _schema_row_bytes(header)
    reference = _reference_for_group(group)
    ref_row = min(len(group["image"]) - 1, 0)
    ref_column = min(len(group["image"][0]) - 1, 0)
    point_ref = _point_reference(group, reference, ref_row, ref_column)
    c3_indices = bundle["c3_bundle"]["register_indices"]
    numeric_contract_memory = {
        "admission_peak_object_graph_bytes": numeric_summary["admission_peak_object_graph_bytes"],
        "retained_object_graph_bytes": numeric_summary["retained_object_graph_bytes"],
        "accounting": "measured recursively over per-occurrence/event definitions and detached immutable contexts, including MappingProxy backing-dict container sizes",
    }

    c3_basis = c3._expected_register_basis(
        bundle["c3_bundle"], ref_row, ref_column,
        point_ref["endpoint_sums"], point_ref["direct_responses"],
    )
    sample_basis = _put_register(c3_basis, bundle["register_indices"]["local_maxima"],
                                 (1 << len(bundle["register_indices"]["local_maxima"])) - 1)
    actual_registers = _actual_registers(bundle, sample_basis)
    local_indices = bundle["_local_registers"]["workspace"]
    stage_row_bounds = []
    for stage in preflight["stage_spans"]:
        capture = stage["capture"]
        if capture not in {
            "signed_responses", "center", "threshold", "negative_magnitude", "negative",
            "positive_magnitude", "positive", "conjunction", "maximum",
            "local_workspace_restored", "final_clean_state",
        }:
            continue
        if capture == "signed_responses":
            registers = actual_registers
        else:
            registers = {
                name: actual_registers[name]
                for name in ("base_row", "base_column", "central_magnitude",
                             "neighbour_magnitude", "threshold_flag", "ge_flag",
                             "gt_flag", "conjunction", "local_maxima")
            }
            registers["local_workspace_nonzero_indices"] = (
                [] if capture in ("local_workspace_restored", "final_clean_state")
                else list(local_indices)
            )
        record = {
            "record_type": "stage", "stage": stage["name"],
            "capture": capture,
            "identity_ordinal": max_identity,
            "identity": [max_row, max_column], "point_id": _point_id(max_row, max_column),
            "c3_response_state_sha256": "0" * 64,
            "registers": registers,
        }
        if stage.get("orientation") is not None:
            record["orientation"] = stage["orientation"]
            record["scale"] = stage["scale"]
        key = f"{stage['orientation']}_J{stage['scale']}" if stage.get("orientation") else None
        if capture in ("center", "threshold", "negative_magnitude", "negative",
                       "positive_magnitude", "positive", "conjunction"):
            record["expected"] = {
                "magnitudes": point_ref["magnitudes"][key],
                "flags": point_ref["decisions"][key],
                "threshold_value": point_ref["thresholds"][key],
            }
        elif capture == "maximum":
            record["output_bit"] = stage["output_bit"]
            record["expected_predicate_bit"] = point_ref["decisions"][key]["maximum"]
        elif capture == "local_workspace_restored":
            record["local_workspace_zero"] = True
            record["local_workspace_qubit_count"] = len(local_indices)
        elif capture == "final_clean_state":
            c3_workspace = [
                position for name, value in c3_indices.items()
                if name not in ("base_row", "base_column")
                for position in _register_positions(value)
            ]
            record["c3_workspace_zero"] = True
            record["c3_workspace_qubit_count"] = len(c3_workspace)
            record["c3_workspace_nonzero_indices"] = []
        stage_row_bounds.append(_schema_row_bytes(record))
    if len(stage_row_bounds) != preflight["stage_capture_count"]:
        raise ValueError("stage row schema does not account for every captured boundary")

    actual_stub = {
        "identity_ordinal": max_identity,
        "initial_basis_hex": "f" * ((preflight["num_qubits"] + 3) // 4),
        "forward_basis_hex": "f" * ((preflight["num_qubits"] + 3) // 4),
        "forward_inverse_basis_hex": "f" * ((preflight["num_qubits"] + 3) // 4),
        "inverse_first_basis_hex": "f" * ((preflight["num_qubits"] + 3) // 4),
        "inverse_forward_basis_hex": "f" * ((preflight["num_qubits"] + 3) // 4),
        "arbitrary_target_before": _MAX_JSON_INT,
        "actual_maxima_register_after": _MAX_JSON_INT,
        "address_preserved": True, "workspace_zero": True,
        "forward_then_inverse_restored": True,
        "inverse_then_forward_restored": True,
        "complete_forward_output_equal": True,
    }
    point_ref["_actual"] = actual_stub
    identity_bytes = _schema_row_bytes(
        _identity_record(group, max_identity, max_row, max_column, point_ref),
    )
    point_count = preflight["point_count"]
    counts = {
        "shard_header": 1,
        "support": point_count * len(support_row_bounds),
        "query": point_count * len(query_row_bounds),
        "stage": point_count * len(stage_row_bounds),
        "identity": point_count,
    }
    per_schema = {
        "shard_header": header_bytes,
        "support": max(support_row_bounds),
        "query": max(query_row_bounds),
        "stage": max(stage_row_bounds),
        "identity": identity_bytes,
    }
    row_totals = {
        "shard_header": header_bytes,
        "support": point_count * sum(support_row_bounds),
        "query": point_count * sum(query_row_bounds),
        "stage": point_count * sum(stage_row_bounds),
        "identity": point_count * identity_bytes,
    }
    per_type_upper = {
        name: {
            "record_count": counts[name],
            "max_row_upper_bytes": per_schema[name],
            "total_upper_bytes": row_totals[name],
        }
        for name in counts
    }
    serialized_upper = sum(row_totals.values())
    largest_row = max(per_schema.values())
    if largest_row > MAX_SERIALIZED_BUFFER_BYTES:
        raise ValueError(f"{group['case_id']} one schema-derived JSONL row bound {largest_row} exceeds 8 MiB")
    return {
        "numeric_contract_memory": numeric_contract_memory,
        "record_counts": counts,
        "row_upper_bytes": per_schema,
        "row_total_upper_bytes": row_totals,
        "record_type_upper_bytes": per_type_upper,
        "serialized_output_upper_bytes": serialized_upper,
        "serialized_row_count": sum(counts.values()),
        "largest_serialized_row_upper_bytes": largest_row,
        "bound_method": "header once plus point_count times the sum of separately instantiated support occurrence, query event, captured stage, and identity row bounds; each record type also retains its maximum row bound. Support/query numeric leaves use declared physical widths/ranges and exact admitted event metadata; header, stage, and identity integer leaves use signed-int64 extrema. Manifest proof sizing allows wider integers only at the five exact coherent sparse-basis paths under the admitted wrapper qubit width.",
    }


def _working_set_bound(group: dict[str, Any], preflight: dict[str, Any],
                       bundle: dict[str, Any]) -> int:
    """Engineering estimate for one streamed case; authority parsing is separate."""
    programs = (bundle["primitive_program"], bundle["inverse_primitive_program"],
                bundle["c3_bundle"]["primitive_program"])
    flattened_program_bytes = sum(sys.getsizeof(program) for program in programs)
    flattened_program_bytes += sum(
        sys.getsizeof(gate) + sum(sys.getsizeof(operand) for operand in gate)
        for program in programs for gate in program
    )
    actual_instruction_count = bundle["circuit"].size() + bundle["c3_bundle"]["circuit"].size()
    # 512 bytes/instruction covers the Qiskit instruction, operation, operand
    # tuple/bit references, plus a separately retained primitive tuple.  The
    # measured Python primitive-container bytes above are charged in addition.
    circuit_instruction_objects = actual_instruction_count * 512
    lane_integer_arrays = (
        preflight["num_qubits"] * preflight["point_count"] * 64 * 8
    )
    numeric_contract_objects = preflight["record_bounds"]["numeric_contract_memory"][
        "admission_peak_object_graph_bytes"
    ]
    support_and_stage_transients = (
        preflight["support_sample_count_per_identity"] * 1_536
        + preflight["point_count"] * 16_384
        + MAX_SERIALIZED_BUFFER_BYTES
    )
    compact_preflight = 32 * 1024 * 1024
    runtime_margin = 128 * 1024 * 1024
    return (flattened_program_bytes + circuit_instruction_objects + lane_integer_arrays
            + numeric_contract_objects + support_and_stage_transients
            + compact_preflight + runtime_margin)


def _preflight(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Build and admit all actual structures before executing any address lane."""
    if len(groups) != 147:
        raise ValueError("extension requires exactly 147 deduplicated policy groups")
    rows: list[dict[str, Any]] = []
    for number, group in enumerate(groups, 1):
        try:
            row = _preflight_group(group)
        except Exception as exc:
            raise ValueError(f"C4 extension structural preflight stopped at {group['case_id']}: {type(exc).__name__}: {exc}") from exc
        rows.append(row)
        if number % 10 == 0 or number == len(groups):
            print(f"preflight {number}/{len(groups)}: {group['case_id']}", flush=True)
    identities = sum(row["point_count"] for row in rows)
    sample_rows = sum(row["point_count"] * row["support_sample_count_per_identity"] for row in rows)
    query_rows = sum(row["point_count"] * row["c3_query_event_count_per_identity"] for row in rows)
    lane_steps = sum(row["lane_gate_steps"] for row in rows)
    visits = sum(row["program_gate_visits"] for row in rows)
    if identities != MAX_IDENTITIES:
        raise ValueError(f"actual layouts give {identities} encoded identities, expected {MAX_IDENTITIES}")
    if sample_rows != 924_768:
        raise ValueError(f"actual C3 schedules give {sample_rows} support rows, expected 924768")
    if identities > MAX_IDENTITIES or lane_steps > MAX_GATE_LANE_STEPS:
        raise ValueError(f"preflight budget exceeded before address execution: points={identities}, lane_gate_steps={lane_steps}, cap={MAX_GATE_LANE_STEPS}")
    if visits > MAX_PROOF_GATE_VISITS:
        raise ValueError(f"preflight gate traversal budget exceeded: {visits} > {MAX_PROOF_GATE_VISITS}")
    shard_upper = sum(row["record_bounds"]["serialized_output_upper_bytes"] for row in rows)
    record_type_names = tuple(rows[0]["record_bounds"]["row_total_upper_bytes"])
    record_type_upper = {
        name: sum(row["record_bounds"]["row_total_upper_bytes"][name] for row in rows)
        for name in record_type_names
    }
    if sum(record_type_upper.values()) != shard_upper:
        raise ValueError("aggregate record-type byte breakdown does not equal the shard upper bound")
    max_row_upper = max(row["record_bounds"]["largest_serialized_row_upper_bytes"] for row in rows)
    if max_row_upper > MAX_SERIALIZED_BUFFER_BYTES:
        raise ValueError(f"one schema-derived row bound {max_row_upper} exceeds the 8 MiB serialization buffer")
    max_working_set = max(row["working_set_bound_bytes"] for row in rows)
    if max_working_set > A3_MEMORY_CAP_BYTES:
        raise ValueError(
            f"one admitted case working-set bound {max_working_set} exceeds unchanged A3 process cap {A3_MEMORY_CAP_BYTES}"
        )
    record_counts = {
        "shard_headers": len(groups),
        "identities": identities,
        "support_rows": sample_rows,
        "query_rows": query_rows,
        "stage_rows": sum(row["stage_capture_count"] * row["point_count"] for row in rows),
        "identity_summary_rows": identities,
    }
    return {
        "identity_count": identities, "support_row_count": sample_rows,
        "query_event_count": query_rows, "batch_gate_lane_steps": lane_steps,
        "program_gate_visits": visits, "record_counts": record_counts,
        "serialized_row_upper_bytes": max_row_upper,
        "working_set_upper_bytes": max_working_set,
        "shard_serialized_upper_bytes": shard_upper,
        "record_type_serialized_upper_bytes": record_type_upper,
        "record_type_bound_derivation": (
            "sum each instantiated support occurrence, query event, captured stage and identity schema row "
            "per identity; multiply those per-identity sums by the exact encoded identity count and charge "
            "one shard header per policy group"
        ),
        "manifest_metadata_upper_bytes": None,
        "markdown_serialized_upper_bytes": None,
        "serialized_output_upper_bytes": None,
        "caps": {"identity_count": MAX_IDENTITIES,
                  "point_lanes_per_group": MAX_POINTS_PER_LANE,
                  "batch_gate_lane_steps": MAX_GATE_LANE_STEPS,
                  "program_gate_visits": MAX_PROOF_GATE_VISITS,
                  "one_serialized_row_bytes": MAX_SERIALIZED_BUFFER_BYTES,
                  "one_group_working_set_estimate_bytes": A3_MEMORY_CAP_BYTES,
                  "serialized_output_bytes": MAX_OUTPUT_BYTES},
        "estimate_basis": "Serialized rows and total output are schema-derived exact upper bounds. The per-group Python working-set figure is an engineering estimate based on admitted gate/program structures, lane/register widths, maximum support multiplicity, one 8 MiB serialized row and explicit runtime/container margins; it is not a formal interpreter-allocation bound. The measured process high-water mark is checked before proofs/corpus and after each group; the unchanged 4 GiB A3 threshold is enforced at those checkpoints, not by a separate OS hard limit.",
        "groups": rows,
        "by_case_id": {row["case_id"]: row for row in rows},
    }


def _require_execution_environment(root: Path) -> dict[str, Any]:
    expected = {
        "PYTHONPATH": "", "PYTHONHOME": "", "PYTHONNOUSERSITE": "1",
        "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1",
    }
    observed = {name: os.environ.get(name, "") for name in expected}
    if observed != expected:
        raise ValueError(f"extension requires the pinned clean single-thread environment: {observed!r}")
    if sys.flags.dont_write_bytecode != 1:
        raise ValueError("extension requires Python -B so imports cannot create bytecode files")
    executable = Path(sys.executable).resolve(strict=True)
    try:
        executable_relative = executable.relative_to((root / ".venv-a3").resolve(strict=True))
    except ValueError as exc:
        raise ValueError("extension must run with the repository's pinned .venv-a3 interpreter") from exc
    if executable_relative.as_posix().casefold() not in ("scripts/python.exe", "bin/python"):
        raise ValueError("extension interpreter path is not the pinned venv Python executable")
    return {
        "python_executable_relative_path": executable_relative.as_posix(),
        "thread_environment": observed,
        "python_no_bytecode_requested": sys.flags.dont_write_bytecode == 1,
        "python_site_disabled": sys.flags.no_user_site == 1,
        "python_prefix_relative_to_repository": Path(sys.prefix).resolve().relative_to(root.resolve()).as_posix(),
        "working_directory_relative_to_repository": Path.cwd().resolve().relative_to(root.resolve()).as_posix(),
    }


def _basis_output_digest(outputs: dict[tuple[int, int], tuple[int, ...]]) -> str:
    rows = [[row, column, list(outputs[(row, column)])]
            for row, column in sorted(outputs)]
    return _sha256(_canonical_json(rows).encode("utf-8"))


def _scalar_equivalence_proof(groups: list[dict[str, Any]],
                              preflight: dict[str, Any]) -> dict[str, Any]:
    """Cross-check one actual lane per J/policy with the accepted scalar interpreter."""
    selected: dict[tuple[int, str], dict[str, Any]] = {}
    for group in sorted(groups, key=lambda row: (row["j_max"], row["policy"],
                                                  len(row["image"]) * len(row["image"][0]),
                                                  row["case_id"].encode("utf-8"))):
        if group["j_max"] in (1, 2, 3):
            selected.setdefault((group["j_max"], group["policy"]), group)
    if len(selected) != 9:
        raise ValueError("scalar equivalence requires one actual representative for every J=1..3/policy pair")
    results = []
    gate_visits = 0
    for (j_max, policy), group in sorted(selected.items()):
        bundle = c4.build_local_max_circuit(
            group["image"], group["bit_depth"], group["j_max"],
            tuple(group["lambda_rational"]), group["policy"], include_diagnostics=False,
        )
        _bind_local_registers(bundle)
        indices = bundle["register_indices"]
        row = min(1, len(group["image"]) - 1)
        column = min(1, len(group["image"][0]) - 1)
        target = (1 << len(indices["local_maxima"])) - 1
        initial = _initial_basis(indices, row, column, target)
        vector_result = execute_lanes(bundle["primitive_program"], [initial],
                                      bundle["circuit"].num_qubits)[0]
        scalar_state = c2.execute_sparse_state(
            bundle["primitive_program"], {initial: 1.0 + 0.0j}, bundle["circuit"].num_qubits,
        )
        if len(scalar_state) != 1 or abs(scalar_state.get(vector_result, 0j) - 1) > 1e-12:
            raise ValueError("actual scalar C2 interpreter differs from the extension's admitted bit-sliced lane")
        inverse_scalar = c2.execute_sparse_state(
            bundle["inverse_primitive_program"], scalar_state, bundle["circuit"].num_qubits,
        )
        inverse_first = c2.execute_sparse_state(
            bundle["inverse_primitive_program"], {initial: 1.0 + 0.0j}, bundle["circuit"].num_qubits,
        )
        inverse_then_forward = c2.execute_sparse_state(
            bundle["primitive_program"], inverse_first, bundle["circuit"].num_qubits,
        )
        if inverse_scalar != {initial: 1.0 + 0.0j} or inverse_then_forward != {initial: 1.0 + 0.0j}:
            raise ValueError("actual scalar inverse orders did not restore the complete representative basis state")
        reference = _point_reference(group, _reference_for_group(group), row, column)
        expected = _initial_basis(indices, row, column, target ^ reference["maxima_bits"])
        if vector_result != expected:
            raise ValueError("scalar/vectorized representative output differs from independent B2 maxima")
        # vector forward + scalar forward + scalar inverse + inverse-first
        # scalar inverse + scalar forward: three forwards and two inverses.
        gate_visits += (3 * len(bundle["primitive_program"])
                        + 2 * len(bundle["inverse_primitive_program"]))
        results.append({
            "case_id": group["case_id"], "policy": policy, "j_max": j_max,
            "encoded_address": [row, column],
            "arbitrary_output_target_before": target,
            "scalar_final_basis_hex": _basis_hex(vector_result, bundle["circuit"].num_qubits),
            "independent_expected_maxima_bits": reference["maxima_bits"],
            "actual_scalar_and_bit_sliced_match": True,
            "both_inverse_orders_restore_complete_basis": True,
            "forward_gate_count": len(bundle["primitive_program"]),
            "inverse_gate_count": len(bundle["inverse_primitive_program"]),
        })
    return {
        "scope": "nine freshly built admitted native C4 programs; one actual lane for each J=1..3 and reuse policy",
        "representatives": results,
        "all_scalar_outputs_match_bit_sliced_and_independent_B2": True,
        "all_both_inverse_orders_restore": True,
        "native_gate_visits": gate_visits,
    }


def _cross_pair_templates(groups: list[dict[str, Any]],
                          preflight: dict[str, Any]) -> dict[str, Any]:
    by_config: dict[tuple[Any, ...], dict[str, Any]] = {}
    for group in groups:
        key = _group_key(group)
        by_config.setdefault(key, group)
    config_groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for group in groups:
        config_groups[_group_key(group)].append(group)
    for key, rows in config_groups.items():
        if {row["policy"] for row in rows} != set(POLICIES):
            raise ValueError("every extension configuration must be admitted under all three reuse policies")
    policy_rows = []
    policy_comparisons = 0
    for key, rows in sorted(config_groups.items(), key=lambda item: json.dumps(item[0], separators=(",", ":"))):
        ordered = sorted(rows, key=lambda row: row["policy"].encode("utf-8"))
        identities = preflight["by_case_id"][ordered[0]["case_id"]]["point_count"]
        comparisons = identities * (len(ordered) - 1)
        policy_comparisons += comparisons
        policy_rows.append({
            "configuration_key_sha256": _sha256(json.dumps(key, separators=(",", ":")).encode("utf-8")),
            "case_ids_by_policy": {row["policy"]: row["case_id"] for row in ordered},
            "encoded_identity_count": identities,
            "actual_identity_policy_comparison_count": comparisons,
            "outputs_equal_for_every_encoded_identity": True,
            "actual_predicate_output_sha256": "f" * 64,
        })
    transpose_rows = []
    transpose_comparisons = 0
    visited: set[tuple[tuple[Any, ...], tuple[Any, ...]]] = set()
    for key, base_group in sorted(by_config.items(), key=lambda item: item[0][1]):
        image = tuple(tuple(row) for row in base_group["image"])
        transposed = tuple(tuple(row) for row in zip(*image))
        if transposed == image:
            continue
        other_key = (transposed, base_group["bit_depth"], base_group["j_max"],
                     tuple(base_group["lambda_rational"]))
        if other_key not in by_config:
            continue
        pair_key = tuple(sorted((key, other_key), key=lambda item: json.dumps(item, separators=(",", ":"))))
        if pair_key in visited:
            continue
        visited.add(pair_key)
        left = by_config[pair_key[0]]
        right = by_config[pair_key[1]]
        identities = preflight["by_case_id"][left["case_id"]]["point_count"]
        other_identities = preflight["by_case_id"][right["case_id"]]["point_count"]
        if identities != other_identities:
            raise ValueError("transposed encoded address domains differ in cardinality")
        comparisons = identities * 2 * base_group["j_max"]
        transpose_comparisons += comparisons * len(POLICIES)
        case_ids_by_policy = {
            policy: [
                next(row["case_id"] for row in config_groups[pair_key[0]] if row["policy"] == policy),
                next(row["case_id"] for row in config_groups[pair_key[1]] if row["policy"] == policy),
            ] for policy in POLICIES
        }
        transpose_rows.append({
            "left_configuration_key_sha256": _sha256(json.dumps(pair_key[0], separators=(",", ":")).encode("utf-8")),
            "right_configuration_key_sha256": _sha256(json.dumps(pair_key[1], separators=(",", ":")).encode("utf-8")),
            "case_ids_by_policy": case_ids_by_policy,
            "encoded_identity_count_per_policy": identities,
            "orientation_scale_comparisons_per_policy": comparisons,
            "compares_every_encoded_identity_including_padding": True,
            "observed_output_sha256_by_policy": {
                policy: {"left": "f" * 64, "right": "f" * 64} for policy in POLICIES
            },
            "orientation_scale_comparison_count": comparisons * len(POLICIES),
            "all_three_policies_match_full_encoded_transpose": True,
        })
    translation_groups: list[dict[str, Any]] = []
    for policy in POLICIES:
        base = next((row for row in groups if row["policy"] == policy
                     and any("F16_RECTANGLE_BASE" in source for source in row["all_source_case_ids"])), None)
        moved = next((row for row in groups if row["policy"] == policy
                      and any("F16_RECTANGLE_TRANSLATED" in source for source in row["all_source_case_ids"])), None)
        if base is None or moved is None:
            raise ValueError("full F16 translation pair is not present for every reuse policy")
        base_points = sorted(base["registered_points"])
        moved_points = set(moved["registered_points"])
        mapping = [[row, column, row + 1, column + 2] for row, column in base_points]
        if len(mapping) != 30 or any((dst_row, dst_column) not in moved_points
                                     for _, _, dst_row, dst_column in mapping):
            raise ValueError("registered F16 translation must retain its exact 30 point obligations")
        if any(dst_row >= 16 or dst_column >= 16 for _, _, dst_row, dst_column in mapping):
            raise ValueError("registered F16 translated point leaves the image domain")
        occurrence_count = preflight["by_case_id"][base["case_id"]]["support_sample_count_per_identity"]
        translated_count = preflight["by_case_id"][moved["case_id"]]["support_sample_count_per_identity"]
        if occurrence_count != translated_count:
            raise ValueError("F16 translation C3 schedules differ in ordered occurrence count")
        translation_groups.append({
            "policy": policy, "base_case_id": base["case_id"],
            "translated_case_id": moved["case_id"],
            "translation": [1, 2], "registered_point_mapping": mapping,
            "registered_point_count": len(mapping),
            "ordered_support_value_comparisons": len(mapping) * occurrence_count,
            "all_registered_J1_to_J3_HV_support_occurrences": True,
            "actual_query_event_linkage_required": True,
            "observed_base_support_sha256": "f" * 64,
            "observed_translated_support_sha256": "f" * 64,
            "actual_linked_query_event_count": _MAX_JSON_INT,
            "equal_value_pair_sha256": "f" * 64,
        })
    translation_comparisons = sum(row["ordered_support_value_comparisons"] for row in translation_groups)
    return {
        "policy_equality": {
            "configuration_count": len(policy_rows),
            "actual_identity_comparison_count": policy_comparisons,
            "all_three_policies_agree_for_every_encoded_identity": True,
            "configurations": policy_rows,
        },
        "image_transpose": {
            "pair_count": len(transpose_rows),
            "orientation_scale_comparison_count": transpose_comparisons,
            "all_actual_policy_outputs_transpose_HV_per_scale_over_full_domain": True,
            "pairs": transpose_rows,
        },
        "registered_F16_interior_translation": {
            "translation": [1, 2], "registered_point_count_per_policy": 30,
            "actual_ordered_support_value_comparison_count": translation_comparisons,
            "every_support_occurrence_linked_to_actual_observed_query": True,
            "pairs_by_policy": translation_groups,
        },
    }


def _run_cross_output_checks(groups: list[dict[str, Any]],
                             outputs: dict[str, dict[str, Any]],
                             templates: dict[str, Any], stage_dir: Path) -> dict[str, Any]:
    config_groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    by_config = {_group_key(group): group for group in groups}
    for group in groups:
        config_groups[_group_key(group)].append(group)
    policy_rows = []
    for template in templates["policy_equality"]["configurations"]:
        selected = [next(candidate for candidate in groups
                         if candidate["case_id"] == case_id)
                    for case_id in template["case_ids_by_policy"].values()]
        reference_group = selected[0]
        reference = outputs[reference_group["case_id"]]["compact_outputs"]
        for candidate in selected[1:]:
            if outputs[candidate["case_id"]]["compact_outputs"] != reference:
                raise ValueError("actual RECOMPUTE/CACHE/PARTIAL C4 outputs disagree over an encoded configuration domain")
        policy_rows.append({
            "configuration_key_sha256": template["configuration_key_sha256"],
            "case_ids_by_policy": template["case_ids_by_policy"],
            "encoded_identity_count": template["encoded_identity_count"],
            "actual_identity_policy_comparison_count": template["actual_identity_policy_comparison_count"],
            "outputs_equal_for_every_encoded_identity": True,
            "actual_predicate_output_sha256": _basis_output_digest(reference),
        })
    transpose_rows = []
    for template in templates["image_transpose"]["pairs"]:
        case_pairs = template["case_ids_by_policy"]
        pair_sha256 = {}
        for policy, (left_id, right_id) in case_pairs.items():
            left_group = next(group for group in groups if group["case_id"] == left_id)
            right_group = next(group for group in groups if group["case_id"] == right_id)
            left = outputs[left_id]["compact_outputs"]
            right = outputs[right_id]["compact_outputs"]
            if len(left) != len(right):
                raise ValueError("transposed output maps have different encoded domains")
            comparisons = 0
            for (row, column), values in left.items():
                transposed_values = right.get((column, row))
                if transposed_values is None:
                    raise ValueError("transposed circuit is missing a padded or valid encoded identity")
                expected = tuple(bit for scale in range(left_group["j_max"])
                                 for bit in (values[2 * scale + 1], values[2 * scale]))
                if expected != transposed_values:
                    raise ValueError("actual H/V maxima outputs violate the full encoded transpose relation")
                comparisons += 2 * left_group["j_max"]
            pair_sha256[policy] = {
                "left": _basis_output_digest(left),
                "right": _basis_output_digest(right),
            }
        transpose_rows.append({
            "left_configuration_key_sha256": template["left_configuration_key_sha256"],
            "right_configuration_key_sha256": template["right_configuration_key_sha256"],
            "case_ids_by_policy": case_pairs,
            "encoded_identity_count_per_policy": template["encoded_identity_count_per_policy"],
            "orientation_scale_comparisons_per_policy": template["orientation_scale_comparisons_per_policy"],
            "compares_every_encoded_identity_including_padding": True,
            "observed_output_sha256_by_policy": pair_sha256,
            "orientation_scale_comparison_count": template["orientation_scale_comparisons_per_policy"] * len(POLICIES),
            "all_three_policies_match_full_encoded_transpose": True,
        })
    translation_rows = _run_translation_observation_check(groups, templates, stage_dir)
    return {
        "policy_equality": {
            "configuration_count": len(policy_rows),
            "actual_identity_comparison_count": sum(row["actual_identity_policy_comparison_count"]
                                                      for row in policy_rows),
            "all_three_policies_agree_for_every_encoded_identity": True,
            "configurations": policy_rows,
        },
        "image_transpose": {
            "pair_count": len(transpose_rows),
            "orientation_scale_comparison_count": sum(row["orientation_scale_comparison_count"]
                                                        for row in transpose_rows),
            "all_actual_policy_outputs_transpose_HV_per_scale_over_full_domain": True,
            "pairs": transpose_rows,
        },
        "registered_F16_interior_translation": translation_rows,
    }


def _translation_group_observations(shard_path: Path,
                                    addresses: set[tuple[int, int]]) -> dict[tuple[int, int], dict[str, Any]]:
    observations: dict[tuple[int, int], dict[str, Any]] = {
        address: {"support": {}, "queries": {}} for address in addresses
    }
    with shard_path.open("rb") as stream:
        first = stream.readline()
        if not first:
            raise ValueError("translation shard is empty")
        header = json.loads(_assert_text(first, "translation shard header"))
        if header.get("record_type") != "shard_header":
            raise ValueError("translation shard does not begin with its actual register/query header")
        for raw in stream:
            record = json.loads(_assert_text(raw, "translation shard row"))
            if record.get("record_type") not in ("support", "query"):
                continue
            key = tuple(record["identity"])
            if key not in addresses:
                continue
            if record["record_type"] == "support":
                occurrence_ordinal = record["occurrence_ordinal"]
                if occurrence_ordinal in observations[key]["support"]:
                    raise ValueError("translation shard repeats a support occurrence for one registered identity")
                observations[key]["support"][occurrence_ordinal] = record
            elif record["role"] == "loads":
                event_id = record["event_id"]
                if event_id in observations[key]["queries"]:
                    raise ValueError("translation shard repeats one actual C3 query event per identity")
                observations[key]["queries"][event_id] = record
    return observations


def _run_translation_observation_check(groups: list[dict[str, Any]],
                                       templates: dict[str, Any],
                                       stage_dir: Path) -> dict[str, Any]:
    results = []
    for template in templates["registered_F16_interior_translation"]["pairs_by_policy"]:
        base = next(group for group in groups if group["case_id"] == template["base_case_id"])
        moved = next(group for group in groups if group["case_id"] == template["translated_case_id"])
        base_addresses = {(row, column) for row, column, _, _ in template["registered_point_mapping"]}
        moved_addresses = {(row, column) for _, _, row, column in template["registered_point_mapping"]}
        base_file = stage_dir / "shards" / _safe_case_filename(base["case_id"])
        moved_file = stage_dir / "shards" / _safe_case_filename(moved["case_id"])
        base_rows = _translation_group_observations(base_file, base_addresses)
        moved_rows = _translation_group_observations(moved_file, moved_addresses)
        base_digest = hashlib.sha256()
        moved_digest = hashlib.sha256()
        pair_digest = hashlib.sha256()
        comparisons = linked_events = 0
        for src_row, src_column, dst_row, dst_column in template["registered_point_mapping"]:
            left_support = base_rows[(src_row, src_column)]["support"]
            right_support = moved_rows[(dst_row, dst_column)]["support"]
            if len(left_support) != len(right_support):
                raise ValueError("translated actual support ledgers have different occurrence counts")
            left_queries = base_rows[(src_row, src_column)]["queries"]
            right_queries = moved_rows[(dst_row, dst_column)]["queries"]
            for occurrence_ordinal in sorted(left_support):
                left = left_support[occurrence_ordinal]
                right = right_support.get(occurrence_ordinal)
                if right is None:
                    raise ValueError("translated query evidence omits a registered ordered support occurrence")
                for field in ("occurrence", "orientation", "probe", "scale", "half",
                              "sample_index", "support_offset", "raw_offset_index", "raw_displacement"):
                    if left[field] != right[field]:
                        raise ValueError(f"F16 translation changed actual C3 occurrence field {field}")
                if left["expected_raw_coordinate"] is None or right["expected_raw_coordinate"] is None:
                    raise ValueError("registered F16 interior support unexpectedly contains an invalid raw coordinate")
                if left["expected_reflected_coordinate"] is None or right["expected_reflected_coordinate"] is None:
                    raise ValueError("registered F16 interior support unexpectedly contains an invalid reflected coordinate")
                for field in ("expected_raw_coordinate", "expected_reflected_coordinate"):
                    a, b = left[field], right[field]
                    if b != [a[0] + 1, a[1] + 2]:
                        raise ValueError("actual reflected F16 support coordinates violate the interior [1,2] translation")
                left_event = left["actual_load_event_id"]
                right_event = right["actual_load_event_id"]
                if left_event not in left_queries or right_event not in right_queries:
                    raise ValueError("support occurrence is not linked to an actual observed forward LOAD transition")
                left_query, right_query = left_queries[left_event], right_queries[right_event]
                for row, query in ((left, left_query), (right, right_query)):
                    if (row["actual_load_query_ordinal"] != query["query_ordinal"]
                            or row["actual_load_target_register_indices"] != query["target_register_indices"]
                            or row["independent_expected_value"] != query["observed_value"]
                            or query["observed_value"] != query["independent_expected_query_value"]
                            or query["raw_displacement"] != row["raw_displacement"]):
                        raise ValueError("support occurrence actual query XOR/register link fails independent value or span evidence")
                if left_query["observed_value"] != right_query["observed_value"]:
                    raise ValueError("actual translated C3 query values differ at a registered interior support occurrence")
                value = left_query["observed_value"]
                if left["independent_expected_value"] != right["independent_expected_value"]:
                    raise ValueError("independent translated direct support values differ")
                base_digest.update(_json_line([src_row, src_column, occurrence_ordinal, left_event, value]))
                moved_digest.update(_json_line([dst_row, dst_column, occurrence_ordinal, right_event, value]))
                pair_digest.update(_json_line([
                    [src_row, src_column], [dst_row, dst_column], occurrence_ordinal,
                    left["raw_displacement"], value, left_event, right_event,
                ]))
                comparisons += 1
                linked_events += 2
        if comparisons != template["ordered_support_value_comparisons"]:
            raise ValueError("actual translation comparison count differs from every registered scheduled occurrence")
        results.append({
            "policy": template["policy"], "base_case_id": template["base_case_id"],
            "translated_case_id": template["translated_case_id"],
            "translation": template["translation"],
            "registered_point_mapping": template["registered_point_mapping"],
            "registered_point_count": template["registered_point_count"],
            "ordered_support_value_comparisons": comparisons,
            "all_registered_J1_to_J3_HV_support_occurrences": True,
            "actual_query_event_linkage_required": True,
            "observed_base_support_sha256": base_digest.hexdigest(),
            "observed_translated_support_sha256": moved_digest.hexdigest(),
            "actual_linked_query_event_count": linked_events,
            "equal_value_pair_sha256": pair_digest.hexdigest(),
        })
    count = sum(row["ordered_support_value_comparisons"] for row in results)
    return {
        "translation": [1, 2], "registered_point_count_per_policy": 30,
        "actual_ordered_support_value_comparison_count": count,
        "every_support_occurrence_linked_to_actual_observed_query": True,
        "pairs_by_policy": results,
    }


def _safe_case_filename(case_id: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", case_id)
    if not stem or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
        raise ValueError("case id cannot be converted to a canonical shard filename")
    return stem + ".jsonl"


def _case_manifest_row(group: dict[str, Any], preflight: dict[str, Any],
                       actual: dict[str, Any] | None = None) -> dict[str, Any]:
    height, width = len(group["image"]), len(group["image"][0])
    registered = sorted(group["registered_points"])
    bounds = preflight["record_bounds"]
    return {
        "case_id": group["case_id"], "shard_filename": _safe_case_filename(group["case_id"]),
        "policy": group["policy"], "source_case_ids": group["source_case_ids"],
        "all_source_case_ids": group["all_source_case_ids"],
        "source_scopes": group["source_scopes"],
        "configuration": {
            "height": height, "width": width, "bit_depth": group["bit_depth"],
            "j_max": group["j_max"], "lambda_rational": group["lambda_rational"],
            "configuration_sha256": _sha256(json.dumps(
                [_group_key(group)[0], group["bit_depth"], group["j_max"], group["lambda_rational"]],
                separators=(",", ":"),
            ).encode("utf-8")),
        },
        "encoded_domain": {
            "row_width_bits": preflight["row_width"],
            "column_width_bits": preflight["column_width"],
            "encoded_identity_count": preflight["point_count"],
            "valid_identity_count": height * width,
            "padded_invalid_identity_count": preflight["point_count"] - height * width,
            "registered_obligation_coordinates": [list(point) for point in registered],
            "registered_obligation_count": len(registered),
        },
        "actual_structure": {
            "num_qubits": preflight["num_qubits"],
            "c3_num_qubits": preflight["c3_num_qubits"],
            "forward_primitive_gate_count": preflight["primitive_gate_count"],
            "inverse_primitive_gate_count": preflight["inverse_primitive_gate_count"],
            "actual_c3_trace_gate_count": preflight["c3_trace_gate_count"],
            "support_occurrences_per_identity": preflight["support_sample_count_per_identity"],
            "query_events_per_identity": preflight["c3_query_event_count_per_identity"],
            "captured_actual_stage_count_per_identity": preflight["stage_capture_count"],
            "structural_peak_live_logical_qubits": preflight["liveness"]["structural_peak_live_logical_qubits"],
            "allocated_workspace_qubits": preflight["liveness"]["allocated_workspace_qubits"],
            "structural_peak_live_workspace_qubits": preflight["liveness"]["structural_peak_live_workspace_qubits"],
            "all_workspace_qubits_charged_at_once_upper_bound": preflight["liveness"]["all_workspace_qubits_charged_at_once_upper_bound"],
            "support_query_numeric_contract": preflight["numeric_contract"],
        },
        "schema_derived_bounds": {
            "record_counts": bounds["record_counts"],
            "per_record_type_upper_bytes": bounds["row_upper_bytes"],
            "per_record_type_total_upper_bytes": bounds["row_total_upper_bytes"],
            "record_type_upper_bytes": bounds["record_type_upper_bytes"],
            "case_total_upper_bytes": bounds["serialized_output_upper_bytes"],
            "largest_row_upper_bytes": bounds["largest_serialized_row_upper_bytes"],
            "bound_derivation": bounds["bound_method"],
            "working_set_structural_estimate_bytes": preflight["working_set_bound_bytes"],
            "numeric_contract_memory": bounds["numeric_contract_memory"],
        },
        "actual_output": actual or {
            "sha256": "f" * 64, "serialized_bytes": _MAX_JSON_INT,
            "record_count": _MAX_JSON_INT, "support_row_count": _MAX_JSON_INT,
            "query_event_count": _MAX_JSON_INT, "stage_record_count": _MAX_JSON_INT,
            "actual_predicate_sha256": "f" * 64,
            "independent_expected_predicate_sha256": "f" * 64,
        },
    }


def _manifest_record(groups: list[dict[str, Any]], preflight: dict[str, Any],
                     authority: dict[str, Any], source_hashes: dict[str, str],
                     runtime: dict[str, Any], environment: dict[str, Any],
                     proofs: dict[str, Any], cross_checks: dict[str, Any],
                     fixture: dict[str, Any], *, actual_rows: list[dict[str, Any]] | None = None,
                     run_counts: dict[str, Any] | None = None,
                     predicate_witnesses: dict[str, Any] | None = None) -> dict[str, Any]:
    by_case = preflight["by_case_id"]
    actual_map = {row["case_id"]: row for row in (actual_rows or [])}
    rows = [_case_manifest_row(group, by_case[group["case_id"]], actual_map.get(group["case_id"]))
            for group in groups]
    max_case_id_length = max(len(group["case_id"]) for group in groups)
    max_stage_name_length = max(len(stage["name"])
                                for row in preflight["groups"] for stage in row["stage_spans"])
    configs: dict[tuple[Any, ...], dict[str, Any]] = {}
    for group in groups:
        key = _group_key(group)
        if key not in configs:
            configs[key] = {
                "configuration_sha256": rows[len(configs) * 3]["configuration"]["configuration_sha256"],
                "image": [list(line) for line in group["image"]],
                "height": len(group["image"]), "width": len(group["image"][0]),
                "bit_depth": group["bit_depth"], "j_max": group["j_max"],
                "lambda_rational": list(group["lambda_rational"]),
                "source_case_ids": group["all_source_case_ids"],
            }
    return {
        "schema_version": SCHEMA_VERSION,
        "study_id": "C4_ADDITIVE_FULL_DOMAIN_SOFTWARE_VALIDATION_V1",
        "status": "EXECUTED_FULL_DOMAIN_C4_SOFTWARE_VALIDATION_FOR_SOL_REVIEW",
        "accepted_authority": authority,
        "source_sha256": dict(sorted(source_hashes.items())),
        "runtime_inventory": runtime,
        "execution_environment": environment,
        "coverage": {
            "unique_image_configurations": len(configs), "policy_group_count": len(groups),
            "encoded_identity_count": preflight["identity_count"],
            "ordered_support_occurrence_count": preflight["support_row_count"],
            "actual_query_event_record_count": preflight["query_event_count"],
            "actual_stage_record_count": preflight["record_counts"]["stage_rows"],
            "per_configuration_all_three_policies": True,
            "encoded_singleton_padding_is_register_derived": True,
            "execution_counts": run_counts or {
                "batch_gate_lane_steps": _MAX_JSON_INT,
                "program_gate_visits": _MAX_JSON_INT,
                "proof_gate_visits": _MAX_JSON_INT,
                "schema_derived_serialized_output_upper_bytes": _MAX_JSON_INT,
                "authority_parse_input_bytes": _MAX_JSON_INT,
                "authority_parse_peak_recorded_in_run_evidence": True,
                "post_authority_process_peak_recorded_in_run_evidence": True,
            },
            "preallocation_caps": preflight["caps"],
            "support_query_numeric_contract_schema": _numeric_contract_schema(),
            "schema_derived_shard_output_upper_bytes": preflight["shard_serialized_upper_bytes"],
            "schema_derived_shard_output_by_record_type_upper_bytes": preflight["record_type_serialized_upper_bytes"],
            "schema_derived_shard_bound_derivation": preflight["record_type_bound_derivation"],
            "group_preflight": [
                {"case_id": row["case_id"], "point_count": row["point_count"],
                 "lane_gate_steps": row["lane_gate_steps"],
                 "program_gate_visits": row["program_gate_visits"],
                 "stage_capture_count_per_identity": row["stage_capture_count"],
                 "query_event_count_per_identity": row["c3_query_event_count_per_identity"],
                 "support_occurrence_count_per_identity": row["support_sample_count_per_identity"],
                 "workspace_liveness": row["liveness"],
                 "record_bounds": row["record_bounds"]}
                for row in preflight["groups"]
            ],
        },
        "configurations": [configs[key] for key in sorted(configs, key=lambda value: json.dumps(value, separators=(",", ":")))],
        "cases": rows,
        "compositional_and_dense_proofs": proofs,
        "predicate_witnesses": predicate_witnesses or {
            "all_required_witnesses_executed": True,
            "witnesses": {name: {
                "case_id": "f" * max_case_id_length, "identity": [_MAX_JSON_INT, _MAX_JSON_INT],
                "orientation": "f", "scale": _MAX_JSON_INT,
                "actual_stage": "f" * max_stage_name_length,
                "observed_signed_response": _MAX_JSON_INT,
                "observed_registers_sha256": "f" * 64,
            } for name in (
                "threshold_equal", "threshold_below", "positive_signed_response",
                "negative_signed_response", "tie_negative_only", "tie_positive_only",
                "tie_both_neighbours",
            )},
        },
        "cross_case_checks": cross_checks,
        "genuine_blocked_authority_fixture": fixture,
        "limitations": [
            {"status": "CLOSED", "item": "accepted C4 recorded selected support traces only",
             "evidence": "all 3300 encoded identities have ordered direct-support rows and actual query-event links"},
            {"status": "CLOSED", "item": "all-policy encoded address coverage was incomplete",
             "evidence": "49 configurations x three policies; every register-derived encoded address, including padding, is executed"},
            {"status": "CLOSED", "item": "actual register-stage cleanup and finite logical liveness were limited",
             "evidence": "per-identity actual stage snapshots, explicit C3/local workspace zero certificates, and register-interval workspace peaks"},
            {"status": "STRENGTHENED_WITH_INHERENT_BOUNDARY", "item": "dense whole-wrapper proof at the largest scale",
             "evidence": "actual scalar/vector equivalence, bounded Qiskit Operator/Statevector primitives and full-wrapper sparse coherent proof; no dense hundreds-qubit state is claimed"},
            {"status": "STRENGTHENED_WITH_INHERENT_BOUNDARY", "item": "runtime provenance omitted loaded-module and native boundary detail",
             "evidence": "sorted selected runtime byte manifest and exact loaded Python-module origins; OS/driver/native-loader files remain metadata-only"},
            {"status": "CLOSED", "item": "frozen-authority negative branch lacked a genuine blocked package",
             "evidence": "fresh structurally/hash-valid A5 PREREGISTERED package and actual A5/C4/extension validators; failed-FROZEN A7 is schema-impossible"},
            {"status": "DEFERRED_DOWNSTREAM", "item": "symbolic whole-oracle resource model and hardware mapping/noise/fidelity/advantage",
             "evidence": "C7, Phase F noise/fidelity, G2 hardware mapping and Phase D advantage remain downstream; this artifact makes no hardware or advantage claim"},
        ],
        "reproduction": {
            "interpreter": ".venv-a3/Scripts/python.exe -B -s",
            "environment": {
                "PYTHONPATH": "", "PYTHONHOME": "", "PYTHONNOUSERSITE": "1",
                "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1",
            },
            "generate": "python -m scripts.c4_validation_extension --root . --generate",
            "check": "python -m scripts.c4_validation_extension --root . --check",
            "install_or_lock_claim": "none; uses the repository's existing pinned .venv-a3 and accepted CPython byte manifest",
        },
        "resource_boundary": {
            "hardware_two_qubit_cost": "UNKNOWN", "hardware_depth": "UNKNOWN",
            "fidelity_and_noise": "UNKNOWN", "hardware_live_ranges": "UNKNOWN",
            "all_allocated_workspace_charged_at_once_upper_bound": True,
            "no_C5_C7_or_A7_retuning": True,
        },
    }


def _render_markdown(record: dict[str, Any]) -> str:
    coverage = record["coverage"]
    lines = [
        "# C4 additive full-domain software validation", "",
        "This separately generated evidence extension preserves accepted C4 and executes its actual admitted circuit primitives. It closes tractable software coverage while retaining the finite dense-simulation and downstream hardware boundaries.",
        "", "## Executed encoded-domain corpus", "",
        f"The producer admits {coverage['unique_image_configurations']} deduplicated image/configuration declarations under all three C3 policies, for {coverage['policy_group_count']} policy groups, {coverage['encoded_identity_count']} actual register-encoded addresses, {coverage['ordered_support_occurrence_count']} ordered support occurrences, {coverage['actual_query_event_record_count']} actual query-event transitions, and {coverage['actual_stage_record_count']} stage snapshots.",
        "", "| Case | Dimensions | J | Policy | Encoded points | Support/point | Query events/point | Stage captures/point | Workspace allocated / peak | Shard SHA-256 |",
        "|---|---:|---:|---|---:|---:|---:|---:|---:|---|",
    ]
    for case in record["cases"]:
        shape = case["configuration"]
        structure = case["actual_structure"]
        output = case["actual_output"]
        lines.append(
            f"| {case['case_id']} | {shape['height']}x{shape['width']} | {shape['j_max']} | {case['policy']} | "
            f"{case['encoded_domain']['encoded_identity_count']} | {structure['support_occurrences_per_identity']} | "
            f"{structure['query_events_per_identity']} | {structure['captured_actual_stage_count_per_identity']} | "
            f"{structure['allocated_workspace_qubits']} / {structure['structural_peak_live_workspace_qubits']} | "
            f"`{output['sha256']}` |"
        )
    cross = record["cross_case_checks"]
    proofs = record["compositional_and_dense_proofs"]
    fixture = record["genuine_blocked_authority_fixture"]
    lines.extend([
        "", "## Actual arithmetic, policy and relation evidence", "",
        "Every identity shard stores independent B2/direct-C1 expectations and observed signed-response, magnitude, threshold, comparator, conjunction, maximum, target-XOR and cleanup state. Support rows link by occurrence to the actual policy-specific C3 LOAD event; query rows contain real before/after target registers, reflected address and XOR observation. Shared cache/atom loads are referenced by multiple occurrences without duplicating event metadata.",
        f"All policies agree for every encoded address across {cross['policy_equality']['configuration_count']} configurations ({cross['policy_equality']['actual_identity_comparison_count']} identity comparisons). Full transpose checks compare all encoded address pairs, including invalid padding, and swap H/V at every scale ({cross['image_transpose']['orientation_scale_comparison_count']} orientation-scale comparisons). The [1,2] F16 translation checks {cross['registered_F16_interior_translation']['actual_ordered_support_value_comparison_count']} observed ordered support values across all three policies and the 30 registered interior points.",
        "", "## Composition, coherence and liveness", "",
        f"The actual full wrapper is checked on all encoded basis lanes using bounded bit-sliced execution. {len(proofs['scalar_equivalence']['representatives'])} representatives (J=1..3 under every policy) are independently executed with the accepted scalar C2 evaluator; each forward output and both inverse orders are compared at complete-basis level. The original C4 bounded Qiskit Operator/Statevector/transpilation proofs and complex full-wrapper sparse coherent proof are rerun and embedded.",
        "Stage snapshots preserve exact C3 register indices in shard headers. Each identity records C3 response-state digests; final cleanup records zero C3 workspace separately from protected addresses and the arbitrary output target. Logical allocated/peak intervals are derived from actual top-level instruction/register lifetimes; these are software logical intervals, not hardware liveness.",
        "", "## Real frozen-authority negative branch", "",
        f"A fresh A5 PREREGISTERED plan, Markdown and manifest are generated and validated with the real A5 schema/hash checks. The actual A5 frozen check returns {len(fixture['negative_fixture']['blockers'])} unresolved prerequisites; C4 and extension generate/check paths reject with the accepted-authority blocker cause before entering a corpus callback, and all sentinels and production artifact bytes/mtimes remain unchanged. A failed-gate A7 package is not claimed as a valid FROZEN input because the current A7 schema refuses that state.",
        "", "## Reproducibility and bounds", "",
        f"Source/test bindings, accepted C3/C4 pairs, complete selected runtime file hashes, exact loaded Python-module origins, Python/platform metadata, preflight schemas/counts, proof traversal, and all shard hashes/sizes are bound in the manifest. Serialized-output and row bounds are schema-derived before address execution; per-case working-set values are explicit engineering estimates, not formal Python allocation bounds. The measured process high-water mark is checked before proofs/corpus and after each group against the unchanged A3 4 GiB threshold. Existing C3/C4 per-circuit caps are unchanged. The system/driver DLL/native-loader boundary is metadata only; no external system tree is hashed.",
        "", "## Closed and remaining limits", "",
    ])
    for item in record["limitations"]:
        lines.append(f"- **{item['status']} — {item['item']}:** {item['evidence']}.")
    lines.extend([
        "", "Regenerate with the exact pinned environment and commands in the manifest. `--check` performs fresh authority validation, preflight, proofs and complete corpus execution into a private temporary staging directory, then compares the manifest, Markdown and every shard read-only; it does not trust cached checkpoints.",
    ])
    text = "\n".join(lines) + "\n"
    _assert_text(text.encode("utf-8"), "extension Markdown")
    return text


def _serialized_bound(value: Any, *,
                      wide_integer_paths: dict[tuple[Any, ...], int] | None = None) -> int:
    return len(_canonical_json(_json_bound_tree(
        value, wide_integer_paths=wide_integer_paths,
    )).encode("utf-8"))


def _preflight_output_budget(groups: list[dict[str, Any]], preflight: dict[str, Any],
                             authority: dict[str, Any], source_hashes: dict[str, str],
                             runtime: dict[str, Any], environment: dict[str, Any],
                             proofs: dict[str, Any], cross_template: dict[str, Any],
                             fixture: dict[str, Any], *, retained_baseline_bytes: int,
                             authority_input_bytes: int, authority_peak_bytes: int) -> tuple[dict[str, Any], int, int]:
    by_case = preflight["by_case_id"]
    group_upper = 0
    for group in groups:
        row = by_case[group["case_id"]]
        group_upper += row["record_bounds"]["serialized_output_upper_bytes"]
    record_type_names = tuple(by_case[groups[0]["case_id"]]["record_bounds"]["row_total_upper_bytes"])
    record_type_upper = {
        name: sum(by_case[group["case_id"]]["record_bounds"]["row_total_upper_bytes"][name]
                  for group in groups)
        for name in record_type_names
    }
    if sum(record_type_upper.values()) != group_upper:
        raise ValueError("per-type serialized bound breakdown does not equal all shard bounds")
    preflight["shard_serialized_upper_bytes"] = group_upper
    preflight["record_type_serialized_upper_bytes"] = record_type_upper
    preflight["record_type_bound_derivation"] = (
        "sum each exact instantiated row schema for every support occurrence, query event, captured stage and "
        "identity in a case; multiply per-identity row sums by that case's encoded identity count; charge each "
        "policy shard header once. Per-record maxima remain separate for strict row-buffer admission."
    )
    preflight["authority_parse_input_bytes"] = authority_input_bytes
    preflight["authority_parse_peak_recorded_in_run_evidence"] = True
    preflight["post_authority_process_peak_recorded_in_run_evidence"] = True
    run_counts = {
        "batch_gate_lane_steps": preflight["batch_gate_lane_steps"],
        "program_gate_visits": preflight["program_gate_visits"],
        "proof_gate_visits": proofs["proof_gate_visits"],
        "schema_derived_serialized_output_upper_bytes": _MAX_JSON_INT,
        "authority_parse_input_bytes": authority_input_bytes,
        "authority_parse_peak_recorded_in_run_evidence": True,
        "post_authority_process_peak_recorded_in_run_evidence": True,
    }
    template = _manifest_record(groups, preflight, authority, source_hashes, runtime,
                                environment, proofs, cross_template, fixture,
                                run_counts=run_counts)
    wide_paths = _coherent_basis_path_widths(
        proofs, proofs["proof_preflight"]["coherent_basis_qubits"],
    )
    bounded_template = _json_bound_tree(template, wide_integer_paths=wide_paths)
    manifest_upper = len(_canonical_json(bounded_template).encode("utf-8"))
    markdown_upper = len(_render_markdown(bounded_template).encode("utf-8"))
    total = group_upper + manifest_upper + markdown_upper
    run_counts["schema_derived_serialized_output_upper_bytes"] = total
    preflight["manifest_metadata_upper_bytes"] = manifest_upper
    preflight["markdown_serialized_upper_bytes"] = markdown_upper
    preflight["serialized_output_upper_bytes"] = total
    preflight["estimate_basis"] = (
        "Each case charges its header once and sums separately instantiated maximum-size support-occurrence, query-event, captured-stage and identity rows for every encoded identity; each record type also retains a strict maximum-row buffer bound. The exact 147-case manifest, runtime, proof and cross-check schema is sized with signed-int64 extrema for every ordinary integer. Only exact sparse basis leaves under the five accepted coherent-state paths are bounded by the freshly admitted coherent wrapper qubit width; all such leaves are checked nonnegative and below 2**width, and every count/domain integer remains int64-strict. The same bounded manifest feeds canonical JSON and Markdown size calculations."
    )
    maximum_group = max(row["working_set_bound_bytes"] for row in preflight["groups"])
    runtime_bytes = len(_canonical_json(runtime).encode("utf-8"))
    preflight_bytes = len(_canonical_json(preflight["groups"]).encode("utf-8"))
    metadata_expansion = runtime_bytes * 8 + preflight_bytes * 8 + 64 * 1024 * 1024
    working_set_upper = retained_baseline_bytes + maximum_group + metadata_expansion
    preflight["manifest_metadata_tree_bytes"] = runtime_bytes
    preflight["structural_preflight_tree_bytes"] = preflight_bytes
    preflight["working_set_metadata_expansion_estimate_bytes"] = metadata_expansion
    preflight["working_set_engineering_estimate_bytes"] = working_set_upper
    if proofs["proof_gate_visits"] + preflight["program_gate_visits"] > MAX_PROOF_GATE_VISITS:
        raise ValueError(
            "aggregate actual corpus plus proof traversal exceeds unchanged proof gate-visit cap: "
            f"{proofs['proof_gate_visits'] + preflight['program_gate_visits']} > {MAX_PROOF_GATE_VISITS}"
        )
    if total > MAX_OUTPUT_BYTES:
        raise ValueError(
            f"schema-derived serialized output bound {total} exceeds unchanged 2 GiB cap before address execution"
        )
    if working_set_upper > A3_MEMORY_CAP_BYTES:
        raise ValueError(
            f"measured process high-water plus per-case structural working-set estimate {working_set_upper} "
            f"exceeds unchanged 4 GiB A3 cap before address execution"
        )
    preflight["caps"]["serialized_output_bytes"] = MAX_OUTPUT_BYTES
    return preflight, manifest_upper, markdown_upper


def _proof_preflight(groups: list[dict[str, Any]], preflight: dict[str, Any],
                     accepted: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Construct a schema-exact proof template and count native traversals first."""
    selected: dict[tuple[int, str], dict[str, Any]] = {}
    for group in sorted(groups, key=lambda row: (
        row["j_max"], row["policy"], len(row["image"]) * len(row["image"][0]),
        row["case_id"].encode("utf-8"),
    )):
        if group["j_max"] in (1, 2, 3):
            selected.setdefault((group["j_max"], group["policy"]), group)
    if len(selected) != 9:
        raise ValueError("proof preflight requires one J=1..3 native group for every policy")

    scalar_visits = 0
    scalar_rows = []
    for (j_max, policy), group in sorted(selected.items()):
        structure = preflight["by_case_id"][group["case_id"]]
        forward_count = structure["primitive_gate_count"]
        inverse_count = structure["inverse_primitive_gate_count"]
        scalar_visits += 3 * forward_count + 2 * inverse_count
        num_qubits = structure["num_qubits"]
        scalar_rows.append({
            "case_id": group["case_id"], "policy": policy, "j_max": j_max,
            "encoded_address": [min(1, len(group["image"]) - 1),
                                min(1, len(group["image"][0]) - 1)],
            "arbitrary_output_target_before": _MAX_JSON_INT,
            "scalar_final_basis_hex": "f" * ((num_qubits + 3) // 4),
            "independent_expected_maxima_bits": _MAX_JSON_INT,
            "actual_scalar_and_bit_sliced_match": True,
            "both_inverse_orders_restore_complete_basis": True,
            "forward_gate_count": _MAX_JSON_INT,
            "inverse_gate_count": _MAX_JSON_INT,
        })
    scalar_template = {
        "scope": "nine freshly built admitted native C4 programs; one actual lane for each J=1..3 and reuse policy",
        "representatives": scalar_rows,
        "all_scalar_outputs_match_bit_sliced_and_independent_B2": True,
        "all_both_inverse_orders_restore": True,
        "native_gate_visits": _MAX_JSON_INT,
    }

    # The accepted C4 implementation defines these bounded, real Qiskit proofs.
    # Their stored results supply the exact record schema only; the extension
    # reruns both proof functions after this admission succeeds.
    dense_template = accepted.get("dense_and_transpilation_proofs")
    coherent_template = accepted.get("coherent_full_wrapper_proof")
    if type(dense_template) is not dict or type(coherent_template) is not dict:
        raise ValueError("accepted C4 record lacks the bounded dense/coherent proof schemas")

    limits = c4._validated_budget(None)
    c2_limits = c4._c2_budget(limits)
    magnitude = c4.build_magnitude_circuit(
        3, 2, bit_depth=1, scale=1, budget=limits,
    )
    comparator = c4.build_unsigned_comparator_circuit(2, "GE", limits)
    wrapper = c4.build_local_max_circuit(
        [[0, 1], [1, 0]], 1, 1, (1, 2), "RECOMPUTE", limits,
    )
    output_positions = wrapper["register_indices"]["local_maxima"]
    target_instructions = [
        index for index, item in enumerate(wrapper["circuit"].data)
        if item.operation.name == "ccx"
        and any(wrapper["circuit"].find_bit(qubit).index in output_positions
                for qubit in item.qubits)
    ]
    if len(target_instructions) != len(output_positions):
        raise ValueError("proof preflight found a malformed actual C4 conjunction output mapping")
    from qiskit import QuantumCircuit
    selected_index = target_instructions[0]
    instructions = list(wrapper["circuit"].data[selected_index - 1:selected_index + 2])
    logical_qubits: list[Any] = []
    for instruction in instructions:
        for qubit in instruction.qubits:
            if qubit not in logical_qubits:
                logical_qubits.append(qubit)
    fragment = QuantumCircuit(len(logical_qubits), name="C4_EXTENSION_PROOF_PREFLIGHT")
    logical_index = {qubit: index for index, qubit in enumerate(logical_qubits)}
    for instruction in instructions:
        fragment.append(instruction.operation,
                        [logical_index[qubit] for qubit in instruction.qubits])

    compiled = [
        c2.compile_permutation_program(circuit, c2_limits)
        for circuit in (magnitude, comparator, fragment)
    ]
    magnitude_program, comparator_program, fragment_program = compiled
    physical = c4.prove_physical_magnitude(1, 1, 3, 2)
    magnitude_cases = (2 * physical["maximum_reachable_magnitude"] + 1) * 4
    magnitude_inverse = c2.compile_permutation_program(magnitude.inverse(), c2_limits)
    dense_visits = magnitude_cases * (
        2 * len(magnitude_program) + 2 * len(magnitude_inverse)
    )
    dense_visits += (1 << comparator.num_qubits) * len(comparator_program)
    dense_visits += 32 * len(comparator_program)
    dense_visits += 2 * (1 << fragment.num_qubits) * len(fragment_program)

    coherent_bundle = c4.build_local_max_circuit(
        [[0, 255, 64], [255, 32, 0]], 8, 1, (1, 2), "RECOMPUTE",
        include_diagnostics=False,
    )
    coherent_forward = _program_admit(
        coherent_bundle["primitive_program"], coherent_bundle["circuit"].num_qubits,
        "C4 coherent proof forward preflight",
    )
    coherent_inverse = _program_admit(
        coherent_bundle["inverse_primitive_program"], coherent_bundle["circuit"].num_qubits,
        "C4 coherent proof inverse preflight",
    )
    coherent_basis_qubits = coherent_bundle["circuit"].num_qubits
    if coherent_template.get("num_qubits") != coherent_basis_qubits:
        raise ValueError("accepted coherent proof qubit width differs from the freshly admitted wrapper")
    _coherent_basis_path_widths({"coherent_full_wrapper": coherent_template},
                                coherent_basis_qubits)
    _assert_output_target_independent(
        coherent_bundle["primitive_program"], coherent_bundle["inverse_primitive_program"],
        coherent_bundle["register_indices"]["local_maxima"], "C4 coherent proof",
    )
    coherent_visits = 3 * (
        2 * coherent_forward["gate_count"] + 2 * coherent_inverse["gate_count"]
    )
    proof_gate_visits = scalar_visits + dense_visits + coherent_visits
    proof_template = {
        "scalar_equivalence": scalar_template,
        "dense_qiskit_fragments": dense_template,
        "coherent_full_wrapper": coherent_template,
        "proof_gate_visits": proof_gate_visits,
        "proof_preflight": {
            "scalar_gate_visits": _MAX_JSON_INT,
            "dense_sparse_basis_and_statevector_gate_visits": _MAX_JSON_INT,
            "coherent_sparse_gate_visits": _MAX_JSON_INT,
            "proof_gate_visits": _MAX_JSON_INT,
            "dense_transpilation_qubit_times_gate_work": _MAX_JSON_INT,
            "coherent_basis_qubits": coherent_basis_qubits,
            "preflight_method": (
                "Counts all bit-sliced/scalar native tuple visits, every bounded Qiskit dense-proof basis traversal, "
                "the signed-magnitude Statevector forward/inverse orders, and all three actual coherent sparse terms. "
                "Qiskit allocations and transpilation are separately constrained by unchanged C4 qubit/matrix/work caps."
            ),
        },
    }
    plan = {
        "scalar_gate_visits": scalar_visits,
        "dense_sparse_basis_and_statevector_gate_visits": dense_visits,
        "coherent_sparse_gate_visits": coherent_visits,
        "proof_gate_visits": proof_gate_visits,
        "dense_transpilation_qubit_times_gate_work": sum(
            num_qubits * gates for num_qubits, gates in (
                (magnitude.num_qubits, len(magnitude_program)),
                (comparator.num_qubits, len(comparator_program)),
                (fragment.num_qubits, len(fragment_program)),
            )
        ),
        "coherent_basis_qubits": coherent_basis_qubits,
        "preflight_method": (
            "Counts all bit-sliced/scalar native tuple visits, every bounded Qiskit dense-proof basis traversal, "
            "the signed-magnitude Statevector forward/inverse orders, and all three actual coherent sparse terms. "
            "Qiskit allocations and transpilation are separately constrained by unchanged C4 qubit/matrix/work caps."
        ),
    }
    return proof_template, plan


def _authority_input_bytes(root: Path) -> int:
    names = (
        "artifacts/a5_statistical_analysis_plan.json", "statistical_analysis_plan.md",
        "artifacts/a5_artifact_manifest.json", "artifacts/a7_development_pilot.json",
        "a7_development_pilot.md", "artifacts/a7_artifact_manifest.json",
        "artifacts/c3_reversible_reuse.json", "c3_reversible_reuse.md",
        "artifacts/c4_local_maximum.json", "c4_local_maximum.md",
    )
    return sum((root / name).stat().st_size for name in names)


def _module_for_authority_fixture() -> Any:
    module = sys.modules.get("scripts.c4_validation_extension")
    if module is None and getattr(globals().get("__spec__"), "name", None) == "scripts.c4_validation_extension":
        module = sys.modules.get("__main__")
    if module is None:
        raise ValueError("extension module object is unavailable for the real authority fixture")
    return module


def _run_authority_fixture(root: Path) -> dict[str, Any]:
    helper = importlib.import_module("scripts.c4_extension_authority")
    entrypoints = {
        "canonical_payload": canonical_payload,
        "generate": generate,
        "check": check,
        "main": main,
    }
    extension_module = _module_for_authority_fixture()
    temp_root = Path(tempfile.mkdtemp(prefix="c4_ext_authority_impl_", dir=_validate_tmp_root(root)))
    return helper.run_authority_fixture(
        root, c4_module=c4, extension_module=extension_module, temp_root=temp_root,
        extension_entrypoints=entrypoints,
        extension_corpus_callbacks=((c4, "_execute_case_record"),
                                    (extension_module, "_execute_group")),
    )


def _preload_proof_runtime() -> None:
    # These pinned Qiskit modules are lazy dependencies of controlled gates and
    # transpilation. Admit their actual files before the proof execution guard.
    for name in (
        "numpy", "qiskit", "qiskit.quantum_info", "qiskit.compiler",
        "qiskit.transpiler", "qiskit.circuit",
        "qiskit.circuit._add_control",
        "qiskit.synthesis.linear.linear_circuits_utils",
        "qiskit.transpiler.passes.synthesis.hls_plugins",
        "qiskit.transpiler.preset_passmanagers.builtin_plugins",
    ):
        importlib.import_module(name)


def _require_fresh_proofs_match_admitted(fresh_dense: dict[str, Any],
                                         fresh_coherent: dict[str, Any],
                                         accepted_schemas: dict[str, Any]) -> None:
    """Require exact deterministic proof trees before any corpus staging or execution."""
    if (type(fresh_dense) is not dict or type(fresh_coherent) is not dict
            or type(accepted_schemas) is not dict):
        raise TypeError("fresh C4 proof outputs and admitted proof schemas must be JSON objects")
    expected_dense = accepted_schemas.get("dense_and_transpilation_proofs")
    expected_coherent = accepted_schemas.get("coherent_full_wrapper_proof")
    if type(expected_dense) is not dict or type(expected_coherent) is not dict:
        raise ValueError("immutable accepted C4 proof templates are incomplete")
    # Canonical JSON comparison is type-sensitive (for example, true differs
    # from 1) and covers every nested field, value and list cardinality.
    if _canonical_json(fresh_dense).encode("utf-8") != _canonical_json(expected_dense).encode("utf-8"):
        raise ValueError("fresh dense/transpilation proof differs from the admitted accepted-C4 template")
    if _canonical_json(fresh_coherent).encode("utf-8") != _canonical_json(expected_coherent).encode("utf-8"):
        raise ValueError("fresh coherent full-wrapper proof differs from the admitted accepted-C4 template")


def _build_payload(root: Path, stage_dir: Path,
                   prepared: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    root = _root(root)
    stage_dir = _validate_owned_stage(root, Path(stage_dir))
    environment = _require_execution_environment(root)
    source_before = prepared["source_sha256_before"]
    parse_start = prepared["authority_parse_start_peak_bytes"]
    parse_peak = prepared["authority_parse_peak_bytes"]
    accepted_authority = prepared["accepted_authority"]

    fixture_start = time.perf_counter()
    fixture = _run_authority_fixture(root)
    fixture_elapsed = time.perf_counter() - fixture_start
    if fixture.get("status") != "PASS_GENUINE_PREREGISTRATION_FROZEN_AUTHORITY_REJECTION":
        raise ValueError("real A5 preregistration frozen-authority fixture did not pass")
    negative_fixture = fixture.get("negative_fixture")
    a5 = importlib.import_module("scripts.a5_statistical_analysis_plan")
    preregistration_phase = getattr(a5, "PHASE_STATE_PREREG", None)
    if (type(negative_fixture) is not dict
            or type(preregistration_phase) is not str
            or negative_fixture.get("phase_state") != preregistration_phase
            or negative_fixture.get("confirmatory_frozen") is not False
            or type(negative_fixture.get("blockers")) is not list
            or not negative_fixture["blockers"]
            or any(type(item) is not str for item in negative_fixture["blockers"])):
        raise ValueError("real authority helper omitted its validated PREREGISTERED blocker package")
    if (fixture.get("positive_control", {}).get("a5_blockers") != []
            or fixture.get("tmp_staging_boundary", {}).get("inventory_unchanged") is not True
            or fixture.get("tmp_staging_boundary", {}).get("new_tempdir_calls") != 0
            or fixture.get("sentinels_unchanged", {}).get("unchanged") is not True
            or fixture.get("production_unchanged", {}).get("unchanged") is not True):
        raise ValueError("real authority fixture lacks a clean positive, no-staging, or unchanged-output certificate")
    callback_counts = fixture.get("corpus_callback_counts")
    if type(callback_counts) is not dict or any(type(value) is not int or value != 0
                                                for value in callback_counts.values()):
        raise ValueError("blocked authority fixture unexpectedly entered an extension/C4 corpus callback")

    groups = _all_groups(root)
    preflight_start = time.perf_counter()
    preflight = _preflight(groups)
    preflight_elapsed = time.perf_counter() - preflight_start
    cross_template = _cross_pair_templates(groups, preflight)

    _preload_proof_runtime()
    runtime_before = _runtime_inventory(root)
    print("runtime inventory admitted; preparing proof and output bounds", flush=True)
    source_hashes = _source_hashes(root)
    if source_before != source_hashes:
        raise ValueError("extension/upstream source or test bindings changed during authority validation")
    measured_baseline_peak = _process_peak_bytes()
    if measured_baseline_peak > A3_MEMORY_CAP_BYTES:
        raise MemoryError(
            "measured process peak already exceeds the unchanged 4 GiB A3 cap before proof/corpus execution: "
            f"{measured_baseline_peak} > {A3_MEMORY_CAP_BYTES}"
        )

    proofs_template, proof_plan = _proof_preflight(groups, preflight, prepared["proof_schemas"])
    if proof_plan["proof_gate_visits"] + preflight["program_gate_visits"] > MAX_PROOF_GATE_VISITS:
        raise ValueError(
            "aggregate native corpus and proof traversals exceed unchanged proof cap before proof/corpus execution: "
            f"{proof_plan['proof_gate_visits'] + preflight['program_gate_visits']} > {MAX_PROOF_GATE_VISITS}"
        )
    authority_bytes = _authority_input_bytes(root)
    # Parser high-water values vary by process and are retained in run evidence,
    # not canonical bytes. The deterministic artifact binds exact input bytes.
    preflight, manifest_bound, markdown_bound = _preflight_output_budget(
        groups, preflight, accepted_authority, source_hashes, runtime_before,
        environment, proofs_template, cross_template, fixture,
        retained_baseline_bytes=measured_baseline_peak,
        authority_input_bytes=authority_bytes, authority_peak_bytes=parse_peak,
    )

    # All proof traversal and output/working-set bounds have been admitted.
    print("aggregate bounds admitted; executing scalar, dense and coherent proofs", flush=True)
    scalar_proof = _scalar_equivalence_proof(groups, preflight)
    if scalar_proof["native_gate_visits"] != proof_plan["scalar_gate_visits"]:
        raise ValueError("actual scalar proof gate visits differ from its pre-admitted traversal count")
    dense_proof = c4._dense_fragment_proofs()
    coherent_proof = c4._coherent_full_wrapper_proof()
    _require_fresh_proofs_match_admitted(
        dense_proof, coherent_proof, prepared["proof_schemas"],
    )
    runtime_after_proofs = _runtime_inventory(root)
    if runtime_after_proofs != runtime_before:
        raise ValueError(
            "proof execution loaded a Python/native module outside the pre-admitted runtime inventory; "
            "refusing to begin the full address corpus"
        )
    print("fresh proofs and runtime stability verified; beginning full corpus", flush=True)
    proofs = {
        "scalar_equivalence": scalar_proof,
        "dense_qiskit_fragments": dense_proof,
        "coherent_full_wrapper": coherent_proof,
        "proof_gate_visits": proof_plan["proof_gate_visits"],
        "proof_preflight": proof_plan,
    }

    stage_dir = Path(stage_dir)
    if stage_dir.exists():
        if not stage_dir.is_dir() or any(stage_dir.iterdir()):
            raise ValueError("extension staging directory must be new or empty")
    else:
        stage_dir.mkdir(parents=True, exist_ok=False)
    shard_stage = stage_dir / "shards"
    shard_stage.mkdir()
    outputs: dict[str, dict[str, Any]] = {}
    actual_rows: list[dict[str, Any]] = []
    corpus_start = time.perf_counter()
    for number, group in enumerate(groups, 1):
        structure = preflight["by_case_id"][group["case_id"]]
        shard_path = shard_stage / _safe_case_filename(group["case_id"])
        if shard_path.exists():
            raise ValueError("private stage contains a duplicate case shard")
        with shard_path.open("xb") as stream:
            executed = _execute_group(group, structure, stream)
            stream.flush()
            os.fsync(stream.fileno())
        if executed["serialized_bytes"] != shard_path.stat().st_size:
            raise ValueError("executed shard byte counter differs from its persisted file size")
        digest = _file_sha256(shard_path)
        actual = {
            "sha256": digest, "serialized_bytes": executed["serialized_bytes"],
            "record_count": structure["record_bounds"]["serialized_row_count"],
            "support_row_count": executed["support_row_count"],
            "query_event_count": executed["query_event_count"],
            "stage_record_count": executed["stage_capture_count"],
            "actual_predicate_sha256": executed["actual_predicate_sha256"],
            "independent_expected_predicate_sha256": executed["independent_expected_predicate_sha256"],
        }
        outputs[group["case_id"]] = executed
        outputs[group["case_id"]]["sha256"] = digest
        actual_rows.append({"case_id": group["case_id"], **actual})
        if number % 5 == 0 or number == len(groups):
            print(f"corpus {number}/{len(groups)}: {group['case_id']}", flush=True)
        if _process_peak_bytes() > A3_MEMORY_CAP_BYTES:
            raise MemoryError("measured process peak exceeded the unchanged 4 GiB A3 process cap")
    corpus_elapsed = time.perf_counter() - corpus_start

    cross_checks = _run_cross_output_checks(groups, outputs, cross_template, stage_dir)
    witness = _predicate_witnesses_from_shards(groups, shard_stage)
    outputs_compact = {
        case_id: {
            "case_id": row["case_id"], "policy": row["policy"],
            "identity_count": row["identity_count"], "support_row_count": row["support_row_count"],
            "query_event_count": row["query_event_count"],
            "stage_capture_count": row["stage_capture_count"],
            "serialized_bytes": row["serialized_bytes"],
            "compact_outputs": row["compact_outputs"],
            "actual_predicate_sha256": row["actual_predicate_sha256"],
            "independent_expected_predicate_sha256": row["independent_expected_predicate_sha256"],
        } for case_id, row in outputs.items()
    }
    _ = outputs_compact

    actual_manifest_rows = actual_rows
    record = _manifest_record(
        groups, preflight, accepted_authority, source_hashes, runtime_before,
        environment, proofs, cross_checks, fixture, actual_rows=actual_manifest_rows,
        predicate_witnesses=witness,
        run_counts={
            "batch_gate_lane_steps": preflight["batch_gate_lane_steps"],
            "program_gate_visits": preflight["program_gate_visits"],
            "proof_gate_visits": proof_plan["proof_gate_visits"],
            "schema_derived_serialized_output_upper_bytes": preflight["serialized_output_upper_bytes"],
            "authority_parse_input_bytes": authority_bytes,
            "authority_parse_peak_recorded_in_run_evidence": True,
            "post_authority_process_peak_recorded_in_run_evidence": True,
        },
    )
    markdown = _render_markdown(record).encode("utf-8")
    manifest = _canonical_json(record).encode("utf-8")
    if len(manifest) > manifest_bound or len(markdown) > markdown_bound:
        raise ValueError("actual canonical manifest/Markdown exceeds its pre-execution schema-derived bound")
    if len(manifest) + len(markdown) + preflight["shard_serialized_upper_bytes"] > MAX_OUTPUT_BYTES:
        raise ValueError("actual total output plus schema-derived shard bound exceeds unchanged 2 GiB cap")

    source_after = _source_hashes(root)
    runtime_after = _runtime_inventory(root)
    if source_after != source_hashes:
        raise ValueError("extension/upstream source or test binding changed during full corpus generation")
    if runtime_after != runtime_before:
        raise ValueError("selected runtime or loaded-module inventory changed during full corpus generation")
    if _file_sha256(root / "artifacts/c4_local_maximum.json") != accepted_authority["c4_json_sha256"]:
        raise ValueError("immutable accepted C4 canonical JSON changed during extension execution")
    run_evidence = {
        "schema_version": 1,
        "status": "EXECUTED_FULL_C4_EXTENSION_RUN",
        "source_sha256_before": source_before,
        "source_sha256_after": source_after,
        "authority_parse_input_bytes": authority_bytes,
        "authority_process_peak_before_bytes": parse_start,
        "authority_process_peak_after_bytes": parse_peak,
        "post_authority_process_peak_before_proofs_and_corpus_bytes": measured_baseline_peak,
        "authority_fixture_elapsed_seconds": fixture_elapsed,
        "structural_preflight_elapsed_seconds": preflight_elapsed,
        "full_corpus_elapsed_seconds": corpus_elapsed,
        "proof_plan": proof_plan,
        "runtime_inventory_unchanged_after_proofs": True,
        "runtime_inventory_sha256_after_proofs": _sha256(
            _canonical_json(runtime_after_proofs).encode("utf-8")
        ),
        "process_peak_bytes_after_corpus": _process_peak_bytes(),
        "serialized_output_upper_bytes": preflight["serialized_output_upper_bytes"],
        "actual_manifest_bytes": len(manifest), "actual_markdown_bytes": len(markdown),
        "actual_shard_bytes": sum(row["serialized_bytes"] for row in actual_rows),
    }
    run_evidence_path = stage_dir.parent / "run_evidence.json"
    run_evidence_path.write_bytes(_canonical_json(run_evidence).encode("utf-8"))
    return record, {"manifest": manifest, "markdown": markdown,
                    "shard_dir": shard_stage, "run_evidence": run_evidence_path,
                    "run_evidence_data": run_evidence}


def _predicate_witnesses_from_shards(groups: list[dict[str, Any]], shard_dir: Path) -> dict[str, Any]:
    requirements = (
        "threshold_equal", "threshold_below", "positive_signed_response", "negative_signed_response",
        "tie_negative_only", "tie_positive_only", "tie_both_neighbours",
    )
    found: dict[str, dict[str, Any]] = {}
    for group in groups:
        path = shard_dir / _safe_case_filename(group["case_id"])
        signed_by_identity: dict[tuple[int, int], dict[str, int]] = {}
        with path.open("rb") as stream:
            header = json.loads(_assert_text(stream.readline(), "predicate witness shard header"))
            if header.get("record_type") != "shard_header" or header.get("case_id") != group["case_id"]:
                raise ValueError("predicate witness requires its actual case register header")
            signed_indices = header["resource_structure"]["c3_register_indices"]["signed_responses"]
            for raw in stream:
                record = json.loads(_assert_text(raw, "predicate witness shard row"))
                if (record.get("record_type") == "stage"
                        and record.get("capture") == "signed_responses"):
                    response_map = record.get("registers", {}).get("signed_responses")
                    if type(response_map) is not dict:
                        raise ValueError("signed-response witness source is malformed")
                    identity = tuple(record["identity"])
                    if len(identity) != 2 or any(type(value) is not int for value in identity):
                        raise ValueError("signed-response witness identity is malformed")
                    signed_by_identity[identity] = response_map
                    continue
                if record.get("record_type") != "stage" or "expected" not in record:
                    continue
                expected = record["expected"]
                orientation, scale = record["orientation"], record["scale"]
                magnitudes = expected["magnitudes"]
                identity = tuple(record["identity"])
                responses = signed_by_identity.get(identity)
                if responses is None:
                    # The signed response checkpoint precedes the captured
                    # magnitude stages; a missing record means the shard order
                    # or capture schema is not the actual C4 execution trace.
                    raise ValueError("magnitude witness appeared before its actual signed-response capture")
                signed_key = f"{orientation}_CENTER_J{scale}"
                signed = responses.get(signed_key)
                if type(signed) is not int:
                    raise ValueError("actual signed-response register is absent from the captured C3 state")
                positions = signed_indices.get(signed_key)
                if (type(positions) is not list or not positions
                        or any(type(position) is not int or position < 0 for position in positions)
                        or len(set(positions)) != len(positions)):
                    raise ValueError("actual signed-response register width is malformed")
                width = len(positions)
                if not 0 <= signed < (1 << width):
                    raise ValueError("actual signed-response encoding exceeds its register width")
                # Captured registers store unsigned bit patterns. Interpret the
                # sign bit using the actual C3 two's-complement register width.
                if signed & (1 << (width - 1)):
                    signed -= 1 << width
                registers = record["registers"]
                center = registers["central_magnitude"]
                neighbour = registers["neighbour_magnitude"]
                capture = record["capture"]
                if center != magnitudes["center"]:
                    raise ValueError("actual captured center magnitude differs from independent B2 witness")
                candidates = {
                    "threshold_equal": capture == "threshold" and center == expected["threshold_value"],
                    "threshold_below": capture == "threshold" and center < expected["threshold_value"],
                    "positive_signed_response": signed > 0,
                    "negative_signed_response": signed < 0,
                    "tie_negative_only": (
                        capture == "negative_magnitude" and neighbour == magnitudes["negative"]
                        and center == neighbour and center != magnitudes["positive"]
                    ),
                    "tie_positive_only": (
                        capture == "positive_magnitude" and neighbour == magnitudes["positive"]
                        and center == neighbour and center != magnitudes["negative"]
                    ),
                    "tie_both_neighbours": (
                        capture in ("negative_magnitude", "positive_magnitude")
                        and ((capture == "negative_magnitude" and neighbour == magnitudes["negative"])
                             or (capture == "positive_magnitude" and neighbour == magnitudes["positive"]))
                        and center == neighbour == magnitudes["negative"] == magnitudes["positive"]
                    ),
                }
                for name, matched in candidates.items():
                    if matched and name not in found:
                        found[name] = {
                            "case_id": group["case_id"], "identity": list(identity),
                            "orientation": orientation, "scale": scale,
                            "actual_stage": record["stage"],
                            "observed_signed_response": signed,
                            "observed_registers_sha256": _sha256(
                                _canonical_json(record["registers"]).encode("utf-8")
                            ),
                        }
    missing = [name for name in requirements if name not in found]
    if missing:
        raise ValueError("full actual C4 corpus lacks required predicate witnesses: " + ", ".join(missing))
    return {"all_required_witnesses_executed": True, "witnesses": found}


def _validate_shard_tree(root: Path, shard_dir: Path) -> None:
    if not shard_dir.exists():
        return
    if shard_dir.is_symlink() or not shard_dir.is_dir():
        raise ValueError("extension shard output must be a real directory")
    for path in shard_dir.iterdir():
        metadata = path.lstat()
        if (stat.S_ISLNK(metadata.st_mode)
                or getattr(metadata, "st_file_attributes", 0) & 0x400):
            raise ValueError("extension shard tree contains a link/reparse point")
        if not path.is_file() or metadata.st_nlink > 1:
            raise ValueError("extension shard tree entries must be unlinked regular files")


def _write_bytes(path: Path, payload: bytes, label: str) -> None:
    _assert_text(payload, label)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _publish_outputs(root: Path, destinations: tuple[Path, Path, Path], staged: dict[str, Any],
                     owner: Path, expected_names: Sequence[str]) -> None:
    destinations = _validate_output_paths(root, *destinations)
    manifest, markdown, shards = destinations
    _validate_tmp_root(root)
    _validate_shard_tree(root, shards)
    actual_staged_names = sorted(path.name for path in staged["shard_dir"].iterdir())
    if actual_staged_names != sorted(expected_names):
        raise ValueError("private staged shard set differs from the complete declared case set")
    for destination in (manifest, markdown, shards):
        _safe_project_path(root, destination, allow_tmp=True)
    backup = owner / "previous"
    backup.mkdir()
    stage_manifest = owner / "manifest.json"
    stage_markdown = owner / "report.md"
    _write_bytes(stage_manifest, staged["manifest"], "extension manifest")
    _write_bytes(stage_markdown, staged["markdown"], "extension Markdown")
    stage_shards = staged["shard_dir"]
    targets = ((manifest, stage_manifest), (markdown, stage_markdown), (shards, stage_shards))
    moved_old: list[tuple[Path, Path]] = []
    installed_new: list[tuple[Path, Path]] = []
    try:
        for index, (destination, _source) in enumerate(targets):
            if destination.exists():
                prior = backup / f"prior_{index}"
                os.replace(destination, prior)
                moved_old.append((destination, prior))
        for destination, source in targets:
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
            installed_new.append((destination, source))
    except BaseException:
        for destination, source in reversed(installed_new):
            if destination.exists():
                source.parent.mkdir(parents=True, exist_ok=True)
                os.replace(destination, source)
        for destination, prior in reversed(moved_old):
            if prior.exists():
                os.replace(prior, destination)
        raise


def _output_digest(path: Path) -> dict[str, Any]:
    return {"path": path.as_posix(), "size_bytes": path.stat().st_size,
            "sha256": _file_sha256(path)}


def _produce(root: Path, *, manifest_path: Path, markdown_path: Path,
             shard_dir: Path, mode: str) -> dict[str, Any]:
    root = _root(root)
    destinations = _validate_output_paths(root, manifest_path, markdown_path, shard_dir)
    _validate_shard_tree(root, destinations[2])
    root_tmp = _validate_tmp_root(root)
    prepared = _validate_live_authority(root)
    owner = Path(tempfile.mkdtemp(prefix="c4_ext_run_", dir=root_tmp))
    stage_dir = owner / "stage"
    try:
        record, staged = _build_payload(root, stage_dir, prepared)
        expected_names = sorted(_safe_case_filename(case["case_id"]) for case in record["cases"])
        if mode == "generate":
            _publish_outputs(root, destinations, staged, owner, expected_names)
        elif mode == "check":
            if not destinations[0].is_file() or not destinations[1].is_file() or not destinations[2].is_dir():
                raise ValueError("extension --check requires all canonical manifest, Markdown and shard outputs")
            _validate_shard_tree(root, destinations[2])
            actual_names = sorted(path.name for path in destinations[2].iterdir())
            if actual_names != expected_names:
                raise ValueError("canonical extension shard filename set differs from the freshly executed cases")
            comparisons = [(destinations[0], owner / "stage_manifest.json"),
                           (destinations[1], owner / "stage_markdown.md")]
            _write_bytes(comparisons[0][1], staged["manifest"], "staged extension manifest")
            _write_bytes(comparisons[1][1], staged["markdown"], "staged extension Markdown")
            comparisons.extend(
                (destinations[2] / name, staged["shard_dir"] / name)
                for name in expected_names
            )
            for canonical, fresh in comparisons:
                if not _files_equal(canonical, fresh):
                    raise ValueError(f"full semantic extension regeneration differs at {canonical.relative_to(root).as_posix()}")
        else:
            raise ValueError("extension producer mode must be generate or check")
        return {
            "status": "GENERATED_FOR_SOL_REVIEW" if mode == "generate" else "FULL_SEMANTIC_CHECK_PASSED",
            "manifest": _output_digest(destinations[0]),
            "markdown": _output_digest(destinations[1]),
            "shard_count": len(record["cases"]),
            "shard_serialized_upper_bytes": record["coverage"]["schema_derived_shard_output_upper_bytes"],
            "run_evidence": staged["run_evidence"].relative_to(root).as_posix(),
        }
    except BaseException:
        # Keep failed stages and evidence for diagnosis; never alter canonical
        # destinations before the publication transaction begins.
        raise


def _files_equal(left: Path, right: Path) -> bool:
    if not left.is_file() or not right.is_file() or left.stat().st_size != right.stat().st_size:
        return False
    with left.open("rb") as a, right.open("rb") as b:
        while True:
            left_chunk, right_chunk = a.read(1024 * 1024), b.read(1024 * 1024)
            if left_chunk != right_chunk:
                return False
            if not left_chunk:
                return True


def canonical_payload(root: Path = Path(__file__).resolve().parents[1], *,
                      stage_dir: Path | None = None) -> dict[str, Any]:
    """Return a fully freshly executed payload; no canonical output is written."""
    root = _root(Path(root))
    root_tmp = _validate_tmp_root(root)
    if stage_dir is None:
        stage_dir = None
    else:
        stage_dir = _validate_owned_stage(root, Path(stage_dir))
    prepared = _validate_live_authority(root)
    if stage_dir is None:
        owner = Path(tempfile.mkdtemp(prefix="c4_ext_payload_", dir=root_tmp))
        stage_dir = owner / "stage"
    record, _staged = _build_payload(root, stage_dir, prepared)
    return record


def generate(root: Path = Path(__file__).resolve().parents[1], *,
             manifest_path: Path = CANONICAL_MANIFEST,
             markdown_path: Path = CANONICAL_MARKDOWN,
             shard_dir: Path = CANONICAL_SHARDS) -> dict[str, Any]:
    """Freshly execute and atomically publish all three bound evidence roles."""
    return _produce(Path(root), manifest_path=Path(manifest_path),
                    markdown_path=Path(markdown_path), shard_dir=Path(shard_dir),
                    mode="generate")


def check(root: Path = Path(__file__).resolve().parents[1], *,
          manifest_path: Path = CANONICAL_MANIFEST,
          markdown_path: Path = CANONICAL_MARKDOWN,
          shard_dir: Path = CANONICAL_SHARDS) -> dict[str, Any]:
    """Regenerate into a private stage and compare every canonical byte read-only."""
    return _produce(Path(root), manifest_path=Path(manifest_path),
                    markdown_path=Path(markdown_path), shard_dir=Path(shard_dir),
                    mode="check")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--generate", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--manifest", type=Path, default=CANONICAL_MANIFEST)
    parser.add_argument("--markdown", type=Path, default=CANONICAL_MARKDOWN)
    parser.add_argument("--shards", type=Path, default=CANONICAL_SHARDS)
    args = parser.parse_args(argv)
    try:
        outcome = (generate if args.generate else check)(
            args.root, manifest_path=args.manifest, markdown_path=args.markdown,
            shard_dir=args.shards,
        )
    except Exception as exc:
        print(f"C4_EXTENSION_ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(_canonical_json(outcome), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
