#!/usr/bin/env python3
"""Check that the files changed on this branch belong to your role.

Every agent runs this before committing (docs/collaboration.md section 7):

  python3 tools/check_scope.py --role A            # or: make scope ROLE=A
  python3 tools/check_scope.py --role A --list     # what role A owns
  python3 tools/check_scope.py --who p4src/lb.p4   # who owns a path

"Changed" = everything that differs from the merge-base with --base
(default origin/main): commits on this branch, staged and unstaged edits,
and untracked files that are not git-ignored.

Exit code 1 if any changed file belongs to another role, to a human only,
or must never be committed. Contract files (shared interfaces) are allowed
for their owner but print who has to review the PR.
"""
import argparse
import fnmatch
import json
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNERSHIP = os.path.join(REPO, "tools", "ownership.json")


def load_rules(path=OWNERSHIP):
    with open(path) as f:
        return json.load(f)


def rule_for(path, rules):
    for r in rules["rules"]:
        if fnmatch.fnmatchcase(path, r["pattern"]):
            return r
    return None


def git(*args):
    out = subprocess.run(["git", "-C", REPO] + list(args), capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), out.stderr.strip()))
    return [line for line in out.stdout.splitlines() if line]


def changed_files(base):
    """-> (changed tracked files, untracked files)."""
    merge_base = git("merge-base", base, "HEAD")[0]
    tracked = set(git("diff", "--name-only", merge_base))        # commits + working tree
    untracked = set(git("ls-files", "--others", "--exclude-standard"))
    return sorted(tracked | untracked), untracked


def classify(path, role, rules):
    """-> (status, rule); status in ok / contract / foreign / human / forbidden."""
    r = rule_for(path, rules)
    owner = r["owner"]
    if owner == "none":
        return "forbidden", r
    if owner == "human":
        return "human", r
    if owner not in ("any", role):
        return "foreign", r
    return ("contract" if r.get("contract") else "ok"), r


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--role", default=os.environ.get("SDN_ROLE"), choices=list("ABCDE"),
                   help="your role (or set SDN_ROLE)")
    p.add_argument("--base", default="origin/main")
    p.add_argument("--list", action="store_true", help="print the rules for --role")
    p.add_argument("--who", metavar="PATH", help="print the owner of PATH and exit")
    p.add_argument("-v", "--verbose", action="store_true", help="also list files that are ok")
    a = p.parse_args()
    rules = load_rules()

    if a.who:
        r = rule_for(a.who, rules)
        print("%s -> owner %s%s%s" % (a.who, r["owner"],
                                      " [contract, reviewers: %s]" % ",".join(r["reviewers"])
                                      if r.get("contract") else "",
                                      "  (%s)" % r["note"] if r.get("note") else ""))
        return 0
    if not a.role:
        p.error("--role (or SDN_ROLE) is required")
    if a.list:
        for r in rules["rules"]:
            if r["owner"] in (a.role, "any"):
                print("%-45s %s%s" % (r["pattern"], r["owner"],
                                      "  contract" if r.get("contract") else ""))
        return 0

    bad, contracts, n_ok, skipped = [], [], 0, 0
    files, untracked = changed_files(a.base)
    for path in files:
        status, r = classify(path, a.role, rules)
        note = "  (%s)" % r["note"] if r.get("note") else ""
        if status == "forbidden" and path in untracked:
            skipped += 1                      # 沒被追蹤的實驗輸出：只要不 stage 就沒事
            continue
        if status == "ok":
            n_ok += 1
            if a.verbose:
                print("  ok        %s" % path)
        elif status == "contract":
            contracts.append(r)
            print("  CONTRACT  %s  -> PR 要標 ⚠️ 介面變更，reviewers: %s%s"
                  % (path, ", ".join(r["reviewers"]), note))
        else:
            bad.append(path)
            label = {"foreign": "owner %s" % r["owner"], "human": "只有人可以改",
                     "forbidden": "不可以 commit"}[status]
            print("  STOP      %s  -> %s%s" % (path, label, note))
    print("\n%d 個檔案在範圍內%s。" % (n_ok, "" if a.verbose else "（-v 列出）"))
    if skipped:
        print("略過 %d 個未追蹤的輸出檔（results/、run/ 等）。不要 stage 它們；"
              "如果它們一直出現，提醒使用者更新 .gitignore。" % skipped)
    if bad:
        print("%d 個檔案不在角色 %s 的範圍內。不要 commit 這些檔案："
              "把需要的修改寫成 issue 或 PR 留言交給 owner（docs/collaboration.md 第 7 節）。"
              % (len(bad), a.role))
        return 1
    if contracts:
        print("有 contract 檔案：照 docs/collaboration.md 第 2 節走 contract PR。")
    else:
        print("OK：所有修改都在角色 %s 的範圍內。" % a.role)
    return 0


if __name__ == "__main__":
    sys.exit(main())
