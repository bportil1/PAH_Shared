"""WCS-07: packaged read-only matrix contract, independent of editor."""
import re
from pah_shared import static_asset


def luminance(hex_color):
    channels = [int(hex_color[i:i+2], 16)/255 for i in (1,3,5)]
    return sum(w * (c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)
               for c,w in zip(channels, (.2126,.7152,.0722)))


def test_paired_opaque_palette_contrast():
    css = static_asset('readonly_matrix.css').read_text(encoding='utf-8')
    colors = re.findall(r'--pah-matrix-fill: (#[0-9a-f]{6}); --pah-matrix-ink: (#[0-9a-f]{6});',css)
    assert len(colors) == 11
    for bg, fg in colors:
        low, high = sorted((luminance(bg), luminance(fg)))
        assert (high+.05)/(low+.05) >= 4.5, (bg, fg)
    assert 'readonly_matrix' not in static_asset('matrix.css').read_text(encoding='utf-8')
