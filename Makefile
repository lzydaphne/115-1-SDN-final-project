# 在 P4 tutorials VM 或 docker/Dockerfile 的 container 裡執行（見 README.md）
P4C      ?= p4c-bm2-ss
BUILD    := build
TOPO     ?= configs/topologies/leafspine_4x2.json
MODE     ?= ecmp
SUDO_PY  := sudo PATH=$(PATH) python3
CFG      ?= experiments/configs/ring_4x2.json

.PHONY: build run smoke exp demo test scope stop clean

build: $(BUILD)/lb.json

$(BUILD)/lb.json: p4src/lb.p4 $(wildcard p4src/include/*.p4)
	mkdir -p $(BUILD)
	$(P4C) --p4v 16 --p4runtime-files $(BUILD)/lb.p4info.txtpb -o $@ p4src/lb.p4

# 互動模式：建網路 + 啟動 controller + Mininet CLI
run: build
	$(SUDO_PY) -m topology.network --topo $(TOPO) --controller --mode $(MODE)

# 非互動連通測試：pingall，有掉包就 exit 1（改到 controller / 拓樸後必跑）
smoke: build
	$(SUDO_PY) -m topology.network --topo $(TOPO) --smoke --mode $(MODE)

# 跑一個完整實驗，結果在 results/
exp: build
	$(SUDO_PY) -m experiments.run_experiment $(CFG) --mode $(MODE)

# 現場 demo：持續的 perm2 流量 + dashboard（http://127.0.0.1:8099/），見 docs/demo.md
demo: build
	$(SUDO_PY) -m experiments.demo

# 不需要 root 的快速檢查
test:
	python3 -m pytest tests -q

# 檢查這個 branch 改到的檔案是否都屬於你的角色（docs/collaboration.md），例：make scope ROLE=A
scope:
	python3 tools/check_scope.py --role $(ROLE)

stop:
	sudo PATH=$(PATH) mn -c

clean:
	rm -rf $(BUILD) run logs
