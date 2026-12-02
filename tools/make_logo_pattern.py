"""Draw the repeating "F" logo pattern used as the sign-in page background.

Usage (from the project folder):
    python3 tools/make_logo_pattern.py OUTPUT.svg PAPER_COLOUR LOGO_COLOUR

Example (the default cream/orange theme):
    python3 tools/make_logo_pattern.py finance/static/logo-pattern.svg '#fbecd6' '#ec5c29'

The six theme files in finance/static/ were made with these colour pairs:
    logo-pattern.svg           '#fbecd6' '#ec5c29'   cream with orange
    logo-pattern-orange.svg    '#ec5c29' '#fbecd6'   orange with cream
    logo-pattern-cream.svg     '#f8f5d5' '#d1d066'   cream with olive
    logo-pattern-olive.svg     '#d1d066' '#f8f5d5'   olive with cream
    logo-pattern-blue.svg      '#d4e7f8' '#8b234b'   light blue with burgundy
    logo-pattern-burgundy.svg  '#8b234b' '#d4e7f8'   burgundy with light blue

The output is one square "tile". The browser repeats it to fill the page
(see body.auth in finance/static/style.css). The logos sit on a diagonal grid
whose spacing divides the tile exactly, so the copies line up at the edges
and the seams are invisible.
"""
import math
import sys

# The "F" logo outline: the same two vector paths as the logo() macro in
# finance/templates/base.html. Its centre is roughly at (167, 165).
LOGO = ('<path d="M55 278C68 215 112 108 150 60C180 28 240 18 268 32C292 48 286 100 262 118L172 123'
        'C142 152 108 232 80 280C72 294 52 292 55 278Z"/>'
        '<path d="M94 288C118 232 142 175 170 134L258 129C276 129 276 161 258 163L200 166C192 169 190 183 200 186'
        'L240 188C256 189 256 221 238 221L174 223C152 252 132 280 120 294C111 304 90 300 94 288Z"/>')

ALONG = 230.0    # distance between logos along the 45-degree diagonal (the slant)
ACROSS = ALONG / 2  # distance between neighbouring diagonal rows
SCALE = 0.62     # logo size (1.0 = original size)
TILT = 15.0      # degrees of clockwise rotation, so the stems run along the diagonal


def make_tile(paper, ink):
    # Tile size chosen so the diagonal grid repeats exactly: sqrt(2) * ALONG.
    size = round(math.sqrt(2) * ALONG)
    # Two grid directions at 45 degrees: one along the slant, one across it.
    along = (ALONG / math.sqrt(2), -ALONG / math.sqrt(2))
    across = (ACROSS / math.sqrt(2), ACROSS / math.sqrt(2))
    points = set()
    for n in range(-6, 7):
        for m in range(-12, 13):
            x = n * along[0] + m * across[0]
            y = n * along[1] + m * across[1]
            # Keep logos that touch the tile, including ones hanging over the
            # edges: their cut-off parts continue on the neighbouring tile.
            if -size * 0.6 <= x <= size * 1.6 and -size * 0.6 <= y <= size * 1.6:
                points.add((round(x, 2), round(y, 2)))
    logos = ''.join(
        f'<g transform="translate({x:g} {y:g}) rotate({TILT:g}) scale({SCALE:g}) translate(-167 -165)">{LOGO}</g>'
        for x, y in sorted(points))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
            f'<rect width="{size}" height="{size}" fill="{paper}"/><g fill="{ink}">{logos}</g></svg>\n')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    output, paper, ink = sys.argv[1:]
    with open(output, 'w') as file:
        file.write(make_tile(paper, ink))
