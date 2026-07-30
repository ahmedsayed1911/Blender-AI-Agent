"""Tests for transport-layer serialization."""

from __future__ import annotations

import json
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.categories import ToolCategory  # noqa: E402
from core.models import ObjectInfo, SceneInfoData  # noqa: E402
from core.serialization import dumps_json, to_json_compatible, to_json_dict  # noqa: E402


class TestSerialization(unittest.TestCase):
    def test_scene_info_to_json_dict(self) -> None:
        scene = SceneInfoData(
            scene_name="Scene",
            objects=[
                ObjectInfo(
                    name="A",
                    type="MESH",
                    location=(1.0, 2.0, 3.0),
                    rotation=(0.0, 0.0, 0.0),
                    scale=(1.0, 1.0, 1.0),
                    selected=False,
                    collection="C",
                    visibility=True,
                )
            ],
        )
        data = to_json_dict(scene)
        self.assertEqual(data["scene_name"], "Scene")
        self.assertEqual(data["objects"][0]["location"], [1.0, 2.0, 3.0])
        # Must be json.dumps-able
        json.dumps(data)

    def test_enum_serialization(self) -> None:
        self.assertEqual(to_json_compatible(ToolCategory.SCENE), "scene")

    def test_non_mapping_wrapped(self) -> None:
        self.assertEqual(to_json_dict(42), {"value": 42})

    def test_dumps_json(self) -> None:
        text = dumps_json({"a": 1}, indent=None)
        self.assertEqual(json.loads(text), {"a": 1})


if __name__ == "__main__":
    unittest.main()
