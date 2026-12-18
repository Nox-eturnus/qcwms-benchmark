"""Reversible C4 local-maximum circuit primitives and wrapper.

The circuit API composes the accepted C3 six-probe response block with
reversible magnitude and unsigned-comparison gates.  Physical response
domains are narrower than the full signed two's-complement domain; the
public C2 absolute-value factory remains unchanged and full-domain safe.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import stat
import sys
import zipfile
from collections import Counter
from math import gcd
from pathlib import Path
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2
from scripts import c2_structured_arithmetic as c2
from scripts import c3_reversible_reuse as c3


__all__ = [
    "POLICIES",
    "prove_physical_magnitude",
    "build_magnitude_circuit",
    "build_unsigned_comparator_circuit",
    "threshold_integer",
    "build_local_max_circuit",
    "execute_diagnostic_point",
    "canonical_payload",
    "generate_canonical",
    "semantic_check",
]

POLICIES = c3.POLICIES
MAX_C4_WIDTH = 16
MAX_DENSE_QUBITS = 10
MAX_DENSE_MATRIX_CELLS = 1 << 20
MAX_STATEVECTOR_AMPLITUDES = 1 << 22
MAX_C4_GATE_COUNT = 20_000_000
MAX_TRANSPILATION_QUBITS = 16
MAX_TRANSPILATION_WORK = 1_600_000
MAX_BASE_RUNTIME_ZIP_ENTRIES = 100_000
MAX_BASE_RUNTIME_ZIP_COMPRESSED_BYTES = 128 * 1024 * 1024
MAX_BASE_RUNTIME_ZIP_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
MAX_BASE_RUNTIME_ZIP_ENTRY_BYTES = 64 * 1024 * 1024
_CANONICAL_JSON_REL = Path("artifacts/c4_local_maximum.json")
_CANONICAL_MARKDOWN_REL = Path("c4_local_maximum.md")
_SCHEMA_VERSION = "c4-local-maximum-v1"
_C4_SOURCE_BINDINGS = (
    "scripts/c4_local_maximum.py",
    "tests/test_c4_local_maximum.py",
    "scripts/b2_exact_maxima_chain.py",
    "tests/test_b2_exact_maxima_chain.py",
)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _require_c4_repository_root(root: Path) -> Path:
    """Require both the caller root and imported C4/C3 implementation locations.

    C3's root check is necessary for its frozen authority, but it cannot prove
    that this C4 module itself was imported from the source whose digest is
    about to be bound.  Compare both module location records to the canonical
    root before any producer or writer work starts.
    """
    resolved = c3._require_repository_root(Path(root))
    expected = (resolved / "scripts/c4_local_maximum.py").resolve()
    imported = Path(__file__).resolve()
    spec_origin = getattr(globals().get("__spec__"), "origin", None)
    if imported != expected:
        raise ValueError("C4 producer must execute from the canonical repository source file")
    if spec_origin is not None and Path(spec_origin).resolve() != expected:
        raise ValueError("C4 imported module origin differs from the canonical repository source file")
    if c3._repository_root() != resolved:
        raise ValueError("C4 and accepted C3 implementation roots differ")
    return resolved


def _sha256_file(root: Path, relative: str | Path) -> str:
    return hashlib.sha256((root / relative).read_bytes()).hexdigest()


def _source_hashes(root: Path) -> dict[str, str]:
    root = _require_c4_repository_root(root)
    bindings = {name: _sha256_file(root, name) for name in _C4_SOURCE_BINDINGS}
    bindings["artifacts/c3_reversible_reuse.json"] = _sha256_file(
        root, "artifacts/c3_reversible_reuse.json"
    )
    bindings["c3_reversible_reuse.md"] = _sha256_file(root, "c3_reversible_reuse.md")
    for name, digest in c3._source_hashes(root).items():
        bindings[f"accepted_C3_dependency::{name}"] = digest
    return dict(sorted(bindings.items()))


def _assert_text_bytes(data: bytes, label: str) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{label} must be UTF-8 without BOM")
    if b"\r" in data:
        raise ValueError(f"{label} must use LF newlines only")
    if not data.endswith(b"\n") or data.endswith(b"\n\n"):
        raise ValueError(f"{label} must have exactly one final newline")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} must be valid UTF-8") from exc


def _accepted_authority(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = _require_c4_repository_root(root)
    # Validate the authoritative frozen inputs first so a missing or malformed
    # A5/A7 dependency is reported directly rather than masked by downstream
    # C3 source-hash drift caused by that same dependency change.
    frozen = c3._frozen_context(root)
    c3_json = (root / "artifacts/c3_reversible_reuse.json").read_bytes()
    c3_markdown = (root / "c3_reversible_reuse.md").read_bytes()
    _assert_text_bytes(c3_json, "accepted C3 JSON")
    _assert_text_bytes(c3_markdown, "accepted C3 Markdown")
    accepted_c3 = c3._validate_stored_pair(c3_json, c3_markdown, root)
    if accepted_c3.get("frozen_A7_context") != frozen:
        raise ValueError("accepted C3 frozen context differs from the currently validated A5/A7 authority")
    return accepted_c3, frozen


def _reparse_or_symlink(metadata: Any) -> bool:
    """Recognize POSIX links and Windows reparse points from lstat metadata."""
    return stat.S_ISLNK(metadata.st_mode) or bool(
        getattr(metadata, "st_file_attributes", 0) & 0x400
    )


def _assert_unlinked_path(path: Path, *, require_directory: bool = False) -> Any:
    metadata = path.lstat()
    if _reparse_or_symlink(metadata):
        raise RuntimeError(f"runtime path is a symbolic link or reparse point: {path}")
    if require_directory and not stat.S_ISDIR(metadata.st_mode):
        raise RuntimeError(f"runtime path is not a directory: {path}")
    return metadata


def _stat_fingerprint(metadata: Any) -> tuple[Any, ...]:
    return tuple(
        getattr(metadata, name, None)
        for name in ("st_dev", "st_ino", "st_size", "st_mtime_ns")
    )


def _hash_runtime_file(path: Path, *, expected_metadata: Any | None = None) -> tuple[int, str]:
    """Hash a selected runtime file in bounded memory and reject concurrent changes."""
    before = _assert_unlinked_path(path)
    if not stat.S_ISREG(before.st_mode):
        raise RuntimeError(f"selected runtime entry is not a regular file: {path}")
    if expected_metadata is not None and _stat_fingerprint(before) != _stat_fingerprint(expected_metadata):
        raise RuntimeError(f"selected runtime file changed before hashing: {path}")
    resolved_before = path.resolve(strict=True)
    digest = hashlib.sha256()
    byte_count = 0
    try:
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if _stat_fingerprint(opened) != _stat_fingerprint(before):
                raise RuntimeError(
                    f"selected runtime file identity changed while opening: {path} "
                    f"(path={_stat_fingerprint(before)!r}, handle={_stat_fingerprint(opened)!r})"
                )
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                byte_count += len(chunk)
    except RuntimeError:
        raise
    except OSError as exc:
        raise RuntimeError(f"cannot read selected runtime file: {path}") from exc
    after = _assert_unlinked_path(path)
    if (not stat.S_ISREG(after.st_mode)
            or _stat_fingerprint(after) != _stat_fingerprint(before)
            or path.resolve(strict=True) != resolved_before
            or byte_count != before.st_size):
        raise RuntimeError(f"selected runtime file changed while hashing: {path}")
    return byte_count, digest.hexdigest()


def _runtime_file_rows(
    tree_root: Path,
    display_root: str,
    *,
    exclude_site_packages: bool = False,
) -> list[dict[str, Any]]:
    """Collect a confined, link-free subtree; sort only after collecting all rows."""
    _assert_unlinked_path(tree_root, require_directory=True)
    resolved_root = tree_root.resolve(strict=True)
    rows: list[dict[str, Any]] = []

    def walk_error(error: OSError) -> None:
        raise RuntimeError(f"cannot enumerate selected runtime tree {tree_root}: {error}") from error

    for directory, dirnames, filenames in os.walk(
        resolved_root, topdown=True, onerror=walk_error, followlinks=False
    ):
        directory_path = Path(directory)
        kept_directories: list[str] = []
        for name in sorted(dirnames, key=lambda value: value.encode("utf-8")):
            child = directory_path / name
            metadata = _assert_unlinked_path(child, require_directory=True)
            del metadata
            if exclude_site_packages and name.casefold() == "site-packages":
                continue
            kept_directories.append(name)
        dirnames[:] = kept_directories
        for name in filenames:
            path = directory_path / name
            metadata = _assert_unlinked_path(path)
            if not stat.S_ISREG(metadata.st_mode):
                raise RuntimeError(f"selected runtime entry is not a regular file: {path}")
            resolved = path.resolve(strict=True)
            try:
                relative = resolved.relative_to(resolved_root).as_posix()
            except ValueError as exc:
                raise RuntimeError(f"runtime file resolves outside selected root: {path}") from exc
            size_bytes, file_hash = _hash_runtime_file(path, expected_metadata=metadata)
            rows.append({
                "path": f"{display_root}/{relative}",
                "size_bytes": size_bytes,
                "sha256": file_hash,
            })
    return sorted(rows, key=lambda row: row["path"].encode("utf-8"))


def _runtime_manifest_digest(rows: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda value: value["path"].encode("utf-8")):
        digest.update(
            f"{row['path']}\0{row['size_bytes']}\0{row['sha256']}\n".encode("utf-8")
        )
    return digest.hexdigest()


def _validate_base_runtime_zip(path: Path, metadata: Any) -> None:
    """Validate an import-path ZIP under strict byte, entry, and decompression caps."""
    if metadata.st_size > MAX_BASE_RUNTIME_ZIP_COMPRESSED_BYTES:
        raise RuntimeError("existing CPython import-path ZIP exceeds its compressed-byte limit")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            entries = archive.infolist()
            if len(entries) > MAX_BASE_RUNTIME_ZIP_ENTRIES:
                raise RuntimeError("existing CPython import-path ZIP exceeds its entry-count limit")
            total_uncompressed = 0
            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise RuntimeError("encrypted CPython import-path ZIP entries are unsupported")
                if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise RuntimeError("unsupported CPython import-path ZIP compression method")
                if entry.file_size < 0 or entry.compress_size < 0:
                    raise RuntimeError("CPython import-path ZIP entry has an invalid declared size")
                if entry.file_size > MAX_BASE_RUNTIME_ZIP_ENTRY_BYTES:
                    raise RuntimeError("CPython import-path ZIP entry exceeds its uncompressed-byte limit")
                total_uncompressed += entry.file_size
                if total_uncompressed > MAX_BASE_RUNTIME_ZIP_UNCOMPRESSED_BYTES:
                    raise RuntimeError("CPython import-path ZIP exceeds its total uncompressed-byte limit")
            if archive.testzip() is not None:
                raise RuntimeError("existing CPython import-path ZIP failed CRC validation")
        after_validation = _assert_unlinked_path(path)
        if _stat_fingerprint(after_validation) != _stat_fingerprint(metadata):
            raise RuntimeError("existing CPython import-path ZIP changed during integrity validation")
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("existing CPython import-path ZIP is invalid") from exc


def _base_runtime_rows(base_prefix: Path, base_executable: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Bind only the explicitly selected CPython base runtime under its prefix."""
    _assert_unlinked_path(base_prefix, require_directory=True)
    base_root = base_prefix.resolve(strict=True)
    expected_executable = Path(os.path.abspath(base_prefix / "python.exe"))
    if (not base_executable.is_absolute()
            or os.path.normcase(os.path.abspath(base_executable)) != os.path.normcase(str(expected_executable))):
        raise RuntimeError("CPython base executable is outside the selected prefix python.exe path")
    executable_metadata = _assert_unlinked_path(base_executable)
    if not stat.S_ISREG(executable_metadata.st_mode):
        raise RuntimeError("CPython base executable is not a regular file")
    executable_resolved = base_executable.resolve(strict=True)
    if executable_resolved.parent != base_root or executable_resolved.name.casefold() != "python.exe":
        raise RuntimeError("CPython base executable is not the selected prefix python.exe")

    rows: list[dict[str, Any]] = []
    selected_files: dict[Path, str] = {executable_resolved: "base_runtime/python.exe"}
    for candidate in base_root.glob("python*.dll"):
        selected_files[candidate] = f"base_runtime/{candidate.name}"

    zip_absent: list[str] = []
    for import_entry in sys.path:
        if not import_entry:
            continue
        candidate = Path(import_entry)
        if candidate.suffix.casefold() != ".zip" or not candidate.name.casefold().startswith("python"):
            continue
        if not candidate.is_absolute():
            raise RuntimeError("relative Python import-path ZIP is outside the selected CPython base prefix")
        candidate = Path(os.path.abspath(candidate))
        if os.path.normcase(str(candidate.parent)) != os.path.normcase(str(base_root)):
            raise RuntimeError("Python import-path ZIP is outside the selected CPython base prefix")
        try:
            _assert_unlinked_path(candidate)
        except FileNotFoundError:
            zip_absent.append(f"base_runtime/{candidate.name}")
            continue
        selected_files[candidate] = f"base_runtime/{candidate.name}"

    for path, display_path in sorted(
        selected_files.items(), key=lambda item: item[1].encode("utf-8")
    ):
        metadata = _assert_unlinked_path(path)
        if not stat.S_ISREG(metadata.st_mode):
            raise RuntimeError(f"selected CPython runtime file is not regular: {path}")
        resolved = path.resolve(strict=True)
        try:
            relative = resolved.relative_to(base_root)
        except ValueError as exc:
            raise RuntimeError(f"selected CPython runtime file escapes its base prefix: {path}") from exc
        if path.suffix.casefold() == ".zip":
            _validate_base_runtime_zip(path, metadata)
        size_bytes, file_hash = _hash_runtime_file(path, expected_metadata=metadata)
        rows.append({
            "path": display_path,
            "size_bytes": size_bytes,
            "sha256": file_hash,
        })

    rows.extend(_runtime_file_rows(base_root / "DLLs", "base_runtime/DLLs"))
    rows.extend(_runtime_file_rows(
        base_root / "Lib", "base_runtime/Lib", exclude_site_packages=True
    ))
    if not any(row["path"] == "base_runtime/python.exe" for row in rows):
        raise RuntimeError("selected CPython base executable is missing from its manifest")
    return rows, {
        "base_prefix": base_root.as_posix(),
        "base_executable_relative_path": "base_runtime/python.exe",
        "selected_zip_paths": sorted(
            (row["path"] for row in rows if row["path"].casefold().endswith(".zip")),
            key=lambda value: value.encode("utf-8"),
        ),
        "absent_optional_import_path_zips": sorted(zip_absent, key=lambda value: value.encode("utf-8")),
        "scope": [
            "base_runtime/python.exe",
            "base_runtime/python*.dll",
            "base_runtime/python*.zip entries present on sys.path (existing ZIPs must pass integrity validation)",
            "base_runtime/DLLs/**",
            "base_runtime/Lib/** excluding site-packages/**",
        ],
        "limitations": [
            "operating-system DLLs, native loader search state, device drivers, and external system libraries are not bound",
            "virtual-environment packages are bound from .venv-a3 rather than from the base-prefix site-packages tree",
        ],
    }


