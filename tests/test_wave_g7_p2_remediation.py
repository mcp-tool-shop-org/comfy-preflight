"""Wave G7 P2 remediation regression tests for comfy-preflight.

Covers:
- [231cc22f] Check 1 negative slots & multi-node cycles; Check 5 non-integer dimensions
- [92af4453] Check 4 bool-vs-int value drift; Check 8 all-declined NOT_APPLICABLE verdict
- [088cc6f4] Graph O(1) class/consumer indexes and linear Check 8 scaling on large graphs
- [c69b1330], [ce103e0d], [d5852123], [02b64f34], [fd7824db] CI, npm wrapper, binary audit,
  blocking coverage gate, and Starlight accessibility contracts.
"""

from __future__ import annotations

import json
import pathlib
import time

import pytest
from conftest import ADAPTER_15, load_graph, mutate

from comfy_preflight.checks.c1_link_topology import check_link_topology
from comfy_preflight.checks.c4_saved_is_submitted import check_saved_is_submitted
from comfy_preflight.checks.c5_frame import check_generator_legal_frame
from comfy_preflight.checks.c8_envelope import check_declared_envelope
from comfy_preflight.envelope import Band, EntryKind, EnvelopeEntry, index
from comfy_preflight.errors import PreflightHalt, Verdict
from comfy_preflight.graph import Graph

ROOT = pathlib.Path(__file__).resolve().parent.parent
UNION = "Qwen-Image-InstantX-ControlNet-Union.safetensors"
EDIT_2509 = "qwen_image_edit_2509_fp8_e4m3fn.safetensors"


# --------------------------------------------------------------------------- #
# [231cc22f] Check 1 — negative slots and multi-node cycles
# --------------------------------------------------------------------------- #


def test_check_1_halts_on_negative_output_slot():
    def bad_slot(raw):
        raw["14"]["inputs"]["samples"] = ["13", -1]

    with pytest.raises(PreflightHalt) as exc:
        check_link_topology(mutate(ADAPTER_15, bad_slot))
    codes = [d.code for d in exc.value.defects]
    assert codes == ["NEGATIVE_SLOT"]
    defect = exc.value.defects[0]
    assert defect.node_id == "14"
    assert defect.input_name == "samples"
    assert "-1" in defect.message


def test_check_1_reports_self_link_and_negative_slot_together():
    def self_neg(raw):
        raw["14"]["inputs"]["samples"] = ["14", -2]

    with pytest.raises(PreflightHalt) as exc:
        check_link_topology(mutate(ADAPTER_15, self_neg))
    assert {d.code for d in exc.value.defects} == {"SELF_LINK", "NEGATIVE_SLOT"}


def test_check_1_halts_on_two_node_cycle():
    graph = Graph.from_api_dict(
        {
            "1": {"class_type": "A", "inputs": {"in": ["2", 0]}},
            "2": {"class_type": "B", "inputs": {"in": ["1", 0]}},
        }
    )
    with pytest.raises(PreflightHalt) as exc:
        check_link_topology(graph)
    defects = [d for d in exc.value.defects if d.code == "LINK_CYCLE"]
    assert len(defects) == 1
    assert defects[0].node_id == "1"
    assert defects[0].input_name == "in"
    assert "1 -> 2 -> 1" in defects[0].message


def test_check_1_halts_on_three_node_cycle_with_non_numeric_ids_and_tail():
    graph = Graph.from_api_dict(
        {
            "alpha": {"class_type": "NodeA", "inputs": {"x": ["beta", 0]}},
            "beta": {"class_type": "NodeB", "inputs": {"y": ["gamma", 0]}},
            "gamma": {"class_type": "NodeC", "inputs": {"z": ["alpha", 0]}},
            "tail": {"class_type": "SaveImage", "inputs": {"images": ["alpha", 0]}},
            "root": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
        }
    )
    with pytest.raises(PreflightHalt) as exc:
        check_link_topology(graph)
    defects = [d for d in exc.value.defects if d.code == "LINK_CYCLE"]
    assert len(defects) == 1
    assert "tail" not in defects[0].message
    assert "root" not in defects[0].message
    assert "alpha -> beta -> gamma -> alpha" in defects[0].message


