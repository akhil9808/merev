import re

# Canonical capability required by this generated provider.
required_capability = "tool_execute"

_MAX_EXPRESSION_LENGTH = 512
_MAX_TOKENS = 128

_NUMBER_RE = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
_TOKEN_RE = re.compile(r"\d+(?:\.\d*)?|\.\d+|[()+\-*/]")


def _tokenize(expression):
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise ValueError("Expression too long")

    expression = expression.strip()

    if not expression:
        raise ValueError("Empty expression")

    # Whitespace is allowed around operators and parentheses, but
    # numbers/tokens must never be joined by whitespace.
    if re.search(r"(?<=\d)\s+(?=\d)", expression):
        raise ValueError("Invalid whitespace between numbers")

    compact = re.sub(r"\s+", "", expression)

    if not compact:
        raise ValueError("Empty expression")

    tokens = _TOKEN_RE.findall(compact)

    if "".join(tokens) != compact:
        raise ValueError("Invalid characters in expression")

    if len(tokens) > _MAX_TOKENS:
        raise ValueError("Too many tokens")

    return tokens


def _number(token):
    if not _NUMBER_RE.fullmatch(token):
        raise ValueError("Invalid number")

    if "." in token:
        return float(token)

    return int(token)


def _apply(values, operator):
    if operator in ("u-", "u+"):
        if not values:
            raise ValueError("Invalid unary operator")

        value = values.pop()

        if operator == "u-":
            values.append(-value)
        else:
            values.append(value)

        return

    if len(values) < 2:
        raise ValueError("Invalid expression")

    right = values.pop()
    left = values.pop()

    if operator == "+":
        values.append(left + right)
    elif operator == "-":
        values.append(left - right)
    elif operator == "*":
        values.append(left * right)
    elif operator == "/":
        if right == 0:
            raise ZeroDivisionError("Division by zero")
        values.append(left / right)
    else:
        raise ValueError("Unsupported operator")


def _evaluate(expression):
    tokens = _tokenize(expression)

    values = []
    operators = []

    precedence = {
        "+": 1,
        "-": 1,
        "*": 2,
        "/": 2,
        "u+": 3,
        "u-": 3,
    }

    expecting_value = True

    for token in tokens:
        if _NUMBER_RE.fullmatch(token):
            if not expecting_value:
                raise ValueError("Missing operator")

            values.append(_number(token))
            expecting_value = False

        elif token in ("+", "-"):
            if expecting_value:
                operator = "u+" if token == "+" else "u-"

                while (
                    operators
                    and operators[-1] != "("
                    and precedence[operators[-1]] > precedence[operator]
                ):
                    _apply(values, operators.pop())

                operators.append(operator)
            else:
                operator = token

                while (
                    operators
                    and operators[-1] != "("
                    and precedence[operators[-1]] >= precedence[operator]
                ):
                    _apply(values, operators.pop())

                operators.append(operator)
                expecting_value = True

        elif token in ("*", "/"):
            if expecting_value:
                raise ValueError("Invalid operator placement")

            operator = token

            while (
                operators
                and operators[-1] != "("
                and precedence[operators[-1]] >= precedence[operator]
            ):
                _apply(values, operators.pop())

            operators.append(operator)
            expecting_value = True

        elif token == "(":
            if not expecting_value:
                raise ValueError("Missing operator before '('")

            operators.append(token)
            expecting_value = True

        elif token == ")":
            if expecting_value:
                raise ValueError("Invalid ')'")

            while operators and operators[-1] != "(":
                _apply(values, operators.pop())

            if not operators:
                raise ValueError("Unmatched ')'")

            operators.pop()
            expecting_value = False

        else:
            raise ValueError("Unsupported token")

    if expecting_value:
        raise ValueError("Incomplete expression")

    while operators:
        if operators[-1] == "(":
            raise ValueError("Unmatched '('")

        _apply(values, operators.pop())

    if len(values) != 1:
        raise ValueError("Invalid expression")

    return values[0]


def run(input_data):
    try:
        result = _evaluate(str(input_data))
        return str(result)
    except ZeroDivisionError:
        return "[ERROR] Division by zero"
    except Exception as exc:
        return f"[ERROR] {exc}"
