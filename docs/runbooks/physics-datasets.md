# Quassar physics data

Generate versioned local packs for robotics, fluid dynamics, rigid bodies and perception. The engines are **complementary**, not interchangeable: native CPU probes provide trajectories, Godot computes rigid-body motion and contact, and Blender renders labeled perception imagery using the separate analytic drop model. A pack never claims that Blender ran CFD or that Godot's ball drop validates the robot controller.

```sh
mkdir -p .local
uv run python scripts/physics_dataset.py generate .local/physics-run \
  --engines reach sort vortex godot blender --seed 42 --count 3
uv run python scripts/physics_dataset.py verify .local/physics-run
```

| Option | Output | Check |
| --- | --- | --- |
| reach | Joint positions, velocities, torque and end-effector position | Final target error |
| sort | Three-object SCARA manipulation actions and states | Final placement and released gripper |
| vortex | D2Q9 velocity grids, total mass and kinetic energy | Finite fields, mass conservation and energy decay |
| godot | GodotPhysics3D sphere drop and contact, with SI time/position/velocity | First-flight acceleration, bounce, floor tolerance and settling |
| blender | CPU-rendered RGB, masks, GLB and camera/object transforms | File type, mask coverage, sample alignment and calibration dimensions |

Godot requires 4.8 stable on PATH; Blender requires 4.3.2. Missing runtimes fail rather than yield placeholder data. Leave out engines you don't need. The manifest records engine roles, source digests, asset checksums and a deterministic split by seed. Keep all frames and modalities from one seed together. A different seed is a new start, not by itself an independent simulation family. This pack does not establish mesh-level accuracy, benchmark transfer to physical hardware, industrial CFD accuracy, or Unreal/Unity/Isaac coverage.

## Import calibrated sensor logs

`import-capture OUTPUT CAPTURE.jsonl CALIBRATION DECLARATION.json` validates monotonic integer timestamps and a consistent finite numeric channel schema. Example row:

```json
{"timestamp_ns":1700000000100000000,"values":{"flow":0.14,"force":2.5}}
```

Declaration example:

```json
{
  "session_id":"bench-run-001",
  "device_id":"bench-sensor-01",
  "operator_ref":"reviewed-capture-01",
  "rights_ref":"approved-project-sensor-use",
  "frame":"bench-sensor-frame",
  "channels":{"flow":"m^3/s","force":"N"},
  "calibration_sha256":"<calibration file sha256>"
}
```

Include actual device provenance and an approved capture/usage record, not personal names or credentials. Store sensor packs privately. Imports use the separate origin `operator_declared_physical_capture`: schema and calibration integrity are checked, but Quassar cannot independently authenticate a capture or validate a physical rig. Split captures by independent device/session/day for real-world evaluation; never random-split frames within a recording. The verifier checks file integrity against the manifest, not signatures or scientific validity.
