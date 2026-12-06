FROM ubuntu:24.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git g++ cmake make gperf zlib1g-dev libssl-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
RUN git clone --depth 1 --recursive https://github.com/tdlib/telegram-bot-api.git
WORKDIR /src/telegram-bot-api
RUN mkdir build && cd build \
    && cmake -DCMAKE_BUILD_TYPE=Release .. \
    && cmake --build . --target install -j2

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libssl3 zlib1g \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api

RUN mkdir -p /var/lib/telegram-bot-api
VOLUME ["/var/lib/telegram-bot-api"]

EXPOSE 8081

CMD ["sh", "-c", "exec telegram-bot-api --api-id=${TELEGRAM_API_ID:?Set TELEGRAM_API_ID} --api-hash=${TELEGRAM_API_HASH:?Set TELEGRAM_API_HASH} --local --http-ip-address=0.0.0.0 --http-port=8081 --dir=/var/lib/telegram-bot-api"]