def test_check_1_handles_chorded_scc_and_parallel_links():
    graph = Graph.from_api_dict(
        {
            "1": {"class_type": "A", "inputs": {"a": ["2", 0], "b": ["2", 1]}},
            "2": {"class_type": "B", "inputs": {"x": ["3", 0]}},
            "3": {"class_type": "C", "inputs": {"p": ["2", 0], "q": ["1", 0]}},
        }
    )
    with pytest.raises(PreflightHalt) as exc:
        check_link_topology(graph)
    defects = [d for d in exc.value.defects if d.code == "LINK_CYCLE"]
    assert len(defects) == 1
    assert defects[0].node_id in {"1", "2", "3"}


def test_check_1_handles_deep_acyclic_chain_without_recursion_error():
    depth = 1500
    raw = {"0": {"class_type": "Source", "inputs": {}}}
    for i in range(1, depth):
        raw[str(i)] = {"class_type": "Step", "inputs": {"prev": [str(i - 1), 0]}}
    result = check_link_topology(Graph.from_api_dict(raw))
    assert result.verdict is Verdict.PASS
    assert "negative_slot" in result.clauses_evaluated
    assert "link_cycle" in result.clauses_evaluated


# --------------------------------------------------------------------------- #
# [231cc22f] Check 5 — non-integer graph literals and input_dimensions
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("bad_width", [1066.0, 1066.5, True, False, "1066", None])
def test_check_5_halts_on_non_integer_declared_width(bad_width):
    def add_bad_latent(raw):
        raw["100"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": bad_width, "height": 1024},
        }

    with pytest.raises(PreflightHalt) as exc:
        check_generator_legal_frame(mutate(ADAPTER_15, add_bad_latent))
    defects = [d for d in exc.value.defects if d.code == "FRAME_INVALID_DIMENSION"]
    assert len(defects) == 1
    assert defects[0].node_id == "100"
    assert defects[0].input_name == "width"


@pytest.mark.parametrize(
    "bad_dims",
    [(True, 1024), (1072, False), (1072.5, 1024), (1072, 1024.0), ("1072", 1024), (float("nan"), 1024)],
)
def test_check_5_halts_on_non_integer_input_dimensions(bad_dims):
    with pytest.raises(PreflightHalt) as exc:
        check_generator_legal_frame(load_graph(ADAPTER_15), input_dimensions=bad_dims)  # type: ignore[arg-type]
    defects = [d for d in exc.value.defects if d.code == "FRAME_INVALID_DIMENSION"]
    assert len(defects) == 1
    assert defects[0].node_id is None


def test_check_5_reports_invalid_and_illegal_dimensions_together():
    def add_mixed(raw):
        raw["100"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": 1066.5, "height": 1066},
        }

    with pytest.raises(PreflightHalt) as exc:
        check_generator_legal_frame(mutate(ADAPTER_15, add_mixed))
    assert {d.code for d in exc.value.defects} == {
        "FRAME_INVALID_DIMENSION",
        "FRAME_NOT_GENERATOR_LEGAL",
    }


# --------------------------------------------------------------------------- #
# [92af4453] Check 4 — bool vs int/float distinction (top-level & nested)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "saved_val,submitted_val",
    [
        (True, 1),
        (False, 0),
        (True, 1.0),
        (False, 0.0),
        ([True, 0], [1, False]),
        ({"flag": True}, {"flag": 1}),
        ({"nested": [{"v": False}]}, {"nested": [{"v": 0}]}),
        ([1, 2], [1]),
        ({"a": 1}, {"b": 1}),
    ],
)
def test_check_4_distinguishes_booleans_from_numbers(saved_val, submitted_val):
    saved = Graph.from_api_dict({"1": {"class_type": "Node", "inputs": {"v": saved_val}}})
    submitted = Graph.from_api_dict({"1": {"class_type": "Node", "inputs": {"v": submitted_val}}})
    with pytest.raises(PreflightHalt) as exc:
        check_saved_is_submitted(saved, submitted)
    assert [d.code for d in exc.value.defects] == ["VALUE_CHANGED"]


