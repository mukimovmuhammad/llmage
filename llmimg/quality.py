"""llmimg.quality — image similarity metrics: PSNR, SSIM and compare()."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Union

import numpy as np
from PIL import Image

__all__ = ["QualityReport", "compare"]

ImageLike = Union[str, Path, Image.Image]


@dataclass
class QualityReport:
    """Quality of image ``b`` compared with reference image ``a``."""

    psnr: float
    ssim: float
    mse: float
    mae: float
    size: tuple

    def to_dict(self) -> dict:
        return asdict(self)

    def __str__(self) -> str:
        psnr = "inf" if math.isinf(self.psnr) else f"{self.psnr:.2f}"
        return (
            f"PSNR {psnr} dB | SSIM {self.ssim:.4f} | "
            f"MSE {self.mse:.2f} | MAE {self.mae:.2f}"
        )


def _as_rgb_array(image: ImageLike) -> np.ndarray:
    if not isinstance(image, Image.Image):
        image = Image.open(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        image = image.convert("RGBA")
        bg = Image.new("RGBA", image.size, (255, 255, 255, 255))
        image = Image.alpha_composite(bg, image)
    return np.asarray(image.convert("RGB"), dtype=np.float64)


def _box_filter(x: np.ndarray, k: int) -> np.ndarray:
    """Mean over every k×k window (valid region) via an integral image."""
    cs = np.pad(x, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)
    s = cs[k:, k:] - cs[:-k, k:] - cs[k:, :-k] + cs[:-k, :-k]
    return s / float(k * k)


def _ssim_channel(x: np.ndarray, y: np.ndarray, k: int = 7, data_range: float = 255.0) -> float:
    k = max(1, min(k, x.shape[0], x.shape[1]))
    if k % 2 == 0 and k > 1:
        k -= 1
    c1 = (0.01 * data_range) ** 2
    c2 = (0.03 * data_range) ** 2
    mu_x = _box_filter(x, k)
    mu_y = _box_filter(y, k)
    mu_x2, mu_y2, mu_xy = mu_x * mu_x, mu_y * mu_y, mu_x * mu_y
    sig_x = np.maximum(_box_filter(x * x, k) - mu_x2, 0.0)
    sig_y = np.maximum(_box_filter(y * y, k) - mu_y2, 0.0)
    sig_xy = _box_filter(x * y, k) - mu_xy
    num = (2.0 * mu_xy + c1) * (2.0 * sig_xy + c2)
    den = (mu_x2 + mu_y2 + c1) * (sig_x + sig_y + c2)
    return float(np.mean(num / den))


def compare(a: ImageLike, b: ImageLike, resize: bool = True) -> QualityReport:
    """Compare two images (paths or PIL images) with PSNR and SSIM.

    Images are converted to RGB. If ``b`` has a different size and
    ``resize=True`` (default) it is resized to ``a``'s size with Lanczos;
    ``resize=False`` raises ``ValueError`` instead. SSIM is the mean over RGB
    channels using an odd uniform window (7×7 by default).
    """
    arr_a = _as_rgb_array(a)
    arr_b = _as_rgb_array(b)
    if arr_a.shape != arr_b.shape:
        if not resize:
            raise ValueError(
                f"image sizes differ: {arr_a.shape[1]}x{arr_a.shape[0]} vs "
                f"{arr_b.shape[1]}x{arr_b.shape[0]}"
            )
        size = (arr_a.shape[1], arr_a.shape[0])
        b_img = Image.fromarray(arr_b.astype(np.uint8)).resize(size, Image.LANCZOS)
        arr_b = np.asarray(b_img, dtype=np.float64)

    diff = arr_a - arr_b
    mse = float(np.mean(diff * diff))
    mae = float(np.mean(np.abs(diff)))
    psnr_val = math.inf if mse == 0 else 10.0 * math.log10((255.0 ** 2) / mse)
    ssim_val = float(
        np.mean([_ssim_channel(arr_a[..., c], arr_b[..., c]) for c in range(3)])
    )
    h, w = arr_a.shape[:2]
    return QualityReport(psnr=psnr_val, ssim=ssim_val, mse=mse, mae=mae, size=(w, h))
