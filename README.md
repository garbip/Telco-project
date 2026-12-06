# Project 1 Report

## Scenario A - Linux namespace network

### Overview

A small routed network was built with Linux namespaces and Docker. Nginx
provided the web service. Connectivity and performance were tested normally,
with delay, and with packet loss.

### Topology

```text
UE -> Access -> Core -> Linux host -> Docker bridge -> Nginx
```

| Component | Addresses |
|---|---|
| UE namespace | `10.0.1.2/24` |
| Access namespace | `10.0.1.1/24`, `10.0.2.1/24` |
| Core namespace | `10.0.2.2/24`, `10.0.4.2/24` |
| Host (`host-core`) | `10.0.4.1/24` |
| Docker bridge (`telco-data`) | `10.0.3.1/24` |
| Nginx (`telco-nginx`) | `10.0.3.10/24` |

Test traffic went from the UE through Access and Core to the host, then to the
`telco-data` Docker network where Nginx runs. The iperf3 server was at the
Docker bridge address `10.0.3.1`, not inside Nginx.

### Test method

The network was set up with `scenario-a/setup.sh`. Ping and HTTP checks were
run from the UE namespace to Nginx at `10.0.3.10`. TCP and UDP iperf3 tests
used a server at the Docker bridge address `10.0.3.1`. UDP was sent at
50 Mbit/s.

The delay and packet-loss tests used `tc netem` on the Access-to-Core link
(`access-core`). The settings were removed after each test. The link was
checked and had no impairment.

### Results

| Condition | Ping to Nginx | HTTP to Nginx | TCP to host (`10.0.3.1`) | UDP to host (`10.0.3.1`) |
|---|---|---|---|---|
| Baseline | 0% loss, avg RTT 0.154 ms | HTTP 200, 9.3 ms | 15.3 Gbit/s, 5,730 sender retransmissions | 50.0 Mbit/s, 0% loss, 0.060 ms jitter |
| 100 ms delay | 0% loss, avg RTT 100.494 ms | HTTP 200, 204 ms | 291 Mbit/s, 0 retransmissions | 49.5 Mbit/s, 0% loss, 0.092 ms jitter |
| 5% configured loss | 4% observed loss over 100 pings | HTTP 200, 366 ms (one request) | 35.3 Mbit/s, 1,631 sender retransmissions | 47.4 Mbit/s, 5.2% loss, 0.079 ms jitter |

These are single runs on a virtual machine. Results can change between runs and
are not real network speeds. Delay increased RTT and HTTP time. Packet loss
reduced TCP speed, caused TCP retransmissions, and caused UDP loss. HTTP still
returned status 200 under packet loss.

### Packet capture

The capture [scenario-a-traffic.pcap](scenario-a-traffic.pcap) was taken on the
host-to-Core link. The protocol hierarchy contained 25,225 IPv4 frames:
ICMP, TCP/HTTP, TCP iperf3, and UDP iperf3. The smaller
[ue_http.pcap](ue_http.pcap) was used to verify the application exchange.

**ICMP**

The ping captures show Echo Requests from `10.0.1.2` to `10.0.3.10` and Echo
Replies in the reverse direction. Frames were 98 bytes including Ethernet
headers. Representative sequence numbers 1, 2, and 3 arrived with RTTs of
0.132 ms, 0.121 ms, and 0.186 ms. This confirms that the UE namespace can
address Nginx and that Nginx generates an ICMP response. The 98-byte frame
size does not represent the 84-byte ping payload state reported by ping: it
includes the capture interface and link/header overhead.

**TCP and HTTP**

The HTTP capture shows the following exchange:

| Frame | Time | Direction | TCP fields | Application evidence |
|---|---:|---|---|---|
| 1 | 0.000000 s | `10.0.1.2:37652` -> `10.0.3.10:80` | SYN, seq 1850705677 | TCP connection initiated |
| 2 | 0.000146 s | `10.0.3.10:80` -> `10.0.1.2:37652` | SYN-ACK, seq 1832879065, ack 1850705678 | Nginx accepted the connection |
| 4 | 0.000437 s | `10.0.1.2:37652` -> `10.0.3.10:80` | ACK/PSH, seq 1850705678 | HTTP `GET` |
| 8 | 0.000655 s | `10.0.3.10:80` -> `10.0.1.2:37652` | ACK/PSH | HTTP `200 OK` |

This packet sequence identifies the complete TCP handshake, HTTP request,
application response, and reverse acknowledgement. The protocol hierarchy was
Ethernet/Linux-cooked capture -> IPv4 -> TCP -> HTTP.

**TCP iperf3**

