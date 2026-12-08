"""Deterministic seed corpus and boundary regression tests for the Atheris fuzz target."""

from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

import pytest

from comfy_preflight import cli, mcp_server
from comfy_preflight.checks.c2_register import check_register_scan
from comfy_preflight.checks.c4_saved_is_submitted import check_saved_is_submitted
from comfy_preflight.checks.c8_envelope import check_declared_envelope
from comfy_preflight.envelope import QWEN_CONTROLNET_UNION_DENOISE
from comfy_preflight.errors import PreflightHalt, Verdict
from comfy_preflight.graph import Graph
from comfy_preflight.register import AdapterRegister

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzz.fuzz_comfy_preflight import TestOneInput  # noqa: E402

CORPUS_SEEDS: tuple[bytes, ...] = (
    b"",
    b"{}",
    b"[]",
    b"1072x1024",
    b"1066*1024",
    b"6.model",
    b"\xff\xfe\x00invalid-utf8-\x80\x81",
    b"[" * 1500,
    json.dumps({"nodes": [], "links": []}).encode("utf-8"),
    json.dumps(
        {
            "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_fp8.safetensors"}},
            "2": {
                "class_type": "ControlNetLoader",
                "inputs": {
                    "control_net_name": "Qwen-Image-InstantX-ControlNet-Union.safetensors"
                },
            },
            "3": {
                "class_type": "ControlNetApplyAdvanced",
                "inputs": {"control_net": ["2", 0], "strength": 0.9},
            },
            "6": {
                "class_type": "KSampler",
                "inputs": {"model": ["1", 0], "denoise": 0.92, "steps": 20, "width": 1072},
            },
            "14": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0]}},
        }
    ).encode("utf-8"),
    # Self-link + dangling link + adapter loader at zero weight
    json.dumps(
        {
            "5": {
                "class_type": "LoraLoaderModelOnly",
                "inputs": {
                    "lora_name": "house_style_v2.safetensors",
                    "strength_model": 0.0,
                },
            },
            "14": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["14", 0], "vae": ["999", 0]},
            },
        }
    ).encode("utf-8"),
    # Non-finite JSON extensions (NaN, Infinity, -Infinity) + Unicode superscript digit node IDs
    (
        '{"\\u00b2": {"class_type": "ControlNetLoader", "inputs": '
        '{"control_net_name": "Qwen-Image-InstantX-ControlNet-Union.safetensors"}}, '
        '"2": {"class_type": "ControlNetApplyAdvanced", "inputs": '
        '{"control_net": ["\\u00b2", 0], "strength": Infinity}}, '
        '"3": {"class_type": "KSampler", "inputs": {"denoise": NaN}}, '
        '"5": {"class_type": "LoraLoaderModelOnly", "inputs": '
        '{"lora_name": "house_style_v2.safetensors", "strength_model": NaN}}}'
    ).encode("utf-8"),
    # Huge integer exceeding IEEE-754 float64 max (10**350)
    (
        '{"1": {"class_type": "ControlNetLoader", "inputs": '
        '{"control_net_name": "Qwen-Image-InstantX-ControlNet-Union.safetensors"}}, '
        '"2": {"class_type": "KSampler", "inputs": {"denoise": ' + ("9" * 350) + "}}}"
    ).encode("utf-8"),
    # MCP transport bundle with malformed types
    json.dumps(
        {
            "graph": {"1": {"class_type": "KSampler", "inputs": {}}},
            "register": {"declared": True, "card": "house_style_v2.safetensors", "weight": True},
            "input_dims": [True, False],
            "consumer_input": 123,
            "schema": {"KSampler": "not-a-list"},
            "family": 42,
        }
    ).encode("utf-8"),
    # Valid MCP transport bundle
    json.dumps(
        {
            "graph": {
                "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "base.safetensors"}},
                "6": {"class_type": "KSampler", "inputs": {"model": ["1", 0]}},
            },
            "register": {"declared": False, "known_cards": ["house_style_v2.safetensors"]},
            "input_dims": [1072, 1024],
            "saved_graph": {
                "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "base.safetensors"}},
                "6": {"class_type": "KSampler", "inputs": {"model": ["1", 0]}},
            },
            "consumer_input": "6.model",
            "schema": {"UNETLoader": ["unet_name"], "KSampler": ["model"]},
            "family": "qwen",
        }
    ).encode("utf-8"),
)


@pytest.mark.parametrize("seed", CORPUS_SEEDS)
def test_fuzz_seed_corpus(seed: bytes) -> None:
    TestOneInput(seed)


