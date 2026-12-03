#!/usr/bin/env bash
# Local, no Docker. Needs: curl, tar, python3, ~6 GB free RAM (a 7B model is the big one).
# Starts Apache Kafka (KRaft) + Apache Flink (standalone) + a llama.cpp server, then the console on http://127.0.0.1:5055
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p sw && cd sw
KAFKA=4.1.2; FLINK=1.20.6; KCONN=3.4.0-1.20
[ -d jre ]   || { mkdir jre;   curl -sL "https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jre/hotspot/normal/eclipse" | tar xz -C jre --strip-components=1; }
[ -d kafka ] || { mkdir kafka; curl -sL "https://downloads.apache.org/kafka/$KAFKA/kafka_2.13-$KAFKA.tgz" | tar xz -C kafka --strip-components=1; }
[ -d flink ] || { mkdir flink; curl -sL "https://downloads.apache.org/flink/flink-$FLINK/flink-$FLINK-bin-scala_2.12.tgz" | tar xz -C flink --strip-components=1
  curl -sL -o flink/lib/flink-sql-connector-kafka-$KCONN.jar "https://repo1.maven.org/maven2/org/apache/flink/flink-sql-connector-kafka/$KCONN/flink-sql-connector-kafka-$KCONN.jar"
  printf 'jobmanager.memory.process.size: 800m\ntaskmanager.memory.process.size: 1400m\ntaskmanager.numberOfTaskSlots: 4\n' >> flink/conf/config.yaml; }
export JAVA_HOME="$PWD/jre" KAFKA_HEAP_OPTS="-Xmx512m -Xms256m"
if [ ! -d kdata ]; then
  cp kafka/config/server.properties server.properties
  sed -i "s#^log.dirs=.*#log.dirs=$PWD/kdata#; s#^num.partitions=.*#num.partitions=1#" server.properties
  kafka/bin/kafka-storage.sh format --standalone -t "$(kafka/bin/kafka-storage.sh random-uuid)" -c server.properties
fi
nohup kafka/bin/kafka-server-start.sh server.properties > kafka.log 2>&1 &
sleep 15; flink/bin/start-cluster.sh
cd ..; python3 -m venv venv && venv/bin/pip install -q -r requirements.txt
venv/bin/python seed.py                                   # topics + history + the 02:00 snapshot
( cd sw && ./flink/bin/sql-client.sh -f ../flink/pipeline.sql ) # the three streaming jobs
echo "Start a local OpenAI-compatible LLM on :8090 (for example llama.cpp: llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --port 8090), then:"
echo "  venv/bin/python app.py   # open http://127.0.0.1:5055 and press Fire shipment delay"
