#!/usr/bin/env python3
"""term_shot.py <evidence.txt> <out.png> — render captured terminal text as a dark-theme PNG."""
import sys
import textwrap
from pathlib import Path


def main():
    if len(sys.argv) != 3:
        print("Usage: term_shot.py <evidence.txt> <out.png>", file=sys.stderr)
        sys.exit(1)

    evidence_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])

    if not evidence_path.exists():
        print(f"File not found: {evidence_path}", file=sys.stderr)
        sys.exit(1)

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow not installed. Run: pip install Pillow", file=sys.stderr)
        sys.exit(1)

    # Read evidence file
    text = evidence_path.read_text(errors='replace')
    lines = text.splitlines()

    # Extract header info (first 3 lines starting with #)
    header_lines = []
    body_lines = []
    for line in lines:
        if line.startswith('#') and len(header_lines) < 5:
            header_lines.append(line)
        else:
            body_lines.append(line)

    # Find an installed monospace font
    import subprocess
    font_path = None
    try:
        fc_out = subprocess.check_output(['fc-list', ':spacing=mono', '--format=%{file}\n'],
                                          stderr=subprocess.DEVNULL, text=True)
        for f in fc_out.strip().splitlines():
            if f.endswith(('.ttf', '.otf')):
                font_path = f.strip()
                break
    except (FileNotFoundError, OSError):
        pass

    font_size = 13
    font = None
    if font_path:
        try:
            font = ImageFont.truetype(font_path, font_size)
        except (OSError, ValueError):
            font = None

    if font is None:
        font = ImageFont.load_default()

    # Wrap lines at 120 columns, max 60 lines (head 30 + tail 30)
    MAX_COLS = 120
    MAX_LINES = 60
    wrapped = []
    for line in body_lines:
        if len(line) > MAX_COLS:
            wrapped.extend(textwrap.wrap(line, MAX_COLS) or [''])
        else:
            wrapped.append(line)

    if len(wrapped) > MAX_LINES:
        omitted = len(wrapped) - MAX_LINES
        wrapped = wrapped[:30] + [f'... {omitted} lines omitted ...'] + wrapped[-30:]

    all_lines = header_lines + [''] + wrapped

    # Measure
    dummy_img = Image.new('RGB', (1, 1))
    dummy_draw = ImageDraw.Draw(dummy_img)
    try:
        bbox = dummy_draw.textbbox((0, 0), 'A', font=font)
        char_w = bbox[2] - bbox[0]
        char_h = bbox[3] - bbox[1] + 2
    except (AttributeError, TypeError):
        char_w, char_h = 8, 16

    pad = 16
    img_w = MAX_COLS * char_w + 2 * pad
    img_h = len(all_lines) * char_h + 2 * pad + char_h  # extra for header

    # Colors: dark theme
    bg_color = (30, 30, 30)
    text_color = (220, 220, 220)
    header_color = (100, 200, 100)
    omit_color = (180, 120, 60)

    img = Image.new('RGB', (img_w, img_h), bg_color)
    draw = ImageDraw.Draw(img)

    y = pad
    for i, line in enumerate(all_lines):
        color = header_color if i < len(header_lines) else text_color
        if 'lines omitted' in line:
            color = omit_color
        try:
            draw.text((pad, y), line[:MAX_COLS], font=font, fill=color)
        except (TypeError, OSError):
            pass
        y += char_h

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))
    print(f"Saved: {out_path}")

if __name__ == '__main__':
    main()