The main capture shows a TCP connection from `10.0.1.2:34056` to
`10.0.3.1:5201`, including SYN, SYN-ACK, ACK, iperf3 data, and reverse
acknowledgements. The destination `10.0.3.1` is the Docker bridge iperf3
server, not the Nginx container. This distinguishes application performance
testing from HTTP service testing.

**UDP iperf3**

The main capture contains UDP traffic on port `5201` with the iperf3
dissector. UE-to-server datagrams carry the controlled 50 Mbit/s test, while
receiver-side reporting identifies datagrams as delivered or lost. UDP lacks
TCP acknowledgements and retransmission; loss therefore appears as missing
datagrams rather than recovery of the original packet.

### Reproduction procedure

Deploy Scenario A from this repository:

```bash
sudo bash scenario-a/setup.sh
```

Verify the topology and application:

```bash
ip netns list
ip -n ue route
ip -n ue ping -c 3 -W 2 10.0.3.10
ip -n ue curl -I --connect-timeout 5 http://10.0.3.10/
```

Start the iperf3 server on the Docker bridge and test from the UE:

```bash
docker run --rm -d --name iperf3-server --network telco-data \
  networkstatic/iperf3 -s
ip netns exec ue iperf3 -c 10.0.3.1 -t 10
ip netns exec ue iperf3 -c 10.0.3.1 -u -b 50M -t 10
```

Capture traffic and analyze it:

```bash
sudo tcpdump -ni host-core -w scenario-a-traffic.pcap
tshark -n -r scenario-a-traffic.pcap -Y icmp
tshark -n -r scenario-a-traffic.pcap -Y 'tcp.port == 5201'
tshark -n -r scenario-a-traffic.pcap -Y 'udp.port == 5201'
```

The main condition tests used `tc netem` on `access-core`. After each test,
the impairment was removed and the link was checked:

```bash
sudo ip netns exec access tc qdisc replace dev access-core root netem delay 100ms
sudo ip netns exec access tc qdisc replace dev access-core root netem loss 5%
sudo ip netns exec access tc qdisc del dev access-core root
sudo ip netns exec access tc -s qdisc show dev access-core
```

### Evidence

Test outputs are in [`results/`](results/). They include baseline, delay,
packet-loss, HTTP-under-loss, and endpoint-to-endpoint connectivity tests.

### Diagnosed failure: cross-Docker traffic blocked

During setup, traffic from the UPF/Open5GS bridge to the `telco-data` bridge
was blocked even though the host and namespace path was operational.

- **Symptom:** HTTP and ping from the UPF/UE side failed to reach Nginx,
  while host-side access succeeded.
- **Packet/firewall evidence:** the Docker `FORWARD`/`DOCKER-USER` rules
  showed dropped packets for UPF-to-Nginx traffic. A matching nftables raw
  PREROUTING rule also dropped destinations other than the `telco-data`
  bridge interface.
- **Root cause:** Docker forwarding policy and the raw nftables blocker
  prevented the cross-bridge path. The UPF and Nginx were on different Docker
  networks.
- **Recovery:** `scenario-a/setup.sh` added narrowly scoped UPF-to-Nginx
  TCP/80 and ICMP accepts and removed the exact nftables blocking rule.
- **Verification:** the firewall counters increased only for the allowed test
  traffic, and HTTP 200 plus successful ping/throughput tests were restored.

## Scenario B - 5G SA

### Network setup and test method

The UE registered with the gNB. The Open5GS core created a PDU session. UE
traffic used this path:

```text
UE (192.168.100.x) -> gNB -> N3/GTP-U -> UPF -> N6/dn-net
  -> Nginx (10.20.6.20:80) or iperf3 (10.20.6.21:5201)
```

`10.0.3.10` is the Nginx for Scenario A; Scenario B used `10.20.6.20`.
A route for `10.20.6.0/24` was added through `uesimtun0`. The route was
temporary and had to be restored after restarting the UE. The UE address
after the latest restart was `192.168.100.4/32`, though it can change.
The iperf3 and curl clients ran in temporary containers that shared the UE
network namespace. UDP tests sent at 50 Mbit/s.

| Component / interface | Address and protocol | Role |
|---|---|---|
| UE `uesimtun0` | `192.168.100.x/32` | UE data interface; route `10.20.6.0/24` through this interface |
| gNB `eth0`, N2 | `172.22.0.23` → AMF `172.22.0.10:38412/SCTP` | NGAP control messages |
| gNB `eth0`, N3 | `172.22.0.23:2152/UDP` ↔ UPF `172.22.0.8:2152/UDP` | GTP-U user traffic |
| SMF / UPF, N4 | SMF `172.22.0.7:8805/UDP` ↔ UPF `172.22.0.8:8805/UDP` | PFCP session control |
| UPF `eth0`, N6 | `10.20.6.2/24` on `dn-net` | Connects the UPF to the data network |
| Nginx | `10.20.6.20:80/TCP` | HTTP application endpoint |
| iperf3 | `10.20.6.21:5201/TCP,UDP` | Performance measurement endpoint |

