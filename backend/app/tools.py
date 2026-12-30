"""Built-in tools. A tool can only run if the published agent version lists it."""
import ast, operator
from datetime import datetime, timezone

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg}

def calculator(expression: str) -> str:
    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)  # floats overflow quickly, so huge powers cannot hang the server
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.operand))
        raise ValueError("Only arithmetic is allowed")
    if len(expression) > 200:
        raise ValueError("Expression too long")
    return str(walk(ast.parse(expression, mode="eval").body))

def current_time() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

TOOLS = {
    "calculator": (calculator, "Evaluate an arithmetic expression", {"expression": {"type": "string"}}),
    "current_time": (current_time, "Current date and time in UTC", {}),
}

def schema(name):
    _, description, props = TOOLS[name]
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}

def box(names):
    return {n: (schema(n), lambda args, n=n: call(n, args, [n])) for n in names}

def call(name, args, allowed) -> str:
    if name not in allowed or name not in TOOLS:
        return "Error: tool not allowed"
    fn, _, props = TOOLS[name]
    if not isinstance(args, dict) or set(args) != set(props) or not all(isinstance(v, str) for v in args.values()):
        return "Error: invalid arguments"
    try:
        return fn(**args)[:2000]
    except (ValueError, SyntaxError, ArithmeticError, RecursionError) as e:
        return f"Error: {e}"
