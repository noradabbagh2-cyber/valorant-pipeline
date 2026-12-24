"""Answer the question and draw the chart.   Usage: python analyze.py

Rule, written down before seeing any results: 9-3 is cursed only if teams lose
that lead more often than they lose an 8-4 lead.
"""
import argparse
import math
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent


def wilson(hits, total, z=1.96):
    """95% confidence interval for a rate. Stays sensible for small groups."""
    rate = hits / total
    middle = (rate + z * z / (2 * total)) / (1 + z * z / total)
    spread = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total**2)) / (1 + z * z / total)
    return max(0.0, middle - spread), min(1.0, middle + spread)


def halftime_table(conn):
    return conn.execute((HERE / "halftime.sql").read_text()).fetchall()


def is_cursed(rows):
    rates = {halftime: rate for halftime, _, _, rate in rows}
    return rates["9-3"] > rates["8-4"]


def draw(rows, path):
    ink, muted, grid = "#0b0b0b", "#52514e", "#e1e0d9"
    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=200, facecolor="#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    for x, (halftime, maps, comebacks, rate) in enumerate(rows):
        low, high = wilson(comebacks, maps)
        ax.bar(x, rate * 100, width=0.6, color="#2a78d6" if halftime == "9-3" else "#b5b4ad")
        ax.plot([x, x], [low * 100, high * 100], color=muted, linewidth=1.2)
        ax.text(x, high * 100 + 1, f"{rate:.1%}\n{maps:,} maps", ha="center", va="bottom",
                color=ink, fontsize=9, fontweight="bold" if halftime == "9-3" else "normal")
    ax.set_xticks(range(len(rows)), [row[0] for row in rows])
    ax.set_ylim(0, max(wilson(c, n)[1] for _, n, c, _ in rows) * 100 + 8)
    ax.yaxis.set_major_formatter(lambda value, _: f"{value:.0f}%")
    ax.set_xlabel("Halftime score", color=muted)
    ax.set_ylabel("Maps the halftime leader lost", color=muted)
    ax.set_title("How often does the halftime leader lose the map?", loc="left", color=ink,
                 fontweight="bold", pad=12)
    ax.grid(axis="y", color=grid, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=muted)
    ax.spines[:].set_visible(False)
    fig.text(0.99, 0.01, "Thin lines: 95% confidence interval", ha="right", color=muted, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Comeback rate by halftime score")
    parser.add_argument("--db", default=HERE / "valorant.db")
    parser.add_argument("--chart", default=HERE / "comeback_rate.png")
    args = parser.parse_args()
    results = halftime_table(sqlite3.connect(args.db))
    print("halftime   maps  comebacks    rate   95% interval")
    for halftime, maps, comebacks, rate in results:
        low, high = wilson(comebacks, maps)
        print(f"{halftime:>8} {maps:>6} {comebacks:>10} {rate:>7.1%}   {low:.1%} to {high:.1%}")
    print("\nIs 9-3 lost more often than 8-4?", "Yes, cursed" if is_cursed(results) else "No curse")
    draw(results, args.chart)
    print("Chart saved to", args.chart)