N2 and N4 carry control messages. UE application traffic uses N3 and N6.
The AMF also uses TCP port 7777 to talk to the SCP and other core functions.

### Scenario B procedure

The deployment was started from the Open5GS Docker repository directory:

```bash
cd scenario-b/docker_open5gs
docker compose -f sa-deploy.yaml up -d
docker compose -f nr-gnb.yaml up -d
docker compose -f nr-ue.yaml up -d
```

After registration, the UE route was checked and, if necessary, restored:

```bash
docker exec nr_ue ip -br addr
docker exec nr_ue ip route add 10.20.6.0/24 dev uesimtun0
docker exec nr_ue ping -I uesimtun0 -c 20 10.20.6.20
docker exec nr_ue curl --interface uesimtun0 -I http://10.20.6.20/
```

The measurement containers shared the UE network namespace and used the
Nginx/iperf3 endpoints listed above. Representative commands were:

```bash
docker exec nr_ue iperf3 -c 10.20.6.21 -t 10
docker exec nr_ue iperf3 -c 10.20.6.21 -u -b 50M -t 10
docker exec nr_ue curl --interface uesimtun0 \
  -o /dev/null -sS -w '%{http_code} %{time_total}\n' \
  http://10.20.6.20/
```

The delay and loss impairments were applied with `tc netem` on the selected
Docker interface. 50 ms was applied on gNB `eth0` toward UPF/N3 or UPF `eth0`
at N6. One percent loss was applied at the same locations. The 20 Mbit/s test
used `tbf` on UPF `eth0`:

```bash
tc qdisc replace dev eth0 root netem delay 50ms
tc qdisc replace dev eth0 root netem loss 1%
tc qdisc replace dev eth0 root tbf rate 20mbit burst 32kb latency 400ms
tc qdisc del dev eth0 root
```

Packet evidence was collected at N2, N3, N4, N6, and SBI:

```bash
sudo tcpdump -ni eth0 -s 96 -w scenario-b-n3.pcap 'udp port 2152'
sudo tcpdump -ni eth0 -s 96 -w scenario-b-n4.pcap 'udp port 8805'
sudo tcpdump -ni eth0 -s 96 -w scenario-b-n6.pcap
```

### 5G protocol and procedure analysis

The UE evidence shows cell selection, RRC establishment, registration,
authentication, security setup, registration accept/complete, and PDU-session
creation. The participating relationships are:

| Procedure | Origin | Destination | Protocol/interface | Evidence |
|---|---|---|---|---|
| Radio and UE registration | UE/gNB | AMF | RRC and NGAP/SCTP, N2 | UE and AMF logs |
| Authentication | AMF | AUSF/UDM/UDR | 5G SBI/HTTP | AUSF log and NRF/UDM/UDR activity |
| PDU-session establishment | UE/gNB | SMF | NGAP/N2 and SMF procedure | UE, AMF, and SMF logs |
| UPF session creation | SMF | UPF | PFCP/UDP, N4 | PFCP packets and SMF/UPF logs |
| UE application data | UE/gNB | UPF | GTP-U/UDP, N3 | N3 capture |
| Application service | UPF | Nginx/iperf3 | IPv4/TCP or UDP, N6 | N6 capture and HTTP/iperf3 results |

NGAP/SCTP on N2 is control-plane signaling and does not carry ordinary UE
application payload. GTP-U on N3 carries the complete inner UE IP packet inside
an outer UDP/IP wrapper. The outer packet uses gNB/UPF endpoints, while the
inner packet carries UE and Nginx/iperf3 application endpoints. PFCP on N4
creates and manages UPF session/forwarding state; it does not carry the HTTP
or iperf3 application payload.

The PDU-session procedure becomes executable user-plane forwarding through
the sequence UE PDU-session request -> SMF session processing -> PFCP session
establishment -> UPF session/IP forwarding state -> UE `uesimtun0` address ->
GTP-U at N3 -> N6 forwarding. This sequence is supported jointly by UE, AMF,
SMF, UPF, and capture evidence. Container state alone was not used as packet
proof.

### Measurements

Each value is the average of three runs. Each ping run sent 20 packets.
Each iperf3 run lasted 10 seconds. HTTP times are approximate.

