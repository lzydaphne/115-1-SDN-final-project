"""The ownership map (tools/ownership.json) must cover the repo and stay valid."""
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import check_scope  # noqa: E402

RULES = check_scope.load_rules()
OWNERS = set(RULES["roles"]) | {"any", "human", "none"}


def test_rules_are_valid():
    for r in RULES["rules"]:
        assert r["owner"] in OWNERS, r
        if r.get("contract"):
            assert r["reviewers"] and set(r["reviewers"]) <= set(RULES["roles"]), r
            assert r["owner"] not in r["reviewers"], r
    assert RULES["rules"][-1]["pattern"] == "*"     # every path has an owner


def test_every_tracked_file_has_an_intended_owner():
    files = subprocess.run(["git", "-C", REPO, "ls-files"], capture_output=True,
                           text=True).stdout.split()
    for path in files:
        r = check_scope.rule_for(path, RULES)
        assert r["owner"] != "none" or path.startswith("third_party/"), path


def test_examples():
    who = lambda p: check_scope.rule_for(p, RULES)["owner"]  # noqa: E731
    assert who("p4src/lb.p4") == "A"
    assert who("controller/failover.py") == "B"
    assert who("workload/collectives.py") == "C"
    assert who("experiments/run_experiment.py") == "D"
    assert who("experiments/configs/t26_ca_asym.json") == "any"
    assert who("experiments/configs/perm2_4x2.json") == "D"
    assert who("docs/report/main.md") == "E"
    assert who("results/x_ecmp/1/flows.csv") == "none"
    assert who("results/README.md") == "D"
    assert who("AGENTS.md") == "human"
    assert check_scope.classify("controller/constants.py", "B", RULES)[0] == "contract"
    assert check_scope.classify("controller/routing.py", "A", RULES)[0] == "foreign"
