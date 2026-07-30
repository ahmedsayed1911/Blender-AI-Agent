"""Tests for MCP schema validation (no Blender required)."""

from __future__ import annotations

import unittest

from mcp_server.schemas import (
    ObjectInfoSchema,
    SceneInfoSchema,
    validate_scene_info_payload,
)


class TestObjectInfoSchema(unittest.TestCase):
    """ObjectInfoSchema parse / serialize tests."""

    def test_round_trip(self) -> None:
        raw = {
            "name": "Cube",
            "type": "MESH",
            "location": [1.0, 2.0, 3.0],
            "rotation": [0.0, 0.0, 0.5],
            "scale": [1.0, 1.0, 1.0],
            "selected": True,
            "collection": "Collection",
            "visibility": True,
        }
        obj = ObjectInfoSchema.from_dict(raw)
        self.assertEqual(obj.name, "Cube")
        self.assertEqual(obj.type, "MESH")
        self.assertEqual(obj.location, (1.0, 2.0, 3.0))
        self.assertTrue(obj.selected)
        again = ObjectInfoSchema.from_dict(obj.to_dict())
        self.assertEqual(again, obj)

    def test_missing_field_raises(self) -> None:
        with self.assertRaises(ValueError):
            ObjectInfoSchema.from_dict({"name": "Cube"})

    def test_bad_vector_raises(self) -> None:
        raw = {
            "name": "Cube",
            "type": "MESH",
            "location": [1.0, 2.0],
            "rotation": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
            "selected": False,
            "collection": "",
            "visibility": True,
        }
        with self.assertRaises(ValueError):
            ObjectInfoSchema.from_dict(raw)


class TestSceneInfoSchema(unittest.TestCase):
    """SceneInfoSchema parse / serialize tests."""

    def test_validate_payload(self) -> None:
        payload = {
            "scene_name": "Scene",
            "objects": [
                {
                    "name": "Light",
                    "type": "LIGHT",
                    "location": [0, 0, 5],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                    "selected": False,
                    "collection": "Collection",
                    "visibility": True,
                }
            ],
        }
        scene = validate_scene_info_payload(payload)
        self.assertIsInstance(scene, SceneInfoSchema)
        self.assertEqual(scene.scene_name, "Scene")
        self.assertEqual(len(scene.objects), 1)
        self.assertEqual(scene.objects[0].name, "Light")

    def test_objects_must_be_list(self) -> None:
        with self.assertRaises(ValueError):
            SceneInfoSchema.from_dict(
                {"scene_name": "Scene", "objects": "nope"}
            )


if __name__ == "__main__":
    unittest.main()