def _runtime_tree_binding(root: Path) -> dict[str, Any]:
    """Hash venv packages and the selected base CPython runtime without links."""
    root = _require_c4_repository_root(root)
    runtime_path = root / ".venv-a3"
    runtime_metadata = _assert_unlinked_path(runtime_path, require_directory=True)
    del runtime_metadata
    runtime_root = runtime_path.resolve(strict=True)
    venv_rows = _runtime_file_rows(runtime_root, ".venv-a3")
    base_prefix = Path(sys.base_prefix)
    base_executable = Path(getattr(sys, "_base_executable", ""))
    base_rows, base_detail = _base_runtime_rows(base_prefix, base_executable)
    manifest = sorted(
        venv_rows + base_rows, key=lambda row: row["path"].encode("utf-8")
    )
    if not manifest:
        raise RuntimeError("pinned runtime selection contains no files")
    executable = Path(sys.executable).resolve(strict=True)
    try:
        executable_relative = executable.relative_to(runtime_root).as_posix()
    except ValueError as exc:
        raise RuntimeError("running interpreter is outside the pinned .venv-a3 runtime") from exc
    return {
        "root": ".venv-a3",
        "base_runtime": base_detail,
        "file_count": len(manifest),
        "total_file_bytes": sum(row["size_bytes"] for row in manifest),
        "manifest_sha256": _runtime_manifest_digest(manifest),
        "manifest_algorithm": "SHA-256 of globally sorted UTF-8 path NUL size NUL file-SHA256 LF rows",
        "python_executable_relative_path": executable_relative,
        "python_executable_sha256": _sha256_file(root, Path(".venv-a3") / executable_relative),
        "file_manifest": manifest,
    }


def _strict_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{label} must be a strict integer; got {type(value).__name__}")
    return value


def _strict_positive(value: Any, label: str, *, maximum: int | None = None) -> int:
    result = _strict_int(value, label)
    if result < 1:
        raise ValueError(f"{label} must be positive")
    if maximum is not None and result > maximum:
        raise ValueError(f"{label} exceeds the declared cap {maximum}")
    return result


def _validated_rational(value: Any) -> tuple[int, int]:
    if type(value) not in (tuple, list) or len(value) != 2:
        raise TypeError("lambda_rational must be a two-item tuple/list of strict integers")
    p, q = value
    _strict_int(p, "lambda numerator")
    _strict_int(q, "lambda denominator")
    if p <= 0 or q <= 0 or p > q:
        raise ValueError("lambda_rational must satisfy 0 < numerator <= denominator")
    if gcd(p, q) != 1:
        raise ValueError("lambda_rational must be reduced")
    return p, q


def _validated_budget(budget: Any = None) -> dict[str, int]:
    return c3.validate_budget(budget)


def _c2_budget(limits: dict[str, int]) -> dict[str, int]:
    return c3._c2_budget_for(limits)


def prove_physical_magnitude(
    bit_depth: Any,
    scale: Any,
    signed_width: Any,
    magnitude_width: Any,
) -> dict[str, int]:
    """Prove C4's physical response never reaches the signed minimum.

    The accepted C2 absolute-value block still requires a full-domain output
    width.  C4 applies that block at ``signed_width`` into clean scratch and
    copies only the low ``magnitude_width`` bits after this exact physical
    bound proves the omitted top bit is always zero.
    """
    b = _strict_positive(bit_depth, "bit_depth", maximum=8)
    j = _strict_positive(scale, "scale", maximum=3)
    signed = _strict_positive(signed_width, "signed_width", maximum=MAX_C4_WIDTH)
    mag = _strict_positive(magnitude_width, "magnitude_width", maximum=MAX_C4_WIDTH)
    expected_signed = b1.signed_response_width(j, b)
    expected_mag = b1.magnitude_width(j, b)
    if signed != expected_signed:
        raise ValueError(
            f"signed_width must equal the accepted B1 width {expected_signed}; got {signed}"
        )
    if mag != expected_mag:
        raise ValueError(
            f"magnitude_width must equal the accepted B1 width {expected_mag}; got {mag}"
        )
    n_half = 1 << (2 * j - 1)
    max_reachable = n_half * ((1 << b) - 1)
    signed_limit = 1 << (signed - 1)
    mag_limit = 1 << mag
    if not max_reachable < signed_limit:
        raise ValueError(
            "physical magnitude proof failed: maximum reachable response "
            f"{max_reachable} is not below 2**({signed}-1)={signed_limit}"
        )
    if not max_reachable < mag_limit:
        raise ValueError(
            "physical magnitude proof failed: maximum reachable response "
            f"{max_reachable} is not representable in {mag} magnitude bits"
        )
    return {
        "bit_depth": b,
        "scale": j,
        "n_half": n_half,
        "signed_width": signed,
        "magnitude_width": mag,
        "maximum_reachable_magnitude": max_reachable,
        "signed_minimum_magnitude": signed_limit,
        "magnitude_capacity": mag_limit,
    }


def build_magnitude_circuit(
    signed_width: Any,
    magnitude_width: Any,
    *,
    bit_depth: Any,
    scale: Any,
    budget: Any = None,
) -> Any:
    """Build ``|s>|m> -> |s>|m XOR abs(s)>`` on the proved C4 domain.

    The full-width accepted C2 abs block is used twice around a low-bit copy,
    leaving its ``full_abs``, negation and borrow workspace clean.  The proof
    is performed before any Qiskit register or gate allocation.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    proof = prove_physical_magnitude(bit_depth, scale, signed_width, magnitude_width)
    limits = _validated_budget(budget)
    width = proof["signed_width"]
    mag_width = proof["magnitude_width"]
    n_borrow = width - 1
    total_qubits = width + mag_width + width + width + n_borrow
    if total_qubits > limits["max_qubits"]:
        raise ValueError(
            f"C4 magnitude qubit budget exceeded before allocation: {total_qubits}"
        )
    if width * 48 + 32 > limits["max_gate_count"]:
        raise ValueError("C4 magnitude gate budget exceeded before allocation")

    signed = QuantumRegister(width, "signed")
    magnitude = QuantumRegister(mag_width, "magnitude")
    full_abs = QuantumRegister(width, "full_abs")
    neg = QuantumRegister(width, "neg")
    borrow = QuantumRegister(n_borrow, "borrow") if n_borrow else None
    regs = [signed, magnitude, full_abs, neg]
    if borrow is not None:
        regs.append(borrow)
    circuit = QuantumCircuit(*regs, name="C4_ABS_NARROW")
    abs_block = c2.build_structured_abs_circuit(width, width, _c2_budget(limits))
    abs_qargs = list(signed) + list(full_abs) + list(neg)
    if borrow is not None:
        abs_qargs.extend(borrow)
    abs_gate = abs_block.to_gate(label="C2_ABS_FULL_DOMAIN")
    circuit.append(abs_gate, abs_qargs)
    for index in range(mag_width):
        circuit.cx(full_abs[index], magnitude[index])
    circuit.append(abs_gate, abs_qargs)
    circuit.metadata = {
        "c4_role": "physical-domain narrow magnitude",
        "proof": proof,
        "c2_abs_output_width": width,
    }
    return circuit


def build_unsigned_comparator_circuit(
    width: Any,
    relation: Any,
    budget: Any = None,
) -> Any:
    """Build clean reversible XOR comparator for unsigned ``left``/``right``.

    ``GE`` toggles result for ``left >= right`` and ``GT`` for ``left > right``.
    The prefix-equality and prefix-greater registers are computed and uncomputed
    around the result toggle, so the output bit may begin in either state.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    w = _strict_positive(width, "width", maximum=MAX_C4_WIDTH)
    if type(relation) is not str:
        raise TypeError("relation must be the strict string 'GE' or 'GT'")
    if relation not in ("GE", "GT"):
        raise ValueError("relation must be 'GE' or 'GT'")
    limits = _validated_budget(budget)
    total_qubits = 4 * w + 1
    # Covers both flag construction and inverse, mixed controls, and result.
    gate_bound = 24 * w + 8
    if total_qubits > limits["max_qubits"]:
        raise ValueError("C4 comparator qubit budget exceeded before allocation")
    if gate_bound > limits["max_gate_count"]:
        raise ValueError("C4 comparator gate budget exceeded before allocation")

    left = QuantumRegister(w, "left")
    right = QuantumRegister(w, "right")
    result = QuantumRegister(1, "result")
    eq_prefix = QuantumRegister(w, "eq_prefix")
    gt_prefix = QuantumRegister(w, "gt_prefix")
    flags = QuantumCircuit(left, right, eq_prefix, gt_prefix, name="C4_CMP_FLAGS")
    for step, bit_index in enumerate(range(w - 1, -1, -1)):
        eq_target = eq_prefix[step]
        gt_target = gt_prefix[step]
        if step == 0:
            # eq iff the most-significant bits match.
            flags.x(eq_target)
            flags.cx(left[bit_index], eq_target)
            flags.cx(right[bit_index], eq_target)
            # gt iff left=1 and right=0 (negative control via conjugation).
            flags.x(right[bit_index])
            flags.ccx(left[bit_index], right[bit_index], gt_target)
            flags.x(right[bit_index])
            continue
        previous_eq = eq_prefix[step - 1]
        previous_gt = gt_prefix[step - 1]
        # Prefix equality and greater-than predicates are disjoint XOR terms.
        flags.mcx([previous_eq, left[bit_index], right[bit_index]], eq_target)
        flags.x(left[bit_index])
        flags.x(right[bit_index])
        flags.mcx([previous_eq, left[bit_index], right[bit_index]], eq_target)
        flags.x(left[bit_index])
        flags.x(right[bit_index])
        flags.cx(previous_gt, gt_target)
        flags.x(right[bit_index])
        flags.mcx([previous_eq, left[bit_index], right[bit_index]], gt_target)
        flags.x(right[bit_index])

    circuit = QuantumCircuit(left, right, result, eq_prefix, gt_prefix, name=f"C4_CMP_{relation}")
    flag_qargs = list(left) + list(right) + list(eq_prefix) + list(gt_prefix)
    circuit.compose(flags, qubits=flag_qargs, inplace=True)
    circuit.cx(gt_prefix[w - 1], result[0])
    if relation == "GE":
        circuit.cx(eq_prefix[w - 1], result[0])
    circuit.compose(flags.inverse(), qubits=flag_qargs, inplace=True)
    circuit.metadata = {"c4_role": "unsigned XOR comparator", "relation": relation, "width": w}
    return circuit


def threshold_integer(scale: Any, bit_depth: Any, lambda_rational: Any) -> int:
    """Return the exact B2 threshold ``ceil(p*n_half*(2**b-1)/q)``."""
    j = _strict_positive(scale, "scale", maximum=3)
    b = _strict_positive(bit_depth, "bit_depth", maximum=8)
    p, q = _validated_rational(lambda_rational)
    numerator = p * (1 << (2 * j - 1)) * ((1 << b) - 1)
    return (numerator + q - 1) // q


