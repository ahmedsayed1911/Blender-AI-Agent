"""
Tests for add-on scene model re-exports (canonical core models).

``object_info_from_bpy`` / ``collect_scene_info`` require Blender and are
not covered here; run those manually inside Blender after install.
"""

from __future__ import annotations

import json
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from blender_addon.scene import ObjectInfo, SceneInfo, SceneInfoData  # noqa: E402
from core.models import ObjectInfo as CoreObjectInfo  # noqa: E402
from core.models import SceneInfo as CoreSceneInfo  # noqa: E402


class TestAddonSceneModels(unittest.TestCase):
    """Pure dataclass tests for blender_addon.scene re-exports."""

    def test_canonical_identity(self) -> None:
        self.assertIs(ObjectInfo, CoreObjectInfo)
        self.assertIs(SceneInfo, CoreSceneInfo)
        self.assertIs(SceneInfoData, CoreSceneInfo)

    def test_object_info_to_dict(self) -> None:
        obj = ObjectInfo(
            name="Cube",
            type="MESH",
            location=(1.0, 2.0, 3.0),
            rotation=(0.1, 0.2, 0.3),
            scale=(1.0, 1.0, 2.0),
            selected=True,
            collection="Collection",
            visibility=True,
        )
        data = obj.to_dict()
        self.assertEqual(
            set(data.keys()),
            {
                "name",
                "type",
                "location",
                "rotation",
                "scale",
                "selected",
                "collection",
                "visibility",
            },
        )
        encoded = json.dumps(data)
        self.assertIsInstance(json.loads(encoded)["location"], list)

    def test_scene_info_data_to_dict(self) -> None:
        scene = SceneInfoData(
            scene_name="Scene",
            objects=[
                ObjectInfo(
                    name="Cube",
                    type="MESH",
                    location=(0.0, 0.0, 0.0),
                    rotation=(0.0, 0.0, 0.0),
                    scale=(1.0, 1.0, 1.0),
                    selected=False,
                    collection="Collection",
                    visibility=True,
                )
            ],
        )
        payload = scene.to_dict()
        self.assertEqual(payload["scene_name"], "Scene")
        self.assertEqual(len(payload["objects"]), 1)
        self.assertEqual(payload["objects"][0]["name"], "Cube")


if __name__ == "__main__":
    unittest.main()