def test_check_4_preserves_nested_int_float_equivalence():
    saved = Graph.from_api_dict(
        {"1": {"class_type": "Node", "inputs": {"v": [1, {"k": 2, "flag": True}]}}}
    )
    submitted = Graph.from_api_dict(
        {"1": {"class_type": "Node", "inputs": {"v": [1.0, {"k": 2.0, "flag": True}]}}}
    )
    result = check_saved_is_submitted(saved, submitted)
    assert result.verdict is Verdict.PASS


# --------------------------------------------------------------------------- #
# [92af4453] Check 8 — all-declined returns NOT_APPLICABLE instead of PASS
# --------------------------------------------------------------------------- #


def test_check_8_returns_not_applicable_when_only_2509_entry_declines():
    graph = Graph.from_api_dict(
        {
            "1": {"class_type": "UNETLoader", "inputs": {"unet_name": EDIT_2509}},
            "2": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "denoise": 0.92}},
        }
    )
    result = check_declared_envelope(graph)
    assert result.verdict is Verdict.NOT_APPLICABLE
    assert result.clauses_evaluated == ()
    assert result.parameters_checked == ()
    assert EDIT_2509 in result.checkpoints_covered
    assert "envelope_measured.input image unique colour count" in dict(result.clauses_declined)


def test_check_8_returns_not_applicable_when_covered_bands_and_ladders_all_decline():
    def strip_operands(raw):
        for node in raw.values():
            if node["class_type"] == "ControlNetApplyAdvanced":
                node["inputs"].pop("strength", None)
            if node["class_type"] in ("KSampler", "KSamplerAdvanced"):
                node["inputs"].pop("denoise", None)

    result = check_declared_envelope(mutate(ADAPTER_15, strip_operands))
    assert result.verdict is Verdict.NOT_APPLICABLE
    assert result.clauses_evaluated == ()
    assert result.parameters_checked == ()
    declined = dict(result.clauses_declined)
    assert "envelope_bands.strength" in declined
    assert "envelope_measured.denoise" in declined


# --------------------------------------------------------------------------- #
# [088cc6f4] Graph O(1) indexing & linear Check 8 scaling on large workflows
# --------------------------------------------------------------------------- #


def test_graph_indexed_accessors_preserve_order_and_handle_empty_query():
    graph = Graph.from_api_dict(
        {
            "10": {"class_type": "Alpha", "inputs": {}},
            "20": {"class_type": "Beta", "inputs": {"src": ["10", 0]}},
            "30": {"class_type": "Alpha", "inputs": {"src": ["10", 1]}},
        }
    )
    assert graph.nodes_of_class() == []
    assert [n.node_id for n in graph.nodes_of_class("Alpha")] == ["10", "30"]
    assert [n.node_id for n in graph.nodes_of_class("Beta", "Alpha", "Beta")] == ["10", "20", "30"]
    assert [(ln.node_id, ln.source_slot) for ln in graph.consumers_of("10")] == [
        ("20", 0),
        ("30", 1),
    ]
    assert graph.consumers_of("missing") == []


def test_check_8_scales_linearly_and_deduplicates_unlinked_entries_on_large_graph():
    count = 300
    raw: dict[str, dict] = {}
    for i in range(count):
        loader_id = f"L{i}"
        apply_id = f"A{i}"
        sampler_id = f"S{i}"
        raw[loader_id] = {
            "class_type": "ControlNetLoader",
            "inputs": {"control_net_name": UNION},
        }
        raw[apply_id] = {
            "class_type": "ControlNetApplyAdvanced",
            "inputs": {"control_net": [loader_id, 0], "strength": 0.9},
        }
        raw[sampler_id] = {
            "class_type": "KSampler",
            "inputs": {"positive": [apply_id, 0], "denoise": 0.92},
        }

    graph = Graph.from_api_dict(raw)
    t0 = time.perf_counter()
    result = check_declared_envelope(graph)
    elapsed_s = time.perf_counter() - t0

    assert elapsed_s < 1.0, f"check_declared_envelope took {elapsed_s:.3f}s on {len(graph)} nodes"
    assert result.verdict is Verdict.ADVISORY
    strength_checked = [p for p in result.parameters_checked if p[1] == "strength"]
    denoise_checked = [p for p in result.parameters_checked if p[1] == "denoise"]
    # Each of the 300 linked apply nodes is checked once, and each of the 300 samplers once
    # (not 300 * 300 = 90,000 times).
    assert len(strength_checked) == count
    assert len(denoise_checked) == count
    assert len(result.findings) == count


