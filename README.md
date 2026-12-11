# Docker-Based IoT Data Collection System

## 1. Project overview
This project collects (simulated) CPU temperature measurements from a remote
classroom virtual machine, sends them over **MQTT** to a **Mosquitto** broker and
stores them in a **MySQL** database. Broker, database and the MQTT→MySQL
subscriber run as containers managed by **Docker Compose** on my own virtual machine.

### Architecture
```
 Classroom VM (10.152.33.194)                 My VM "iot-vm" (10.152.34.198)
 +--------------------------+   MQTT/1883   +--------------------------------------+
 | cron (every 2 min)       |-------------->| mosquitto  (eclipse-mosquitto:2)     |
 |  +- publish.sh           |  topic:       |     | subscribe iot/classroom/cpu_temp|
 |     mosquitto_pub (JSON) |  iot/classroom|     v                                |
 +--------------------------+  /cpu_temp    | subscriber (Python, paho-mqtt)       |
                                            |     | INSERT                         |
                                            |     v                                |
                                            | mysql (mysql:8.0) -> volume mysql_data|
                                            +--------------------------------------+
```
Message format (JSON):
```json
{"device":"ak12isst","temperature":49.1,"timestamp":"2026-12-11 07:45:44"}
```

### Repository structure
```
iot-cpu-temp/
├── docker-compose.yml          # all services
├── mosquitto/config/mosquitto.conf
├── mysql/init/01-init.sql      # creates the table on first start
├── subscriber/                 # MQTT -> MySQL service
│   ├── Dockerfile
│   ├── requirements.txt
│   └── subscriber.py
├── remote/                     # files for the classroom (data source) VM
│   ├── publish.sh
│   └── crontab.txt
└── README.md
```

## 2. Prerequisites
- Host computer: macOS with Homebrew (or any PC with a hypervisor)
- Multipass (VM manager), or VirtualBox with a Bridged adapter
- Ubuntu 24.04 LTS inside the VM
- Docker Engine + Docker Compose v2, git (inside the VM)
- Network access from the VM to the classroom VM (same network, 10.152.x.x)
- On the classroom VM: `mosquitto-clients` (`mosquitto_pub`) and `cron`
- Images: `eclipse-mosquitto:2`, `mysql:8.0`, `python:3.12-slim`
- Python packages: `paho-mqtt`, `PyMySQL`, `cryptography`

## 3. Virtual machine setup
The host must be connected to the classroom network (10.152.x.x).
```bash
# on the host (macOS)
brew install --cask multipass
multipass networks                         # find the physical interface, e.g. en0
multipass launch 24.04 --name iot-vm --cpus 2 --memory 4G --disk 20G --network en0
multipass shell iot-vm                     # open a shell in the VM
```
Inside the VM, check the bridged interface has a classroom IP:
```bash
sudo netplan apply
ip -4 a show eth1                          # e.g. inet 10.152.34.198/23
nc -vz -w 5 10.152.33.194 22               # classroom VM must be reachable
```
Install Docker:
```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER && newgrp docker
docker compose version
```
VirtualBox alternative: create an Ubuntu VM, set Network → Adapter 1 → **Bridged Adapter**,
install `openssh-server`, then run the same Docker commands.

## 4. Docker configuration
`docker-compose.yml` defines three services on one Compose network
(containers reach each other by service name):

| Service | Image | Purpose | Ports / volumes |
|---|---|---|---|
| mosquitto | eclipse-mosquitto:2 | MQTT broker | `1883:1883`, volumes `mosquitto_data`, `mosquitto_log` |
| mysql | mysql:8.0 | database | volume `mysql_data`, init script in `/docker-entrypoint-initdb.d` |
| subscriber | built from `./subscriber` | receives MQTT messages, writes to MySQL | – |

- `restart: unless-stopped`: services come back after a restart
- `mysql` has a healthcheck; `subscriber` starts only when MySQL is healthy
- Named volumes keep data when containers are recreated

Build and start:
```bash
git clone https://github.com/<your-user>/iot-cpu-temp.git
cd iot-cpu-temp
docker compose up -d --build
docker ps                                  # mosquitto, mysql, subscriber = Up
```

## 5. MQTT configuration
`mosquitto/config/mosquitto.conf`:
```
listener 1883 0.0.0.0      # accept connections from other machines
allow_anonymous true       # no authentication (classroom test network only)
persistence true
persistence_location /mosquitto/data/
log_dest stdout
```
Topic: `iot/classroom/cpu_temp`

