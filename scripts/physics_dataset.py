"""Build bounded robotics, fluid, rigid-body and perception datasets with explicit provenance."""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from foundry import blender_runtime, environments, manipulation
from PIL import Image

HERE = Path(__file__).resolve().parent
SCHEMA = "quassar.physics-dataset@1"
FLUID_TOLERANCE = 1e-8


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def metadata(path, value):
    path.write_text(encode(value) + "\n", encoding="utf8")


def finite_vector(values, n):
    return (
        isinstance(values, list)
        and len(values) == n
        and all(type(v) in (float, int) and math.isfinite(v) for v in values)
    )


def check_cpu(engine, episode):
    if engine == "reach":
        if episode["reward"] != 1 or math.dist(episode["steps"][-1]["tip"], episode["goal"]) > 0.001:
            raise ValueError("Arm missed the target")
    elif engine == "sort":
        final = episode["steps"][-1]
        if (
            final["held"] is not None
            or episode["reward"] != 1
            or any(math.dist(final["objects"][k], v) > 1e-8 for k, v in episode["goals"].items())
        ):
            raise ValueError("Arm did not complete sorting")
    elif engine == "vortex":
        frames = episode["frames"]
        area = episode["width"] * episode["height"]
        energy = [f["kinetic_energy"] for f in frames]
        if (
            not all(0 <= point <= 10 for point in energy)
            or any(b >= a for a, b in zip(energy, energy[1:], strict=False))
            or any(
                abs(f["density_sum"] - area) > FLUID_TOLERANCE
                or len(f["velocity"]) != area
                or any(not finite_vector(v, 2) for v in f["velocity"])
                for f in frames
            )
        ):
            raise ValueError("Unstable fluid trajectory")
    encode(episode)


def check_drop(episode):
    frames = episode["frames"]
    g = episode["gravity_m_s2"]
    radius = episode["radius_m"]
    if len(frames) != 150 or g != 9.81 or radius != 0.15:
        raise ValueError("Unexpected Godot drop protocol")
    for tick, frame in enumerate(frames):
        if (
            frame["tick"] != tick
            or not math.isclose(frame["time_s"], tick / 60, abs_tol=1e-9)
            or not finite_vector(frame["position_m"], 3)
            or not finite_vector(frame["velocity_m_s"], 3)
        ):
            raise ValueError("Invalid rigid-body sample")
    start, flight = frames[0], frames[6]
    delta_v = flight["velocity_m_s"][1] - start["velocity_m_s"][1]
    if (
        not math.isclose(delta_v, -g * (flight["time_s"] - start["time_s"]), abs_tol=0.02)
        or min(f["position_m"][1] for f in frames) < radius - 0.07
        or not any(f["velocity_m_s"][1] > 0.1 for f in frames[15:60])
        or abs(frames[-1]["position_m"][1] - radius) > 0.05
    ):
        raise ValueError("Godot free-flight or contact check failed")


def run_engine(executable, args, env, cwd, timeout):
    binary = shutil.which(executable)
    if binary is None:
        raise ValueError(f"Install {executable} before including this engine")
    log = cwd / "runtime.log"
    with log.open("wb") as out:
        result = subprocess.run(
            [binary, *args],
            cwd=cwd,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    if result.returncode:
        raise ValueError(
            f"{executable} exited {result.returncode}: {log.read_bytes()[-4096:].decode(errors='replace')}"
        )
    return log.read_text(errors="replace").splitlines()[0]


def engine_env(root):
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(root),
        "LANG": "C.UTF-8",
        "XDG_CACHE_HOME": str(root / "cache"),
        "XDG_DATA_HOME": str(root / "data"),
        "XDG_CONFIG_HOME": str(root / "config"),
    }


def godot(seed, output):
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        version = run_engine("godot", ["--version"], engine_env(scratch), scratch, 10)
        if not re.fullmatch(r"4\.8\.stable\.[\w.]+", version):
            raise ValueError(f"Godot 4.8 stable is required, got {version}")
        # Copy only versioned local inputs so the engine can never scan the caller's project.
        for name in ("project.godot", "drop.gd"):
            shutil.copyfile(HERE / "quassar_godot" / name, scratch / name)
        episode_path = scratch / "drop.json"
        run_engine(
            "godot",
            ["--headless", "--path", str(scratch), "--script", "drop.gd", "--", str(episode_path), str(seed)],
            engine_env(scratch),
            scratch,
            20,
        )
        episode = json.loads(episode_path.read_text())
        if episode["seed"] != seed or episode["environment"] != "godot.rigid_drop@1":
            raise ValueError("Unexpected Godot episode identity")
        check_drop(episode)
        metadata(output, episode)
        return {
            "runtime": version,
            "role": "game_engine_rigid_body_dynamics",
            "source_sha256": {p.name: sha(p) for p in (scratch / "project.godot", scratch / "drop.gd")},
        }


