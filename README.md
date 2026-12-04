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

The capture `scenario-a-traffic.pcap` was taken on the host-to-Core link. It
contains ICMP, HTTP, TCP iperf3, and UDP iperf3 traffic. It shows ICMP
requests and replies, a TCP handshake, an HTTP `GET` and `200 OK`, and UDP
datagrams on port 5201.

### Evidence

Test outputs are in [`results/`](results/). They include the baseline, delay,
packet-loss, and HTTP-under-loss tests.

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
