"""SQL Server rejects some SQL that SQLite (the test database) accepts. Guard the known traps."""
import re
from pathlib import Path

from sqlalchemy import select, true
from sqlalchemy.dialects import mssql

from app.models import App

SRC = Path(__file__).resolve().parents[1]


def test_no_is_true_comparisons():
    # col.is_(True) compiles to "col IS 1", which SQL Server rejects (Incorrect syntax near '1'). Use col == true().
    bad = []
    for p in list((SRC / "app").rglob("*.py")) + list((SRC / "scripts").rglob("*.py")):
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.is_\((True|False)\)|\.isnot\((True|False)\)|\.is_not\((True|False)\)", line):
                bad.append(f"{p.relative_to(SRC)}:{n}")
    assert not bad, bad


def test_boolean_filter_compiles_for_sql_server():
    sql = str(select(App.id).where(App.active == true(), App.in_production == true()).compile(dialect=mssql.dialect()))
    assert " IS 1" not in sql and "apps.active = 1" in sql