def build_local_max_circuit(
    image: Any,
    bit_depth: Any,
    j_max: Any,
    lambda_rational: Any,
    policy: Any,
    budget: Any = None,
    include_diagnostics: Any = False,
) -> dict[str, Any]:
    """Build a C3-backed clean C4 local-maximum XOR circuit.

    The output register contains one bit for each orientation/scale.  All
    response, magnitude, comparison and C3 workspace is uncomputed before the
    circuit exits.  Raw unit displacements and reflected per-sample C3 support
    semantics are inherited from the actual accepted six-probe circuit.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _validated_budget(budget)
    selected_policy = c3.validate_policy(policy)
    if type(include_diagnostics) is not bool:
        raise TypeError("include_diagnostics must be a strict bool")
    bit_depth = _strict_positive(bit_depth, "bit_depth", maximum=8)
    j_max = _strict_positive(j_max, "j_max", maximum=3)
    p, q = _validated_rational(lambda_rational)
    # Apply the accepted C1 domain validator before constructing any C4
    # sub-blocks. C3 validates again when it builds the query oracle, while
    # this first pass ensures malformed samples/shapes fail before circuit
    # allocation or any expensive executable-resource work.
    _, height, image_width = c3.c1._validate_image(image, bit_depth)
    layout = c3.preflight_layout(height, image_width, bit_depth, j_max, selected_policy, limits)
    max_mag = b1.magnitude_width(j_max, bit_depth)
    max_signed = b1.signed_response_width(j_max, bit_depth)
    new_qubits = 2 * j_max + 5 * max_mag + 3 * max_signed + 3
    diagnostic_extra_qubits = (
        sum(6 * b1.magnitude_width(j, bit_depth) + 6 for j in range(1, j_max + 1))
        + 3 * max_mag + 3 * max_signed - 1
    )
    total_upper = layout["admission_upper_bounds"]["total_qubits"] + max(
        new_qubits, diagnostic_extra_qubits if include_diagnostics else 0
    )
    if total_upper > limits["max_qubits"]:
        raise ValueError(
            f"C4 qubit budget exceeded before C3 allocation: upper bound {total_upper}"
        )
    if layout["admission_upper_bounds"]["combined_storage_bits"] > limits["max_storage_bits"]:
        raise ValueError("C4 storage budget exceeded before C3 allocation")
    if layout["admission_upper_bounds"]["raw_sample_occurrences"] > limits["max_sample_occurrences"]:
        raise ValueError("C4 sample traversal budget exceeded before C3 allocation")

    expected_response_ids = {
        f"{orientation}_{probe}_J{j}"
        for j in range(1, j_max + 1)
        for orientation in ("H", "V")
        for probe in ("CENTER", "NEGATIVE", "POSITIVE")
    }
    admitted_response_ids = {item["response_id"] for item in layout["response_layout"]}
    if admitted_response_ids != expected_response_ids:
        raise ValueError("C3 preflight response identities do not match the six-probe C4 contract")

    gate_upper = 2 * layout["admission_upper_bounds"]["conservative_forward_gate_bound"]
    diagnostic_gate_upper = layout["admission_upper_bounds"]["conservative_forward_gate_bound"]
    for j in range(1, j_max + 1):
        signed_width = b1.signed_response_width(j, bit_depth)
        mag_width = b1.magnitude_width(j, bit_depth)
        abs_bound = 2 * (24 * signed_width + 16) + mag_width
        threshold_bound = 16 * mag_width + 8
        comparator_bound = 24 * mag_width + 8
        gate_upper += 2 * (8 * abs_bound + 2 * threshold_bound + 4 * comparator_bound + 3)
        diagnostic_gate_upper += 6 * abs_bound + 2 * threshold_bound + 4 * comparator_bound
    if gate_upper > limits["max_gate_count"]:
        raise ValueError(
            "C4 conservative compute/uncompute gate bound exceeds budget "
            f"before C3 allocation: {gate_upper} > {limits['max_gate_count']}"
        )
    if include_diagnostics and diagnostic_gate_upper > limits["max_gate_count"]:
        raise ValueError(
            "C4 diagnostic conservative gate bound exceeds budget before C3 allocation: "
            f"{diagnostic_gate_upper} > {limits['max_gate_count']}"
        )

    magnitude_blocks = {
        j: build_magnitude_circuit(
            b1.signed_response_width(j, bit_depth), b1.magnitude_width(j, bit_depth),
            bit_depth=bit_depth, scale=j, budget=limits,
        )
        for j in range(1, j_max + 1)
    }
    comparators = {
        (j, relation): build_unsigned_comparator_circuit(
            b1.magnitude_width(j, bit_depth), relation, limits
        )
        for j in range(1, j_max + 1)
        for relation in ("GE", "GT")
    }
    threshold_blocks = {
        j: c2.build_structured_threshold_circuit(
            b1.magnitude_width(j, bit_depth),
            threshold_integer(j, bit_depth, (p, q)), _c2_budget(limits),
        )
        for j in range(1, j_max + 1)
    }

    c3_bundle = c3.build_reversible_circuit(image, bit_depth, j_max, selected_policy, limits)
    c3_metrics = c3.compile_executable_resources(c3_bundle)
    base_circuit = c3_bundle["circuit"]
    # C3's resource validator freshly compiles the inverse of this forward
    # circuit. Never compose the separately stored inverse object, which is
    # mutable bundle data and is not the object validated above.
    validated_c3_inverse = base_circuit.inverse()
    response_indices = c3_bundle["register_indices"]["signed_responses"]
    response_widths = {
        item["response_id"]: item["signed_response_width"]
        for item in c3_bundle["layout"]["response_layout"]
    }

    maxima = QuantumRegister(2 * j_max, "local_maxima")
    central_mag = QuantumRegister(max_mag, "central_mag")
    neighbour_mag = QuantumRegister(max_mag, "neighbour_mag")
    full_abs = QuantumRegister(max_signed, "full_abs")
    neg = QuantumRegister(max_signed, "abs_neg")
    abs_borrow = QuantumRegister(max(0, max_signed - 1), "abs_borrow") if max_signed > 1 else None
    cmp_eq = QuantumRegister(max_mag, "cmp_eq")
    cmp_gt = QuantumRegister(max_mag, "cmp_gt")
    threshold_borrow = QuantumRegister(max_mag, "threshold_borrow")
    threshold_flag = QuantumRegister(1, "threshold_flag")
    ge_flag = QuantumRegister(1, "ge_flag")
    gt_flag = QuantumRegister(1, "gt_flag")
    conjunction = QuantumRegister(1, "conjunction")
    extra_regs = [maxima, central_mag, neighbour_mag, full_abs, neg]
    if abs_borrow is not None:
        extra_regs.append(abs_borrow)
    extra_regs.extend([cmp_eq, cmp_gt, threshold_borrow, threshold_flag, ge_flag, gt_flag, conjunction])
    circuit = QuantumCircuit(*base_circuit.qregs, *extra_regs, name=f"C4_{selected_policy}_J{j_max}")
    base_qubits = list(base_circuit.qubits)
    circuit.compose(base_circuit, qubits=base_qubits, inplace=True)

    def append_abs(response_id: str, target: Any) -> None:
        width = response_widths[response_id]
        signed_positions = response_indices[response_id]
        signed_qubits = [circuit.qubits[index] for index in signed_positions]
        scale = int(response_id.rsplit("J", 1)[1])
        block = magnitude_blocks[scale]
        # The C4 response-width proof is per scale; shared max-width scratch is
        # sliced to the exact C2 full-domain absolute-value register widths.
        mag_width = b1.magnitude_width(int(response_id.rsplit("J", 1)[1]), bit_depth)
        use_borrow = max(0, width - 1)
        local_abs_qargs = signed_qubits + list(target)[:mag_width] + list(full_abs)[:width] + list(neg)[:width]
        if use_borrow:
            local_abs_qargs.extend(abs_borrow[:use_borrow])
        # Compose the full reversible narrow-magnitude block on shared scratch.
        circuit.compose(block, qubits=local_abs_qargs, inplace=True)

    def append_comparator(left: Any, right: Any, result: Any, relation: str, scale: int) -> None:
        width = b1.magnitude_width(scale, bit_depth)
        block = comparators[(scale, relation)]
        circuit.compose(
            block,
            qubits=(
                list(left) + list(right) + [result]
                + list(cmp_eq)[:width]
                + list(cmp_gt)[:width]
            ),
            inplace=True,
        )

    out_bit = 0
    for j in range(1, j_max + 1):
        mag_width = b1.magnitude_width(j, bit_depth)
        threshold_block = threshold_blocks[j]
        for orientation in ("H", "V"):
            center_id = f"{orientation}_CENTER_J{j}"
            negative_id = f"{orientation}_NEGATIVE_J{j}"
            positive_id = f"{orientation}_POSITIVE_J{j}"
            append_abs(center_id, central_mag)
            threshold_qargs = list(central_mag)[:mag_width] + [threshold_flag[0]] + list(threshold_borrow)[:mag_width]
            circuit.compose(threshold_block, qubits=threshold_qargs, inplace=True)
            append_abs(negative_id, neighbour_mag)
            append_comparator(central_mag[:mag_width], neighbour_mag[:mag_width], ge_flag[0], "GE", j)
            append_abs(negative_id, neighbour_mag)
            append_abs(positive_id, neighbour_mag)
            append_comparator(central_mag[:mag_width], neighbour_mag[:mag_width], gt_flag[0], "GT", j)
            circuit.ccx(threshold_flag[0], ge_flag[0], conjunction[0])
            circuit.ccx(conjunction[0], gt_flag[0], maxima[out_bit])
            circuit.ccx(threshold_flag[0], ge_flag[0], conjunction[0])
            append_comparator(central_mag[:mag_width], neighbour_mag[:mag_width], gt_flag[0], "GT", j)
            append_abs(positive_id, neighbour_mag)
            append_abs(negative_id, neighbour_mag)
            append_comparator(central_mag[:mag_width], neighbour_mag[:mag_width], ge_flag[0], "GE", j)
            append_abs(negative_id, neighbour_mag)
            circuit.compose(threshold_block, qubits=threshold_qargs, inplace=True)
            append_abs(center_id, central_mag)
            out_bit += 1

    circuit.compose(validated_c3_inverse, qubits=base_qubits, inplace=True)
    inverse = circuit.inverse()
    inverse.name = f"C4_{selected_policy}_J{j_max}_inv"
    c2_limits = _c2_budget(limits)
    c4_program, c4_spans = c2.compile_permutation_program_with_spans(circuit, c2_limits)
    inverse_program = c2.compile_permutation_program(inverse, c2_limits)
    if len(c4_program) > gate_upper or len(inverse_program) > limits["max_gate_count"]:
        raise ValueError("measured C4 primitive occurrences exceed the admitted bound")

    ccx_probe = QuantumCircuit(3, name="C4_RESOURCE_CCX")
    ccx_probe.ccx(0, 1, 2)
    ccx_cost = len(c2.compile_permutation_program(ccx_probe, c2_limits))
    block_costs = {}
    local_resource_ledger = {"by_scale": {}, "shared": {}}
    exact_local_gate_count = 0
    for j in range(1, j_max + 1):
        abs_cost = len(c2.compile_permutation_program(magnitude_blocks[j], c2_limits))
        threshold_cost = len(c2.compile_permutation_program(threshold_blocks[j], c2_limits))
        ge_cost = len(c2.compile_permutation_program(comparators[(j, "GE")], c2_limits))
        gt_cost = len(c2.compile_permutation_program(comparators[(j, "GT")], c2_limits))
        block_costs[j] = {"magnitude": abs_cost, "threshold": threshold_cost, "GE": ge_cost, "GT": gt_cost}
        for orientation in ("H", "V"):
            calls = {
                "magnitude": 8,
                "threshold": 2,
                "GE": 2,
                "GT": 2,
                "conjunction_ccx": 3,
            }
            costs = {
                "magnitude": abs_cost * calls["magnitude"],
                "threshold": threshold_cost * calls["threshold"],
                "GE": ge_cost * calls["GE"],
                "GT": gt_cost * calls["GT"],
                "conjunction_ccx": ccx_cost * calls["conjunction_ccx"],
            }
            exact_local_gate_count += sum(costs.values())
            local_resource_ledger["by_scale"].setdefault(str(j), {})[orientation] = {
                "actual_compiled_primitive_gate_count": sum(costs.values()),
                "call_multiplicity": calls,
                "actual_block_primitive_costs": block_costs[j] | {"CCX": ccx_cost},
                "attributed_primitive_gate_counts": costs,
            }
    c3_compute_gates = c3_metrics["forward"]["primitive_gate_count"]
    c3_uncompute_gates = c3_metrics["inverse"]["primitive_gate_count"]
    attributed_total = c3_compute_gates + exact_local_gate_count + c3_uncompute_gates
    if len(c4_program) != attributed_total:
        raise ValueError(
            "actual C4 primitive count differs from measured C3/local component attribution: "
            f"{len(c4_program)} != {attributed_total}"
        )
    c4_loads = sum(span[3] == "loads" for span in c4_spans)
    c4_unloads = sum(span[3] == "unloads" for span in c4_spans)
    if len(c4_spans) != c3_metrics["forward"]["query_count"] + c3_metrics["inverse"]["query_count"]:
        raise ValueError("actual C4 query spans do not equal the measured C3 compute/uncompute spans")
    query_attribution = _query_resource_attribution(c3_bundle, c3_metrics)
    local_resource_ledger["shared"] = {
        "c3_compute_primitive_gates": c3_compute_gates,
        "c3_uncompute_primitive_gates": c3_uncompute_gates,
        "local_exact_primitive_gates": exact_local_gate_count,
        "attributed_total_primitive_gates": attributed_total,
        "actual_c4_forward_load_occurrences": c4_loads,
        "actual_c4_forward_unload_occurrences": c4_unloads,
        "c3_actual_query_attribution": query_attribution,
        "classical_table_storage_bits": c3_bundle["resources"]["classical_table_storage_bits"],
        "analytic_fallback_used": False,
    }

    diagnostic = None
    diagnostic_program = None
    diagnostic_indices = None
    if include_diagnostics:
        diagnostic_magnitudes: dict[str, Any] = {}
        diagnostic_flags: dict[str, dict[str, Any]] = {}
        for j in range(1, j_max + 1):
            for orientation in ("H", "V"):
                for probe in ("CENTER", "NEGATIVE", "POSITIVE"):
                    response_id = f"{orientation}_{probe}_J{j}"
                    diagnostic_magnitudes[response_id] = QuantumRegister(
                        b1.magnitude_width(j, bit_depth), f"mag_{response_id.lower()}"
                    )
                diagnostic_flags[f"{orientation}_J{j}"] = {
                    name: QuantumRegister(1, f"{name.lower()}_{orientation.lower()}_j{j}")
                    for name in ("threshold", "ge", "gt")
                }
        diagnostic_full_abs = QuantumRegister(max_signed, "diag_full_abs")
        diagnostic_neg = QuantumRegister(max_signed, "diag_abs_neg")
        diagnostic_abs_borrow = QuantumRegister(max(0, max_signed - 1), "diag_abs_borrow") if max_signed > 1 else None
        diagnostic_eq = QuantumRegister(max_mag, "diag_cmp_eq")
        diagnostic_gt_prefix = QuantumRegister(max_mag, "diag_cmp_gt")
        diagnostic_threshold_borrow = QuantumRegister(max_mag, "diag_threshold_borrow")
        diagnostic_regs = list(diagnostic_magnitudes.values())
        for values in diagnostic_flags.values():
            diagnostic_regs.extend(values.values())
        diagnostic_regs.extend([diagnostic_full_abs, diagnostic_neg])
        if diagnostic_abs_borrow is not None:
            diagnostic_regs.append(diagnostic_abs_borrow)
        diagnostic_regs.extend([diagnostic_eq, diagnostic_gt_prefix, diagnostic_threshold_borrow])
        diagnostic = QuantumCircuit(*base_circuit.qregs, *diagnostic_regs, name=f"C4_DIAG_{selected_policy}_J{j_max}")
        diagnostic_base_qubits = list(base_circuit.qubits)
        diagnostic.compose(base_circuit, qubits=diagnostic_base_qubits, inplace=True)
        for j in range(1, j_max + 1):
            for orientation in ("H", "V"):
                for probe in ("CENTER", "NEGATIVE", "POSITIVE"):
                    response_id = f"{orientation}_{probe}_J{j}"
                    width = response_widths[response_id]
                    signed_qubits = [diagnostic.qubits[index] for index in response_indices[response_id]]
                    mag_width = b1.magnitude_width(j, bit_depth)
                    mag_target = diagnostic_magnitudes[response_id]
                    local_qargs = signed_qubits + list(mag_target) + list(diagnostic_full_abs)[:width] + list(diagnostic_neg)[:width]
                    if width > 1:
                        local_qargs.extend(diagnostic_abs_borrow[: width - 1])
                    diagnostic.compose(magnitude_blocks[j], qubits=local_qargs, inplace=True)
                central = diagnostic_magnitudes[f"{orientation}_CENTER_J{j}"]
                negative = diagnostic_magnitudes[f"{orientation}_NEGATIVE_J{j}"]
                positive = diagnostic_magnitudes[f"{orientation}_POSITIVE_J{j}"]
                flags = diagnostic_flags[f"{orientation}_J{j}"]
                threshold_block = threshold_blocks[j]
                diagnostic.compose(
                    threshold_block,
                    qubits=list(central) + [flags["threshold"][0]] + list(diagnostic_threshold_borrow)[:len(central)],
                    inplace=True,
                )
                for relation, right, target in (
                    ("GE", negative, flags["ge"][0]),
                    ("GT", positive, flags["gt"][0]),
                ):
                    comparator = comparators[(j, relation)]
                    diagnostic.compose(
                        comparator,
                        qubits=(list(central) + list(right) + [target]
                                + list(diagnostic_eq)[:len(central)]
                                + list(diagnostic_gt_prefix)[:len(central)]),
                        inplace=True,
                    )
        diagnostic_program = c2.compile_permutation_program(diagnostic, c2_limits)
        if len(diagnostic_program) > diagnostic_gate_upper:
            raise ValueError("measured C4 diagnostic primitive occurrences exceed its admitted bound")
        diagnostic_indices = {
            "base_row": list(c3_bundle["register_indices"]["base_row"]),
            "base_column": list(c3_bundle["register_indices"]["base_column"]),
            "endpoint_sums": {
                key: list(value)
                for key, value in c3_bundle["register_indices"]["endpoint_sums"].items()
            },
            "signed_responses": {key: list(value) for key, value in response_indices.items()},
            "magnitudes": {
                key: [diagnostic.find_bit(qubit).index for qubit in reg]
                for key, reg in diagnostic_magnitudes.items()
            },
            "comparisons": {
                key: {
                    name: [diagnostic.find_bit(qubit).index for qubit in reg]
                    for name, reg in values.items()
                }
                for key, values in diagnostic_flags.items()
            },
        }
        diagnostic_retained = set(
            diagnostic_indices["base_row"] + diagnostic_indices["base_column"]
        )
        for role in ("endpoint_sums", "signed_responses", "magnitudes"):
            for positions in diagnostic_indices[role].values():
                diagnostic_retained.update(positions)
        for values in diagnostic_indices["comparisons"].values():
            for positions in values.values():
                diagnostic_retained.update(positions)
        diagnostic_indices["workspace"] = [
            index for index in range(diagnostic.num_qubits) if index not in diagnostic_retained
        ]
    address_indices = (
        list(c3_bundle["register_indices"]["base_row"])
        + list(c3_bundle["register_indices"]["base_column"])
    )
    maxima_indices = [circuit.find_bit(qubit).index for qubit in maxima]
    protected = set(address_indices + maxima_indices)
    workspace_indices = [index for index in range(circuit.num_qubits) if index not in protected]
    allocated_workspace = len(workspace_indices)
    register_indices = {
        "base_row": list(c3_bundle["register_indices"]["base_row"]),
        "base_column": list(c3_bundle["register_indices"]["base_column"]),
        "local_maxima": maxima_indices,
        "workspace": workspace_indices,
    }
    circuit_register_layout = [
        {
            "name": register.name,
            "size": len(register),
            "indices": [circuit.find_bit(qubit).index for qubit in register],
        }
        for register in circuit.qregs
    ]
    return {
        "circuit": circuit,
        "inverse_circuit": inverse,
        "c3_bundle": c3_bundle,
        "c3_metrics": c3_metrics,
        "image": c3_bundle["image"],
        "height": height,
        "width": image_width,
        "bit_depth": bit_depth,
        "j_max": j_max,
        "lambda_rational": [p, q],
        "policy": selected_policy,
        "layout": c3_bundle["layout"],
        "circuit_register_layout": circuit_register_layout,
        "register_indices": register_indices,
        "thresholds": {j: threshold_integer(j, bit_depth, (p, q)) for j in range(1, j_max + 1)},
        "magnitude_proofs": {
            j: prove_physical_magnitude(
                bit_depth, j, b1.signed_response_width(j, bit_depth), b1.magnitude_width(j, bit_depth)
            )
            for j in range(1, j_max + 1)
        },
        "resources": {
            "num_qubits": circuit.num_qubits,
            "c3_num_qubits": base_circuit.num_qubits,
            "allocated_workspace_qubits": allocated_workspace,
            "peak_live_workspace_upper_bound_qubits": allocated_workspace,
            "workspace_peak_bound_method": "all allocated non-address/non-output qubits charged live concurrently",
            "workspace_live_range_measured": False,
            "classical_table_storage_bits": c3_bundle["resources"]["classical_table_storage_bits"],
            "primitive_gate_count": len(c4_program),
            "inverse_primitive_gate_count": len(inverse_program),
            "diagnostic_enabled": include_diagnostics,
            "diagnostic_primitive_gate_count": len(diagnostic_program) if diagnostic_program is not None else None,
            "conservative_primitive_gate_upper_bound": gate_upper,
            "diagnostic_conservative_primitive_gate_upper_bound": diagnostic_gate_upper,
            "query_span_count": len(c4_spans),
            "query_load_occurrences": c4_loads,
            "query_unload_occurrences": c4_unloads,
            "resource_attribution": local_resource_ledger,
            "primitive_resources_measured": True,
        },
        "primitive_program": c4_program,
        "inverse_primitive_program": inverse_program,
        "query_spans": c4_spans,
        "diagnostic_circuit": diagnostic,
        "diagnostic_primitive_program": diagnostic_program,
        "diagnostic_indices": diagnostic_indices,
    }


def _put_register_value(basis: int, positions: list[int], value: int) -> int:
    if value < 0 or value >= (1 << len(positions)):
        raise ValueError("expected register value does not fit its declared width")
    for bit, position in enumerate(positions):
        basis |= ((value >> bit) & 1) << position
    return basis


def _register_value(basis: int, positions: list[int]) -> int:
    return sum(((basis >> position) & 1) << bit for bit, position in enumerate(positions))


def _decode_signed(encoded: int, width: int) -> int:
    return encoded - (1 << width) if encoded & (1 << (width - 1)) else encoded


def _query_resource_attribution(
    c3_bundle: dict[str, Any], c3_metrics: dict[str, Any],
) -> dict[str, Any]:
    """Aggregate only actual validated C3 query events and compiled spans."""
    aggregate: dict[str, dict[str, Any]] = {}
    totals: dict[str, dict[str, int]] = {}
    for direction, events, metrics_key in (
        ("compute", c3_bundle["query_events"], "forward"),
        ("uncompute", c3_metrics["inverse"]["query_events"], "inverse"),
    ):
        metrics = c3_metrics[metrics_key]
        spans = metrics["query_spans"]
        if len(events) != len(spans) or len(events) != metrics["query_count"]:
            raise ValueError(f"actual C3 {direction} event/span/query counts differ")
        direction_totals = {"query_calls": 0, "loads": 0, "unloads": 0}
        for event, span in zip(events, spans):
            physical_role = (
                "loads" if event.get("kind") == "load"
                else "unloads" if event.get("kind") == "unload"
                else None
            )
            # Inverse spans retain the forward-definition role while the
            # inverse event separately records its physical load/unload kind.
            definition_kind = event.get("definition_role", event.get("kind"))
            span_role = (
                "loads" if definition_kind == "load"
                else "unloads" if definition_kind == "unload"
                else None
            )
            if physical_role is None or span_role is None or span[3] != span_role:
                raise ValueError(f"actual C3 {direction} query role differs from compiled span")
            consumers = event.get("endpoint_consumers")
            if type(consumers) is not list or not consumers:
                raise ValueError(f"actual C3 {direction} query has no registered endpoint consumers")
            orientations = sorted({item.get("orientation") for item in consumers})
            scales = sorted({item.get("scale") for item in consumers})
            if not orientations or any(item not in ("H", "V") for item in orientations):
                raise ValueError("actual C3 query endpoint orientation metadata is invalid")
            if not scales or any(type(item) is not int for item in scales):
                raise ValueError("actual C3 query endpoint scale metadata is invalid")
            group = "shared" if len(orientations) > 1 else orientations[0]
            key = f"{direction}|{group}|scales={','.join(map(str, scales))}|{event['consumer_class']}"
            row = aggregate.setdefault(key, {
                "direction": direction,
                "orientation_attribution": group,
                "scales": scales,
                "consumer_class": event["consumer_class"],
                "query_calls": 0,
                "loads": 0,
                "unloads": 0,
                "compiled_primitive_occurrences": 0,
            })
            start, end = span[0], span[1]
            if type(start) is not int or type(end) is not int or not 0 <= start <= end:
                raise ValueError("actual C3 query span offsets are malformed")
            row["query_calls"] += 1
            row[physical_role] += 1
            row["compiled_primitive_occurrences"] += end - start
            direction_totals["query_calls"] += 1
            direction_totals[physical_role] += 1
        if (direction_totals["query_calls"] != metrics["query_count"]
                or direction_totals["loads"] != metrics["query_loads"]
                or direction_totals["unloads"] != metrics["query_unloads"]):
            raise ValueError(f"actual C3 {direction} resource aggregation lost query occurrences")
        totals[direction] = direction_totals | {
            "primitive_gate_count": metrics["primitive_gate_count"],
            "primitive_depth": metrics["primitive_depth"],
        }
    return {"by_orientation_scale_direction": [aggregate[key] for key in sorted(aggregate)], "totals": totals}


def execute_diagnostic_point(
    bundle: Any,
    row: Any,
    column: Any,
    *,
    include_query_trace: Any = False,
) -> dict[str, Any]:
    """Execute native C3/C4 diagnostic blocks and return observed stage values.

    This evidence view deliberately retains endpoint/response/magnitude and
    predicate outputs. The production ``build_local_max_circuit`` remains a
    clean XOR block and uncomputes all of these values.
    """
    if type(bundle) is not dict or bundle.get("diagnostic_circuit") is None:
        raise ValueError("bundle must be built with include_diagnostics=True")
    r = _strict_int(row, "row")
    c = _strict_int(column, "column")
    if type(include_query_trace) is not bool:
        raise TypeError("include_query_trace must be a strict bool")
    indices = bundle["diagnostic_indices"]
    address_basis = _put_register_value(0, indices["base_row"], r)
    address_basis = _put_register_value(address_basis, indices["base_column"], c)
    state = c2.execute_sparse_state(
        bundle["diagnostic_primitive_program"],
        {address_basis: 1},
        bundle["diagnostic_circuit"].num_qubits,
    )
    if len(state) != 1 or next(iter(state.values())) != 1 + 0j:
        raise ValueError("actual diagnostic circuit did not produce one exact basis output")
    final = next(iter(state))
    if (_register_value(final, indices["base_row"]) != r
            or _register_value(final, indices["base_column"]) != c):
        raise ValueError("C4 diagnostic execution changed the input address")

    c3_indices = bundle["c3_bundle"]["register_indices"]
    direct, endpoint_sums, response_arithmetic = c3._direct_c3_samples(
        bundle["image"], bundle["bit_depth"], bundle["j_max"], r, c,
    )
    response_widths = {
        item["response_id"]: item["signed_response_width"]
        for item in bundle["layout"]["response_layout"]
    }
    observed_responses: dict[str, dict[str, int]] = {}
    expected_basis = address_basis
    for name, positions in c3_indices["endpoint_sums"].items():
        observed_sum = _register_value(final, positions)
        expected_basis = _put_register_value(expected_basis, positions, endpoint_sums[name])
        if observed_sum != endpoint_sums[name]:
            raise ValueError(f"actual C3 endpoint sum differs for {name}")
    for name, positions in indices["signed_responses"].items():
        encoded = _register_value(final, positions)
        signed = _decode_signed(encoded, response_widths[name])
        expected_encoded = response_arithmetic[name]["signed_encoded"]
        expected_basis = _put_register_value(expected_basis, positions, expected_encoded)
        if encoded != expected_encoded or signed != response_arithmetic[name]["signed_mathematical"]:
            raise ValueError(f"actual C3 signed response differs for {name}")
        observed_responses[name] = {
            "signed_encoded": encoded,
            "signed_value": signed,
            "signed_width": response_widths[name],
        }

    observed_magnitudes: dict[str, int] = {}
    for name, positions in indices["magnitudes"].items():
        observed = _register_value(final, positions)
        signed = observed_responses[name]["signed_value"]
        expected = abs(signed)
        if observed != expected:
            raise ValueError(f"actual C4 magnitude block differs for {name}")
        expected_basis = _put_register_value(expected_basis, positions, expected)
        observed_magnitudes[name] = observed

    decisions: dict[str, dict[str, Any]] = {}
    for j in range(1, bundle["j_max"] + 1):
        tau = bundle["thresholds"][j]
        for orientation in ("H", "V"):
            center_id = f"{orientation}_CENTER_J{j}"
            negative_id = f"{orientation}_NEGATIVE_J{j}"
            positive_id = f"{orientation}_POSITIVE_J{j}"
            center = observed_magnitudes[center_id]
            negative = observed_magnitudes[negative_id]
            positive = observed_magnitudes[positive_id]
            expected_flags = {
                "threshold": int(center >= tau),
                "ge": int(center >= negative),
                "gt": int(center > positive),
            }
            flag_key = f"{orientation}_J{j}"
            observed_flags: dict[str, int] = {}
            for name, positions in indices["comparisons"][flag_key].items():
                flag = _register_value(final, positions)
                if flag != expected_flags[name]:
                    raise ValueError(f"actual C4 {name} comparison differs for {flag_key}")
                expected_basis = _put_register_value(expected_basis, positions, expected_flags[name])
                observed_flags[name] = flag
            decisions[flag_key] = {
                "scale": j,
                "orientation": orientation,
                "threshold": tau,
                "center_magnitude": center,
                "negative_magnitude": negative,
                "positive_magnitude": positive,
                "observed_comparisons": observed_flags,
                "local_maximum": int(all(observed_flags[name] for name in ("threshold", "ge", "gt"))),
            }

    retained = set(indices["base_row"] + indices["base_column"])
    for role in ("endpoint_sums", "signed_responses"):
        for positions in c3_indices[role].values():
            retained.update(positions)
    for role in ("magnitudes",):
        for positions in indices[role].values():
            retained.update(positions)
    for values in indices["comparisons"].values():
        for positions in values.values():
            retained.update(positions)
    workspace_positions = [i for i in range(bundle["diagnostic_circuit"].num_qubits) if i not in retained]
    if workspace_positions != indices["workspace"]:
        raise ValueError("C4 diagnostic workspace register indices differ from the full register complement")
    dirty = [position for position in workspace_positions if ((final >> position) & 1)]
    if dirty:
        raise ValueError(f"C4 diagnostic scratch is dirty at qubits {dirty[:8]}")
    if final != expected_basis:
        raise ValueError("complete diagnostic register output differs from independently enumerated expectation")
    direct_rows: list[dict[str, Any]] = []
    seen_samples: set[tuple[str, int]] = set()
    for occurrence in bundle["c3_bundle"]["schedule"]["occurrences"]:
        key = (occurrence["endpoint_id"], occurrence["sample_index"])
        sample = direct.get(key)
        if sample is None or key in seen_samples:
            raise ValueError("ordered diagnostic support differs from the admitted C3 schedule")
        seen_samples.add(key)
        for field in ("orientation", "probe", "scale", "half", "sample_index"):
            if occurrence[field] != sample[field]:
                raise ValueError("ordered diagnostic support identity differs from C3 schedule")
        direct_rows.append({
            "occurrence_id": occurrence["occurrence_id"],
            "endpoint_id": occurrence["endpoint_id"],
            "orientation": sample["orientation"],
            "probe": sample["probe"],
            "scale": sample["scale"],
            "half": sample["half"],
            "sample_index": sample["sample_index"],
            "support_offset": sample["support_offset"],
            "raw_displacement": sample["raw_displacement"],
            "raw_coordinate": sample["raw_coordinate"],
            "reflected_coordinate": sample["reflected_coordinate"],
            "value": sample["value"],
            "valid_base": sample["valid_base"],
        })
    if seen_samples != set(direct):
        raise ValueError("C3 schedule omitted or added independently enumerated support samples")
    query_trace = None
    if include_query_trace:
        traced_c3_basis, query_trace = c3._query_trace_for_basis(
            bundle["c3_bundle"], bundle["c3_metrics"], "forward", address_basis,
        )
        for role in ("endpoint_sums", "signed_responses"):
            for name, positions in c3_indices[role].items():
                if _register_value(traced_c3_basis, positions) != _register_value(final, positions):
                    raise ValueError("actual C3 query-traced output differs from diagnostic execution")
    return {
        "base": [r, c],
        "valid_base": 0 <= r < bundle["height"] and 0 <= c < bundle["width"],
        "observed_signed_responses": observed_responses,
        "observed_magnitudes": observed_magnitudes,
        "decisions": decisions,
        "ordered_support_samples": direct_rows,
        "expected_basis": expected_basis,
        "observed_basis": final,
        "complete_register_output_equal": final == expected_basis,
        "workspace_qubits_zero": len(workspace_positions),
        "workspace_dirty_qubits": dirty,
        "c3_forward_query_trace": query_trace,
    }


def _basis_for_input(bundle: dict[str, Any], row: int, column: int, target: int) -> int:
    indices = bundle["register_indices"]
    basis = _put_register_value(0, indices["base_row"], row)
    basis = _put_register_value(basis, indices["base_column"], column)
    return _put_register_value(basis, indices["local_maxima"], target)


def _one_basis(program: list[tuple[int, int, int]], basis: int, num_qubits: int) -> int:
    state = c2.execute_sparse_state(program, {basis: 1}, num_qubits)
    if len(state) != 1:
        raise ValueError("admitted C4 permutation did not preserve a basis state")
    final, amplitude = next(iter(state.items()))
    if amplitude != 1 + 0j:
        raise ValueError("admitted C4 permutation introduced an unsupported phase")
    return final


def _register_layout(circuit: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": register.name,
            "size": len(register),
            "indices": [circuit.find_bit(qubit).index for qubit in register],
        }
        for register in circuit.qregs
    ]


def _reference_config(
    image: list[list[int]], bit_depth: int, j_max: int, numerator: int, denominator: int,
    *, weight_family: str = "UNIFORM", coverage: tuple[int, int] = (1, 1),
    sign_policy: str = "OFF", fine_floor: str = "OFF",
) -> dict[str, Any]:
    return b2.exact_maxima_chain(
        image, bit_depth, j_max, numerator, denominator, weight_family,
        coverage[0], coverage[1], sign_policy, fine_floor,
    )


def _execute_case_record(
    *, case_id: str, image: list[list[int]], bit_depth: int, j_max: int,
    lambda_rational: tuple[int, int], policy: str, addresses: list[list[int]],
    scope: str, selected_trace_addresses: set[tuple[int, int]] | None = None,
    reference_config: dict[str, Any] | None = None,
    registered_points: dict[tuple[int, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build and execute one exact C4 case; no expected output is table-driven."""
    if not addresses:
        raise ValueError(f"C4 case {case_id} has no declared encoded addresses")
    selected_trace_addresses = selected_trace_addresses or set()
    registered_points = registered_points or {}
    p, q = lambda_rational
    bundle = build_local_max_circuit(
        image, bit_depth, j_max, (p, q), policy, include_diagnostics=True,
    )
    if bundle["resources"]["num_qubits"] > 1024:
        raise ValueError("C4 complete allocated register set exceeds the unchanged 1024-qubit cap")
    expected_cfg = reference_config or {}
    reference = _reference_config(
        image, bit_depth, j_max, p, q,
        weight_family=expected_cfg.get("weight_family", "UNIFORM"),
        coverage=expected_cfg.get("coverage", (1, 1)),
        sign_policy=expected_cfg.get("sign_policy", "OFF"),
        fine_floor=expected_cfg.get("fine_floor", "OFF"),
    )
    if type(bundle["diagnostic_indices"].get("workspace")) is not list:
        raise ValueError("C4 diagnostic register layout does not enumerate its complete workspace")
    indices = bundle["register_indices"]
    output_width = 2 * j_max
    output_mask = (1 << output_width) - 1
    point_records: list[dict[str, Any]] = []
    for point_index, point in enumerate(addresses):
        if type(point) not in (list, tuple) or len(point) != 2:
            raise TypeError("C4 case addresses must be two-item coordinate sequences")
        row = _strict_int(point[0], "row")
        column = _strict_int(point[1], "column")
        valid = 0 <= row < bundle["height"] and 0 <= column < bundle["width"]
        trace_selected = (row, column) in selected_trace_addresses
        diagnostic = execute_diagnostic_point(
            bundle, row, column, include_query_trace=trace_selected,
        )
        direct, _, direct_responses = c3._direct_c3_samples(
            image, bit_depth, j_max, row, column,
        )
        expected_signed = {
            key: value["signed_mathematical"]
            for key, value in direct_responses.items()
        }
        expected_magnitudes: dict[str, int] = {}
        expected_decisions: dict[str, dict[str, Any]] = {}
        expected_maxima: list[int] = []
        for j in range(1, j_max + 1):
            for orientation in ("H", "V"):
                center_id = f"{orientation}_CENTER_J{j}"
                negative_id = f"{orientation}_NEGATIVE_J{j}"
                positive_id = f"{orientation}_POSITIVE_J{j}"
                if valid:
                    node = reference["per_scale"][j][orientation]
                    center = reference["responses"][j][orientation]["magnitude"][row][column]
                    negative = node["negative_neighbour_magnitude"][row][column]
                    positive = node["positive_neighbour_magnitude"][row][column]
                    threshold_pass = node["threshold_pass"][row][column]
                    maximum = node["local_maximum"][row][column]
                else:
                    center = negative = positive = threshold_pass = maximum = 0
                expected_magnitudes[center_id] = center
                expected_magnitudes[negative_id] = negative
                expected_magnitudes[positive_id] = positive
                expected_flags = {
                    "threshold": threshold_pass,
                    "ge": int(center >= negative),
                    "gt": int(center > positive),
                }
                if bool(valid) and maximum != int(all(expected_flags.values())):
                    raise ValueError("independent B2 reference comparisons do not reproduce its maximum bit")
                actual_decision = diagnostic["decisions"][f"{orientation}_J{j}"]
                if actual_decision["observed_comparisons"] != expected_flags:
                    raise ValueError(f"actual native C4 comparison flags differ from B2 for {case_id} at {(row, column)}")
                if actual_decision["local_maximum"] != maximum:
                    raise ValueError(f"actual native C4 maximum differs from B2 for {case_id} at {(row, column)}")
                expected_decisions[f"{orientation}_J{j}"] = {
                    "threshold": actual_decision["threshold"],
                    "center_magnitude": center,
                    "negative_magnitude": negative,
                    "positive_magnitude": positive,
                    "comparisons": expected_flags,
                    "local_maximum": maximum,
                }
                expected_maxima.append(maximum)
        if diagnostic["observed_signed_responses"] != {
            key: value | {"signed_width": diagnostic["observed_signed_responses"][key]["signed_width"]}
            for key, value in {
                key: {
                    "signed_encoded": direct_responses[key]["signed_encoded"],
                    "signed_value": direct_responses[key]["signed_mathematical"],
                }
                for key in diagnostic["observed_signed_responses"]
            }.items()
        }:
            raise ValueError(f"actual C3 signed values differ from independent direct arithmetic for {case_id}")
        if diagnostic["observed_magnitudes"] != expected_magnitudes:
            raise ValueError(f"actual native C4 magnitudes differ from independent B2 for {case_id} at {(row, column)}")
        if [diagnostic["decisions"][f"{o}_J{j}"]["local_maximum"]
                for j in range(1, j_max + 1) for o in ("H", "V")] != expected_maxima:
            raise ValueError("C4 diagnostic maxima are not in canonical H/V and scale order")

        target = (point_index * 7 + row * 3 + column * 5 + j_max) & output_mask
        initial = _basis_for_input(bundle, row, column, target)
        final = _one_basis(bundle["primitive_program"], initial, bundle["circuit"].num_qubits)
        observed_bits = _register_value(final, indices["local_maxima"])
        expected_bits = sum(bit << position for position, bit in enumerate(expected_maxima))
        if observed_bits != (target ^ expected_bits):
            raise ValueError(f"clean C4 XOR output differs from B2 for {case_id} at {(row, column)}")
        observed_maxima_bits = observed_bits ^ target
        if observed_maxima_bits != expected_bits:
            raise ValueError(f"decoded C4 maxima predicate differs from B2 for {case_id} at {(row, column)}")
        if (_register_value(final, indices["base_row"]) != row
                or _register_value(final, indices["base_column"]) != column):
            raise ValueError("clean C4 circuit did not preserve its input address")
        if any((final >> position) & 1 for position in indices["workspace"]):
            raise ValueError("clean C4 circuit left non-output workspace dirty")
        restored = _one_basis(bundle["inverse_primitive_program"], final, bundle["circuit"].num_qubits)
        if restored != initial:
            raise ValueError("actual C4 forward then inverse did not restore the complete input register")
        point_record: dict[str, Any] = {
            "base": [row, column],
            "valid_base": valid,
            "expected_signed_responses": expected_signed,
            "observed_signed_responses": {
                key: value["signed_value"] for key, value in diagnostic["observed_signed_responses"].items()
            },
            "expected_magnitudes": expected_magnitudes,
            "observed_magnitudes": diagnostic["observed_magnitudes"],
            "expected_decisions": expected_decisions,
            "observed_decisions": diagnostic["decisions"],
            "expected_maxima_bits": expected_bits,
            "observed_maxima_bits": observed_maxima_bits,
            "observed_xor_output_bits": observed_bits,
            "xor_target_before": target,
            "xor_target_after": observed_bits,
            "address_preserved": True,
            "workspace_zero": True,
            "forward_then_inverse_restored": True,
            "complete_diagnostic_register_output_equal": diagnostic["complete_register_output_equal"],
            "diagnostic_workspace_qubits_zero": diagnostic["workspace_qubits_zero"],
        }
        registered = registered_points.get((row, column))
        if registered is not None:
            registered_maxima = {
                f"{orientation}_J{j}": registered["scales"][str(j)][orientation]["maximum"]
                for j in range(1, j_max + 1) for orientation in ("H", "V")
            }
            if registered_maxima != {key: value["local_maximum"] for key, value in expected_decisions.items()}:
                raise ValueError("C4/B2 local maxima differ from the registered A2 fixture point")
            point_record["registered_a2_expected_maxima"] = registered_maxima
            point_record["registered_a2_point_id"] = registered.get("point_id")
        if trace_selected:
            if type(diagnostic["c3_forward_query_trace"]) is not list:
                raise ValueError("selected executed point is missing its actual C3 query trace")
            point_record["ordered_support_samples"] = diagnostic["ordered_support_samples"]
            point_record["c3_forward_query_trace"] = diagnostic["c3_forward_query_trace"]
            point_record["actual_support_query_trace_equal"] = True
        point_records.append(point_record)

    selected_address = tuple(addresses[0])
    selected_row, selected_column = selected_address
    selected_target = (7 + selected_row * 3 + selected_column * 5 + j_max) & output_mask
    selected_initial = _basis_for_input(bundle, selected_row, selected_column, selected_target)
    inverse_first = _one_basis(
        bundle["inverse_primitive_program"], selected_initial, bundle["circuit"].num_qubits,
    )
    inverse_then_forward = _one_basis(
        bundle["primitive_program"], inverse_first, bundle["circuit"].num_qubits,
    )
    if inverse_then_forward != selected_initial:
        raise ValueError("actual C4 inverse then forward did not restore the complete input register")

    forward_depth = c3._primitive_program_resources(
        bundle["primitive_program"], bundle["circuit"].num_qubits,
    )
    inverse_depth = c3._primitive_program_resources(
        bundle["inverse_primitive_program"], bundle["circuit"].num_qubits,
    )
    resources = dict(bundle["resources"])
    resources.update({
        "primitive_depth": forward_depth["primitive_depth"],
        "inverse_primitive_depth": inverse_depth["primitive_depth"],
        "primitive_gate_count_measured": len(bundle["primitive_program"]),
        "inverse_primitive_gate_count_measured": len(bundle["inverse_primitive_program"]),
    })
    return {
        "case_id": case_id,
        "scope": scope,
        "image": image,
        "bit_depth": bit_depth,
        "j_max": j_max,
        "lambda_rational": [p, q],
        "thresholds": {str(j): bundle["thresholds"][j] for j in range(1, j_max + 1)},
        "policy": policy,
        "reference_configuration": {
            "weight_family": expected_cfg.get("weight_family", "UNIFORM"),
            "coverage": list(expected_cfg.get("coverage", (1, 1))),
            "sign_policy": expected_cfg.get("sign_policy", "OFF"),
            "fine_floor": expected_cfg.get("fine_floor", "OFF"),
        },
        "address_count": len(point_records),
        "register_layout": bundle["circuit_register_layout"],
        "register_indices": bundle["register_indices"],
        "diagnostic_register_layout": _register_layout(bundle["diagnostic_circuit"]),
        "diagnostic_register_indices": bundle["diagnostic_indices"],
        "resources": resources,
        "actual_c3_query_resource_attribution": bundle["resources"]["resource_attribution"]["shared"]["c3_actual_query_attribution"],
        "inverse_orders": {
            "forward_then_inverse_on_all_addresses": True,
            "inverse_then_forward_selected_address": list(selected_address),
            "inverse_then_forward_restored": True,
        },
        "points": point_records,
    }


