"""Low-level image comparison used to verify that a civic defect was actually fixed.

The verification question is local, not global: *is the defect visible in the
citizen's photograph still visible in the officer's photograph?* Comparing whole
frames with SSIM alone answers the wrong question, because a pothole or a waste
pile covers a few percent of the frame and the unchanged background dominates
every global score.

Pipeline (measured signals are combined at decision time):

1. EXIF-correct, resize and equalise illumination (CLAHE) so exposure differences
   do not read as scene changes.
2. ORB keypoints + RANSAC homography align the "after" photograph into the
   "before" frame, for *both* the grey and the colour image, so a different
   camera angle does not look like a repair.
3. Defect segmentation against a **locally estimated** background (median of the
   neighbourhood), so a dark road, a bright road, shade and sunlight all segment
   the same physical defect. Only the ground plane is considered.
4. **Defect persistence** - how much of the original defect region is still
   defect-like after alignment. This is the primary resolution signal: a filled
   pothole has low persistence, an untouched pothole has high persistence.
5. Change analysis split into *inside the defect region* versus *the rest of the
   scene*, so an unrelated photograph (different place, different day) cannot
   masquerade as a repair.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger("civicmind.vision")

WORK_SIZE = (640, 480)
MIN_MEAN_BRIGHTNESS = 25.0
MAX_MEAN_BRIGHTNESS = 235.0
MIN_SHARPNESS = 18.0

#: Fraction of the frame height ignored when looking for ground defects
#: (sky, foliage, building tops).
GROUND_START = 0.16
#: A defect pixel is darker than this fraction of its local background.
DEFECT_DARK_RATIO = 0.68
#: Absolute darkness that counts as a defect regardless of the background.
DEFECT_ABS_DARK = 46.0
#: Saturated, mid-dark pixels: coloured litter, painted debris, algae.
DEFECT_SATURATION = 150.0
#: Connected components smaller than this are noise, not a defect.
MIN_DEFECT_COMPONENT = 90
#: Grey-level difference that counts as "the scene changed here".
CHANGE_THRESHOLD = 22
#: Dilation applied to the before-defect region before measuring persistence, to
#: absorb the residual error of the homography.
PERSISTENCE_DILATION = 11
ROAD_LOCAL_KERNEL = 51
ROAD_LOCAL_CONTRAST = 18.0


@dataclass
class ProcessedImage:
    name: str
    rgb: np.ndarray
    gray: np.ndarray
    shape: tuple
    mean_brightness: float
    sharpness: float
    quality_flags: list[str] = field(default_factory=list)


@dataclass
class ComparisonMetrics:
    ssim: float
    histogram_correlation: float
    clutter_before: float
    clutter_after: float
    edge_density_before: float
    edge_density_after: float
    change_magnitude: float
    alignment_inliers: int
    alignment_ratio: float
    colour_shift: float
    water_before: float = 0.0
    water_after: float = 0.0
    bright_before: float = 0.0
    bright_after: float = 0.0
    # ---- localised defect analysis (the resolution signal) ---------------- #
    defect_area_before: float = 0.0
    defect_area_after: float = 0.0
    defect_persistence: float = 0.0
    defect_change: float = 0.0
    change_area: float = 0.0
    scene_change_outside_defect: float = 0.0
    scene_ssim_outside: float = 1.0
    overlap_ratio: float = 1.0
    quality_flags: list[str] = field(default_factory=list)

    # ---- convenience ------------------------------------------------------ #
    @property
    def defect_reduction(self) -> float:
        return self.defect_area_before - self.defect_area_after

    def as_dict(self) -> dict:
        return {
            "ssim": round(self.ssim, 4),
            "histogram_correlation": round(self.histogram_correlation, 4),
            "clutter_before": round(self.clutter_before, 4),
            "clutter_after": round(self.clutter_after, 4),
            "edge_density_before": round(self.edge_density_before, 4),
            "edge_density_after": round(self.edge_density_after, 4),
            "change_magnitude": round(self.change_magnitude, 4),
            "alignment_inliers": int(self.alignment_inliers),
            "alignment_ratio": round(self.alignment_ratio, 4),
            "colour_shift": round(self.colour_shift, 4),
            "water_before": round(self.water_before, 4),
            "water_after": round(self.water_after, 4),
            "bright_before": round(self.bright_before, 4),
            "bright_after": round(self.bright_after, 4),
            "defect_area_before": round(self.defect_area_before, 4),
            "defect_area_after": round(self.defect_area_after, 4),
            "defect_reduction": round(self.defect_reduction, 4),
            "defect_persistence": round(self.defect_persistence, 4),
            "defect_change": round(self.defect_change, 4),
            "change_area": round(self.change_area, 4),
            "scene_change_outside_defect": round(self.scene_change_outside_defect, 4),
            "scene_ssim_outside": round(self.scene_ssim_outside, 4),
            "overlap_ratio": round(self.overlap_ratio, 4),
            "quality_flags": list(self.quality_flags),
        }

    def feature_vector(self) -> list[float]:
        """Ordered features consumed by the calibrated probability model."""
        return [
            self.defect_persistence,
            self.defect_area_before,
            self.defect_area_after,
            self.defect_reduction,
            self.defect_change,
            self.change_area,
            self.scene_change_outside_defect,
            self.ssim,
            self.histogram_correlation,
            self.alignment_ratio,
            self.colour_shift,
            self.water_before - self.water_after,
            self.bright_after - self.bright_before,
        ]


FEATURE_NAMES = [
    "defect_persistence",
    "defect_area_before",
    "defect_area_after",
    "defect_reduction",
    "defect_change",
    "change_area",
    "scene_change_outside_defect",
    "ssim",
    "histogram_correlation",
    "alignment_ratio",
    "colour_shift",
    "water_delta",
    "bright_delta",
]


def load_image(path, *, name: str | None = None) -> ProcessedImage:
    """Decode, EXIF-orient, resize and normalise illumination.

    ``path`` may be a filesystem path or an open binary file (the storage layer
    hands back a file object when evidence lives in Supabase Storage).
    """
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
        rgb = np.asarray(image, dtype=np.uint8)

    rgb = cv2.resize(rgb, WORK_SIZE, interpolation=cv2.INTER_AREA)

    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    lightness, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    lightness = clahe.apply(lightness)
    balanced = cv2.cvtColor(cv2.merge([lightness, a_channel, b_channel]), cv2.COLOR_LAB2RGB)

    gray = cv2.cvtColor(balanced, cv2.COLOR_RGB2GRAY)
    mean_brightness = float(gray.mean())
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    flags = []
    if mean_brightness < MIN_MEAN_BRIGHTNESS:
        flags.append("too_dark")
    if mean_brightness > MAX_MEAN_BRIGHTNESS:
        flags.append("overexposed")
    if sharpness < MIN_SHARPNESS:
        flags.append("blurry")

    return ProcessedImage(
        name=str(name if name is not None else path),
        rgb=balanced,
        gray=gray,
        shape=rgb.shape[:2],
        mean_brightness=mean_brightness,
        sharpness=sharpness,
        quality_flags=flags,
    )


def _identity_alignment(
    after: ProcessedImage, before: ProcessedImage
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    size = (before.gray.shape[1], before.gray.shape[0])
    return (
        cv2.resize(after.gray, size, interpolation=cv2.INTER_AREA),
        cv2.resize(after.rgb, size, interpolation=cv2.INTER_AREA),
        np.ones(before.gray.shape, dtype=np.uint8),
    )


def _align(
    before: ProcessedImage, after: ProcessedImage
) -> tuple[np.ndarray, np.ndarray, int, float, np.ndarray]:
    """Estimate a homography so different camera angles can still be compared.

    Returns aligned gray and RGB images, the RANSAC inlier data, and the valid
    overlap mask. Both channels use the same matrix; pixels outside the overlap
    are excluded from comparison rather than treated as black road defects.
    """
    orb = cv2.ORB_create(nfeatures=1500)
    keypoints_before, descriptors_before = orb.detectAndCompute(before.gray, None)
    keypoints_after, descriptors_after = orb.detectAndCompute(after.gray, None)
    if (
        descriptors_before is None
        or descriptors_after is None
        or len(keypoints_before) < 20
        or len(keypoints_after) < 20
    ):
        gray, rgb, overlap = _identity_alignment(after, before)
        return gray, rgb, 0, 0.0, overlap

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    matches = matcher.knnMatch(descriptors_after, descriptors_before, k=2)
    good = [pair[0] for pair in matches if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]
    ratio = len(good) / max(1, min(len(keypoints_before), len(keypoints_after)))
    if len(good) < 12:
        gray, rgb, overlap = _identity_alignment(after, before)
        return gray, rgb, len(good), ratio, overlap

    source = np.float32([keypoints_after[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    target = np.float32([keypoints_before[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, mask = cv2.findHomography(source, target, cv2.RANSAC, 4.0)
    if homography is None or not np.isfinite(homography).all():
        gray, rgb, overlap = _identity_alignment(after, before)
        return gray, rgb, len(good), ratio, overlap

    inliers = int(mask.sum()) if mask is not None else 0
    if inliers < 12:
        gray, rgb, overlap = _identity_alignment(after, before)
        return gray, rgb, inliers, ratio, overlap
    size = (before.gray.shape[1], before.gray.shape[0])
    warped_gray = cv2.warpPerspective(
        after.gray, homography, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    warped_rgb = cv2.warpPerspective(
        after.rgb, homography, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    source_valid = np.ones(after.gray.shape, dtype=np.uint8)
    overlap = cv2.warpPerspective(
        source_valid,
        homography,
        size,
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    if not overlap.any():
        gray, rgb, overlap = _identity_alignment(after, before)
        return gray, rgb, inliers, ratio, overlap
    return warped_gray, warped_rgb, inliers, ratio, overlap


def _ssim_map(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Per-pixel structural similarity map (standard stabilising constants)."""
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a = cv2.GaussianBlur(a, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b, (11, 11), 1.5)
    mu_a_sq, mu_b_sq, mu_ab = mu_a * mu_a, mu_b * mu_b, mu_a * mu_b
    sigma_a_sq = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu_a_sq
    sigma_b_sq = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu_b_sq
    sigma_ab = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu_ab
    numerator = (2 * mu_ab + c1) * (2 * sigma_ab + c2)
    denominator = (mu_a_sq + mu_b_sq + c1) * (sigma_a_sq + sigma_b_sq + c2)
    return numerator / denominator


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Mean structural similarity with the standard stabilising constants."""
    return float(np.mean(_ssim_map(a, b)))


def defect_mask(rgb: np.ndarray, category: str | None = None) -> tuple[np.ndarray, float]:
    """Segment defect-like material relative to its *local* background.

    A defect is anything materially darker than the surface around it (potholes,
    shadows in a hole, wet patches, waste), absolutely very dark, or a strongly
    saturated coloured pile. Using a local median instead of a global threshold is
    what makes the same physical defect segment under sunlight and under shade.
    """
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    _hue, saturation, value = cv2.split(hsv)
    value_f = value.astype(np.float32)
    is_pothole = category == "ROAD_AND_POTHOLE"
    is_streetlight = category == "STREETLIGHT"
    is_overhead_infrastructure = category == "ELECTRICITY_INFRASTRUCTURE"
    local = cv2.medianBlur(value, ROAD_LOCAL_KERNEL if is_pothole else 31).astype(np.float32)
    local = np.maximum(local, 1.0)

    if is_pothole:
        # Real potholes are often darker than their surrounding asphalt without
        # being near-black. A local contrast test catches those while ignoring
        # broad exposure changes across the whole frame.
        relative_dark = (value_f < (local - ROAD_LOCAL_CONTRAST)) & (value_f < 180.0)
    else:
        relative_dark = value_f < (DEFECT_DARK_RATIO * local)
    absolute_dark = value_f < DEFECT_ABS_DARK
    coloured_waste = (
        (saturation > DEFECT_SATURATION) & (value_f < 210.0)
        if not is_pothole
        else np.zeros_like(value_f, dtype=bool)
    )

    mask = (relative_dark | absolute_dark | coloured_waste).astype(np.uint8)
    if is_streetlight:
        # Lamp heads and damaged fittings sit above the road. Keep the upper
        # scene where the reported asset is visible and use smaller components
        # because a failed bulb can occupy only a small patch of the frame.
        mask[: int(mask.shape[0] * 0.08), :] = 0
        mask[int(mask.shape[0] * 0.52) :, :] = 0
    elif not is_overhead_infrastructure:
        # Other civic defects in this verifier are expected on or near ground.
        mask[: int(mask.shape[0] * GROUND_START), :] = 0

    kernel_size = 3 if is_streetlight else 5
    minimum_component = 12 if is_streetlight else MIN_DEFECT_COMPONENT
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    component_count, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, 8)
    cleaned = np.zeros_like(mask)
    for index in range(1, component_count):
        if stats[index, cv2.CC_STAT_AREA] >= minimum_component:
            cleaned[labels == index] = 1

    return cleaned, float(cleaned.mean())


def water_ratio(rgb: np.ndarray, valid_mask: np.ndarray | None = None) -> float:
    """Bluish, moderately saturated bright regions (puddles, leakage)."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue, saturation, value = cv2.split(hsv)
    mask = ((hue >= 95) & (hue <= 135) & (saturation >= 25) & (saturation <= 150) & (value >= 120)).astype(
        np.uint8
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    if valid_mask is not None:
        mask = (mask.astype(bool) & valid_mask.astype(bool)).astype(np.uint8)
        denominator = int(valid_mask.sum())
    else:
        denominator = mask.size
    return float(mask.sum() / max(1, denominator))


def bright_ratio(rgb: np.ndarray, valid_mask: np.ndarray | None = None) -> float:
    """Very bright, low saturation areas: a working lamp, a clean surface."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    _hue, saturation, value = cv2.split(hsv)
    mask = ((value >= 225) & (saturation <= 60)).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    if valid_mask is not None:
        mask = (mask.astype(bool) & valid_mask.astype(bool)).astype(np.uint8)
        denominator = int(valid_mask.sum())
    else:
        denominator = mask.size
    return float(mask.sum() / max(1, denominator))


def edge_density(gray: np.ndarray, valid_mask: np.ndarray | None = None) -> float:
    edges = cv2.Canny(gray, 60, 160)
    if valid_mask is None:
        return float((edges > 0).sum() / edges.size)
    return float(((edges > 0) & valid_mask.astype(bool)).sum() / max(1, int(valid_mask.sum())))


def histogram_correlation(
    before: ProcessedImage, after: ProcessedImage, valid_mask: np.ndarray | None = None
) -> float:
    before_hsv = cv2.cvtColor(before.rgb, cv2.COLOR_RGB2HSV)
    after_hsv = cv2.cvtColor(after.rgb, cv2.COLOR_RGB2HSV)
    score = 0.0
    weights = (0.5, 0.3, 0.2)
    cv_mask = None if valid_mask is None else (valid_mask.astype(np.uint8) * 255)
    for channel, weight in zip(range(3), weights):
        hist_before = cv2.calcHist([before_hsv], [channel], cv_mask, [64], [0, 256])
        hist_after = cv2.calcHist([after_hsv], [channel], cv_mask, [64], [0, 256])
        cv2.normalize(hist_before, hist_before)
        cv2.normalize(hist_after, hist_after)
        score += weight * float(cv2.compareHist(hist_before, hist_after, cv2.HISTCMP_CORREL))
    return max(0.0, min(1.0, score))


def compare(
    before: ProcessedImage, after: ProcessedImage, category: str | None = None
) -> ComparisonMetrics:
    """Measure how much of the reported defect survived into the after photograph."""
    aligned_gray, aligned_rgb, inliers, ratio, overlap = _align(before, after)

    before_gray = before.gray
    if aligned_gray.shape != before_gray.shape:
        aligned_gray = cv2.resize(aligned_gray, (before_gray.shape[1], before_gray.shape[0]))
    if aligned_rgb.shape[:2] != before_gray.shape:
        aligned_rgb = cv2.resize(aligned_rgb, (before_gray.shape[1], before_gray.shape[0]))

    valid = overlap.astype(bool)
    overlap_ratio = float(valid.mean())
    valid_pixels = max(1, int(valid.sum()))

    before_mask, _ = defect_mask(before.rgb, category=category)
    after_mask, _ = defect_mask(aligned_rgb, category=category)
    before_mask = (before_mask.astype(bool) & valid).astype(np.uint8)
    after_mask = (after_mask.astype(bool) & valid).astype(np.uint8)
    defect_before = float(before_mask.sum() / valid_pixels)
    defect_after = float(after_mask.sum() / valid_pixels)

    # --- persistence: how much of the original defect is still there --------- #
    dilation_kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (PERSISTENCE_DILATION, PERSISTENCE_DILATION)
    )
    before_region = cv2.dilate(before_mask, dilation_kernel, iterations=1).astype(bool) & valid
    region_pixels = int(before_region.sum())
    if region_pixels >= 150:
        persistence = float((after_mask.astype(bool) & before_region).sum() / region_pixels)
    else:
        # Nothing defect-like was found in the citizen photograph.
        persistence = 0.0

    # --- change analysis, split inside / outside the defect region ---------- #
    diff = cv2.absdiff(before_gray, aligned_gray)
    diff_blurred = cv2.GaussianBlur(diff, (5, 5), 0)
    changed = diff_blurred > CHANGE_THRESHOLD
    change_area = float((changed & valid).sum() / valid_pixels)
    change_magnitude = float(diff[valid].mean() / 255.0) if valid.any() else 0.0

    outside = valid & ~before_region
    if region_pixels >= 150:
        defect_change = float(diff_blurred[before_region].mean() / 255.0)
        scene_change_outside = float(diff_blurred[outside].mean() / 255.0) if outside.any() else 0.0
    else:
        defect_change = 0.0
        scene_change_outside = change_magnitude

    ssim_pixels = _ssim_map(before_gray, aligned_gray)
    ssim_value = float(ssim_pixels[valid].mean()) if valid.any() else 0.0
    scene_ssim_outside = (
        float(ssim_pixels[outside].mean()) if region_pixels >= 150 and outside.any() else ssim_value
    )

    mean_before = float(before.rgb[valid].mean(axis=0).sum()) if valid.any() else 0.0
    mean_after = float(aligned_rgb[valid].mean(axis=0).sum()) if valid.any() else 0.0
    colour_shift = float(min(1.0, abs(mean_before - mean_after) / 765.0))

    flags = list({*before.quality_flags, *after.quality_flags})
    # A low match *ratio* with a healthy number of inliers means a well aligned
    # scene with plenty of texture, not two different places. Only flag overlap
    # when the geometry genuinely could not be recovered.
    if inliers < 12 or overlap_ratio < 0.60:
        flags.append("low_scene_overlap")
    if change_magnitude < 0.004:
        flags.append("identical_images")
    if region_pixels < 150:
        flags.append("no_defect_detected_before")
    if scene_ssim_outside < 0.35 and region_pixels >= 150:
        # The two photographs barely share a scene; a "fix" cannot be judged.
        flags.append("different_scene")

    return ComparisonMetrics(
        ssim=ssim_value,
        histogram_correlation=histogram_correlation(
            before,
            ProcessedImage(
                name=after.name,
                rgb=aligned_rgb,
                gray=aligned_gray,
                shape=after.shape,
                mean_brightness=after.mean_brightness,
                sharpness=after.sharpness,
                quality_flags=after.quality_flags,
            ),
            valid,
        ),
        clutter_before=defect_before,
        clutter_after=defect_after,
        edge_density_before=edge_density(before_gray, valid),
        edge_density_after=edge_density(aligned_gray, valid),
        change_magnitude=change_magnitude,
        alignment_inliers=inliers,
        alignment_ratio=ratio,
        colour_shift=colour_shift,
        water_before=water_ratio(before.rgb, valid),
        water_after=water_ratio(aligned_rgb, valid),
        bright_before=bright_ratio(before.rgb, valid),
        bright_after=bright_ratio(aligned_rgb, valid),
        defect_area_before=defect_before,
        defect_area_after=defect_after,
        defect_persistence=persistence,
        defect_change=defect_change,
        change_area=change_area,
        scene_change_outside_defect=scene_change_outside,
        scene_ssim_outside=scene_ssim_outside,
        overlap_ratio=overlap_ratio,
        quality_flags=sorted(set(flags)),
    )
