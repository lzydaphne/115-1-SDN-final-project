#!/usr/bin/env bash
set -euo pipefail

sudo_py=(sudo env "PATH=$PATH" "PYTHONPATH=/home/p4/src/mininet" /home/p4/src/p4dev-python-venv/bin/python3)
sudo_mn=(sudo /home/p4/src/p4dev-python-venv/bin/mn)

exp="${1:-e1}"
retry_bad="${2:-0}"

queue_file="experiments/queue.txt"
ok_file="experiments/ok.jsonl"
bad_file="experiments/bad.jsonl"

# --- E1: ECMP hash collision (lb_mode=0, perm2, 30 seeds) ---
e1_configs=(experiments/configs/perm2_4x2.json)
e1_modes=(ecmp)
e1_seeds=($(seq 1 30))

case "$exp" in
    e1)
        configs=("${e1_configs[@]}")
        modes=("${e1_modes[@]}")
        seeds=("${e1_seeds[@]}")
        ;;
    *)
        echo "Usage: bash $0 {e1|e2|e3|e4} [retry_bad: 0|1]"
        exit 2
        ;;
esac

python3 ./experiments/pending_runs.py \
    --configs "${configs[@]}" \
    --modes "${modes[@]}" \
    --seeds "${seeds[@]}" \
    --retry-bad "$retry_bad" \
    --ok-file "$ok_file" \
    --bad-file "$bad_file" \
    --out "$queue_file"

# --- 讀入 queue.txt (空白分隔的 id) 轉成查詢表 ---
declare -A in_queue=()
if [[ -s "$queue_file" ]]; then
    read -ra ids < "$queue_file"
    for qid in "${ids[@]}"; do
        [[ -z "$qid" ]] && continue
        in_queue["$qid"]=1
    done
fi
"${sudo_mn[@]}" -c
touch "$ok_file" "$bad_file"

# --- 展開 configs x modes x seeds 矩陣，id 從 1 開始 ---
id=0
for cfg in "${configs[@]}"; do
    for mode in "${modes[@]}"; do
        for seed in "${seeds[@]}"; do
            id=$((id + 1))
            if [[ -z "${in_queue[$id]:-}" ]]; then
                continue
            fi

            name="${exp}_id${id}_${mode}_s${seed}"
            echo "[RUN] id=$id cfg=$cfg mode=$mode seed=$seed name=$name"

            run_log="$(mktemp)"
            set +e
            "${sudo_py[@]}" -m experiments.run_experiment "$cfg" --mode "$mode" --seed "$seed" --name "$name" 2>&1 | tee "$run_log"
            rc=${PIPESTATUS[0]}
            set -e

            out_dir="$(
                python3 - "$run_log" <<'PY'
import re, sys
lines = [l.strip() for l in open(sys.argv[1], encoding="utf-8", errors="replace") if l.strip()]
if lines:
    last = lines[-1]
    m = re.search(r"results in (.+)$", last)
    print(m.group(1).strip() if m else last)
PY
            )"
            rm -f "$run_log"

            if [[ "$rc" -eq 0 && -n "$out_dir" ]]; then
                python3 - "$id" "$cfg" "$mode" "$seed" "$out_dir" >> "$ok_file" <<'PY'
import json, sys
print(json.dumps({
    "id": int(sys.argv[1]),
    "configs": sys.argv[2],
    "modes": sys.argv[3],
    "seeds": int(sys.argv[4]),
    "out_dir": sys.argv[5],
}, ensure_ascii=False))
PY
                echo "[OK]  id=$id out_dir=$out_dir -> $ok_file"
            else
                python3 - "$id" "$cfg" "$mode" "$seed" >> "$bad_file" <<'PY'
import json, sys
print(json.dumps({
    "id": int(sys.argv[1]),
    "configs": sys.argv[2],
    "modes": sys.argv[3],
    "seeds": int(sys.argv[4]),
    "out_dir": None,
}, ensure_ascii=False))
PY
                echo "[BAD] id=$id out_dir=None -> $bad_file"
            fi

            "${sudo_mn[@]}" -c
        done
    done
done