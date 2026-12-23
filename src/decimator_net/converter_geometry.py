"""Offline input rectangle from the stock KPA preview helper."""

import struct


def float32(value):
    """Match the native single-precision stores used by the helper."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def input_rectangle(mode, aspect_index, ratios):
    """Return inclusive bounds in input raster pixels, or None for an unknown code."""
    if type(aspect_index) is not int or not 0 <= aspect_index < len(ratios):
        return None
    width, height = mode["width"], mode["height"]
    numerator, denominator = mode["aspect"]
    native = float32(numerator / denominator)
    pixel = float32(native * height / width)
    desired = native if aspect_index == 0 else float32(ratios[aspect_index][0] / ratios[aspect_index][1])
    if desired > native:
        content_width = width
        content_height = 2 * round(float32(width / desired * pixel) / 2)
    elif desired < native:
        content_width = 2 * round(float32(height * desired / pixel) / 2)
        content_height = height
    else:
        content_width, content_height = width, height
    # Native uses unsigned arithmetic. Refuse anomalous bounds in the fixture.
    if not (0 < content_width <= width and 0 < content_height <= height):
        return None
    left, top = (width - content_width) // 2, (height - content_height) // 2
    return {"left": left, "top": top, "right_inclusive": left + content_width - 1,
            "bottom_inclusive": top + content_height - 1}


def output_rectangle(input_mode, output_mode, aspect_index, output_aspect, ratios):
    """Return inclusive output bounds. Fill bounds may extend beyond the raster."""
    if output_aspect not in range(5) or input_rectangle(input_mode, aspect_index, ratios) is None:
        return None
    width, height = output_mode["width"], output_mode["height"]
    native = float32(output_mode["aspect"][0] / output_mode["aspect"][1])
    pixel = float32(native * height / width)
    desired = float32(input_mode["aspect"][0] / input_mode["aspect"][1]) if aspect_index == 0 else float32(
        ratios[aspect_index][0] / ratios[aspect_index][1])
    if output_aspect == 4 or desired == native:
        content_width, content_height = width, height
    elif desired > native:
        if output_aspect == 0:
            content_width = width
            content_height = 2 * round(float32(width / desired * pixel) / 2)
        else:
            content_width = 2 * round(float32(height * desired / pixel) / 2)
            content_height = height
    else:
        if output_aspect == 0:
            content_width = 2 * round(float32(height * desired / pixel) / 2)
            content_height = height
        else:
            content_width = width
            content_height = 2 * round(float32(width / desired * pixel) / 2)
    if content_width <= 0 or content_height <= 0:
        return None
    left, top = position(width - content_width, height - content_height, output_aspect)
    return {"left": left, "top": top, "right_inclusive": left + content_width - 1,
            "bottom_inclusive": top + content_height - 1}


def position(dx, dy, alignment):
    """Native fill alignment uses signed division toward zero."""
    if alignment == 2:
        return 0, 0
    if alignment == 3:
        return dx, dy
    return int(dx / 2), int(dy / 2)


def source_rectangle(input_mode, output_mode, aspect_index, output_aspect, ratios):
    """Return the source crop used by the stock preview."""
    bounds = input_rectangle(input_mode, aspect_index, ratios)
    if bounds is None or output_aspect not in range(5):
        return None
    if output_aspect in (0, 4):
        return bounds
    width, height = input_mode["width"], input_mode["height"]
    native = float32(input_mode["aspect"][0] / input_mode["aspect"][1])
    pixel = float32(native * height / width)
    desired = native if aspect_index == 0 else float32(ratios[aspect_index][0] / ratios[aspect_index][1])
    target = float32(output_mode["aspect"][0] / output_mode["aspect"][1])
    w = bounds["right_inclusive"] - bounds["left"] + 1
    h = bounds["bottom_inclusive"] - bounds["top"] + 1
    if target > desired:
        h = 2 * round(float32(w / target * pixel) / 2)
    elif target < desired:
        w = 2 * round(float32(h * target / pixel) / 2)
    if not 0 < w <= width or not 0 < h <= height:
        return None
    left, top = position(width - w, height - h, output_aspect)
    return {"left": left, "top": top, "right_inclusive": left + w - 1,
            "bottom_inclusive": top + h - 1}


def preview_svg(input_mode, output_mode, input_bounds, source_bounds, output_bounds):
    """Illustrate the calculated bounds with a synthetic raster."""
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 220" role="img">',
             '<title>Illustrative converter geometry</title>',
             '<rect width="900" height="220" fill="#171b22"/>']

    def extent(rect):
        return (rect["left"], rect["top"], rect["right_inclusive"] - rect["left"] + 1,
                rect["bottom_inclusive"] - rect["top"] + 1)

    def grid(width, height):
        lines = [f'<rect width="{width}" height="{height}" fill="#24394b"/>']
        for i in range(1, 8):
            x, y = width*i/8, height*i/8
            lines.append(f'<path d="M{x} 0 V{height} M0 {y} H{width}" '
                         'stroke="#62829b" stroke-width="2" fill="none"/>')
        lines.append(f'<path d="M0 0 L{width} {height} M{width} 0 L0 {height}" '
                     'stroke="#a3bdce" stroke-width="3" fill="none"/>')
        return "".join(lines)

    for index, (title, mode) in enumerate((("Input bounds", input_mode),
                                            ("Source crop", input_mode),
                                            ("Output bounds", output_mode))):
        x = index * 300 + 10
        parts.append(f'<text x="{x}" y="22" fill="#fff" font-size="16">{title}</text>')
        width, height = mode["width"], mode["height"]
        ratio = mode["aspect"][0] / mode["aspect"][1]
        display_w = min(280, 170 * ratio)
        display_h = display_w / ratio
        y = 34 + (170 - display_h) / 2
        dx = x + (280 - display_w) / 2
        parts.append(f'<svg x="{dx}" y="{y}" width="{display_w}" height="{display_h}" '
                     f'viewBox="0 0 {width} {height}" preserveAspectRatio="none" overflow="hidden">')
        if index < 2:
            parts.append(grid(width, height))
            rect = input_bounds if index == 0 else source_bounds
            if rect:
                left, top, w, h = extent(rect)
                parts.append(f'<rect x="{left}" y="{top}" width="{w}" height="{h}" '
                             'fill="none" stroke="#67e8b0" stroke-width="6"/>')
        else:
            parts.append(f'<rect width="{width}" height="{height}" fill="#080a0e"/>')
            if source_bounds and output_bounds:
                sx, sy, sw, sh = extent(source_bounds)
                ox, oy, ow, oh = extent(output_bounds)
                parts.append(f'<svg x="{ox}" y="{oy}" width="{ow}" height="{oh}" '
                             f'viewBox="{sx} {sy} {sw} {sh}" preserveAspectRatio="none" overflow="hidden">'
                             + grid(input_mode["width"], input_mode["height"]) + '</svg>')
        parts.append('</svg>')
    return "".join(parts) + "</svg>"