def _dense_fragment_proofs() -> dict[str, Any]:
    """Run genuinely bounded Statevector, Operator, and fixed transpilation proofs."""
    import numpy as np
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Operator, Statevector

    limits = _validated_budget(None)
    c2_limits = _c2_budget(limits)
    magnitude = build_magnitude_circuit(3, 2, bit_depth=1, scale=1, budget=limits)
    magnitude_qubits = magnitude.num_qubits
    amplitude_count = 1 << magnitude_qubits
    if magnitude_qubits > MAX_TRANSPILATION_QUBITS or amplitude_count > MAX_STATEVECTOR_AMPLITUDES:
        raise ValueError("full physical magnitude Statevector proof exceeds its explicit pre-allocation cap")
    physical = prove_physical_magnitude(1, 1, 3, 2)
    magnitude_cases = 0
    for signed in range(-physical["maximum_reachable_magnitude"], physical["maximum_reachable_magnitude"] + 1):
        for target in range(1 << 2):
            initial = (signed & 0b111) | (target << 3)
            state = Statevector.from_int(initial, dims=(2,) * magnitude_qubits).evolve(magnitude)
            nonzero = np.flatnonzero(np.abs(state.data) > 1e-12)
            expected = initial ^ (abs(signed) << 3)
            if len(nonzero) != 1 or int(nonzero[0]) != expected:
                raise ValueError("full physical magnitude Statevector proof disagrees with exact XOR arithmetic")
            if abs(state.data[expected] - 1) > 1e-12:
                raise ValueError("full physical magnitude Statevector proof introduced phase or amplitude error")
            inverse_state = Statevector.from_int(expected, dims=(2,) * magnitude_qubits).evolve(magnitude.inverse())
            inverse_first = Statevector.from_int(initial, dims=(2,) * magnitude_qubits).evolve(magnitude.inverse())
            inverse_then_forward = inverse_first.evolve(magnitude)
            if (np.flatnonzero(np.abs(inverse_state.data) > 1e-12).tolist() != [initial]
                    or np.flatnonzero(np.abs(inverse_then_forward.data) > 1e-12).tolist() != [initial]):
                raise ValueError("full physical magnitude Statevector inverse orders failed")
            if (abs(inverse_state.data[initial] - 1) > 1e-12
                    or abs(inverse_then_forward.data[initial] - 1) > 1e-12):
                raise ValueError("full physical magnitude inverse orders introduced phase or amplitude error")
            magnitude_cases += 1

    comparator = build_unsigned_comparator_circuit(2, "GE", limits)
    conjunction_wrapper = build_local_max_circuit(
        [[0, 1], [1, 0]], 1, 1, (1, 2), "RECOMPUTE", limits,
    )
    wrapper_circuit = conjunction_wrapper["circuit"]
    local_output_positions = conjunction_wrapper["register_indices"]["local_maxima"]
    target_instructions = [
        index for index, item in enumerate(wrapper_circuit.data)
        if item.operation.name == "ccx"
        and any(wrapper_circuit.find_bit(qubit).index in local_output_positions for qubit in item.qubits)
    ]
    if len(target_instructions) != len(local_output_positions):
        raise ValueError("clean C4 wrapper is missing a unique native CCX toggle for each maxima output")
    selected_index = target_instructions[0]
    selected = wrapper_circuit.data[selected_index - 1:selected_index + 2]
    if len(selected) != 3 or any(item.operation.name != "ccx" for item in selected):
        raise ValueError("C4 local-maximum output is not the admitted three-CCX compute/toggle/uncompute sequence")
    logical_qubits: list[Any] = []
    for instruction in selected:
        for qubit in instruction.qubits:
            if qubit not in logical_qubits:
                logical_qubits.append(qubit)
    fragment = QuantumCircuit(len(logical_qubits), name="C4_LOCAL_MAXIMUM_CCX_FRAGMENT")
    logical_index = {qubit: position for position, qubit in enumerate(logical_qubits)}
    for instruction in selected:
        fragment.append(instruction.operation, [logical_index[q] for q in instruction.qubits])
    first, middle, last = selected
    threshold_index = logical_index[first.qubits[0]]
    ge_index = logical_index[first.qubits[1]]
    workspace_index = logical_index[first.qubits[2]]
    gt_index = logical_index[middle.qubits[1]]
    output_index = logical_index[middle.qubits[2]]
    if last.qubits != first.qubits:
        raise ValueError("C4 output conjunction does not uncompute its actual workspace control")

    dense_operator_results: dict[str, Any] = {}
    for label, circuit in (("unsigned_GE_width2", comparator), ("local_maximum_CCX_fragment", fragment)):
        qubits = circuit.num_qubits
        dimension = 1 << qubits
        matrix_cells = dimension * dimension
        paired_cells = 4 * matrix_cells
        if (qubits > MAX_DENSE_QUBITS
                or paired_cells > MAX_DENSE_MATRIX_CELLS
                or paired_cells > MAX_TRANSPILATION_WORK):
            raise ValueError(f"{label} dense Operator proof exceeds its explicit pre-allocation cap")
        compiled = c2.compile_permutation_program(circuit, c2_limits)
        expected_matrix = np.zeros((dimension, dimension), dtype=np.complex128)
        for initial in range(dimension):
            final = _one_basis(compiled, initial, qubits)
            expected_matrix[final, initial] = 1
        actual_matrix = Operator(circuit).data
        error = float(np.max(np.abs(actual_matrix - expected_matrix)))
        inverse_matrix = Operator(circuit.inverse()).data
        inverse_error = float(np.max(np.abs(inverse_matrix - actual_matrix.conj().T)))
        composition_error = float(np.max(np.abs(actual_matrix @ inverse_matrix - np.eye(dimension))))
        if error > 1e-12:
            raise ValueError(f"{label} dense Operator differs from actual compiled reversible permutation")
        if inverse_error > 1e-12 or composition_error > 1e-12:
            raise ValueError(f"{label} dense actual inverse Operator proof failed")
        if label == "unsigned_GE_width2":
            for left in range(4):
                for right in range(4):
                    for target in (0, 1):
                        initial = left | (right << 2) | (target << 4)
                        final = _one_basis(compiled, initial, qubits)
                        expected = target ^ int(left >= right)
                        if ((final >> 4) & 1) != expected or final >> 5:
                            raise ValueError("dense comparator target-XOR/cleanup control failed")
        else:
            for initial in range(dimension):
                final = _one_basis(compiled, initial, qubits)
                if ((final >> workspace_index) & 1) != ((initial >> workspace_index) & 1):
                    raise ValueError("actual C4 conjunction fragment does not restore arbitrary workspace")
                if ((initial >> workspace_index) & 1) == 0:
                    predicate = int(bool((initial >> threshold_index) & 1)
                                    and bool((initial >> ge_index) & 1)
                                    and bool((initial >> gt_index) & 1))
                    if ((final >> output_index) & 1) != (((initial >> output_index) & 1) ^ predicate):
                        raise ValueError("actual C4 conjunction fragment has incorrect clean-workspace XOR output")
                    if ((final >> workspace_index) & 1) != 0:
                        raise ValueError("actual C4 conjunction fragment failed to uncompute clean workspace")
        dense_operator_results[label] = {
            "scope": "actual bounded circuit Operator compared to C2-compiled basis permutation",
            "num_qubits": qubits,
            "matrix_cells_per_operator": matrix_cells,
            "paired_matrix_cells_allocated": paired_cells,
            "compiled_primitive_gate_count": len(compiled),
            "maximum_absolute_operator_error": error,
            "actual_inverse_operator_error": inverse_error,
            "forward_inverse_composition_error": composition_error,
            "all_basis_states_checked": dimension,
            "target_xor_and_workspace_checks": True,
        }

    transpilation: dict[str, Any] = {}
    for label, circuit in (
        ("physical_magnitude_b1_j1", magnitude),
        ("unsigned_GE_width2", comparator),
        ("local_maximum_CCX_fragment", fragment),
    ):
        qubits = circuit.num_qubits
        measured = len(c2.compile_permutation_program(circuit, c2_limits))
        work_bound = qubits * max(1, measured)
        if qubits > MAX_TRANSPILATION_QUBITS or work_bound > MAX_TRANSPILATION_WORK:
            raise ValueError(f"{label} transpilation proof exceeds its explicit pre-allocation work cap")
        transpilation[label] = c2.structured_transpiled_resources(
            circuit, basis_gates=("u", "cx"), optimization_level=1, seed_transpiler=0,
        ) | {
            "actual_compiled_input_gate_count": measured,
            "preflight_qubit_times_gate_bound": work_bound,
            "cap_qubits": MAX_TRANSPILATION_QUBITS,
            "cap_qubit_times_gates": MAX_TRANSPILATION_WORK,
        }

    return {
        "physical_narrow_magnitude_statevector": {
            "signed_width": 3,
            "magnitude_width": 2,
            "maximum_reachable_magnitude": physical["maximum_reachable_magnitude"],
            "amplitude_count_per_state": amplitude_count,
            "statevector_amplitude_cap": MAX_STATEVECTOR_AMPLITUDES,
            "signed_values_x_arbitrary_magnitude_targets_checked": magnitude_cases,
            "full_physical_narrow_magnitude_block": True,
            "input_preserved_output_xor_and_scratch_zero": True,
        },
        "operator_proofs": dense_operator_results,
        "operator_caps": {
            "maximum_qubits": MAX_DENSE_QUBITS,
            "maximum_paired_matrix_cells": MAX_DENSE_MATRIX_CELLS,
        },
        "transpilation_proofs": transpilation,
        "transpilation_caps": {
            "maximum_qubits": MAX_TRANSPILATION_QUBITS,
            "maximum_qubit_times_gates": MAX_TRANSPILATION_WORK,
        },
        "hardware_costs": {
            "two_qubit_cost": "UNKNOWN",
            "depth_cost": "UNKNOWN",
            "fidelity_cost": "UNKNOWN",
        },
    }


