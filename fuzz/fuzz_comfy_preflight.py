"""Atheris fuzzing harness for comfy-preflight workflow graph, register, and preflight parsers.

Exercises:
- ComfyUI API-format workflow JSON parsing (`Graph.from_api_dict`, links, literals, consumers)
- Subject adapter register deserialization (`AdapterRegister.from_dict`)
- Check 1/2/4/5/8 composition (`preflight` aggregator and `check_declared_envelope` non-halt law)
- CLI option parsers (`_parse_dims`, `_parse_consumer`) and MCP transport (`run_preflight`)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    import atheris
except ImportError:  # pragma: no cover - atheris ships native wheels for Linux
    atheris = None  # type: ignore[assignment]

if atheris is not None:  # pragma: no cover
    with atheris.instrument_imports():
        from comfy_preflight.aggregate import preflight
        from comfy_preflight.checks.c1_link_topology import NodeSchema
        from comfy_preflight.checks.c4_saved_is_submitted import check_saved_is_submitted
        from comfy_preflight.checks.c8_envelope import check_declared_envelope
        from comfy_preflight.cli import UsageError, _parse_consumer, _parse_dims
        from comfy_preflight.errors import PreflightHalt, Verdict
        from comfy_preflight.graph import Graph
        from comfy_preflight.mcp_server import run_preflight
        from comfy_preflight.register import AdapterRegister
else:
    from comfy_preflight.aggregate import preflight
    from comfy_preflight.checks.c1_link_topology import NodeSchema
    from comfy_preflight.checks.c4_saved_is_submitted import check_saved_is_submitted
    from comfy_preflight.checks.c8_envelope import check_declared_envelope
    from comfy_preflight.cli import UsageError, _parse_consumer, _parse_dims
    from comfy_preflight.errors import PreflightHalt, Verdict
    from comfy_preflight.graph import Graph
    from comfy_preflight.mcp_server import run_preflight
    from comfy_preflight.register import AdapterRegister

_MAX_INPUT_BYTES = 65_536
_NO_ADAPTER = AdapterRegister(
    declared=False,
    known_cards=frozenset({"house_style_v2.safetensors"}),
)
_DECLARED_ADAPTER = AdapterRegister(
    declared=True,
    card="house_style_v2.safetensors",
    weight=0.75,
)
_SAMPLE_SCHEMA = NodeSchema(
    inputs_by_class={
        "KSampler": frozenset(
            {"model", "positive", "negative", "latent_image", "seed", "steps", "cfg", "denoise"}
        ),
        "VAEDecode": frozenset({"samples", "vae"}),
    }
)


def _exercise_cli_parsers(text: str) -> None:
    snippet = text[:80]
    try:
        w, h = _parse_dims(snippet)
    except UsageError:
        pass
    else:
        if not isinstance(w, int) or not isinstance(h, int):
            raise RuntimeError("parsed dimensions must be integers")

    try:
        nid, inp = _parse_consumer(snippet)
    except UsageError:
        pass
    else:
        if not nid or not inp:
            raise RuntimeError("parsed consumer must have non-empty node and input")


def _exercise_graph(graph: Graph) -> None:
    _ = list(graph.links())
    _ = list(graph.literals())
    for nid in list(graph.node_ids)[:8]:
        _ = graph.consumers_of(nid)

    # Check 8 must NEVER raise PreflightHalt on any parsed graph.
    c8 = check_declared_envelope(graph)
    if c8.verdict not in (Verdict.PASS, Verdict.ADVISORY, Verdict.NOT_APPLICABLE):
        raise RuntimeError(f"check 8 returned unexpected verdict: {c8.verdict}")

    # Reflexive Check 4: every parsed graph equals itself unless a NaN literal exists.
    try:
        check_saved_is_submitted(graph, graph)
    except PreflightHalt as halt:
        codes = {d.code for d in halt.defects}
        if not codes.issubset({"VALUE_CHANGED"}):
            raise RuntimeError(f"unexpected reflexive check 4 defect codes: {codes}") from halt

    for reg, dims, schema in (
        (None, None, None),
        (_NO_ADAPTER, (1072, 1024), _SAMPLE_SCHEMA),
        (_DECLARED_ADAPTER, (1066, 1024), None),
    ):
        try:
            result = preflight(
                graph,
                reg,
                dims,
                saved_graph=graph,
                schema=schema,
                consumer_input=("1", "model"),
            )
            payload = result.to_dict()
        except PreflightHalt as halt:
            if halt.report is None:
                raise RuntimeError("aggregator PreflightHalt must attach report") from halt
            payload = halt.report.to_dict()

        if payload.get("verdict") not in {"pass", "advisory", "not_applicable", "halt"}:
            raise RuntimeError(f"unexpected aggregate verdict: {payload.get('verdict')!r}")


def _exercise_json_payload(payload: Any) -> None:
    try:
        AdapterRegister.from_dict(payload)
    except ValueError:
        pass

    if isinstance(payload, dict) and "graph" in payload:
        try:
            out = run_preflight(
                payload.get("graph"),  # type: ignore[arg-type]
                register=payload.get("register"),
                input_dims=payload.get("input_dims"),
                saved_graph=payload.get("saved_graph"),
                consumer_input=payload.get("consumer_input"),
                schema=payload.get("schema"),
                family=payload.get("family", "qwen"),
            )
        except ValueError:
            pass
        else:
            if out.get("verdict") not in {"pass", "advisory", "not_applicable", "halt"}:
                raise RuntimeError(f"unexpected MCP verdict: {out.get('verdict')!r}")

    try:
        graph = Graph.from_api_dict(payload)
    except PreflightHalt:
        return

    if len(graph) <= 64:
        _exercise_graph(graph)


def TestOneInput(data: bytes) -> None:
    if len(data) > _MAX_INPUT_BYTES:
        return

    text = data.decode("utf-8", errors="ignore")
    _exercise_cli_parsers(text)

    try:
        decoded = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return

    _exercise_json_payload(decoded)


def main() -> int:  # pragma: no cover
    if atheris is None:
        print(
            "atheris is not installed in this environment; run corpus tests via pytest.",
            file=sys.stderr,
        )
        return 2
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
