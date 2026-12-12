"""Draw the held-out residuals of the conditional fit."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    with (ROOT / "predictions.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    points = []
    for row in rows:
        before = float(row["held_orbit_only_mas"])
        after = float(row["held_eclipse_mas"])
        group = 0 if row["eclipse"] == "False" else 1 if row["primary_side"] == "True" else 2
        points.append((group, before - after, before, after))
    colors = ("#667687", "#006696", "#b9470a")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="700" viewBox="0 0 900 700" role="img">',
        "<title>Gaia DR4 4883510895115548928. Predicted and measured shifts during eclipses</title>",
        "<desc>Held-out shifts follow the one-to-one line. Subtracting the predicted motion reduces the scatter.</desc>",
        '<rect width="900" height="700" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="16" fill="#12283b">',
    ]

    def label(x, y, text, anchor="start", size=16):
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{text}</text>')

    def line(x1, y1, x2, y2, color="#d9e0e6", dash="none"):
        parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-dasharray="{dash}"/>')

    label(32, 36, "Gaia DR4 4883510895115548928", size=23)
    label(32, 63, "Conditional predictions across five time blocks · 102 transits")
    for i, (x, name) in enumerate([(468, "Outside (80)"), (626, "Primary (15)"), (770, "Secondary (7)")]):
        parts.append(f'<circle cx="{x}" cy="31" r="5" fill="{colors[i]}"/>')
        label(x + 10, 37, name)

    def xpos(x):
        return 98 + (x + 1.15) * 275

    for panel, (top, height, bound, ticks, title) in enumerate(
        [
            (122, 288, 1.6, (-1.5, -1, -0.5, 0, 0.5, 1, 1.5), "Orbit residual before correction (mas)"),
            (
                475,
                132,
                0.33,
                (-0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3),
                "Residual after subtracting the predicted shift (mas)",
            ),
        ]
    ):
        label(98, top - 14, title, size=18)

        def ypos(y, top=top, height=height, bound=bound):
            return top + height * (1 - y / bound) / 2

        for y in ticks:
            line(98, ypos(y), 854, ypos(y), "#8495a3" if y == 0 else "#e0e5eb")
            label(84, ypos(y) + 5, f"{y:g}", "end", 14)
        for x in (-1, -0.5, 0, 0.5, 1, 1.5):
            line(xpos(x), top, xpos(x), top + height)
            if panel:
                label(xpos(x), 631, f"{x:g}", "middle")
        if not panel:
            line(98, ypos(-1.15), 854, ypos(1.6), "#354e61", "6 4")
            label(593, 152, "Equal shifts", size=14)
        for group, x, before, after in sorted(points):
            y = after if panel else before
            assert abs(y) <= bound and -1.15 <= x <= 1.6
            parts.append(
                f'<circle cx="{xpos(x):.2f}" cy="{ypos(y):.2f}" r="{5 if group else 3}" fill="{colors[group]}" fill-opacity="{0.9 if group else 0.47}" stroke="white" stroke-width=".6"/>'
            )
    label(476, 667, "Predicted eclipse displacement along the scan (mas)", "middle", 18)
    parts.append("</g></svg>")
    (ROOT / "displacement.svg").write_text("\n".join(parts) + "\n")


if __name__ == "__main__":
    main()
