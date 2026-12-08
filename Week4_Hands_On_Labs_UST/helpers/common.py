"""Shared bits: imports, chart style, and a 'say' printer for plain-English takeaways."""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import labkit as L  # noqa: E402,F401
import numpy as np  # noqa: F401
import pandas as pd
import matplotlib.pyplot as plt

pd.set_option("display.max_colwidth", 100)
pd.set_option("display.width", 200)
plt.rcParams.update({"figure.figsize": (8, 4), "axes.grid": True, "grid.alpha": .3,
                     "axes.spines.top": False, "axes.spines.right": False})

try:
    from IPython.display import display, Markdown
except ImportError:          # running outside Jupyter
    display = print
    Markdown = str


def say(text: str):
    """Print a takeaway line, rendered as Markdown in Jupyter."""
    display(Markdown("👉 " + text))


def pct(x: float) -> str:
    return f"{x:.0%}"
