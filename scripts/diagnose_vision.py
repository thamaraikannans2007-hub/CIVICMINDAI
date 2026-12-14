"""Diagnostic: do the verification metrics separate resolved from unresolved pairs?"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

import numpy as np  # noqa: E402

from image_verification import synthetic  # noqa: E402
from image_verification.vision import compare, load_image  # noqa: E402

rows = []
with tempfile.TemporaryDirectory() as temp_dir:
    for category in synthetic.CATEGORIES:
        for resolved in (True, False):
            for seed in range(3):
                before, after = synthetic.make_pair(
                    category, resolved=resolved, seed=seed * 17 + 3, intensity=1.0
                )
                before_path, after_path = synthetic.write_pair(
                    Path(temp_dir), f"{category}_{resolved}_{seed}", before, after
                )
                metrics = compare(load_image(before_path), load_image(after_path))
                rows.append((category, resolved, metrics))

print(f"{'category':26s} {'resolved':9s} {'clut_b':>7s} {'clut_a':>7s} {'edge_b':>7s} {'edge_a':>7s} {'ssim':>6s} {'chg':>6s} {'align':>6s}")
for category, resolved, m in rows:
    print(
        f"{category:26s} {str(resolved):9s} {m.clutter_before:7.3f} {m.clutter_after:7.3f} "
        f"{m.edge_density_before:7.3f} {m.edge_density_after:7.3f} {m.ssim:6.3f} "
        f"{m.change_magnitude:6.3f} {m.alignment_ratio:6.3f}"
    )

resolved_rows = [m for _, r, m in rows if r]
unresolved_rows = [m for _, r, m in rows if not r]
for name, fn in (
    ("clutter_after", lambda m: m.clutter_after),
    ("clutter_delta", lambda m: m.clutter_before - m.clutter_after),
    ("edge_delta", lambda m: m.edge_density_before - m.edge_density_after),
    ("ssim", lambda m: m.ssim),
    ("change", lambda m: m.change_magnitude),
):
    a = np.array([fn(m) for m in resolved_rows])
    b = np.array([fn(m) for m in unresolved_rows])
    print(f"{name:14s} resolved mean={a.mean():.4f} sd={a.std():.4f} | unresolved mean={b.mean():.4f} sd={b.std():.4f}")