def blender(seed, output, count):
    script = Path(blender_runtime.__file__).resolve()
    output.mkdir()
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        version = run_engine("blender", ["--version"], engine_env(scratch), scratch, 10)
        if version != "Blender 4.3.2":
            raise ValueError(f"Blender 4.3.2 is required, got {version}")
        config = scratch / "config.json"
        metadata(
            config,
            {
                "count": count,
                "seed": seed,
                "render_samples": 2,
                "resolution": 64,
                "fps": 5,
                "motion": "drop",
                "gravity": 9.81,
                "restitution": 0.5,
                "object_type": "sphere",
                "randomize": True,
                "frames_per_scene": 3,
            },
        )
        run_engine(
            "blender",
            [
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--threads",
                "2",
                "--python-exit-code",
                "1",
                "--python",
                str(script),
                "--",
                str(config),
                str(output),
            ],
            engine_env(scratch),
            scratch,
            180,
        )
    frames = json.loads((output / "frames.json").read_text())
    if len(frames) != count * 3:
        raise ValueError("Missing perception frames")
    for index, frame in enumerate(frames):
        if frame["seed"] != seed + index // 3 or frame["frame_index"] != index % 3:
            raise ValueError("Unexpected frame/episode mapping")
        for field in ("rgb_file", "mask_file"):
            with Image.open(output / frame[field]) as image:
                image.load()
                if image.format != "PNG" or image.size != (64, 64) or image.getextrema() is None:
                    raise ValueError("Invalid perception frame")
                if (
                    field == "mask_file"
                    and image.convert("L").getextrema()[0] == image.convert("L").getextrema()[1]
                ):
                    raise ValueError("Object mask has no foreground/background separation")
        with (output / frame["scene_file"]).open("rb") as scene:
            if scene.read(4) != b"glTF":
                raise ValueError("Invalid GLB scene")
        for field, size in (("camera_intrinsics", 3), ("camera_to_world", 4), ("object_to_world", 4)):
            if len(frame[field]) != size or any(not finite_vector(v, size) for v in frame[field]):
                raise ValueError("Invalid camera or object calibration")
    return {"runtime": version, "role": "rendering_only_analytic_drop_labels", "source_sha256": sha(script)}


def inventory(folder):
    return {
        str(p.relative_to(folder)): {"bytes": p.stat().st_size, "sha256": sha(p)}
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def split(seed):
    # Keep every modality and sibling frame from one seed in the same split.
    return (
        "holdout"
        if int(hashlib.sha256(f"quassar-physics/{seed}".encode()).hexdigest(), 16) % 5 == 0
        else "train"
    )


def build(output, seed, count, engines):
    if output.exists() or output.is_symlink() or not 1 <= count <= 30 or not 0 <= seed <= 2**31 - 30:
        raise ValueError("Use a fresh output and 1–30 episodes with a nonnegative seed")
    if "blender" in engines and count > 5:
        raise ValueError("Local Blender packs support at most five scenes per run")
    if len(engines) != len(set(engines)):
        raise ValueError("Select each engine only once")
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp).resolve()
        declared = {}
        groups = [{"seed": n, "partition": split(n)} for n in range(seed, seed + count)]
        for engine in engines:
            if engine == "godot":
                for n in range(seed, seed + count):
                    declared[engine] = godot(n, folder / f"godot-{n}.json")
            elif engine == "blender":
                declared[engine] = blender(seed, folder / "perception", count)
            else:
                declared[engine] = {
                    "role": {
                        "reach": "joint_dynamics",
                        "sort": "kinematic_manipulation",
                        "vortex": "D2Q9_fluid",
                    }[engine],
                    "source_sha256": sha(Path((manipulation if engine == "sort" else environments).__file__)),
                }
                with (folder / f"{engine}.jsonl").open("x") as stream:
                    for n in range(seed, seed + count):
                        episode = environments.ENGINES[engine](n)
                        check_cpu(engine, episode)
                        stream.write(encode(episode) + "\n")
        result = {
            "schema": SCHEMA,
            "origin": "simulation",
            "hardware_validated": False,
            "episodes_per_engine": count,
            "physics_engines": declared,
            "episode_groups": groups,
            "files": inventory(folder),
        }
        metadata(folder / "manifest.json", result)
        folder.rename(output)
    return result


