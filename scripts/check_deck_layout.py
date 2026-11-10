"""Check a built deck for layout defects we cannot see without a renderer.

    python scripts/check_deck_layout.py reports/presentation_v2_NOV10.pptx

There is no LibreOffice on this machine, so slides cannot be rendered to images and
inspected. These are the defects that matter and that the file itself can be asked
about:

1. STRETCHED PICTURES. A picture placed at an aspect ratio different from the image's
   own is distorted. Charts distorted this way misrepresent their own geometry.
2. OVERLAPPING SHAPES. Two text frames occupying the same rectangle means one is drawn
   over the other.
3. SHAPES OFF THE SLIDE, or running under the footer and slide number.

Reports every finding with the slide number and the measurements, and exits non-zero if
anything is found, so it can gate a build.
"""
from __future__ import annotations

import io
import sys

from PIL import Image
from pptx import Presentation
from pptx.util import Emu

ASPECT_TOLERANCE = 0.02      # 2 per cent, below which no one can see it
FOOTER_TOP_IN = 6.88         # the footer and slide number live below this
OVERLAP_AREA_TOLERANCE = 0.02   # square inches, ignores hairline touching


def inches(v) -> float:
    return Emu(v).inches if v is not None else 0.0


def rect(sh) -> tuple[float, float, float, float]:
    x, y = inches(sh.left), inches(sh.top)
    return x, y, x + inches(sh.width), y + inches(sh.height)


def overlap_area(a, b) -> float:
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return dx * dy if dx > 0 and dy > 0 else 0.0


def has_text(sh) -> bool:
    return sh.has_text_frame and sh.text_frame.text.strip() != ""


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "reports/presentation_v2_NOV10.pptx"
    prs = Presentation(path)
    sw, sh_ = inches(prs.slide_width), inches(prs.slide_height)
    print(f"{path}\n{len(prs.slides.__iter__.__self__._sldIdLst)} slides, "
          f"{sw:.2f} x {sh_:.2f} inches\n")
    problems = []

    for n, slide in enumerate(prs.slides, start=1):
        boxes = []
        for sh in slide.shapes:
            if sh.left is None or sh.top is None:
                continue
            r = rect(sh)

            if sh.shape_type == 13 or sh.__class__.__name__ == "Picture":
                try:
                    im = Image.open(io.BytesIO(sh.image.blob))
                    native = im.width / im.height
                except Exception:
                    native = None
                drawn = (r[2] - r[0]) / (r[3] - r[1]) if r[3] > r[1] else 0
                if native and abs(drawn - native) / native > ASPECT_TOLERANCE:
                    pct = 100 * (drawn - native) / native
                    problems.append(
                        f"slide {n}: picture stretched {pct:+.1f}% "
                        f"(drawn {drawn:.3f}, native {native:.3f}, "
                        f"{r[2]-r[0]:.2f}x{r[3]-r[1]:.2f} in). "
                        f"Height for this width should be {(r[2]-r[0])/native:.2f} in")

            if r[0] < -0.01 or r[1] < -0.01 or r[2] > sw + 0.01 or r[3] > sh_ + 0.01:
                problems.append(f"slide {n}: shape off the slide, "
                                f"({r[0]:.2f},{r[1]:.2f})-({r[2]:.2f},{r[3]:.2f})")

            label = (sh.text_frame.text.strip().split("\n")[0][:42]
                     if has_text(sh) else sh.__class__.__name__)
            # The footer and the slide number are meant to be down there.
            if r[3] > FOOTER_TOP_IN and "COMP 5630" not in label and len(label) > 3:
                problems.append(f"slide {n}: {label!r} runs to {r[3]:.2f} in, "
                                f"under the footer at {FOOTER_TOP_IN}")
            if has_text(sh) or sh.has_table or sh.__class__.__name__ == "Picture":
                boxes.append((label, r))

        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                area = overlap_area(a[1], b[1])
                if area > OVERLAP_AREA_TOLERANCE:
                    problems.append(
                        f"slide {n}: {a[0]!r} overlaps {b[0]!r} by {area:.2f} sq in")

    if problems:
        print(f"{len(problems)} layout problems\n")
        for p in problems:
            print("  " + p)
        return 1
    print("no layout problems found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