def test_fuzz_deterministic_mutations() -> None:
    rng = random.Random(20261208)
    alphabet = list(CORPUS_SEEDS)
    for _ in range(120):
        base = bytearray(rng.choice(alphabet))
        if base:
            idx = rng.randrange(len(base))
            base[idx] ^= rng.randrange(1, 256)
        else:
            base.extend(rng.randbytes(16))
        TestOneInput(bytes(base))


def test_oversized_input_is_ignored_cleanly() -> None:
    TestOneInput(b"a" * 70_000)


def test_nan_and_huge_int_do_not_crash_check_8_or_ladder() -> None:
    raw = json.loads(
        '{"1": {"class_type": "ControlNetLoader", "inputs": '
        '{"control_net_name": "Qwen-Image-InstantX-ControlNet-Union.safetensors"}}, '
        '"2": {"class_type": "KSampler", "inputs": {"denoise": NaN}}, '
        '"3": {"class_type": "ControlNetApplyAdvanced", "inputs": '
        '{"control_net": ["1", 0], "strength": ' + ("9" * 350) + "}}}"
    )
    graph = Graph.from_api_dict(raw)
    result = check_declared_envelope(graph)
    if result.verdict not in (Verdict.PASS, Verdict.ADVISORY, Verdict.NOT_APPLICABLE):
        raise AssertionError(f"unexpected check 8 verdict: {result.verdict}")

    ladder = QWEN_CONTROLNET_UNION_DENOISE.ladders[0]
    with pytest.raises(ValueError, match="non-NaN"):
        ladder.nearest(float("nan"))


def test_unicode_superscript_node_ids_do_not_crash_check_4() -> None:
    a = Graph.from_api_dict({"\u00b2": {"class_type": "KSampler", "inputs": {"steps": 20}}})
    b = Graph.from_api_dict({"\u00b2": {"class_type": "KSampler", "inputs": {"steps": 25}}})
    with pytest.raises(PreflightHalt) as exc:
        check_saved_is_submitted(a, b)
    if {d.code for d in exc.value.defects} != {"VALUE_CHANGED"}:
        raise AssertionError(f"unexpected defects: {exc.value.defects}")


def test_register_rejects_boolean_non_finite_and_overflow_weights() -> None:
    for bad in (True, False, float("nan"), float("inf"), float("-inf"), 10**350):
        with pytest.raises(ValueError):
            AdapterRegister.from_dict(
                {"declared": True, "card": "house_style_v2.safetensors", "weight": bad}
            )

    with pytest.raises(ValueError):
        AdapterRegister(declared=True, card="house_style_v2.safetensors", weight=float("nan"))

    # A loader node carrying NaN strength must halt Check 2 rather than passing silently.
    reg = AdapterRegister(declared=True, card="house_style_v2.safetensors", weight=0.75)
    graph = Graph.from_api_dict(
        {
            "5": {
                "class_type": "LoraLoaderModelOnly",
                "inputs": {
                    "lora_name": "house_style_v2.safetensors",
                    "strength_model": float("nan"),
                },
            }
        }
    )
    with pytest.raises(PreflightHalt) as exc:
        check_register_scan(graph, reg)
    if "ADAPTER_WEIGHT_MISMATCH" not in {d.code for d in exc.value.defects}:
        raise AssertionError(f"NaN weight did not trigger ADAPTER_WEIGHT_MISMATCH: {exc.value}")


def test_mcp_and_cli_reject_non_utf8_and_malformed_types_cleanly(tmp_path: Path) -> None:
    binary_file = tmp_path / "not_utf8.json"
    binary_file.write_bytes(b"\xff\xfe\x00\x80")
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["check", str(binary_file)], out=out, err=err)
    if code != cli.EXIT_USAGE or "INTERNAL_ERROR" in err:
        raise AssertionError(f"non-UTF-8 input should be UsageError, got code={code} err={err!r}")

    valid_graph = {"1": {"class_type": "KSampler", "inputs": {}}}
    with pytest.raises(ValueError, match="integers"):
        mcp_server.run_preflight(valid_graph, input_dims=[True, False])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="6.model"):
        mcp_server.run_preflight(valid_graph, consumer_input=123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="schema"):
        mcp_server.run_preflight(valid_graph, schema={"KSampler": "bad"})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="family"):
        mcp_server.run_preflight(valid_graph, family=123)  # type: ignore[arg-type]