def import_capture(output, capture, calibration, declaration):
    fields = {
        "session_id",
        "device_id",
        "operator_ref",
        "rights_ref",
        "frame",
        "channels",
        "calibration_sha256",
    }
    if set(declaration) != fields or output.exists() or output.is_symlink():
        raise ValueError("Provide complete provenance and a fresh output")
    for key in ("session_id", "device_id", "operator_ref", "rights_ref", "frame"):
        if not isinstance(declaration[key], str) or not 1 <= len(declaration[key].strip()) <= 128:
            raise ValueError("Physical captures require bounded provenance identifiers")
    channels = declaration["channels"]
    if (
        not isinstance(channels, dict)
        or not 1 <= len(channels) <= 64
        or any(not isinstance(u, str) or not u.strip() or len(u) > 32 for u in channels.values())
        or calibration.stat().st_size > 1024 * 1024
        or not calibration.stat().st_size
        or sha(calibration) != declaration["calibration_sha256"]
        or capture.stat().st_size > 16 * 1024 * 1024
    ):
        raise ValueError("Invalid channel units, calibration digest or capture size")
    prior, count = -1, 0
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        shutil.copyfile(calibration, folder / "calibration")
        if sha(folder / "calibration") != declaration["calibration_sha256"]:
            raise ValueError("Calibration changed during import")
        with capture.open("rb") as source, (folder / "capture.jsonl").open("x") as target:
            while line := source.readline(65537):
                if len(line) > 65536 or count >= 100000:
                    raise ValueError("Capture exceeds line or row limit")
                row = json.loads(line)
                timestamp = row["timestamp_ns"]
                if (
                    set(row) != {"timestamp_ns", "values"}
                    or type(timestamp) is not int
                    or not prior < timestamp <= 2**63 - 1
                    or set(row["values"]) != set(channels)
                    or not finite_vector(list(row["values"].values()), len(channels))
                ):
                    raise ValueError("Invalid capture telemetry or nonmonotonic timestamps")
                prior, count = timestamp, count + 1
                target.write(encode(row) + "\n")
        if count < 2:
            raise ValueError("Need at least two sensor observations")
        result = {
            "schema": SCHEMA,
            "origin": "operator_declared_physical_capture",
            "hardware_validated": False,
            "provenance": declaration,
            "observations": count,
            "files": inventory(folder),
        }
        metadata(folder / "manifest.json", result)
        folder.rename(output)
    return result


def verify_pack(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest["schema"] != SCHEMA or manifest["origin"] not in {
        "simulation",
        "operator_declared_physical_capture",
    }:
        raise ValueError("Unknown dataset schema or origin")
    if any(path.is_symlink() for path in folder.rglob("*")):
        raise ValueError("Dataset packs must not contain symlinks")
    actual = inventory(folder)
    actual.pop("manifest.json")
    if actual != manifest["files"]:
        raise ValueError("Dataset file inventory does not match the manifest")
    return {"schema": SCHEMA, "origin": manifest["origin"], "verified_files": len(actual)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("generate")
    generate.add_argument("output", type=Path)
    generate.add_argument("--seed", type=int, default=42)
    generate.add_argument("--count", type=int, default=1)
    generate.add_argument(
        "--engines",
        nargs="+",
        choices=(*environments.ENGINES, "godot", "blender"),
        default=list(environments.ENGINES),
    )
    physical = sub.add_parser("import-capture")
    physical.add_argument("output", type=Path)
    physical.add_argument("capture", type=Path)
    physical.add_argument("calibration", type=Path)
    physical.add_argument("declaration", type=Path)
    sub.add_parser("verify").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "generate":
        result = build(args.output, args.seed, args.count, args.engines)
    elif args.command == "import-capture":
        if args.declaration.stat().st_size > 16384:
            parser.error("Capture declaration exceeds 16 KiB")
        result = import_capture(
            args.output, args.capture, args.calibration, json.loads(args.declaration.read_text())
        )
    else:
        result = verify_pack(args.folder)
    print(encode(result))


if __name__ == "__main__":
    main()
