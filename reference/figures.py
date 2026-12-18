"""Draw the crossover and synthetic benchmark figures from the replay data."""

from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from scripts.d5_crossover import stored_fraction


def save_svg(fig, path):
    with path.open("w", encoding="utf-8", newline="\n") as output:
        fig.savefig(output, format="svg", metadata={"Date": None})
    plt.close(fig)


def render_figures(output, theory, empirical):
    with plt.rc_context({"svg.hashsalt": "qcwms-benchmark"}):
        draw_crossover(output / "query_crossover.svg", theory)
        draw_empirical(output / "synthetic_benchmark.svg", empirical)


def draw_crossover(path, theory):
    fig, (powers, finite) = plt.subplots(1, 2, figsize=(10, 4.8), layout="constrained")
    fig.suptitle("Conditional IM-1 crossover for one verified find request")
    groups = (
        ("Candidate region", "#007275", "o"),
        ("Exponent tie", "#a46300", "s"),
        ("Other grid cells", "#5c6370", "x"),
    )
    points = [row for row in theory["power"] if stored_fraction(row["reuse"]) == 0]
    buckets = {name: [] for name, _, _ in groups}
    for row in points:
        if "Q_OVER_RAM_POSSIBLE" in row["labels"]:
            group = "Candidate region"
        elif row["equality_boundary"]:
            group = "Exponent tie"
        else:
            group = "Other grid cells"
        buckets[group].append((float(stored_fraction(row["beta"])),
                               float(stored_fraction(row["alpha"]))))
    for name, color, marker in groups:
        x, y = zip(*buckets[name], strict=True)
        powers.scatter(x, y, color=color, marker=marker, label=name)
    powers.plot([0, 1], [1, 0.5], color="#5c6370", linestyle="--", linewidth=1)
    powers.set(xlabel="Sparsity exponent β", ylabel="Support exponent α",
               title="Leading powers with reuse exponent r = 0")
    powers.legend(loc="lower right", fontsize=8)

    styles = (("AF-1", "o"), ("AF-2", "s"), ("AF-3", "^"), ("Rectangular control", "D"))
    for family, marker in styles:
        points = [row for row in theory["finite"]
                  if (row.get("family_sequence") or "Rectangular control") == family]
        finite.scatter([row["N_image"] for row in points], [
            float(stored_fraction(row["quantum_image_queries"]) /
                  stored_fraction(row["best_classical_image_queries"]))
            for row in points
        ], alpha=0.7, marker=marker, label=family)
    finite.axhline(1, color="#5c6370", linestyle="--", linewidth=1, label="Query tie")
    finite.set(xscale="log", yscale="log", xlabel="Image pixels",
               ylabel="Quantum / best named classical image queries",
               title=f"{len(theory['finite'])} comparable finite cases")
    finite.legend(fontsize=8)
    save_svg(fig, path)


def draw_empirical(path, empirical):
    methods = {
        "SINGLE_SCALE_HV_RESPONSE": "Single-scale H/V",
        "MULTISCALE_ENERGY": "Multiscale energy",
        "SCALE_MULTIPLICATION": "Scale multiplication",
        "CROSS_SCALE_CORRELATION": "Cross-scale correlation",
        "WTMM_MAXIMA_LINE": "WTMM reference",
        "MATCHED_DISCRETE_MAXIMA_CHAIN": "QCWMS",
        "SOBEL": "Sobel",
        "CANNY": "Canny",
    }
    cases = empirical["method_metrics"]
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    ax.barh(list(methods.values()), [mean(case[key] for case in cases) for key in methods],
            color=["#007275" if name == "QCWMS" else "#63788e" for name in methods.values()])
    ax.set(xlabel="Mean tolerant F1", xlim=(0, 1),
           title=f"Exploratory synthetic benchmark · {len(cases)} cases across two synthetic scenes")
    ax.invert_yaxis()
    save_svg(fig, path)
