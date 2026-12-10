# P4 開發環境：p4c + bmv2 (simple_switch_grpc) + Mininet + P4Runtime Python 套件
# 以 p4lang 官方 Docker Hub image 為基礎（都是 Ubuntu 24.04）。
# 建置與使用方式見 docker/README.md。
FROM p4lang/p4c:latest AS p4c

FROM p4lang/behavioral-model:latest
ENV DEBIAN_FRONTEND=noninteractive

# p4c-bm2-ss 只動態連結 libstdc++/libc，可以直接搬過來
COPY --from=p4c /usr/local/bin/p4c /usr/local/bin/p4c-bm2-ss /usr/local/bin/
COPY --from=p4c /usr/local/share/p4c /usr/local/share/p4c

RUN apt-get update && apt-get install -y --no-install-recommends \
        mininet iproute2 iputils-ping net-tools ethtool tcpdump iperf3 \
        make sudo procps psmisc cpp \
    && rm -rf /var/lib/apt/lists/*

# bmv2 image 的 Python 是 /root/p4-python-venv（已含 p4runtime / grpcio / protobuf / psutil / scapy），
# 把 apt 裝的 mininet Python 套件接進這個 venv。
RUN SITE=$(python3 -c 'import site; print(site.getsitepackages()[0])') \
    && ln -s /usr/lib/python3/dist-packages/mininet "$SITE/mininet" \
    && pip install --no-cache-dir "pandas>=1.5" "matplotlib>=3.6" "pytest>=7" \
    && python3 -c "import mininet.net, p4.v1.p4runtime_pb2, grpc, psutil"

WORKDIR /work
CMD ["bash"]
