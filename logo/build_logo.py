"""Turn the AI-generated mascot raster into clean, path-only SVG artwork.

Pipeline
1. split the flattened artwork into its flat colour regions
2. extract sub-pixel contours, smooth them adaptively (flat runs are
   relaxed, corners such as the hair flick stay sharp)
3. orient every loop by nesting depth so the default non-zero winding
   reproduces the source fill (no reliance on fill-rule="evenodd")
4. fit each contour with as few cubic beziers as the error budget allows
5. stack the regions silhouette -> skin -> hair -> band -> cup -> ink

Outputs are written into logo/ and logo/icon-composer/.
"""
import json
import re
import sys

import cv2
import numpy as np
from lxml import etree
from PIL import Image
from scipy import ndimage

sys.path.insert(0, "logo")
import fitcurve  # noqa: E402

SRC = "logo/source.webp"
OUT = "logo"
ICON_DIR = "logo/icon-composer"
UP = 4  # supersampling before contour extraction

COLORS = {
    "ink": "#1f201d",
    "hair": "#3c393c",
    "skin": "#fce7dc",
    "band": "#9e9ea2",
    "blue": "#0a63fd",
}
PALETTE = {
    "ink": (31, 32, 29),
    "hair": (60, 57, 60),
    "skin": (252, 231, 220),
    "band": (158, 158, 162),
    "blue": (10, 99, 253),
}
ORDER = ["silhouette", "skin", "hair", "band", "blue", "ink"]
NS = "http://www.w3.org/2000/svg"


def labelled_regions():
    im = Image.open(SRC).convert("RGBA")
    a = np.array(im).astype(np.float32)
    rgb, al = a[..., :3], a[..., 3]
    names = list(PALETTE)
    P = np.array([PALETTE[n] for n in names], np.float32)
    idx = ((rgb[..., None, :] - P) ** 2).sum(-1).argmin(-1)
    fg = al > 160
    masks = {n: ((idx == i) & fg).astype(np.uint8) for i, n in enumerate(names)}
    masks["silhouette"] = ndimage.binary_closing(
        ndimage.binary_fill_holes(al > 160), np.ones((5, 5))).astype(np.uint8)
    ys, xs = np.where(al > 160)
    return masks, (xs.min(), ys.min(), xs.max(), ys.max())


def clean(m, min_area=40):
    m = ndimage.binary_opening(m, np.ones((3, 3)))
    lab, n = ndimage.label(m)
    if n:
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        keep = np.zeros(n + 1, bool)
        keep[1:] = sizes >= min_area
        m = keep[lab]
    return m.astype(np.uint8)


