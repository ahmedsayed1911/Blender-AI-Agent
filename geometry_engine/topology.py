"""Pure aggregation helpers for Blender-produced topology metrics."""

from .models import TopologyReport


def aggregate_topology(items) -> TopologyReport:
    items = tuple(items)
    return TopologyReport(
        len(items),
        sum(int(item.get("vertex_count", 0)) for item in items),
        sum(int(item.get("edge_count", 0)) for item in items),
        sum(int(item.get("face_count", 0)) for item in items),
        sum(int(item.get("loose_elements", 0)) for item in items),
        sum(int(item.get("non_manifold_count", 0)) for item in items),
        sum(int(item.get("degenerate_face_count", 0)) for item in items),
        tuple(warning for item in items for warning in item.get("warnings", ())),
    )
