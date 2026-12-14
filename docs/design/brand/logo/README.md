# Tether.ai logo kit

<p align="center">
  <img src="svg/tether-lockup.svg" alt="tether.ai" height="72">
</p>

The mark is **one cord between two nodes**: a session moving from one agent to another. The filled node is where it starts, the ring is where it lands. The wordmark is drawn as monoline strokes (the same weight as the cord), so it needs no font.

## Files

| Use | File |
|---|---|
| Mark on light backgrounds | `svg/tether-mark.svg` |
| Mark on dark backgrounds | `svg/tether-mark-on-dark.svg` |
| One-colour mark (print, stamps, dark or light) | `svg/tether-mark-black.svg`, `svg/tether-mark-white.svg` |
| Horizontal lockup (mark + wordmark) | `svg/tether-lockup.svg`, `svg/tether-lockup-on-dark.svg` |
| One-colour lockup | `svg/tether-lockup-black.svg`, `svg/tether-lockup-white.svg` |
| Wordmark only | `svg/tether-wordmark.svg`, `svg/tether-wordmark-on-dark.svg` |
| App icon (rounded tile) | `svg/tether-icon.svg` |
| App icon, square corners (stores, favicons that get masked) | `svg/tether-icon-square.svg` |
| Maskable icon (PWA, mark inside the safe zone) | `svg/tether-icon-maskable.svg` |
| Favicon (bolder strokes for 16 px) | `svg/favicon.svg`, `favicon.ico` (16, 32, 48 px) |
| PNGs | `png/mark/`, `png/icon/` (16 to 1024 px, Apple touch icon 180, maskable 192 and 512), `png/lockup/` (400, 800, 1600 px wide) |
| Social images | `png/social/github-social-preview-1280x640.png`, `png/social/og-image-1200x630.png` |

Pick the file by the **background it sits on**: `-on-dark` for dark surfaces, no suffix for light ones, `-black` or `-white` only when colour is not possible.

## Colours

| Name | Hex | Use |
|---|---|---|
| Brand blue | `#4F7DF3` | Filled node, start of the gradient |
| Brand mint | `#35D0C0` | Ring node, end of the gradient, ".ai" in the wordmark |
| Ink | `#141C27` | Cord and wordmark on light backgrounds |
| Ink (tile top) | `#202B3D` | Top of the app-icon tile gradient |
| Ink (tile bottom) | `#0E141C` | Bottom of the app-icon tile gradient |
| White | `#FFFFFF` | Cord and wordmark on dark backgrounds |

## Rules

- **Clear space:** keep at least the height of the filled node free on every side.
- **Minimum size:** mark 16 px (use `favicon.svg` below 24 px); lockup 96 px wide.
- **Don't** recolour the nodes, stretch or rotate the mark, add shadows or outlines, or place the colour mark on a busy photo.
- **Agent logos** (Claude, Codex, Cursor, OpenCode, Antigravity) belong to their owners and are used only to identify each agent. They live next to this folder, in `docs/design/brand/`.
- The previous logo is in `../legacy/`. Don't use it in new material.

## Regenerating

The SVGs are generated so the proportions stay exact. From this folder:

```bash
python3 source/build.py .          # writes svg/ (edit the geometry in source/build.py, not the SVGs)
uv run --with cairosvg --with pillow python source/export.py .   # writes png/ and favicon.ico
```
