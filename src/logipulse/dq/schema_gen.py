"""Sinh dbt/models/marts/_marts_contract.yml (dbt tests) từ contracts/marts_contract.yml.

Chạy: python -m logipulse.dq.schema_gen  (kết quả được commit; test đơn vị kiểm tra file luôn đồng bộ với contract).
"""
from __future__ import annotations

import yaml

from logipulse.config import DBT_DIR, contract

OUT = DBT_DIR / "models" / "marts" / "_marts_contract.yml"
HEADER = "# TỰ SINH từ contracts/marts_contract.yml bởi logipulse.dq.schema_gen - không sửa tay.\n"


def build_schema() -> dict:
    c = contract("marts")
    models = []
    for name, spec in c["tables"].items():
        cols: dict[str, dict] = {col: {"name": col, "description": s.get("desc", "")}
                                 for col, s in spec["columns"].items()}
        tests: list = []
        pk = spec["pk"]
        if len(pk) == 1:
            cols[pk[0]].setdefault("data_tests", []).extend(["unique", "not_null"])
        else:
            tests.append({"unique_combination": {"arguments": {"columns": pk}}})
            for k in pk:
                cols[k].setdefault("data_tests", []).append("not_null")
        for col in spec.get("not_null", []):
            t = cols[col].setdefault("data_tests", [])
            if "not_null" not in t:
                t.append("not_null")
        for col, ref in spec.get("fk", {}).items():
            rt, rc = ref.split(".")
            cols[col].setdefault("data_tests", []).append(
                {"relationships": {"arguments": {"to": f"ref('{rt}')", "field": rc}}})
        for col, vals in spec.get("accepted", {}).items():
            cols[col].setdefault("data_tests", []).append(
                {"accepted_values": {"arguments": {"values": vals}}})
        for col, (lo, hi) in spec.get("range", {}).items():
            cols[col].setdefault("data_tests", []).append(
                {"value_between": {"arguments": {"min_value": lo, "max_value": hi}}})
        if "expected_row_count" in spec:
            tests.append({"row_count_equals": {"arguments": {"expected": spec["expected_row_count"]}}})
        m = {"name": name, "description": spec.get("grain", ""), "columns": list(cols.values())}
        if tests:
            m["data_tests"] = tests
        models.append(m)
    return {"version": 2, "models": models}


def render() -> str:
    return HEADER + yaml.safe_dump(build_schema(), allow_unicode=True, sort_keys=False, width=120)


def main() -> None:
    OUT.write_text(render(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
