from dataclasses import replace

import pytest

from anatomy_engine import (
    AnatomyArchetype, AnatomyEdge, AnatomyGraph, AnatomyNode,
    AnatomySpecification, AppendageSpecification, NodeKind, SegmentChain,
    SymmetryGroup, build_anatomy_graph, classify_archetype,
    compile_anatomy_to_components, validate_anatomy_specification,
)
from anatomy_engine.validation import (
    MAX_APPENDAGES, MAX_NODES, MAX_SEGMENTS_PER_CHAIN, validate_anatomy_graph,
)


def _root_and_child():
    root = AnatomyNode("root", NodeKind.BODY_CORE, None, "body_mass",
                        tags=("idle_torso",))
    head = AnatomyNode("head", NodeKind.HEAD, "root", "head_identity",
                        tags=("idle_head",))
    return root, head


@pytest.mark.parametrize("archetype", list(AnatomyArchetype))
def test_every_archetype_builds_a_valid_specification(archetype):
    spec = build_anatomy_graph(archetype)
    result = validate_anatomy_specification(spec)
    assert result.valid, result.errors
    assert len(spec.graph.nodes) <= MAX_NODES
    assert len(spec.appendages) <= MAX_APPENDAGES
    assert all(chain.segment_count <= MAX_SEGMENTS_PER_CHAIN for chain in spec.chains)
    ids = [node.node_id for node in spec.graph.nodes]
    assert len(ids) == len(set(ids))
    assert any(node.kind is NodeKind.HEAD for node in spec.graph.nodes)


def test_archetypes_produce_structurally_different_graphs():
    kinds = {}
    leg_counts = {}
    for archetype in AnatomyArchetype:
        spec = build_anatomy_graph(archetype)
        kinds[archetype] = frozenset(node.kind for node in spec.graph.nodes)
        leg_counts[archetype] = sum(
            1 for node in spec.graph.nodes if node.kind is NodeKind.LIMB_TERMINAL
        )

    assert kinds[AnatomyArchetype.DRAGON] != kinds[AnatomyArchetype.SPIDER]
    assert kinds[AnatomyArchetype.DRAGON] != kinds[AnatomyArchetype.SERPENT]
    assert kinds[AnatomyArchetype.DRAGON] != kinds[AnatomyArchetype.QUADRUPED_BEAST]
    assert kinds[AnatomyArchetype.SPIDER] != kinds[AnatomyArchetype.SERPENT]
    assert kinds[AnatomyArchetype.QUADRUPED_BEAST] != kinds[AnatomyArchetype.BIPED_MONSTER]

    # Dragon has wings + horns; spider does not; serpent has no legs at all.
    assert NodeKind.WING_MEMBRANE in kinds[AnatomyArchetype.DRAGON]
    assert NodeKind.WING_MEMBRANE not in kinds[AnatomyArchetype.SPIDER]
    assert NodeKind.MANDIBLE in kinds[AnatomyArchetype.SPIDER]
    assert NodeKind.MANDIBLE not in kinds[AnatomyArchetype.DRAGON]
    assert leg_counts[AnatomyArchetype.SPIDER] == 8
    assert leg_counts[AnatomyArchetype.DRAGON] == 4
    assert leg_counts[AnatomyArchetype.SERPENT] == 0
    assert leg_counts[AnatomyArchetype.QUADRUPED_BEAST] != leg_counts[AnatomyArchetype.SPIDER]


@pytest.mark.parametrize("text,expected", [
    ("Create a dark fantasy dragon", AnatomyArchetype.DRAGON),
    ("A terrifying wyvern", AnatomyArchetype.DRAGON),
    ("A giant spider crawling", AnatomyArchetype.SPIDER),
    ("An arachnid monster", AnatomyArchetype.SPIDER),
    ("A slithering serpent", AnatomyArchetype.SERPENT),
    ("A venomous snake creature", AnatomyArchetype.SERPENT),
    ("A biped monster with claws", AnatomyArchetype.BIPED_MONSTER),
    ("A humanoid ogre", AnatomyArchetype.BIPED_MONSTER),
    ("A stylized dark fantasy creature", AnatomyArchetype.QUADRUPED_BEAST),
    ("A lizard monster", AnatomyArchetype.QUADRUPED_BEAST),
])
def test_classify_archetype_keyword_mapping(text, expected):
    assert classify_archetype(text) is expected


