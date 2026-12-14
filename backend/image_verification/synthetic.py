"""Procedural civic scenes used to CALIBRATE the verification score.

Real labelled before/after pairs are not distributable with this project, so the
calibration set is generated. What matters is that the generated task is the
*same task* the model has to solve in production:

* one physical scene, photographed twice (different lighting, slightly different
  camera angle);
* the issue is drawn at **identical coordinates** in both photographs;
* "resolved" means the issue was removed, "not resolved" means the very same
  issue is still in the same place, and ``progress`` produces graded partial
  removals (a half-filled pothole, waste partly cleared).

Ground truth is known by construction, so the probability model is fitted and
validated against a real question rather than against scene-to-scene noise.
"""

from __future__ import annotations

import numpy as np
import cv2

SCENE_SIZE = (640, 480)
CATEGORIES = [
    "GARBAGE_MANAGEMENT",
    "ROAD_AND_POTHOLE",
    "DRAINAGE_AND_SEWAGE",
    "STREETLIGHT",
    "WATER_SUPPLY",
    "PUBLIC_PROPERTY_DAMAGE",
    "ILLEGAL_DUMPING",
    "PUBLIC_SANITATION",
    "ELECTRICITY_INFRASTRUCTURE",
    "OTHER_CIVIC",
]
LIGHTING = {"bright": 1.25, "normal": 1.0, "dim": 0.62, "shade": 0.8}
TRASH_COLOURS = [
    (60, 55, 50),
    (35, 90, 45),
    (25, 60, 110),
    (140, 120, 40),
    (20, 20, 20),
    (90, 140, 70),
]