def _parse_rational_text(value: Any, label: str) -> tuple[int, int]:
    if type(value) is not str:
        raise TypeError(f"{label} must be a reduced rational string")
    if value.count("/") == 0:
        if not value.isdecimal():
            raise ValueError(f"{label} must contain a positive decimal integer or p/q")
        return _validated_rational((int(value), 1))
    if value.count("/") != 1:
        raise ValueError(f"{label} must contain exactly one rational separator")
    left, right = value.split("/")
    if not left.isdecimal() or not right.isdecimal():
        raise ValueError(f"{label} must contain positive decimal integers")
    pair = (int(left), int(right))
    return _validated_rational(pair)


def _registered_a2_fixtures(root: Path) -> list[dict[str, Any]]:
    path = root / "artifacts/a2_predicate_fixtures.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("registered A2 fixture authority is not valid UTF-8 JSON") from exc
    expected_ids = {
        "F8_VERTICAL_STEP", "F8_HORIZONTAL_STEP", "F8_H_TIE", "F8_V_TIE",
        "F16_RECTANGLE_BASE", "F16_RECTANGLE_TRANSLATED",
    }
    fixtures = [fixture for group in payload.get("fixtures", {}).values()
                for fixture in group if fixture.get("fixture_id") in expected_ids]
    if {fixture.get("fixture_id") for fixture in fixtures} != expected_ids:
        raise ValueError("A2 registered C4 fixture set is incomplete or duplicated")
    if len(fixtures) != len(expected_ids):
        raise ValueError("A2 registered C4 fixture identifiers must be unique")
    for fixture in fixtures:
        config = fixture.get("config")
        if type(config) is not dict:
            raise ValueError(f"registered A2 fixture {fixture['fixture_id']} is missing its config")
        p, q = _parse_rational_text(config.get("lambda"), "A2 lambda")
        if (config.get("weight_family") != "UNIFORM"
                or config.get("sign_policy") != "ANCHOR_FINE"
                or config.get("fine_floor") not in ("OFF", "ON_AT_PRIMARY_THRESHOLD")
                or config.get("coverage") not in ("1", "1/2")):
            raise ValueError(f"registered A2 fixture {fixture['fixture_id']} has an unexpected frozen config")
        if config.get("j") not in (1, 2, 3) or config.get("b") != 8:
            raise ValueError(f"registered A2 fixture {fixture['fixture_id']} has unsupported registered dimensions")
        if type(fixture.get("points")) is not list or not fixture["points"]:
            raise ValueError(f"registered A2 fixture {fixture['fixture_id']} has no points")
        for point in fixture["points"]:
            coordinate = point.get("coordinate")
            if type(coordinate) is not list or len(coordinate) != 2:
                raise ValueError("registered A2 point coordinate must be a two-item list")
            _strict_int(coordinate[0], "A2 row")
            _strict_int(coordinate[1], "A2 column")
            for j in range(1, config["j"] + 1):
                scale = point.get("scales", {}).get(str(j))
                if type(scale) is not dict or set(scale) != {"H", "V"}:
                    raise ValueError("registered A2 point is missing an H/V scale result")
                for orientation in ("H", "V"):
                    maximum = scale[orientation].get("maximum")
                    if type(maximum) is not int or maximum not in (0, 1):
                        raise ValueError("registered A2 maxima must be explicit integer bits")
        fixture["_lambda_pair"] = [p, q]
    return sorted(fixtures, key=lambda row: row["fixture_id"])


