# Unit tests

Normal-Python tests live in `tests/` today for backward-compatible test
discovery. New isolated unit tests belong here and must not import `bpy`.

Run the complete normal-Python suite from the repository root:

```powershell
python -m pytest -q
```
