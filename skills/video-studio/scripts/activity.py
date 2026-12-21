"""Find local visual accents without adding cuts or guessing what changed."""

import math

import numpy as np
from PIL import Image, ImageDraw


class CellMotion:
    """Keep nine numbers per frame, and small review images only for short windows."""

    def __init__(self, duration):
        self.thumb = [] if duration <= 16 else None
        self.last = None
        self.scores = []

    def add(self, image):
        cells = np.asarray(image.resize((90, 54), Image.Resampling.BOX), dtype=np.int16)
        cells = cells.reshape(3, 18, 3, 30, 3)
        change = np.zeros(9)
        if self.last is not None:
            change = abs(cells - self.last).mean(axis=(1, 3, 4)).ravel() / 255
        self.scores.append(change)
        self.last = cells
        if self.thumb is not None:
            small = image.copy()
            small.thumbnail((176, 100), Image.Resampling.BILINEAR)
            self.thumb.append(small)

    def review(self, start, fps, boundaries, peaks, out):
        if len(self.scores) < 2:
            return []
        cells = np.asarray(self.scores)
        # Uniform full-frame changes cancel. Raise the threshold for continuing motion.
        common = np.median(cells, axis=1)
        strength = cells.max(axis=1) - common
        # A flash ending on a textured frame can leave a large spatial residual.
        # Reject if a majority of cells changed by a quarter of the RGB range.
        strength[common >= 0.25] = 0
        r = max(1, round(0.25 * fps))
        nearby = np.lib.stride_tricks.sliding_window_view(
            np.pad(strength, r, mode="edge"), 2 * r + 1
        )
        gate = 0.055 + 1.5 * np.median(nearby, axis=1)
        for t in boundaries:
            # Exclude samples within 100 ms of existing boundaries before peak suppression.
            # Local boundary times have already been rounded to four decimal places.
            pad = 0.1 + 0.00005
            lo, hi = math.ceil((t - pad) * fps), math.floor((t + pad) * fps)
            strength[max(0, lo) : hi + 1] = 0
        indices = peaks(strength, gate, max(1, math.ceil(0.14 * fps)))
        events = []
        for i in indices:
            row, col = divmod(int(cells[i].argmax()), 3)
            events.append(
                {
                    "time_s": round(start + int(i) / fps, 4),
                    "row": row + 1,
                    "column": col + 1,
                    "strength": round(float(strength[i]), 4),
                }
            )
        if events and self.thumb:
            selected = sorted(
                sorted(range(len(events)), key=lambda k: -events[k]["strength"])[:12]
            )
            sheet = Image.new("RGB", (740, 136 * ((len(selected) + 1) // 2)), "#10141d")
            draw = ImageDraw.Draw(sheet)
            for j, k in enumerate(selected):
                e = events[k]
                e["pair"] = j + 1
                x, y = 370 * (j % 2), 136 * (j // 2)
                for offset in [0, 1]:
                    pic = self.thumb[indices[k] - 1 + offset]
                    sheet.paste(
                        pic, (x + 92 + offset * 182 - pic.width // 2, y + 54 - pic.height // 2)
                    )
                draw.text(
                    (x + 5, y + 111),
                    f"{j + 1:02d}   {e['time_s']:09.3f} s    row {e['row']} / col {e['column']}",
                    fill="#f4efe7",
                )
            sheet.save(out / "accents.jpg", quality=93)
        return events