def _background(rng: np.random.Generator, category: str) -> np.ndarray:
    """Textured ground: asphalt for road-ish issues, soil/grass otherwise."""
    height, width = SCENE_SIZE[1], SCENE_SIZE[0]
    if category in ("ROAD_AND_POTHOLE", "DRAINAGE_AND_SEWAGE", "WATER_SUPPLY", "PUBLIC_PROPERTY_DAMAGE"):
        base = np.full((height, width, 3), (118, 118, 122), dtype=np.int16)
        noise = rng.normal(0, 14, (height, width, 1)).astype(np.int16)
        base = np.clip(base + noise, 0, 255).astype(np.uint8)
        for _ in range(90):
            x, y = rng.integers(0, width), rng.integers(0, height)
            length = rng.integers(8, 42)
            shade = int(rng.integers(60, 150))
            cv2.line(base, (int(x), int(y)), (int(x + length), int(y + rng.integers(-6, 6))), (shade, shade, shade), 1)
    else:
        base = np.zeros((height, width, 3), dtype=np.uint8)
        base[:, :] = (96, 110, 84)
        noise = rng.normal(0, 18, (height, width, 1)).astype(np.int16)
        base = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        for _ in range(160):
            x, y = rng.integers(0, width), rng.integers(0, height)
            cv2.circle(base, (int(x), int(y)), int(rng.integers(1, 4)), (int(rng.integers(60, 130)), int(rng.integers(80, 150)), int(rng.integers(50, 110))), -1)
    # a horizon band keeps the scene from looking like pure texture
    cv2.rectangle(base, (0, int(height * 0.72)), (width, height), tuple(int(v * 0.85) for v in base[height // 2, width // 2]), -1)
    return base


def _plan_issue(rng: np.random.Generator, category: str, intensity: float = 1.0) -> list[dict]:
    """Draw the geometry of the issue *once*.

    Separating planning from drawing is what makes the before and after
    photographs show the same physical object: the plan is regenerated from the
    same seed, and only the drawn subset changes when work is (partly) done.
    """
    height, width = SCENE_SIZE[1], SCENE_SIZE[0]
    shapes: list[dict] = []
    count = int(rng.integers(6, 16) * intensity)

    if category in ("GARBAGE_MANAGEMENT", "ILLEGAL_DUMPING", "PUBLIC_SANITATION"):
        for _ in range(count):
            shapes.append(
                {
                    "kind": "blob",
                    "centre": (int(rng.integers(40, width - 40)), int(rng.integers(int(height * 0.45), height - 30))),
                    "axes": (int(rng.integers(12, 46) * intensity), int(rng.integers(8, 26) * intensity)),
                    "angle": float(rng.integers(0, 180)),
                    "colour": TRASH_COLOURS[int(rng.integers(0, len(TRASH_COLOURS)))],
                }
            )
        for _ in range(count // 2):
            start = (int(rng.integers(0, width)), int(rng.integers(int(height * 0.5), height)))
            shapes.append(
                {
                    "kind": "stick",
                    "start": start,
                    "end": (start[0] + int(rng.integers(-40, 40)), start[1] + int(rng.integers(-25, 25))),
                    "colour": TRASH_COLOURS[int(rng.integers(0, 4))],
                    "thickness": int(rng.integers(2, 6)),
                }
            )
    elif category == "ROAD_AND_POTHOLE":
        for _ in range(int(rng.integers(1, 4) * intensity)):
            shapes.append(
                {
                    "kind": "pothole",
                    "centre": (int(rng.integers(80, width - 80)), int(rng.integers(int(height * 0.4), height - 60))),
                    "axes": (int(rng.integers(35, 95) * intensity), int(rng.integers(18, 45) * intensity)),
                    "angle": float(rng.integers(0, 60)),
                }
            )
    elif category == "DRAINAGE_AND_SEWAGE":
        start_x = int(rng.integers(60, width - 200))
        shapes.append(
            {
                "kind": "drain",
                "rect": (start_x, int(height * 0.5), start_x + 170, int(height * 0.92)),
            }
        )
        for _ in range(int(14 * intensity)):
            shapes.append(
                {
                    "kind": "debris",
                    "centre": (start_x + int(rng.integers(0, 170)), int(rng.integers(int(height * 0.52), int(height * 0.9)))),
                    "radius": int(rng.integers(4, 14)),
                }
            )
    elif category == "STREETLIGHT":
        pole_x = int(rng.integers(120, width - 120))
        shapes.append({"kind": "pole", "x": pole_x})
        for _ in range(int(5 * intensity)):
            shapes.append(
                {
                    "kind": "lamp_damage",
                    "centre": (pole_x + int(rng.integers(-14, 14)), int(height * 0.16) + int(rng.integers(-12, 12))),
                    "radius": int(rng.integers(2, 6)),
                }
            )
    elif category == "ELECTRICITY_INFRASTRUCTURE":
        for _ in range(int(rng.integers(1, 4) * intensity)):
            shapes.append(
                {
                    "kind": "electrical_fault",
                    "centre": (int(rng.integers(70, width - 70)), int(rng.integers(int(height * 0.2), int(height * 0.7)))),
                    "axes": (int(rng.integers(8, 24) * intensity), int(rng.integers(5, 15) * intensity)),
                    "angle": float(rng.integers(0, 180)),
                }
            )
    elif category == "WATER_SUPPLY":
        for _ in range(int(rng.integers(1, 3) * intensity)):
            shapes.append(
                {
                    "kind": "puddle",
                    "centre": (int(rng.integers(100, width - 100)), int(rng.integers(int(height * 0.55), height - 40))),
                    "axes": (int(rng.integers(60, 140) * intensity), int(rng.integers(25, 60) * intensity)),
                    "angle": float(rng.integers(0, 180)),
                }
            )
        shapes.append({"kind": "pipe"})
    else:  # public property damage
        for _ in range(int(rng.integers(2, 5) * intensity)):
            x, y = int(rng.integers(60, width - 140)), int(rng.integers(int(height * 0.4), height - 80))
            shapes.append(
                {
                    "kind": "damage",
                    "points": np.array(
                        [
                            [x, y],
                            [x + int(rng.integers(60, 130)), y + int(rng.integers(-20, 20))],
                            [x + int(rng.integers(30, 90)), y + int(rng.integers(30, 80))],
                        ],
                        dtype=np.int32,
                    ),
                }
            )
    return shapes


def _draw_issue(image: np.ndarray, shapes: list[dict], keep_fraction: float = 1.0) -> np.ndarray:
    """Draw the first ``keep_fraction`` of the planned shapes."""
    height, width = image.shape[:2]
    output = image.copy()
    keep = int(round(len(shapes) * max(0.0, min(1.0, keep_fraction))))
    for shape in shapes[:keep]:
        kind = shape["kind"]
        if kind == "blob":
            cv2.ellipse(output, shape["centre"], shape["axes"], shape["angle"], 0, 360, shape["colour"], -1)
            cv2.ellipse(output, shape["centre"], shape["axes"], 0, 0, 360, (40, 40, 40), 1)
        elif kind == "stick":
            cv2.line(output, shape["start"], shape["end"], shape["colour"], shape["thickness"])
        elif kind == "pothole":
            cv2.ellipse(output, shape["centre"], shape["axes"], shape["angle"], 0, 360, (28, 28, 30), -1)
            cv2.ellipse(output, shape["centre"], shape["axes"], 0, 0, 360, (70, 70, 72), 2)
        elif kind == "drain":
            x0, y0, x1, y1 = shape["rect"]
            cv2.rectangle(output, (x0, y0), (x1, y1), (32, 34, 30), -1)
            cv2.rectangle(output, (x0 - 6, y0 - 6), (x1 + 6, y0 + 6), (90, 90, 90), -1)
        elif kind == "debris":
            cv2.circle(output, shape["centre"], shape["radius"], (22, 30, 20), -1)
        elif kind == "pole":
            cv2.line(output, (shape["x"], int(height * 0.15)), (shape["x"], int(height * 0.9)), (70, 72, 78), 7)
            cv2.line(output, (shape["x"], int(height * 0.17)), (shape["x"] + 70, int(height * 0.17)), (70, 72, 78), 5)
            cv2.ellipse(output, (shape["x"] + 74, int(height * 0.19)), (16, 9), 0, 0, 360, (35, 35, 35), -1)
        elif kind == "lamp_damage":
            cv2.circle(output, shape["centre"], shape["radius"], (18, 18, 18), -1)
        elif kind == "electrical_fault":
            cv2.ellipse(output, shape["centre"], shape["axes"], shape["angle"], 0, 360, (28, 26, 24), -1)
            cv2.line(
                output,
                (shape["centre"][0] - shape["axes"][0], shape["centre"][1]),
                (shape["centre"][0] + shape["axes"][0], shape["centre"][1] + 4),
                (75, 58, 40),
                2,
            )
        elif kind == "puddle":
            overlay = output.copy()
            cv2.ellipse(overlay, shape["centre"], shape["axes"], shape["angle"], 0, 360, (150, 175, 205), -1)
            output = cv2.addWeighted(overlay, 0.72, output, 0.28, 0)
        elif kind == "pipe":
            cv2.line(output, (int(width * 0.3), int(height * 0.35)), (int(width * 0.42), int(height * 0.62)), (120, 120, 125), 6)
        elif kind == "damage":
            cv2.fillPoly(output, [shape["points"]], (55, 52, 48))
            cv2.polylines(output, [shape["points"]], True, (120, 120, 120), 2)
    return output


def _lighting(image: np.ndarray, mode: str, rng: np.random.Generator) -> np.ndarray:
    factor = LIGHTING[mode]
    adjusted = np.clip(image.astype(np.float32) * factor, 0, 255)
    height, width = adjusted.shape[:2]
    gradient = np.linspace(1.05, 0.82 if mode != "bright" else 1.0, width, dtype=np.float32)
    adjusted = adjusted * gradient.reshape(1, width, 1)
    if mode in ("dim", "shade"):
        adjusted = adjusted * 0.94 + rng.normal(0, 3, adjusted.shape)
    return np.clip(adjusted, 0, 255).astype(np.uint8)


def _angle(image: np.ndarray, rng: np.random.Generator, max_shift: float = 0.06) -> np.ndarray:
    height, width = image.shape[:2]
    shift = float(rng.uniform(0.0, max_shift)) * width
    tilt = float(rng.uniform(0.0, max_shift)) * height
    source = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    target = np.float32(
        [
            [shift, tilt],
            [width - shift * 0.6, 0],
            [width, height - tilt * 0.4],
            [shift * 0.4, height],
        ]
    )
    matrix = cv2.getPerspectiveTransform(source, target)
    return cv2.warpPerspective(image, matrix, (width, height), borderMode=cv2.BORDER_REPLICATE)


def make_pair(
    category: str,
    *,
    resolved: bool,
    seed: int,
    before_lighting: str = "normal",
    after_lighting: str = "normal",
    intensity: float = 1.0,
    progress: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (before, after) uint8 RGB images of the *same* physical scene.

    ``resolved=True`` removes the issue completely. ``progress`` (0.0-1.0) grades
    the removal instead, which is how partial repairs enter the calibration set.
    """
    rng = np.random.default_rng(seed)
    background = _background(rng, category)
    shapes = _plan_issue(np.random.default_rng(seed * 31 + 7), category, intensity=intensity)

    before = _draw_issue(background, shapes, keep_fraction=1.0)
    before = _lighting(before, before_lighting, rng)
    before = _angle(before, rng)

    removal = 1.0 if resolved else 0.0
    if progress is not None:
        removal = float(max(0.0, min(1.0, progress)))
    after_base = _draw_issue(background, shapes, keep_fraction=1.0 - removal)
    after = _lighting(after_base, after_lighting, rng)
    after = _angle(after, rng)
    return before, after


def write_pair(directory, name: str, before: np.ndarray, after: np.ndarray) -> tuple:
    from pathlib import Path

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    before_path = directory / f"{name}_before.png"
    after_path = directory / f"{name}_after.png"
    cv2.imwrite(str(before_path), cv2.cvtColor(before, cv2.COLOR_RGB2BGR))
    cv2.imwrite(str(after_path), cv2.cvtColor(after, cv2.COLOR_RGB2BGR))
    return before_path, after_path