def contours(mask, blur=1.2):
    f = ndimage.gaussian_filter(mask.astype(np.float32), blur)
    big = cv2.resize(f, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
    big = (big > 0.5).astype(np.uint8)
    cs, _ = cv2.findContours(big, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    loops = []
    for c in cs:
        if abs(cv2.contourArea(c)) / (UP * UP) < 12:
            continue
        loops.append(c[:, 0, :].astype(np.float64) / UP)
    return loops


def signed_area(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def inside(pt, poly):
    x, y = pt
    x1, y1 = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x1, -1), np.roll(y1, -1)
    straddle = (y1 > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = (x2 - x1) * (y - y1) / (y2 - y1) + x1
    crossings = int(np.count_nonzero(straddle & (x < xint)))
    return crossings % 2 == 1


def analyse(mask):
    """Return loops, signed areas and nesting depths of one region."""
    loops = contours(clean(mask))
    areas = [signed_area(l) for l in loops]
    depths = []
    for i, loop in enumerate(loops):
        probe = loop[len(loop) // 2]
        depths.append(sum(1 for j, other in enumerate(loops)
                          if j != i and inside(probe, other)))
    return loops, areas, depths


def oriented(loops, areas, depths, keep=None):
    """Even depth counter-clockwise, odd depth clockwise -> non-zero fill."""
    out = []
    for loop, area, depth in zip(loops, areas, depths):
        if keep is not None and depth not in keep:
            continue
        if (area > 0) != (depth % 2 == 0):
            loop = loop[::-1]
        out.append(np.ascontiguousarray(loop))
    return out


def fit(loops, error, smooth, step):
    d = []
    for pts in loops:
        segs = fitcurve.fit_loop(pts, error=error, smooth=smooth, step=step)
        d.append(fitcurve.segments_to_d(segs))
    return "".join(d)


def build_paths(error=0.4, smooth=2.2, step=1.4):
    """Layered shapes with holes (smallest file, exact outlines)."""
    masks, bbox = labelled_regions()
    paths = {}
    for name in ORDER:
        loops, areas, depths = analyse(masks[name])
        paths[name] = fit(oriented(loops, areas, depths), error, smooth, step)
    return paths, bbox


def build_flat_paths(error=0.4, smooth=2.2, step=1.4):
    """Same artwork with no holes anywhere: every shape is one simple loop,
    so importers that flatten subpaths cannot invent stray geometry."""
    masks, bbox = labelled_regions()
    skin = ndimage.binary_fill_holes(clean(masks["skin"])).astype(np.uint8)
    detail = {}
    loops, areas, depths = analyse(masks["ink"])
    # depth 2 inside the ink network == eyes, brows, nose, mouth
    detail["ink"] = (loops, areas, depths, {2})
    sources = {
        "silhouette": masks["silhouette"],
        "skin": skin,
        "hair": masks["hair"],
        "band": masks["band"],
        "blue": masks["blue"],
    }
    paths = {}
    for name in ORDER:
        if name == "ink":
            loops, areas, depths, keep = detail["ink"]
            paths[name] = fit(oriented(loops, areas, depths, keep),
                              error, smooth, step)
            continue
        loops, areas, depths = analyse(sources[name])
        paths[name] = fit(oriented(loops, areas, depths, {0}),
                          error, smooth, step)
    return paths, bbox


def svg_root(viewbox, width=None, height=None, label=None):
    root = etree.Element(f"{{{NS}}}svg", nsmap={None: NS})
    root.set("viewBox", viewbox)
    if width is not None:
        root.set("width", str(width))
        root.set("height", str(height))
    if label:
        root.set("role", "img")
        root.set("aria-label", label)
    return root


def add_paths(parent, paths, colors, prefix=""):
    for key in ORDER:
        p = etree.SubElement(parent, f"{{{NS}}}path")
        p.set("id", f"{prefix}{key}")
        p.set("fill", colors[key])
        p.set("d", paths[key])


def halo_path(ring, error=0.4, smooth=2.2, step=1.4):
    """Outline path of the silhouette grown by `ring` units (a keyline)."""
    masks, _ = labelled_regions()
    r = max(1, int(round(ring)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    grown = cv2.dilate(masks["silhouette"], k)
    loops, areas, depths = analyse(grown)
    return fit(oriented(loops, areas, depths, {0}), error, smooth, step)


def svg_doc(paths, viewbox, width, height, colors, title, desc, halo=None):
    root = svg_root(viewbox, width, height, title)
    etree.SubElement(root, f"{{{NS}}}title").text = title
    etree.SubElement(root, f"{{{NS}}}desc").text = desc
    if halo:
        p = etree.SubElement(root, f"{{{NS}}}path")
        p.set("id", "halo")
        p.set("fill", "#ffffff")
        p.set("d", halo)
    add_paths(root, paths, colors)
    return etree.tostring(root, pretty_print=True, xml_declaration=False).decode()


def bake(d, scale, tx, ty):
    """Apply translate+scale to the coordinate pairs of a path string."""
    state = {"i": 0}

    def repl(m):
        v = float(m.group(0))
        out = v * scale + (tx if state["i"] % 2 == 0 else ty)
        state["i"] += 1
        return f"{out:.1f}"

    return re.sub(r"-?\d+\.?\d*", repl, d)


def art_scale(size, inset=0.78):
    _, (x0, y0, x1, y1) = LABELLED
    return inset * min(size / (x1 - x0), size / (y1 - y0))


def place(paths, size, inset=0.78):
    """Scale/centre the artwork inside a square icon canvas."""
    _, (x0, y0, x1, y1) = LABELLED
    art_w, art_h = x1 - x0, y1 - y0
    scale = inset * min(size / art_w, size / art_h)
    tx = (size - art_w * scale) / 2 - x0 * scale
    ty = (size - art_h * scale) / 2 - y0 * scale
    return {k: bake(d, scale, tx, ty) for k, d in paths.items()}


def fit_artwork(paths, colors, size, name, label, inset=0.78, halo=None):
    """Square, background-free artwork placed for an icon canvas."""
    shapes = dict(paths)
    if halo:
        shapes["halo"] = halo
    placed = place(shapes, size, inset)
    root = svg_root(f"0 0 {size} {size}", size, size, label)
    if halo:
        p = etree.SubElement(root, f"{{{NS}}}path")
        p.set("id", f"{name}-halo")
        p.set("fill", "#ffffff")
        p.set("d", placed.pop("halo"))
    add_paths(root, placed, colors, prefix=f"{name}-")
    return etree.tostring(root, pretty_print=True, xml_declaration=False).decode()


def main():
    global LABELLED
    paths, bbox = build_paths()
    LABELLED = (None, bbox)
    json.dump(paths, open("/tmp/paths_final.json", "w"))

    x0, y0, x1, y1 = bbox
    pad = 10
    w, h = (x1 - x0) + 2 * pad, (y1 - y0) + 2 * pad
    vb = f"{x0 - pad:.0f} {y0 - pad:.0f} {w:.0f} {h:.0f}"

    color = dict(COLORS)
    color["silhouette"] = COLORS["ink"]
    open(f"{OUT}/mascot-logo.svg", "w").write(svg_doc(
        paths, vb, w, h, color,
        "Headset mascot logo",
        "Vector mascot mark: smiling face with dark hair, grey headband, "
        "blue ear cup and microphone boom."))

    mono = {k: "#ffffff" for k in COLORS}
    mono.update({"ink": COLORS["ink"], "hair": COLORS["ink"],
                 "blue": "#ffffff", "silhouette": COLORS["ink"]})
    open(f"{OUT}/mascot-logo-mono.svg", "w").write(svg_doc(
        paths, vb, w, h, mono,
        "Headset mascot logo (single colour)",
        "Single-colour version of the headset mascot mark."))

    # keyline versions: white ring around the mark so it works on dark
    ring = 20
    halo = halo_path(ring)
    pad2 = ring + 12
    w2, h2 = (x1 - x0) + 2 * pad2, (y1 - y0) + 2 * pad2
    vb2 = f"{x0 - pad2:.0f} {y0 - pad2:.0f} {w2:.0f} {h2:.0f}"
    open(f"{OUT}/mascot-logo-halo.svg", "w").write(svg_doc(
        paths, vb2, w2, h2, color,
        "Headset mascot logo with white keyline",
        "Colour mark with a white outline so it stays legible on dark backgrounds.",
        halo=halo))
    open(f"{OUT}/mascot-logo-mono-halo.svg", "w").write(svg_doc(
        paths, vb2, w2, h2, mono,
        "Headset mascot logo, single colour with white keyline",
        "Single-colour mark with a white outline for dark backgrounds.",
        halo=halo))

    # app-icon tile (rounded cream plate baked in)
    icon = 1024
    root = svg_root(f"0 0 {icon} {icon}", icon, icon, "Headset mascot app icon")
    etree.SubElement(root, f"{{{NS}}}title").text = "Headset mascot app icon"
    etree.SubElement(root, f"{{{NS}}}desc").text = (
        "App-icon tile: the mascot centred on a rounded cream square.")
    bg = etree.SubElement(root, f"{{{NS}}}rect")
    bg.set("width", str(icon))
    bg.set("height", str(icon))
    bg.set("rx", "224")
    bg.set("fill", "#fdf3ec")
    add_paths(root, place(paths, icon), color, prefix="icon-")
    open(f"{OUT}/mascot-icon.svg", "w").write(
        etree.tostring(root, pretty_print=True, xml_declaration=False).decode())

    # Icon Composer: square, transparent artwork layers.
    # flat = no holes anywhere in the geometry, safest for app importers
    flat, _ = build_flat_paths()
    json.dump(flat, open("/tmp/paths_flat.json", "w"))
    open(f"{ICON_DIR}/mascot-layer.svg", "w").write(
        fit_artwork(flat, color, 1024, "art", "Headset mascot artwork"))
    open(f"{ICON_DIR}/mascot-layer-mono.svg", "w").write(
        fit_artwork(flat, mono, 1024, "art", "Headset mascot artwork"))
    open(f"{ICON_DIR}/mascot-layer-outlines.svg", "w").write(
        fit_artwork(paths, color, 1024, "art", "Headset mascot artwork"))
    ring_icon = 24 / art_scale(1024)
    halo_icon = halo_path(ring_icon)
    open(f"{ICON_DIR}/mascot-layer-mono-halo.svg", "w").write(
        fit_artwork(flat, mono, 1024, "art", "Headset mascot artwork",
                    halo=halo_icon))
    open(f"{ICON_DIR}/mascot-layer-halo.svg", "w").write(
        fit_artwork(flat, color, 1024, "art", "Headset mascot artwork",
                    halo=halo_icon))
    open(f"{ICON_DIR}/background.svg", "w").write(
        f'<svg xmlns="{NS}" viewBox="0 0 1024 1024" width="1024" height="1024">'
        f'<rect width="1024" height="1024" fill="#fdf3ec"/></svg>\n')
    open(f"{ICON_DIR}/background-dark.svg", "w").write(
        f'<svg xmlns="{NS}" viewBox="0 0 1024 1024" width="1024" height="1024">'
        f'<rect width="1024" height="1024" fill="#1c1c1e"/></svg>\n')

    print("layered path chars:", sum(len(v) for v in paths.values()))
    print("flat path chars:", sum(len(v) for v in flat.values()))
    print("viewBox:", vb)


LABELLED = None

if __name__ == "__main__":
    main()
