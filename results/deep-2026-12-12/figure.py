"""Plot pooled prediction errors and the five individual time-block errors."""

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEFT, WIDTH, MAXIMUM = 330, 560, 0.7
INK, MUTED, BLUE, GRID = "#203447", "#8996a4", "#00718b", "#e3e8ee"


def main() -> None:
    primary = json.loads((ROOT / "motion/comparison.json").read_text())
    controls = json.loads((ROOT / "motion/controls.json").read_text())
    panels = [
        (
            "BH-018 / Gaia 4883510895115548928",
            primary,
            [
                ("orbit", "Orbit alone"),
                ("static", "Fixed blend"),
                ("drifting", "Drifting blend"),
                ("moving", "Eclipse motion: Gaia timing"),
                ("optical_moving", "Eclipse motion: ASAS-SN timing"),
                ("ir_split", "Eclipse motion: NEOWISE timing"),
            ],
        ),
        (
            "TYC 9353-516-1 / Gaia 4632931233072288896",
            controls["4632931233072288896"],
            [
                ("orbit_expanded", "Orbit alone, expanded search"),
                ("static_expanded", "Fixed blend, expanded search"),
                ("moving_expanded", "Eclipse motion, expanded search"),
            ],
        ),
        (
            "Gaia 4702006058222771072",
            controls["4702006058222771072"],
            [("orbit", "Orbit alone"), ("drifting", "Drifting blend"), ("moving", "Eclipse motion")],
        ),
    ]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 730" width="1040" height="730">',
        "<title>Predictions of positions withheld in five chronological blocks</title>",
        "<desc>Bars show pooled prediction RMS; dots show the five individual block scores. Smaller errors are better. External timing does not supply independent position measurements.</desc>",
        '<rect width="1040" height="730" fill="white"/>',
        f'<g fill="{INK}" font-family="Arial, sans-serif">',
    ]

    def text(x: float, y: float, label: str, size: int = 14, **attributes: str) -> None:
        extra = " ".join(f'{key.replace("_", "-")}="{value}"' for key, value in attributes.items())
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" {extra}>{escape(label)}</text>')

    text(30, 34, "Do eclipse models predict withheld positions?", 24)
    text(30, 62, "Bars: pooled RMS. Dots: five time blocks. All positions are Gaia measurements.")
    y = 105
    for heading, records, entries in panels:
        text(30, y, heading, 18)
        start = y + 18
        stop = start + len(entries) * 32
        for i in range(8):
            x = LEFT + WIDTH * i / 7
            svg.append(f'<path d="M{x} {start}V{stop}" stroke="{GRID}"/>')
        for key, label in entries:
            y += 32
            row = records[key]
            value = row["pooled_rms_mas"]
            color = BLUE if "moving" in key or key == "ir_split" else MUTED
            text(30, y + 5, label)
            svg.append(
                f'<rect x="{LEFT}" y="{y - 8}" width="{WIDTH * value / MAXIMUM}" height="16" fill="{color}" opacity="0.55"/>'
            )
            for fold in row["folds"]:
                value_fold = fold["rms_mas"]
                if value_fold > MAXIMUM:
                    raise ValueError("A plotted value exceeds the shared axis")
                svg.append(
                    f'<circle cx="{LEFT + WIDTH * value_fold / MAXIMUM}" cy="{y}" r="3.5" fill="{INK}" stroke="white"/>'
                )
            text(920, y + 5, f"{value:.3f}")
        y += 48
    axis = 658
    for i in range(8):
        text(LEFT + WIDTH * i / 7, axis, f"{i / 10:.1f}", text_anchor="middle")
    text(LEFT + WIDTH / 2, axis + 26, "Prediction RMS (milliarcseconds)", text_anchor="middle")
    text(
        30,
        716,
        "Fits are local and conditional on each light-curve template. See the reports for aliases, bounds and model limits.",
        13,
    )
    svg.append("</g></svg>")
    (ROOT / "predictions.svg").write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
