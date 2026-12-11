#!/bin/bash
# Publishes a simulated CPU temperature (random 35.0-75.0 °C) to the MQTT broker.
BROKER="10.152.34.198"
TOPIC="iot/classroom/cpu_temp"
TEMP=$(awk -v r=$RANDOM 'BEGIN{printf "%.1f", 35 + (r % 401) / 10}')
TS=$(date '+%Y-%m-%d %H:%M:%S')
mosquitto_pub -h "$BROKER" -p 1883 -t "$TOPIC" \
  -m "{\"device\":\"$(hostname)\",\"temperature\":$TEMP,\"timestamp\":\"$TS\"}"
echo "$TS published $TEMP"
