import ast
import operator
import re

NUMERIC = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def names(formula: str) -> list[str]:
    return [node.id for node in ast.walk(ast.parse(formula, mode="eval")) if isinstance(node, ast.Name)]


def evaluate(formula: str, values: dict[str, str] | None = None) -> float:
    return _evaluate(ast.parse(formula, mode="eval").body, values or {})


def amount(value: float) -> str:
    return f"{value:,.2f}".removesuffix(".00")


def _evaluate(node: ast.AST, values: dict[str, str]) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        match = NUMERIC.search(values.get(node.id) or "")
        if match is None:
            raise ValueError(f"{node.id} has no numeric value")
        return float(match.group().replace(",", ""))
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.left, values), _evaluate(node.right, values))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.operand, values))
    raise ValueError("Only numbers, field names, + - * / and parentheses are supported")