def _case_declarations(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Declare the full primary corpus plus bounded supplementary controls."""
    primary: list[dict[str, Any]] = []
    for pattern in range(16):
        image = [[(pattern >> (row * 2 + column)) & 1 for column in range(2)]
                 for row in range(2)]
        for j_max in (1, 2):
            for policy in POLICIES:
                primary.append({
                    "case_id": f"BINARY_2X2_P{pattern:02d}_J{j_max}_{policy}",
                    "image": image, "bit_depth": 1, "j_max": j_max,
                    "lambda_rational": (1, 2), "policy": policy,
                    "addresses": [[row, column] for row in range(2) for column in range(2)],
                    "scope": "exhaustive binary 2x2 primary corpus; every encoded address",
                    "trace": {(0, 0)},
                })

    supplementary = [
        {
            "case_id": "SINGLETON_1X1_MAX_J1_RECOMPUTE", "image": [[255]],
            "bit_depth": 8, "j_max": 1, "lambda_rational": (1, 2),
            "policy": "RECOMPUTE", "addresses": [[0, 0]],
            "scope": "singleton axes and maximum sample value",
            "trace": {(0, 0)},
        },
        {
            "case_id": "NONPOWER_2X3_ALL_ENCODED_J2_CACHE", "image": [[0, 64, 127], [128, 192, 255]],
            "bit_depth": 8, "j_max": 2, "lambda_rational": (1, 2),
            "policy": "CACHE_INTENSITIES",
            "addresses": [[row, column] for row in range(2) for column in range(4)],
            "scope": "non-power dimensions, all encoded addresses including padded column 3",
            "trace": {(0, 0), (1, 2), (0, 3)},
        },
        {
            "case_id": "PREDICATE_WITNESS_ZERO_2X3_J1", "image": [[0, 0, 0], [0, 0, 0]],
            "bit_depth": 1, "j_max": 1, "lambda_rational": (1, 2),
            "policy": "RECOMPUTE",
            "addresses": [[row, column] for row in range(2) for column in range(3)],
            "scope": "executed threshold-below and two-sided plateau equality witnesses",
            "trace": {(0, 0)},
        },
        {
            "case_id": "PREDICATE_WITNESS_SIGNED_2X3_J1", "image": [[0, 0, 0], [0, 0, 1]],
            "bit_depth": 1, "j_max": 1, "lambda_rational": (1, 2),
            "policy": "RECOMPUTE",
            "addresses": [[row, column] for row in range(2) for column in range(3)],
            "scope": "executed threshold-equality, positive/negative response and one-sided tie witnesses",
            "trace": {(0, 0), (1, 2)},
        },
        {
            "case_id": "TRANSPOSE_SOURCE_2X3_J2_PARTIAL", "image": [[0, 64, 255], [32, 128, 192]],
            "bit_depth": 8, "j_max": 2, "lambda_rational": (1, 2),
            "policy": "REUSE_PARTIAL_SUMS",
            "addresses": [[row, column] for row in range(2) for column in range(3)],
            "scope": "actual H/V orientation transpose relation source",
            "trace": {(0, 0)},
        },
        {
            "case_id": "TRANSPOSE_IMAGE_3X2_J2_PARTIAL", "image": [[0, 32], [64, 128], [255, 192]],
            "bit_depth": 8, "j_max": 2, "lambda_rational": (1, 2),
            "policy": "REUSE_PARTIAL_SUMS",
            "addresses": [[row, column] for row in range(3) for column in range(2)],
            "scope": "actual H/V orientation transpose relation transposed image",
            "trace": {(0, 0)},
        },
    ]
    control_points = [[0, 0], [0, 4], [1, 2], [2, 4], [3, 5]]
    for case_id, image, policy, description in (
        ("ZERO_3X5", [[0] * 5 for _ in range(3)], "RECOMPUTE", "zero response and threshold below"),
        ("CONSTANT_3X5_37", [[37] * 5 for _ in range(3)], "CACHE_INTENSITIES", "two-sided plateau equality"),
        ("CONSTANT_3X5_MAX", [[255] * 5 for _ in range(3)], "REUSE_PARTIAL_SUMS", "maximum-value two-sided plateau"),
        ("VERTICAL_STEP_3X5", [[0, 0, 255, 255, 255] for _ in range(3)], "RECOMPUTE", "positive/negative signed and threshold controls"),
        ("DIAGONAL_3X5", [[255 if row == column else 0 for column in range(5)] for row in range(3)], "REUSE_PARTIAL_SUMS", "reflected edges and asymmetric neighbour ties"),
    ):
        addresses = control_points
        supplementary.append({
            "case_id": f"{case_id}_J2", "image": image, "bit_depth": 8,
            "j_max": 2, "lambda_rational": (1, 2), "policy": policy,
            "addresses": addresses, "scope": description + "; valid and padded addresses",
            "trace": {(0, 0), (2, 4), (3, 5)},
        })

    registered = _registered_a2_fixtures(root)
    for fixture in registered:
        config = fixture["config"]
        p, q = fixture["_lambda_pair"]
        addresses = [point["coordinate"] for point in fixture["points"]]
        coverage = _parse_rational_text(config["coverage"], "A2 coverage")
        point_map = {tuple(point["coordinate"]): point for point in fixture["points"]}
        supplementary.append({
            "case_id": f"{fixture['fixture_id']}_J{config['j']}_RECOMPUTE",
            "image": fixture["image"], "bit_depth": config["b"], "j_max": config["j"],
            "lambda_rational": (p, q), "policy": "RECOMPUTE", "addresses": addresses,
            "scope": "registered A2 points only; large-image representative execution, not exhaustive",
            "trace": {tuple(addresses[0])},
            "reference_config": {
                "weight_family": config["weight_family"], "coverage": coverage,
                "sign_policy": config["sign_policy"], "fine_floor": config["fine_floor"],
            },
            "registered_points": point_map,
            "fixture_id": fixture["fixture_id"],
            "registered_config": {
                key: config[key] for key in (
                    "j", "lambda", "weight_family", "coverage", "sign_policy", "fine_floor",
                )
            },
        })
    return primary, supplementary


def _sparse_rows(state: dict[int, complex]) -> list[dict[str, Any]]:
    return [
        {"basis": int(basis), "amplitude": [float(amplitude.real), float(amplitude.imag)]}
        for basis, amplitude in sorted(state.items())
    ]


def _coherent_full_wrapper_proof() -> dict[str, Any]:
    """Compare a complex valid/padded superposition through the actual C4 unitary."""
    import cmath

    image = [[0, 255, 64], [255, 32, 0]]
    bundle = build_local_max_circuit(
        image, 8, 1, (1, 2), "RECOMPUTE", include_diagnostics=False,
    )
    indices = bundle["register_indices"]
    terms = (
        ((0, 1), 0b01, complex(1 / (3 ** 0.5), 0.0)),
        ((1, 0), 0b10, complex(0.0, 1 / (3 ** 0.5))),
        ((0, 3), 0b11, complex(-1 / (6 ** 0.5), 1 / (6 ** 0.5))),
    )
    initial: dict[int, complex] = {}
    expected: dict[int, complex] = {}
    b2_reference = b2.exact_maxima_chain(
        image, 8, 1, 1, 2, "UNIFORM", 1, 1, "OFF", "OFF",
    )
    term_rows: list[dict[str, Any]] = []
    effective_flip_count = 0
    workspace_positions = indices["workspace"]
    for (row, column), target, amplitude in terms:
        address_basis = _basis_for_input(bundle, row, column, 0)
        basis = _put_register_value(address_basis, indices["local_maxima"], target)
        initial[basis] = amplitude
        valid = row < len(image) and column < len(image[0])
        if valid:
            predicate = sum(
                b2_reference["per_scale"][1][orientation]["local_maximum"][row][column] << i
                for i, orientation in enumerate(("H", "V"))
            )
        else:
            predicate = 0
        if valid and predicate and target != (target ^ predicate):
            effective_flip_count += 1
        observed_expected_basis = _put_register_value(
            address_basis, indices["local_maxima"], target ^ predicate,
        )
        expected[observed_expected_basis] = amplitude
        term_rows.append({
            "address": [row, column], "valid_address": valid,
            "arbitrary_output_target_before": target,
            "expected_predicate_bits": predicate,
            "expected_output_target_after": target ^ predicate,
            "effective_output_flip": bool(predicate and target != (target ^ predicate)),
            "initial_amplitude": [float(amplitude.real), float(amplitude.imag)],
        })
    if effective_flip_count != 2:
        raise ValueError("C4 coherent proof must exercise two valid nonzero predicates that flip arbitrary targets")
    norm = sum(abs(amplitude) ** 2 for amplitude in initial.values())
    if abs(norm - 1.0) > 1e-12:
        raise ValueError("C4 coherent proof input is not normalized")
    forward = c2.execute_sparse_state(
        bundle["primitive_program"], initial, bundle["circuit"].num_qubits,
    )
    if set(forward) != set(expected) or any(abs(forward[key] - expected[key]) > 1e-12 for key in expected):
        raise ValueError("actual full C4 wrapper coherent output differs from independent B2 superposition mapping")
    if any((basis >> position) & 1 for basis in forward for position in workspace_positions):
        raise ValueError("actual full C4 coherent output left non-output workspace dirty")
    inverse_program = bundle["inverse_primitive_program"]
    forward_inverse = c2.execute_sparse_state(inverse_program, forward, bundle["circuit"].num_qubits)
    inverse_first = c2.execute_sparse_state(inverse_program, initial, bundle["circuit"].num_qubits)
    inverse_then_forward = c2.execute_sparse_state(
        bundle["primitive_program"], inverse_first, bundle["circuit"].num_qubits,
    )
    for restored in (forward_inverse, inverse_then_forward):
        if set(restored) != set(initial) or any(abs(restored[key] - initial[key]) > 1e-12 for key in initial):
            raise ValueError("actual C4 coherent inverse order did not restore the complete complex input state")
    if any(abs(sum(abs(value) ** 2 for value in state.values()) - 1.0) > 1e-12
           for state in (forward, forward_inverse, inverse_first, inverse_then_forward)):
        raise ValueError("C4 coherent proof changed normalized state probability")
    return {
        "scope": "actual sparse full-wrapper complex coherent execution; two valid and one padded invalid encoded address",
        "image": image,
        "policy": "RECOMPUTE",
        "lambda_rational": [1, 2],
        "num_qubits": bundle["circuit"].num_qubits,
        "register_layout": bundle["circuit_register_layout"],
        "terms": term_rows,
        "normalized_complex_initial_state": _sparse_rows(initial),
        "expected_full_output_state": _sparse_rows(expected),
        "observed_full_output_state": _sparse_rows(forward),
        "observed_inverse_after_forward_state": _sparse_rows(forward_inverse),
        "observed_forward_after_inverse_state": _sparse_rows(inverse_then_forward),
        "normalized_complex_full_state_matches_independent_reference": True,
        "invalid_address_outputs_zero_predicate": True,
        "workspace_zero": True,
        "both_inverse_orders_restore_full_state": True,
        "effective_nonzero_predicate_target_flips": effective_flip_count,
        "maximum_amplitude_error": max(abs(forward[key] - expected[key]) for key in expected),
        "hardware_cost": "UNKNOWN",
    }


def _case_predicate_map(case: dict[str, Any]) -> dict[tuple[int, int], dict[str, Any]]:
    return {tuple(point["base"]): point for point in case["points"]}


def _cross_case_checks(cases: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {case["case_id"]: case for case in cases}
    source = by_id["TRANSPOSE_SOURCE_2X3_J2_PARTIAL"]
    transposed = by_id["TRANSPOSE_IMAGE_3X2_J2_PARTIAL"]
    source_points = _case_predicate_map(source)
    transposed_points = _case_predicate_map(transposed)
    transpose_rows: list[dict[str, Any]] = []
    for (row, column), point in sorted(source_points.items()):
        other = transposed_points[(column, row)]
        for j in (1, 2):
            for source_orientation, transposed_orientation in (("H", "V"), ("V", "H")):
                source_value = point["observed_decisions"][f"{source_orientation}_J{j}"]["local_maximum"]
                transposed_value = other["observed_decisions"][f"{transposed_orientation}_J{j}"]["local_maximum"]
                if source_value != transposed_value:
                    raise ValueError("actual C4 maxima violate the exact image-transpose H/V relation")
                transpose_rows.append({
                    "source_address": [row, column], "transposed_address": [column, row],
                    "scale": j, "source_orientation": source_orientation,
                    "transposed_orientation": transposed_orientation,
                    "source_observed_maximum": source_value,
                    "transposed_observed_maximum": transposed_value,
                })

    base = by_id["F16_RECTANGLE_BASE_J3_RECOMPUTE"]
    shifted = by_id["F16_RECTANGLE_TRANSLATED_J3_RECOMPUTE"]
    base_points = _case_predicate_map(base)
    shifted_points = _case_predicate_map(shifted)
    translation_rows: list[dict[str, Any]] = []
    translation = (1, 2)
    for address, point in sorted(base_points.items()):
        shifted_address = (address[0] + translation[0], address[1] + translation[1])
        translated = shifted_points.get(shifted_address)
        if translated is None:
            raise ValueError("registered F16 translation pair is missing a matching shifted point")
        if point["observed_maxima_bits"] != translated["observed_maxima_bits"]:
            raise ValueError("actual C4 outputs differ under the registered F16 interior translation")
        translation_rows.append({
            "base_address": list(address), "translated_address": list(shifted_address),
            "observed_maxima_bits_base": point["observed_maxima_bits"],
            "observed_maxima_bits_translated": translated["observed_maxima_bits"],
            "all_orientation_scale_bits_equal": True,
        })
    if len(translation_rows) != 30:
        raise ValueError("registered F16 translation comparison must cover all 30 declared points")
    return {
        "image_transpose": {
            "scope": "all 6 valid points x 2 scales x both swapped orientations, actual executed outputs",
            "comparison_count": len(transpose_rows), "comparisons": transpose_rows,
            "relation_passed": True,
        },
        "registered_F16_interior_translation": {
            "scope": "all 30 registered points, paired address displacement [1,2]",
            "translation": list(translation), "comparison_count": len(translation_rows),
            "comparisons": translation_rows, "relation_passed": True,
        },
    }


def _predicate_witnesses(cases: list[dict[str, Any]]) -> dict[str, Any]:
    requirements = (
        "threshold_equal", "threshold_below", "positive_signed_response", "negative_signed_response",
        "tie_negative_only", "tie_positive_only", "tie_both_neighbours",
    )
    found: dict[str, dict[str, Any]] = {}
    for case in cases:
        for point in case["points"]:
            if not point["valid_base"]:
                continue
            for decision_id, decision in point["observed_decisions"].items():
                orientation, scale_text = decision_id.split("_J")
                scale = int(scale_text)
                center = decision["center_magnitude"]
                negative = decision["negative_magnitude"]
                positive = decision["positive_magnitude"]
                threshold = decision["threshold"]
                signed = point["observed_signed_responses"][f"{orientation}_CENTER_J{scale}"]
                flags = decision["observed_comparisons"]
                candidates = {
                    "threshold_equal": center == threshold,
                    "threshold_below": center < threshold,
                    "positive_signed_response": signed > 0,
                    "negative_signed_response": signed < 0,
                    "tie_negative_only": center == negative and center > positive,
                    "tie_positive_only": center == positive and center >= negative,
                    "tie_both_neighbours": center == negative == positive,
                }
                for key, matched in candidates.items():
                    if matched and key not in found:
                        found[key] = {
                            "case_id": case["case_id"], "base": point["base"],
                            "orientation": orientation, "scale": scale,
                            "center_magnitude": center, "negative_magnitude": negative,
                            "positive_magnitude": positive, "threshold": threshold,
                            "signed_response": signed,
                            "observed_comparisons": flags,
                            "observed_maximum": decision["local_maximum"],
                        }
    missing = [key for key in requirements if key not in found]
    if missing:
        raise ValueError("executed C4 corpus is missing required actual predicate witnesses: " + ", ".join(missing))
    return {"all_required_witnesses_executed": True, "witnesses": found}


def canonical_payload(root: Path = Path(__file__).resolve().parents[1]) -> dict[str, Any]:
    """Build the complete hash-bound C4 corpus from actual reversible execution."""
    root = _require_c4_repository_root(root)
    accepted_c3, frozen = _accepted_authority(root)
    environment = c3._execution_environment(root)
    runtime = _runtime_tree_binding(root)
    source_hashes = _source_hashes(root)
    primary, supplementary = _case_declarations(root)
    cases: list[dict[str, Any]] = []
    for declaration in primary + supplementary:
        case = _execute_case_record(
            case_id=declaration["case_id"],
            image=declaration["image"], bit_depth=declaration["bit_depth"],
            j_max=declaration["j_max"], lambda_rational=declaration["lambda_rational"],
            policy=declaration["policy"], addresses=declaration["addresses"],
            scope=declaration["scope"], selected_trace_addresses=declaration.get("trace"),
            reference_config=declaration.get("reference_config"),
            registered_points=declaration.get("registered_points"),
        )
        for optional_key in ("fixture_id", "registered_config"):
            if optional_key in declaration:
                case[optional_key] = declaration[optional_key]
        cases.append(case)

    primary_cases = cases[:len(primary)]
    primary_points = sum(case["address_count"] for case in primary_cases)
    primary_decisions = sum(
        case["address_count"] * 2 * case["j_max"] for case in primary_cases
    )
    if (len(primary_cases) != 96 or primary_points != 384 or primary_decisions != 1152):
        raise ValueError("exhaustive 2x2 primary corpus failed exact case/identity/decision counts")

    witness_proof = _predicate_witnesses(cases)
    cross_checks = _cross_case_checks(cases)
    coherent = _coherent_full_wrapper_proof()
    dense = _dense_fragment_proofs()
    if _source_hashes(root) != source_hashes:
        raise ValueError("C4/B2/C3 source, test, frozen or dependency bytes changed during corpus execution")
    runtime_after = _runtime_tree_binding(root)
    if runtime_after != runtime:
        raise ValueError("pinned C4 runtime bytes changed during corpus execution")
    c3_pair = {
        "json_sha256": _sha256_file(root, "artifacts/c3_reversible_reuse.json"),
        "markdown_sha256": _sha256_file(root, "c3_reversible_reuse.md"),
        "status": accepted_c3.get("status"),
        "frozen_A7_context": frozen,
    }
    trace_points = [
        {"case_id": case["case_id"], "base": point["base"],
         "support_sample_count": len(point["ordered_support_samples"]),
         "query_event_count": len(point["c3_forward_query_trace"]),
         "ordered_support_samples": point["ordered_support_samples"],
         "c3_forward_query_trace": point["c3_forward_query_trace"]}
        for case in cases for point in case["points"] if "ordered_support_samples" in point
    ]
    corpus = {
        "primary_scope": "all 16 binary 2x2 images x J=1,2 x all three accepted policies x every one of four encoded addresses; lambda=1/2",
        "primary_case_count": len(primary_cases),
        "primary_point_identity_count": primary_points,
        "primary_orientation_scale_decision_count": primary_decisions,
        "supplementary_case_count": len(cases) - len(primary_cases),
        "case_count": len(cases),
        "point_identity_count": sum(case["address_count"] for case in cases),
        "orientation_scale_decision_count": sum(case["address_count"] * 2 * case["j_max"] for case in cases),
        "selected_actual_trace_point_count": len(trace_points),
        "ordered_raw_reflected_value_support_row_count": sum(row["support_sample_count"] for row in trace_points),
        "actual_C3_query_event_count_in_selected_traces": sum(row["query_event_count"] for row in trace_points),
        "cases": cases,
        "selected_actual_trace_points": trace_points,
    }
    return {
        "schema_version": _SCHEMA_VERSION,
        "study_id": "C4_QUANTUM_EXACT_LOCAL_MAXIMUM_V1",
        "status": "EXECUTED_BOUNDED_CIRCUIT_STUDY_FOR_SOL_REVIEW",
        "scientific_scope": {
            "predicate": "m=(A>=tau_j) AND (A>=A_minus) AND (A>A_plus), for H/V and all scales 1..J",
            "neighbour_semantics": "raw +/- unit normal displacement is applied before edge-inclusive per-sample reflection; centre is not reflected first",
            "threshold": "integer threshold from reduced lambda; corpus validation lambda=1/2, registered A2 cases use exact preregistered rational",
            "tie_rule": "negative-direction equality is admitted; positive-direction equality is rejected",
            "outputs": "out-of-place address-preserving XOR maxima; all non-output workspace is uncomputed; invalid padded bases output zero",
            "limitations": ["finite compiled QROM evidence only", "large A2 cases execute registered points only", "hardware costs UNKNOWN", "no C5-C7 or A7 retuning"],
        },
        "frozen_A7_context": frozen,
        "accepted_C3_artifacts": c3_pair,
        "execution_environment": environment,
        "runtime_tree_binding": runtime,
        "source_hashes": source_hashes,
        "corpus": corpus,
        "predicate_witnesses": witness_proof,
        "cross_case_checks": cross_checks,
        "coherent_full_wrapper_proof": coherent,
        "dense_and_transpilation_proofs": dense,
        "resource_limits": {
            "max_c4_width": MAX_C4_WIDTH,
            "max_qubits": 1024,
            "max_dense_operator_qubits": MAX_DENSE_QUBITS,
            "max_paired_operator_matrix_cells": MAX_DENSE_MATRIX_CELLS,
            "max_statevector_amplitudes": MAX_STATEVECTOR_AMPLITUDES,
            "max_transpilation_qubits": MAX_TRANSPILATION_QUBITS,
            "max_transpilation_qubit_times_gates": MAX_TRANSPILATION_WORK,
            "max_c4_gate_count": MAX_C4_GATE_COUNT,
            "allocation_policy": "all C4/C3 qubit, gate, table, sample, statevector, operator and transpilation bounds are preflighted before the corresponding allocation; measured resources are separately recorded per case",
            "workspace_semantics": "allocated qubits and conservative peak-live bounds are labeled separately; no hardware live range is claimed",
        },
        "hardware_costs": {"two_qubit_cost": "UNKNOWN", "depth_cost": "UNKNOWN", "fidelity_cost": "UNKNOWN"},
    }


def render_markdown(record: dict[str, Any]) -> str:
    corpus = record["corpus"]
    cases = corpus["cases"]
    lines = [
        "# Phase C4: quantum-exact local maximum circuit",
        "",
        "This report accompanies the deterministic JSON execution record. Each case is produced by the actual accepted C3 six-probe circuit followed by reversible magnitude, threshold and comparator blocks. The clean public circuit preserves the encoded address, XORs maxima into the caller's target register, and returns all other work to zero.",
        "",
        "## Frozen authority and scope",
        "",
        "Generation, writing and semantic checking validate the current A5/A7 frozen authority before consulting accepted C3's bound artifact pair. The accepted A7 choice remains J=3, lambda=1/4, COARSE_LINEAR, kappa=1/2, sign OFF and fine floor OFF. C4's exhaustive tiny validation uses the explicit lambda=1/2; registered A2 fixtures use their exact stored parameters and do not retune A7.",
        "",
        "The local maximum is `m=(A>=tau_j) AND (A>=A_minus) AND (A>A_plus)`. Raw unit normal displacement is applied before edge-inclusive per-sample reflection. Negative-neighbour equality passes; positive-neighbour equality fails. Invalid padded bases produce zero output bits and clean work.",
        "",
        "## Executed corpus",
        "",
        f"The primary exhaustive corpus contains {corpus['primary_case_count']} circuits, {corpus['primary_point_identity_count']} encoded point identities and {corpus['primary_orientation_scale_decision_count']} orientation-scale decisions. It spans all 16 binary 2x2 images, J=1 and J=2, every encoded address, and all three accepted reuse policies. The supplementary corpus contains {corpus['supplementary_case_count']} bounded controls. Large A2 image runs are limited to all registered points; they are representative, not exhaustive.",
        "",
        f"Across all cases the record contains {corpus['case_count']} circuits, {corpus['point_identity_count']} executed identities, {corpus['orientation_scale_decision_count']} orientation-scale decisions, and {corpus['selected_actual_trace_point_count']} selected actual support/query traces ({corpus['ordered_raw_reflected_value_support_row_count']} ordered support rows). Complete point-level expected/observed signed responses, magnitudes, comparisons, maxima, register layouts, resource attribution and inverse checks are in JSON.",
        "",
        "| Case | Dimensions | J | Policy | Points | Qubits | Forward gates | Inverse gates | C3 query calls | Workspace allocated / peak upper bound |",
        "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for case in cases:
        resource = case["resources"]
        height, width = len(case["image"]), len(case["image"][0])
        lines.append(
            f"| {case['case_id']} | {height}x{width} | {case['j_max']} | {case['policy']} | "
            f"{case['address_count']} | {resource['num_qubits']} | "
            f"{resource['primitive_gate_count_measured']} | {resource['inverse_primitive_gate_count_measured']} | "
            f"{resource['query_load_occurrences']} + {resource['query_unload_occurrences']} | "
            f"{resource['allocated_workspace_qubits']} / {resource['peak_live_workspace_upper_bound_qubits']} |"
        )
    dense = record["dense_and_transpilation_proofs"]
    coherent = record["coherent_full_wrapper_proof"]
    lines.extend([
        "",
        "## Predicate, coherent and circuit proofs",
        "",
        f"The executed corpus includes all required threshold/equality, positive/negative response and asymmetric-neighbour tie witnesses: {', '.join(sorted(record['predicate_witnesses']['witnesses']))}.",
        f"Actual-output transpose checks cover {record['cross_case_checks']['image_transpose']['comparison_count']} orientation/scale pairs. The registered F16 translation comparison covers all {record['cross_case_checks']['registered_F16_interior_translation']['comparison_count']} points.",
        f"The full {coherent['num_qubits']}-qubit clean wrapper was run on a normalized complex sparse superposition with valid and padded invalid addresses. The exact observed output state matches the independently derived B2 mapping, and both inverse orders restore all amplitudes; no workspace remains dirty.",
        f"The full physical narrow magnitude Statevector checks {dense['physical_narrow_magnitude_statevector']['signed_values_x_arbitrary_magnitude_targets_checked']} signed-value/target pairs. Genuine dense Operator proofs are limited to at most {dense['operator_caps']['maximum_qubits']} qubits and {dense['operator_caps']['maximum_paired_matrix_cells']} paired cells; the extracted local-max CCX fragment proves arbitrary-workspace restoration for every basis input and local predicate behavior on clean workspace. The fixed u/cx optimization-level-1, seed-0 transpilation proofs are bounded and recorded in JSON.",
        "",
        "## Resources, assumptions and limits",
        "",
        "All gate and query figures come from the measured compiled circuits. C3 QROM table storage and actual load/unload calls remain separately accounted. C4 compute and uncompute response, magnitude, comparator and scratch use are charged in the declared upper bounds. Allocated workspace is distinguished from a conservative live-workspace upper bound; it is not a measured hardware live range. Two-qubit cost, depth cost and fidelity remain UNKNOWN. No universal QRAM, speedup, C5-C7 or new A7-selection claim is made.",
        "",
        "The JSON binds exact C4/B2 sources and tests, accepted C3 source/test/dependency and artifact bytes, frozen A5/A7 authority, and the complete pinned `.venv-a3` runtime tree. `--check` reconstructs the entire executed corpus and is read-only. Independent fresh process generations must be byte-identical.",
        "",
        "## Reproduction",
        "",
        "Run from PowerShell at the repository root using the existing pinned interpreter:",
        "",
        "```powershell",
        "$env:PYTHONNOUSERSITE = '1'",
        "Remove-Item Env:PYTHONPATH,Env:PYTHONHOME -ErrorAction SilentlyContinue",
        "$env:OPENBLAS_NUM_THREADS = '1'; $env:OMP_NUM_THREADS = '1'; $env:MKL_NUM_THREADS = '1'; $env:NUMEXPR_NUM_THREADS = '1'",
        "$tempPath = Join-Path (Get-Location) 'tmp/c4_worker_temp'",
        "New-Item -ItemType Directory -Force $tempPath | Out-Null",
        "$env:TEMP = $tempPath; $env:TMP = $tempPath; $env:TMPDIR = $tempPath",
        ".\\.venv-a3\\Scripts\\python.exe -B -m scripts.c4_local_maximum --generate",
        ".\\.venv-a3\\Scripts\\python.exe -B -m scripts.c4_local_maximum --check",
        "```",
        "",
        "<!-- c4-json-sha256:" + hashlib.sha256(_canonical_json(record).encode("utf-8")).hexdigest() + " -->",
        "",
    ])
    return "\n".join(lines)


def _artifact_bytes(record: dict[str, Any]) -> tuple[bytes, bytes]:
    json_bytes = _canonical_json(record).encode("utf-8")
    markdown = render_markdown(record).replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\n"
    markdown_bytes = markdown.encode("utf-8")
    _assert_text_bytes(json_bytes, "generated C4 JSON")
    _assert_text_bytes(markdown_bytes, "generated C4 Markdown")
    return json_bytes, markdown_bytes


def _validate_stored_pair(stored_json: bytes, stored_markdown: bytes, root: Path) -> dict[str, Any]:
    root = _require_c4_repository_root(root)
    _accepted_authority(root)
    _assert_text_bytes(stored_json, "stored C4 JSON")
    markdown_text = _assert_text_bytes(stored_markdown, "stored C4 Markdown")
    try:
        record = json.loads(stored_json.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("stored C4 JSON is invalid UTF-8 JSON") from exc
    if type(record) is not dict or record.get("schema_version") != _SCHEMA_VERSION:
        raise ValueError("stored C4 schema version differs")
    if stored_json != _canonical_json(record).encode("utf-8"):
        raise ValueError("stored C4 JSON is not canonical UTF-8/LF JSON")
    if record.get("source_hashes") != _source_hashes(root):
        raise ValueError("stored C4 exact source/test/dependency hash bindings differ")
    marker = "<!-- c4-json-sha256:" + hashlib.sha256(stored_json).hexdigest() + " -->"
    if marker not in markdown_text:
        raise ValueError("stored C4 Markdown is not bound to the exact stored JSON bytes")
    if record.get("frozen_A7_context") != _accepted_authority(root)[1]:
        raise ValueError("stored C4 frozen A7 context differs from currently validated authority")
    return record


def _safe_output(root: Path, path: str | Path) -> Path:
    root = _require_c4_repository_root(root)
    requested = Path(path)
    suffix = requested.suffix.lower()
    if suffix == ".json":
        canonical = _CANONICAL_JSON_REL
    elif suffix == ".md":
        canonical = _CANONICAL_MARKDOWN_REL
    else:
        raise ValueError("C4 output must use a .json or .md suffix")
    resolved = (root / requested).resolve() if not requested.is_absolute() else requested.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("C4 output must remain inside the repository") from exc
    if relative != canonical and not (relative.parts[:1] == ("tmp",) and relative.name.startswith("c4_")):
        raise ValueError("C4 output must be canonical or under tmp/c4_*")
    return resolved


def generate_canonical(
    root: Path = Path(__file__).resolve().parents[1],
    json_path: str | Path = _CANONICAL_JSON_REL,
    markdown_path: str | Path = _CANONICAL_MARKDOWN_REL,
) -> dict[str, Any]:
    root = _require_c4_repository_root(root)
    json_target = _safe_output(root, json_path)
    markdown_target = _safe_output(root, markdown_path)
    if json_target == markdown_target:
        raise ValueError("C4 JSON and Markdown outputs must be distinct paths")
    record = canonical_payload(root)
    if record["source_hashes"] != _source_hashes(root):
        raise ValueError("C4 source/test/dependency bytes changed before canonical artifacts could be written")
    json_bytes, markdown_bytes = _artifact_bytes(record)
    for target, data in ((json_target, json_bytes), (markdown_target, markdown_bytes)):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {
        "record": record, "json_path": json_target, "markdown_path": markdown_target,
        "json_sha256": hashlib.sha256(json_bytes).hexdigest(),
        "markdown_sha256": hashlib.sha256(markdown_bytes).hexdigest(),
    }


def semantic_check(root: Path = Path(__file__).resolve().parents[1]) -> dict[str, Any]:
    """Read-only authority check plus complete executed semantic regeneration."""
    root = _require_c4_repository_root(root)
    _accepted_authority(root)
    json_target = (root / _CANONICAL_JSON_REL).resolve()
    markdown_target = (root / _CANONICAL_MARKDOWN_REL).resolve()
    before_json_stat = json_target.stat()
    before_markdown_stat = markdown_target.stat()
    stored_json, stored_markdown = json_target.read_bytes(), markdown_target.read_bytes()
    _validate_stored_pair(stored_json, stored_markdown, root)
    expected_json, expected_markdown = _artifact_bytes(canonical_payload(root))
    if stored_json != expected_json:
        raise ValueError("stored C4 JSON differs from freshly regenerated executed semantics")
    if stored_markdown != expected_markdown:
        raise ValueError("stored C4 Markdown differs from freshly rendered canonical semantics")
    after_json_stat = json_target.stat()
    after_markdown_stat = markdown_target.stat()
    if (before_json_stat.st_mtime_ns != after_json_stat.st_mtime_ns
            or before_markdown_stat.st_mtime_ns != after_markdown_stat.st_mtime_ns):
        raise ValueError("read-only C4 semantic check changed a canonical artifact mtime")
    return {
        "status": "PASS_READ_ONLY_FULL_SEMANTIC_REGENERATION",
        "json_sha256": hashlib.sha256(stored_json).hexdigest(),
        "markdown_sha256": hashlib.sha256(stored_markdown).hexdigest(),
        "case_count": len(json.loads(stored_json)["corpus"]["cases"]),
        "primary_point_identity_count": json.loads(stored_json)["corpus"]["primary_point_identity_count"],
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Generate or semantically check the bounded C4 local maximum study.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--generate", action="store_true", help="Generate canonical artifacts (default).")
    modes.add_argument("--check", action="store_true", help="Read-only full semantic regeneration of canonical artifacts.")
    parser.add_argument("--json-output", default=str(_CANONICAL_JSON_REL), help="Canonical or tmp/c4_* JSON output path.")
    parser.add_argument("--markdown-output", default=str(_CANONICAL_MARKDOWN_REL), help="Canonical or tmp/c4_* Markdown output path.")
    args = parser.parse_args(argv)
    try:
        root = _require_c4_repository_root(Path(__file__).resolve().parents[1])
        if args.check:
            json_target = _safe_output(root, args.json_output)
            markdown_target = _safe_output(root, args.markdown_output)
            if (json_target != (root / _CANONICAL_JSON_REL).resolve()
                    or markdown_target != (root / _CANONICAL_MARKDOWN_REL).resolve()):
                raise ValueError("--check always checks the canonical C4 artifact pair")
            result = semantic_check(root)
            print(json.dumps(result, sort_keys=True))
        else:
            result = generate_canonical(root, args.json_output, args.markdown_output)
            print(json.dumps({key: str(result[key]) for key in (
                "json_path", "markdown_path", "json_sha256", "markdown_sha256",
            )}, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"C4 validation failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
