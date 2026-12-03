# Project 1 - Scenario A

## Goal

Build a small routed network with Linux namespaces, connect it to a Docker Nginx
service, then measure connectivity and performance under normal and degraded
conditions.

## Topology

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

The UE sends traffic through Access and Core. The host routes it to the
`telco-data` Docker network, where Nginx serves HTTP. The iperf3 server used
for throughput tests was bound to the host's Docker bridge address
`10.0.3.1`; it was not running inside Nginx.

## Run and test

With Docker and the `telco-data` network available, and `telco-nginx` running:

```bash
sudo bash scenario-a/setup.sh
sudo ip netns exec ue ping -c 20 -W 2 10.0.3.10
sudo ip netns exec ue curl -sS -o /dev/null \
  -w 'HTTP %{http_code} connect=%{time_connect}s total=%{time_total}s\n' \
  http://10.0.3.10/
```

For iperf3, start a server in one terminal and run clients from the UE
namespace in another:

```bash
sudo iperf3 -s -B 10.0.3.1
sudo ip netns exec ue iperf3 -c 10.0.3.1 -t 10
sudo ip netns exec ue iperf3 -c 10.0.3.1 -u -b 50M -t 10
```

The delay and packet-loss tests applied `tc netem` to the Access-to-Core link
(`access-core`). The impairment was removed after testing; the link was checked
to be back at `noqueue`.

## Results

| Condition | Ping to Nginx | HTTP to Nginx | TCP to host (`10.0.3.1`) | UDP to host (`10.0.3.1`) |
|---|---|---|---|---|
| Baseline | 0% loss, avg RTT 0.154 ms | HTTP 200, 9.3 ms | 15.3 Gbit/s, 5,730 sender retransmissions | 50.0 Mbit/s, 0% loss, 0.060 ms jitter |
| 100 ms delay | 0% loss, avg RTT 100.494 ms | HTTP 200, 204 ms | 291 Mbit/s, 0 retransmissions | 49.5 Mbit/s, 0% loss, 0.092 ms jitter |
| 5% configured loss | 4% observed loss over 100 pings | HTTP 200, 366 ms (one request) | 35.3 Mbit/s, 1,631 sender retransmissions | 47.4 Mbit/s, 5.2% loss, 0.079 ms jitter |

These are single-run results from a virtual lab, so rates can vary and are not
physical network speeds. The delay increased RTT and HTTP response time.
Packet loss appeared in UDP, reduced TCP throughput, and caused TCP
retransmissions. HTTP still returned 200 under loss, but its single measured
response took longer.

## Packet capture

The capture `scenario-a-traffic.pcap` was taken on the host-to-Core link while
ICMP, HTTP, TCP iperf3, and UDP iperf3 traffic was generated. It showed ICMP
requests and replies, a TCP handshake, an HTTP `GET` with `200 OK`, and UDP
datagrams on port 5201.

## Evidence

Raw test outputs are in [`results/`](results/), including the baseline,
delay, packet-loss, and HTTP-under-loss measurements.