Test the broker:
```bash
# terminal 1 – watch all messages
docker exec mosquitto mosquitto_sub -t 'iot/#' -v
# terminal 2 – send a test message
docker exec mosquitto mosquitto_pub -t iot/classroom/cpu_temp \
  -m '{"device":"test","temperature":42.5,"timestamp":"2026-12-11 09:35:00"}'
```

## 6. Database configuration
Database `iot`, user `iot` / password `iotpass` (environment variables in
`docker-compose.yml`). On the first start MySQL runs `mysql/init/01-init.sql`:
```sql
CREATE TABLE IF NOT EXISTS cpu_temperature (
  id INT AUTO_INCREMENT PRIMARY KEY,
  device VARCHAR(64) NOT NULL,          -- hostname of the data source
  temperature DECIMAL(5,2) NOT NULL,    -- CPU temperature value (°C)
  measured_at DATETIME NOT NULL,        -- timestamp of the measurement
  received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP  -- time stored (UTC)
);
```
The subscriber (`subscriber/subscriber.py`) connects to the broker, subscribes to
the topic, parses each JSON message and inserts one row. It retries automatically
until MySQL and Mosquitto are available.

## 7. Remote machine configuration (classroom VM)
Log in and work only inside your own folder:
```bash
ssh ak12isst@10.152.33.194
mkdir -p ~/test/MartinsMasals && cd ~/test/MartinsMasals
```
Create `publish.sh` there with the content of `remote/publish.sh`
(set `BROKER` to the IP of your VM), then:
```bash
chmod +x publish.sh
./publish.sh                               # manual test -> "... published 49.1"
```
The classroom VM has no hardware temperature sensor (`sensors` → "No sensors found"),
so `publish.sh` generates a simulated CPU temperature between 35.0 and 75.0 °C and
publishes it as JSON with `mosquitto_pub`.

Automatic publishing every 2 minutes with cron (adds the line to the existing crontab):
```bash
(crontab -l 2>/dev/null; echo "*/2 * * * * /home/ak12isst/test/MartinsMasals/publish.sh >> /home/ak12isst/test/MartinsMasals/publish.log 2>&1") | crontab -
crontab -l
tail -f ~/test/MartinsMasals/publish.log
```

## 8. System execution
Start (on your VM, in the project folder):
```bash
docker compose up -d --build
```
Stop (data is kept in the volumes):
```bash
docker compose down
```
Restart:
```bash
docker compose restart
```
Do **not** use `docker compose down -v`: it deletes the volumes and all data.

Stop publishing on the classroom VM: run `crontab -e` and delete the `publish.sh` line.

## 9. Verification
```bash
docker ps                                                   # 3 containers Up
docker exec mosquitto mosquitto_sub -t 'iot/#' -v           # a message every 2 min
docker logs -f subscriber                                   # "Stored: ak12isst 47.1 C at ..."
docker exec mysql mysql -uiot -piotpass iot \
  -e "SELECT * FROM cpu_temperature ORDER BY id;"           # rows ~2 minutes apart
```
Persistence test:
```bash
docker compose down
docker compose up -d
docker exec mysql mysql -uiot -piotpass iot -e "SELECT COUNT(*) FROM cpu_temperature;"
```
The rows are still there after the restart.

## 10. Troubleshooting
| Problem | Cause / solution |
|---|---|
| Classroom VM not reachable (ping/ssh time out) | Host is on the wrong network. Connect the host to the classroom network (10.152.x.x). |
| VM interface `eth1` has no IPv4 | Run `sudo netplan apply`; check the host is on the classroom network. |
| `no configuration file provided` | Run `docker compose` inside the project folder. |
| Subscriber log: `'cryptography' package is required` | MySQL 8 login needs `cryptography`; it is in `requirements.txt`. Rebuild: `docker compose up -d --build subscriber`. |
| Subscriber log: `DB not ready, retrying` | Normal for the first ~20 s while MySQL starts. |
| `Permission denied` on ssh | Check the username/password exactly (`ak12isst`: digits 1 and 2). |
| `sensors`: No sensors found | VMs have no temperature sensor; the script publishes a simulated value. |
| No new rows | Check `crontab -l` and `publish.log` on the classroom VM; run `nc -vz <VM-IP> 1883` from the classroom VM. |
| Port 1883 blocked | Run `sudo ufw allow 1883` on your VM if the firewall is active. |