| Condition | Ping RTT / loss | TCP sender / receiver; sender retransmissions | UDP received; loss; jitter | HTTP |
|---|---|---|---|---|
| Baseline | 2.32 ms; 0% | 158.3 / 158.0 Mbit/s; 231 | 49.8 Mbit/s; 0.35%; 0.14 ms | 200; 8 ms |
| N6: 50 ms on UPF `eth0` | 53.90 ms; 0% | 53.0 / 50.3 Mbit/s; 346 | 49.5 Mbit/s; 0.40%; 0.26 ms | 200; 160 ms |
| N3: 50 ms on gNB `eth0`, filtered to GTP-U toward UPF | 53.37 ms; 0% | 28.8 / 27.1 Mbit/s; 162 | 48.0 Mbit/s; 3.30%; 0.36 ms | 200; 177 ms |
| N3: 1% loss on GTP-U toward UPF | 2.80 ms; 1.67% | 39.5 / 39.2 Mbit/s; 387 | 49.5 Mbit/s; 1.07%; 0.18 ms | 200; 5.49 ms |
| N6: 1% loss on UPF `eth0` | 2.46 ms; 5.00% | 42.2 / 41.9 Mbit/s; 396 | 49.5 Mbit/s; 1.02%; 0.18 ms | 200; 4.91 ms |
| N6: 20 Mbit/s TBF cap on UPF `eth0` | 2.41 ms; 0% | 21.4 / 19.1 Mbit/s; 36 | 19.4 Mbit/s; 59.6%; 0.41 ms | 200; 7.64 ms |

The 20 Mbit/s limit used `tc tbf rate 20mbit burst 32kb latency 400ms` on UPF
`eth0`. The limit was removed after the test. UDP sent at 50 Mbit/s and
received 19.4 Mbit/s. About 59.6% of the UDP packets were lost. TCP received
about 19.1 Mbit/s. The result can be below the configured limit because of
protocol overhead and the virtual lab. Ping and HTTP were tested separately,
not during the full-rate iperf3 test. The three HTTP requests returned status
200 and an 896-byte response. Average TCP connection setup time was 2.84 ms.

The 72 individual runs are in
[`results/scenario-b-measurements.csv`](results/scenario-b-measurements.csv).
There are six conditions, four tests, and three runs per test. The analysis
script `scripts/analyze_scenario_b.py` checked the run counts. Python with
NumPy, pandas, and Matplotlib was used to generate the plot:
[`results/scenario-b-performance.png`](results/scenario-b-performance.png).

![Scenario B baseline, delay, loss, and rate-limit performance](results/scenario-b-performance.png)

The plot shows RTT, TCP speed, TCP retransmissions, UDP speed, UDP loss, and
HTTP response time.

Adding 50 ms delay on either N3 or N6 increased RTT and HTTP response time.
TCP speed was lower with delay on N3 than on N6. With 1% configured loss, UDP
loss was about 1%. Ping loss changed between runs because each run used only
20 packets. With the N6 rate limit, UDP was offered more data than the link
could carry, so packets were lost. UDP does not retransmit lost packets. TCP
uses acknowledgements and retransmissions. All HTTP requests returned status
200. These are virtual lab results, not real network speeds.

### Control-plane and packet evidence

The UE log shows cell selection, RRC connection, registration, authentication,
security setup, and PDU session setup. The AMF log shows successful
registration. The AUSF log shows the `nausf-auth` service and its UDM endpoint.
The SMF and UPF logs show PFCP association and session setup. After the UE was
restarted, the old UPF session was removed and a new session was created.
UDM/UDR logs show NRF subscription activity. We did not confirm a specific
subscriber-data lookup or PCF policy message.

Packet captures showed NGAP signaling on N2, PFCP session messages on N4, and
AMF-to-SCP traffic on SBI/TCP 7777. The N3 capture showed GTP-U carrying UE
traffic to `10.20.6.21`; the N6 capture showed the iperf3 flow to that server.
The rate-limit capture showed TCP retransmissions and HTTP 200 responses.
Captures used a 96-byte snapshot, so some packet details are cut off. The
PCAP files are stored locally in `results/` and are not included in Git.

### Prometheus and Grafana

Prometheus checks AMF, SMF, UPF, and PCF every five seconds. All four checks
were up. At the final check, it showed one registered UE, one SMF session,
one UPF session, and six successful PDU sessions. The Open5GS N3 counters
showed zero, but the packet captures showed GTP-U traffic. The captures and
iperf3 results were used for user-plane performance.

The Grafana dashboard is
[`scenario_b_observability.json`](scenario-b/docker_open5gs/grafana/dashboards/scenario_b_observability.json).
It shows UE registration, SMF/UPF sessions, authentication and registration,
PDU-session creation, N4/UPF state, and exporter status. The CSV and plot show
the performance results. These results are not sent to Grafana. Prometheus
does not currently collect host CPU, iperf3, ping, or HTTP measurements.
The performance chart should therefore be interpreted as a separate
measurement source from the Grafana control-plane/session dashboard.