def test_check_8_deduplicates_unlinked_band_across_multiple_loaders():
    raw = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "zz_unlinked.safetensors"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "zz_unlinked.safetensors"}},
        "3": {"class_type": "KSampler", "inputs": {"cfg": 9.0}},
    }
    entry = EnvelopeEntry(
        checkpoint="zz_unlinked.safetensors",
        source_url="https://example.invalid/card",
        retrieved="2026-08-14",
        kind=EntryKind.VENDOR,
        bands=(
            Band(
                parameter="cfg",
                low=1.0,
                high=5.0,
                node_classes=frozenset({"KSampler"}),
                quote="cfg in [1.0, 5.0]",
                mapping="KSampler.cfg",
                linked=False,
            ),
        ),
    )
    result = check_declared_envelope(Graph.from_api_dict(raw), table=index(entry))
    assert result.verdict is Verdict.ADVISORY
    assert len(result.findings) == 1
    assert len(result.parameters_checked) == 1


# --------------------------------------------------------------------------- #
# [c69b1330], [ce103e0d], [d5852123], [02b64f34], [fd7824db] CI / site / cov
# --------------------------------------------------------------------------- #


def test_blocking_coverage_gate_configured():
    verify_text = (ROOT / "verify.py").read_text(encoding="utf-8")
    assert "--cov-fail-under=90" in verify_text
    codecov_text = (ROOT / "codecov.yml").read_text(encoding="utf-8")
    assert "informational: true" not in codecov_text
    assert "target: 85%" in codecov_text


def test_ci_and_pages_workflows_harden_wrapper_binary_audit_and_site_validation():
    ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pages_text = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")

    assert "permissions: {}" in ci_text
    assert "--all-groups" in ci_text
    assert "npm-wrapper:" in ci_text
    assert "npm ci --ignore-scripts" in ci_text
    assert "node --check bin/comfy-preflight.js" in ci_text
    assert "npm pack --dry-run" in ci_text
    assert "site-changes:" in ci_text
    assert "site-check:" in ci_text
    assert "${BASE_SHA}...${HEAD_SHA}" in ci_text
    assert "site/" in ci_text and ".github/workflows/pages.yml" in ci_text

    assert "cancel-in-progress: false" in pages_text
    assert "permissions: {}" in pages_text
    assert "npm audit --audit-level=moderate" in pages_text
    assert "npm run check" in pages_text


def test_starlight_docs_a11y_overrides_and_logo_alt():
    astro_cfg = (ROOT / "site" / "astro.config.mjs").read_text(encoding="utf-8")
    assert "alt: ''" in astro_cfg
    assert "Search: './src/components/Search.astro'" in astro_cfg
    assert "MarkdownContent: './src/components/MarkdownContent.astro'" in astro_cfg

    assert (ROOT / "site" / "src" / "components" / "Search.astro").is_file()
    assert (ROOT / "site" / "src" / "components" / "MarkdownContent.astro").is_file()
    assert (ROOT / "site" / "src" / "env.d.ts").is_file()

    css = (ROOT / "site" / "src" / "styles" / "starlight-custom.css").read_text(encoding="utf-8")
    assert ":root:not([data-theme='light'])" in css

    pkg = json.loads((ROOT / "site" / "package.json").read_text(encoding="utf-8"))
    assert pkg["scripts"]["check"] == "astro check"
    assert "@astrojs/check" in pkg["devDependencies"]
    assert "typescript" in pkg["devDependencies"]
