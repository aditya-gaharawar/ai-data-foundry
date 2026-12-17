"""Generate bounded, replayable CPU episodes for offline training."""

import argparse
import json
import math
import os
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from .manipulation import sort_objects


def reach(seed: int):
    """Planar arm with two unit links, damped joint dynamics and a PD controller."""
    rng = random.Random(seed)
    radius = rng.uniform(0.5, 1.9)
    angle = rng.uniform(-1.5, 1.5)
    goal = [radius * math.cos(angle), radius * math.sin(angle)]
    elbow = math.acos((radius**2 - 2) / 2)
    target = [angle - elbow / 2, elbow]
    q = [0.0, 0.0]
    velocity = [0.0, 0.0]
    trace = []
    dt = 0.025
    for _ in range(140):
        torque = [
            max(-10, min(10, 25 * (desired - current) - 8 * speed))
            for current, desired, speed in zip(q, target, velocity, strict=True)
        ]
        for j in range(2):
            velocity[j] += dt * (torque[j] - 0.5 * velocity[j])
            q[j] += dt * velocity[j]
        tip = [fn(q[0]) + fn(sum(q)) for fn in (math.cos, math.sin)]
        error = math.dist(tip, goal)
        trace.append(
            {"torque": torque, "joints": q.copy(), "velocity": velocity.copy(), "tip": tip, "error": error}
        )
    if error > 0.001:
        raise ValueError("Reach did not converge")
    return {"environment": "arm.reach@1", "seed": seed, "goal": goal, "dt": dt, "steps": trace, "reward": 1}


# D2Q9 lattice, periodic boundaries. Density and velocity are in lattice units.
LATTICE = (
    (0, 0, 4 / 9),
    (1, 0, 1 / 9),
    (-1, 0, 1 / 9),
    (0, 1, 1 / 9),
    (0, -1, 1 / 9),
    (1, 1, 1 / 36),
    (-1, 1, 1 / 36),
    (1, -1, 1 / 36),
    (-1, -1, 1 / 36),
)


def equilibrium(rho, u, v):
    return [
        rho * w * (1 + 3 * d + 4.5 * d * d - 1.5 * (u * u + v * v))
        for x, y, w in LATTICE
        for d in (x * u + y * v,)
    ]


def vortex(seed: int):
    """Decay of an unforced Taylor–Green vortex, relaxation time one."""
    n = 24
    wave = 2 * math.pi / n
    speed = random.Random(seed).uniform(0.01, 0.05)
    cells = []
    for i in range(n * n):
        x, y = (i % n) * wave, (i // n) * wave
        cells.append(equilibrium(1, speed * math.cos(x) * math.sin(y), -speed * math.sin(x) * math.cos(y)))
    trace = []
    for step in range(25):
        mass = energy = 0.0
        field = []
        next_cells = [[0.0] * 9 for _ in cells]
        for i, pop in enumerate(cells):
            rho = sum(pop)
            u = (pop[1] - pop[2] + pop[5] - pop[6] + pop[7] - pop[8]) / rho
            v = (pop[3] - pop[4] + pop[5] + pop[6] - pop[7] - pop[8]) / rho
            mass += rho
            energy += rho * (u * u + v * v) / 2
            if step % 8 == 0:
                field.append([u, v])
            outgoing = equilibrium(rho, u, v)
            for j, (dx, dy, _) in enumerate(LATTICE):
                destination = ((i // n + dy) % n) * n + (i % n + dx) % n
                next_cells[destination][j] = outgoing[j]
        if not math.isclose(mass, n * n, abs_tol=1e-9) or not math.isfinite(energy):
            raise ValueError("Unstable fluid state")
        if field:
            trace.append({"step": step, "density_sum": mass, "kinetic_energy": energy, "velocity": field})
        cells = next_cells
    return {
        "environment": "fluid.vortex@1",
        "seed": seed,
        "width": n,
        "height": n,
        "viscosity": 1 / 6,
        "frames": trace,
    }


ENGINES = {"reach": reach, "vortex": vortex, "sort": sort_objects}


def generate_shard(engine, output, seed, count, workers, rank):
    if not 1 <= count <= 10000 or not 1 <= workers <= min(count, 256) or not 0 <= rank < workers:
        raise ValueError("Require 1–10000 episodes, at most 256 workers and a zero-based rank")
    indices = range(rank, count, workers)
    if len(indices) > 100:
        raise ValueError("Use more workers for at most 100 episodes per shard")
    with TemporaryDirectory(dir=output.parent) as temp:
        path = Path(temp) / "episodes"
        with path.open("x") as stream:
            for index in indices:
                episode = ENGINES[engine](seed + index)
                print(json.dumps(episode, allow_nan=False), file=stream)
        os.link(path, output)
    return len(indices)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=ENGINES)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--rank", type=int, default=0)
    print("Episodes written", generate_shard(**vars(parser.parse_args())))


if __name__ == "__main__":
    main()
