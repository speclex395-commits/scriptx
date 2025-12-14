import sympy as sp
import re

try:
    from mathpix import mathpix
except:
    mathpix = None  # fallback if API isn't installed

def extract_formula(text: str) -> str:
    # Detect formulas like "P = F/A"
    formula_pattern = r"[A-Za-z0-9\*\+\-/\^\(\)=]+"
    match = re.search(formula_pattern, text.replace(" ", ""))
    return match.group(0) if match else ""

def latex_from_mathpix(image):
    if not mathpix:
        return None
    try:
        r = mathpix.latex({"src": image})
        return r.get("latex", None)
    except:
        return None

def parse_sympy(expr_str: str):
    try:
        return sp.sympify(expr_str)
    except:
        return None