def test_anatomy_components_compile_to_positive_dimensions():
    for archetype in AnatomyArchetype:
        spec = build_anatomy_graph(archetype)
        nodes = compile_anatomy_to_components(spec)
        assert len(nodes) == len(spec.graph.nodes)
        assert all(all(value > 0 for value in node.dimensions) for node in nodes)
        assert all(node.component_id for node in nodes)


def test_cycle_is_rejected():
    a = AnatomyNode("a", NodeKind.BODY_CORE, None, "body_mass")
    b = AnatomyNode("b", NodeKind.HEAD, "a", "head_identity")
    graph = AnatomyGraph(
        (replace(a, parent_id="b"), b),
        (AnatomyEdge("e1", "b", "a", "link"), AnatomyEdge("e2", "a", "b", "link")),
        "a",
    )
    assert not validate_anatomy_graph(graph).valid


def test_orphan_parent_is_rejected():
    root, head = _root_and_child()
    orphan = AnatomyNode("orphan", NodeKind.HORN, "missing_parent", "horn_silhouette")
    graph = AnatomyGraph(
        (root, head, orphan),
        (AnatomyEdge("e1", "root", "head", "link"),
         AnatomyEdge("e2", "missing_parent", "orphan", "link")),
        "root",
    )
    assert not validate_anatomy_graph(graph).valid


def test_excessive_appendages_are_rejected():
    root, head = _root_and_child()
    spec = AnatomySpecification(
        AnatomyArchetype.QUADRUPED_BEAST,
        AnatomyGraph((root, head), (AnatomyEdge("e1", "root", "head", "link"),), "root"),
        appendages=tuple(
            AppendageSpecification(
                f"appendage_{i}", "leg", 2, NodeKind.LIMB_TERMINAL, f"group_{i}", i,
            ) for i in range(MAX_APPENDAGES + 1)
        ),
    )
    assert not validate_anatomy_specification(spec).valid


def test_excessive_segment_chain_is_rejected():
    root, head = _root_and_child()
    spec = AnatomySpecification(
        AnatomyArchetype.SERPENT,
        AnatomyGraph((root, head), (AnatomyEdge("e1", "root", "head", "link"),), "root"),
        chains=(SegmentChain("tail", "tail", MAX_SEGMENTS_PER_CHAIN + 1),),
    )
    assert not validate_anatomy_specification(spec).valid


def test_invalid_symmetry_pairing_is_rejected():
    root, head = _root_and_child()
    lone_horn = AnatomyNode("horn_left_1", NodeKind.HORN, "head", "horn_silhouette",
                             symmetry_group="horn_pair1", mirror_sign=1)
    graph = AnatomyGraph(
        (root, head, lone_horn),
        (AnatomyEdge("e1", "root", "head", "link"),
         AnatomyEdge("e2", "head", "horn_left_1", "link")),
        "root",
        (SymmetryGroup("horn_pair1", ("horn_left_1",)),),
    )
    assert not validate_anatomy_graph(graph).valid


def test_node_count_overflow_is_rejected():
    root, head = _root_and_child()
    extra = [
        AnatomyNode(f"extra_{i}", NodeKind.DORSAL_SPINE, "root", "dorsal_silhouette")
        for i in range(MAX_NODES)
    ]
    graph = AnatomyGraph(
        (root, head, *extra),
        (AnatomyEdge("e1", "root", "head", "link"),
         *(AnatomyEdge(f"edge_{i}", "root", f"extra_{i}", "link") for i in range(MAX_NODES))),
        "root",
    )
    assert not validate_anatomy_graph(graph).valid
