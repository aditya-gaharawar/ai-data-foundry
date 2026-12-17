"""Kinematic SCARA sorting with a vertical gripper and collision checks."""

import math
import random
from itertools import combinations

RADIUS = 0.075
CLEARANCE = 0.35


def joints(point):
    x, y, z = point
    r = math.hypot(x, y)
    if not 0.25 <= r <= 1.95 or not 0 <= z <= CLEARANCE:
        raise ValueError("Unreachable target")
    elbow = math.acos((r * r - 2) / 2)
    return (math.atan2(y, x) - elbow / 2, elbow, z)


def tip(q):
    a, b, z = q
    return [math.cos(a) + math.cos(a + b), math.sin(a) + math.sin(a + b), z]


def check_contacts(objects):
    for a, b in combinations(objects.values(), 2):
        if math.dist(a, b) < 2 * RADIUS:
            raise ValueError("Object collision")


def sort_objects(seed: int):
    rng = random.Random(seed)
    names = ["red", "green", "blue"]
    goals = {name: [0.8 + 0.35 * i, 0.55, 0.0] for i, name in enumerate(names)}
    rng.shuffle(names)
    objects = {
        name: [0.8 + 0.35 * i + rng.uniform(-0.06, 0.06), rng.uniform(-0.65, -0.45), 0.0]
        for i, name in enumerate(names)
    }
    initial = objects.copy()
    q = joints([1, 0, CLEARANCE])
    held = None
    steps = []

    def record(action):
        check_contacts(objects)
        steps.append(
            {"action": action, "joints": list(q), "tip": tip(q), "held": held, "objects": objects.copy()}
        )

    def move(point):
        nonlocal q
        start = q
        end = joints(point)
        # Bound each joint increment; transport horizontally only at clearance.
        count = max(1, math.ceil(max(abs(x - y) for x, y in zip(start, end, strict=True)) / 0.04))
        for i in range(1, count + 1):
            fraction = i / count
            q = tuple(a + (b - a) * fraction for a, b in zip(start, end, strict=True))
            if held is not None:
                objects[held] = tip(q)
            record("move")

    record("start")
    for name in names:
        pick = objects[name]
        goal = goals[name]
        move([*pick[:2], CLEARANCE])
        move(pick)
        if math.dist(tip(q), pick) > 1e-8:
            raise ValueError("Missed grasp")
        held = name
        record("grasp")
        move([*pick[:2], CLEARANCE])
        move([*goal[:2], CLEARANCE])
        move(goal)
        if math.dist(objects[name], goal) > 1e-8:
            raise ValueError("Missed placement")
        held = None
        record("release")
        move([*goal[:2], CLEARANCE])
    return {
        "environment": "arm.sort@1",
        "seed": seed,
        "radius": RADIUS,
        "initial": initial,
        "goals": goals,
        "steps": steps,
        "reward": int(all(math.dist(objects[k], v) < 1e-8 for k, v in goals.items())),
    }
