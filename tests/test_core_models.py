"""Tests for shared core models (no Blender required)."""

from __future__ import annotations

import json
import unittest

from core.models import ObjectInfo, SceneInfo, SceneInfoData, ToolResult
from core.serialization import model_to_dict


class TestObjectInfo(unittest.TestCase):
    """ObjectInfo dataclass tests."""

    def test_to_dict_is_json_serializable(self) -> None:
        obj = ObjectInfo(
            name="Camera",
            type="CAMERA",
            location=(0.0, -5.0, 2.0),
            rotation=(1.4, 0.0, 0.0),
            scale=(1.0, 1.0, 1.0),
            selected=False,
            collection="Collection",
            visibility=True,
        )
        payload = obj.to_dict()
        encoded = json.dumps(payload)
        self.assertIn("Camera", encoded)
        self.assertEqual(payload["location"], [0.0, -5.0, 2.0])

    def test_from_dict_round_trip(self) -> None:
        original = ObjectInfo(
            name="Empty",
            type="EMPTY",
            location=(0.0, 0.0, 0.0),
            rotation=(0.0, 0.0, 0.0),
            scale=(1.0, 1.0, 1.0),
            selected=True,
            collection="Extras",
            visibility=False,
        )
        restored = ObjectInfo.from_dict(original.to_dict())
        self.assertEqual(restored, original)


class TestSceneInfoData(unittest.TestCase):
    """SceneInfoData dataclass tests."""

    def test_object_count(self) -> None:
        scene = SceneInfoData(
            scene_name="Scene",
            objects=[
                ObjectInfo(
                    name="A",
                    type="MESH",
                    location=(0, 0, 0),
                    rotation=(0, 0, 0),
                    scale=(1, 1, 1),
                    selected=False,
                    collection="Collection",
                    visibility=True,
                )
            ],
        )
        self.assertEqual(scene.object_count, 1)
        self.assertEqual(scene.to_dict()["scene_name"], "Scene")
        self.assertEqual(model_to_dict(scene)["scene_name"], "Scene")

    def test_runtime_name_and_compatibility_alias(self) -> None:
        self.assertIs(SceneInfo, SceneInfoData)
        self.assertEqual(SceneInfoData.__module__, "core.models")
        self.assertEqual(SceneInfoData.__name__, "SceneInfoData")


class TestToolResult(unittest.TestCase):
    """ToolResult envelope tests."""

    def test_ok_and_fail_factories(self) -> None:
        ok = ToolResult.ok("scene_info", data={"scene_name": "Scene"}, message="done")
        self.assertTrue(ok.success)
        self.assertIn("data", ok.to_dict())

        fail = ToolResult.fail("scene_info", error="boom")
        self.assertFalse(fail.success)
        self.assertEqual(fail.to_dict()["error"], "boom")


if __name__ == "__main__":
    unittest.main()
