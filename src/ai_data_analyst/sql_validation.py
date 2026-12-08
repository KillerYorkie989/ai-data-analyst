"""AST-based validation of user SQL (SQLGlot, DuckDB dialect).

Defense in depth: this is the first layer. DuckDB itself is also locked down
(external access disabled, configuration locked) in database.py.
"""

import sqlglot
from sqlglot import exp


class UnsafeQueryError(ValueError):
    """Raised with a user-safe reason when a query is rejected."""


# Structural node types a read-only analytical SELECT may contain.
# Anything not listed (Command, Set, Pragma, Copy, Create, Insert, Attach, ...) is rejected.
_STRUCTURAL_NODE_NAMES = (
    "Select",
    "Union",
    "Intersect",
    "Except",
    "With",
    "CTE",
    "TableAlias",
    "Table",
    "Subquery",
    "Alias",
    "Column",
    "Identifier",
    "Literal",
    "Null",
    "Boolean",
    "Star",
    "Paren",
    "Tuple",
    "Distinct",
    "From",
    "Join",
    "Where",
    "Group",
    "Having",
    "Qualify",
    "Order",
    "Ordered",
    "Limit",
    "Offset",
    "Window",
    "WindowSpec",
    "Partition",
    "Filter",
    "DataType",
    "DataTypeParam",
    "Interval",
    "Neg",
    "Not",
    "And",
    "Or",
    "Is",
    "In",
    "Between",
    "Like",
    "ILike",
    "EQ",
    "NEQ",
    "GT",
    "GTE",
    "LT",
    "LTE",
    "Add",
    "Sub",
    "Mul",
    "Div",
    "Mod",
    "DPipe",
    "Escape",
    "Var",
)
# Missing classes are skipped, which fails closed: a construct we cannot name is rejected.
STRUCTURAL_NODE_TYPES = tuple(
    getattr(exp, name) for name in _STRUCTURAL_NODE_NAMES if hasattr(exp, name)
)

# Scalar/aggregate/window functions permitted in analytical queries (lower-case names).
ALLOWED_FUNCTIONS = frozenset(
    {
        # aggregates
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "median",
        "stddev",
        "variance",
        # math
        "round",
        "abs",
        "floor",
        "ceil",
        "ceiling",
        "sqrt",
        "power",
        "pow",
        "ln",
        "log",
        "log10",
        "exp",
        "greatest",
        "least",
        # string
        "lower",
        "upper",
        "trim",
        "ltrim",
        "rtrim",
        "length",
        "substring",
        "substr",
        "concat",
        "replace",
        # null / conditional / casting
        "coalesce",
        "nullif",
        "if",
        "case",
        "cast",
        "try_cast",
        # date
        "date_trunc",
        "timestamp_trunc",  # sqlglot rewrites date_trunc on DuckDB output
        "extract",
        "year",
        "month",
        "day",
        "quarter",
        "date_diff",
        # window
        "row_number",
        "rank",
        "dense_rank",
        "lag",
        "lead",
    }
)


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.this).lower()
    return node.sql_name().lower()


def validate_query(sql: str, table_name: str) -> str:
    """Parse and validate a single read-only SELECT. Returns regenerated, normalized SQL.

    The caller must execute the returned string, not the original input, so that
    comments and other text outside the validated AST cannot reach DuckDB.
    """
    if not sql or not sql.strip():
        raise UnsafeQueryError("Enter a SQL query.")

    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeQueryError("The SQL could not be parsed.") from exc
    if len(statements) != 1:
        raise UnsafeQueryError("Submit exactly one SQL statement.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise UnsafeQueryError("Only read-only SELECT queries are allowed.")

    allowed_tables = {table_name.lower()}
    for cte in tree.find_all(exp.CTE):
        allowed_tables.add(cte.alias_or_name.lower())

    for node in tree.walk():
        if isinstance(node, exp.Func):
            if _function_name(node) not in ALLOWED_FUNCTIONS:
                raise UnsafeQueryError(f"Function not allowed: {_function_name(node)}()")
        elif isinstance(node, exp.Table):
            _check_table(node, allowed_tables)
        elif not isinstance(node, STRUCTURAL_NODE_TYPES):
            raise UnsafeQueryError(f"SQL construct not allowed: {type(node).__name__}")

    return tree.sql(dialect="duckdb")


def _check_table(node: exp.Table, allowed_tables: set[str]) -> None:
    if not isinstance(node.this, exp.Identifier):
        raise UnsafeQueryError("Table functions and file access are not allowed.")
    if node.args.get("db") or node.args.get("catalog"):
        raise UnsafeQueryError("Only the registered dataset table may be queried.")
    if node.name.lower() not in allowed_tables:
        raise UnsafeQueryError(f"Unknown table: {node.name}")
