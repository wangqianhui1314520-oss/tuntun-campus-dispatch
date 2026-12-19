"""Immutable server-side product boundaries. No decisions use client input."""
from __future__ import annotations
import json
from pathlib import Path

# Order creation, negotiation and settlement form one transactional unit.
ORDERS = frozenset({"dispatch", "escrow"})
FEATURES = {
    "all": ORDERS | {"guard", "credit", "lab", "diary"},
    "11": ORDERS | {"credit"},  # 结算后完成双方互评（手册 #11）。
    "12": frozenset({"guard"}),
    "13": ORDERS,
    "14": ORDERS | {"credit"},
    "15": ORDERS | {"lab"},
    "16": ORDERS | {"diary"},
}


def validate(value):
    if not isinstance(value, str) or value not in FEATURES:
        raise ValueError("版本必须是 all、11、12、13、14、15 或 16。")
    return value


def read_edition(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return validate(data.get("id") if isinstance(data, dict) else None)


EDITION = read_edition(Path(__file__).with_name("edition.json"))


def default_port(demo, edition=EDITION):
    number = validate(edition)
    return (8200 if demo else 8300) + (10 if number == "all" else int(number))


def permits(features, action):
    """Gate module commands, including optional AI routes and matching labs."""
    area, _, op = action.partition("/")
    if area == "insight":
        if op not in {"escrow", "diary"}:
            raise ValueError("未知操作。")
        return op in features
    if area == "dispatch" and op not in {"prefs", "parse"}:
        return "lab" in features and op in {"begin", "run"}
    return area in features

