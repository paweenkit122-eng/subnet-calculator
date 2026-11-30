# subnet-calculator

A small, dependency-free **IPv4/IPv6 subnet calculator and VLSM planner** —
a command-line tool and a clean Python API.

[![CI](https://github.com/paweenkit122-eng/subnet-calculator/actions/workflows/ci.yml/badge.svg)](https://github.com/paweenkit122-eng/subnet-calculator/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/runtime%20deps-none-brightgreen)

> Built while studying **Computer Networks (01204421)** to turn subnetting and
> IP-address design from a whiteboard exercise into working, tested code. It is
> built on Python's standard-library `ipaddress` for correctness, with network
> engineering helpers (VLSM allocation, supernetting) layered on top.

---

## What it does

| Command | Purpose |
|---|---|
| `info` | Full breakdown of a block: network/broadcast, mask, wildcard, usable range, host count, scope, legacy class |
| `split` | Divide a block into equal subnets — by target prefix **or** by count |
| `vlsm` | **Variable-Length Subnet Masking**: fit a set of named host requirements into a base network, largest-first |
| `contains` | Test whether an IP address falls inside a network |
| `summarize` | Collapse several networks into the minimal set of CIDR blocks (route aggregation) |

Everything works for both **IPv4 and IPv6**.

## Install / run

No third-party packages are required at runtime (Python 3.9+).

```bash
git clone https://github.com/paweenkit122-eng/subnet-calculator.git
cd subnet-calculator

# run straight from source
python -m subnetcalc info 192.168.1.0/24

# or install it (adds a `subnetcalc` command)
pip install -e .
subnetcalc info 192.168.1.0/24
```

## Examples

### `info` — break a block down

```console
$ python -m subnetcalc info 192.168.1.0/24
CIDR            : 192.168.1.0/24
IP version      : IPv4
Network address : 192.168.1.0
Broadcast       : 192.168.1.255
Netmask         : 255.255.255.0
Wildcard        : 0.0.0.255
Prefix length   : /24
Total addresses : 256
Usable hosts    : 254
Host range      : 192.168.1.1 – 192.168.1.254
Scope           : private
Legacy class    : C
```

It also understands `/31` (RFC 3021 point-to-point), `/32` host routes, and IPv6:

```console
$ python -m subnetcalc info 2001:db8::/48
```

### `split` — equal subnets

```console
$ python -m subnetcalc split 192.168.1.0/24 --prefix 26
192.168.1.0/24 split into 4 subnet(s):

  1. 192.168.1.0/26    hosts 192.168.1.1 – 192.168.1.62   (62 usable)
  2. 192.168.1.64/26   hosts 192.168.1.65 – 192.168.1.126 (62 usable)
  3. 192.168.1.128/26  hosts 192.168.1.129 – 192.168.1.190 (62 usable)
  4. 192.168.1.192/26  hosts 192.168.1.193 – 192.168.1.254 (62 usable)
```

`--count 3` would round up to the next power of two (4 × /26).

### `vlsm` — fit real requirements into a block

```console
$ python -m subnetcalc vlsm 10.0.0.0/24 \
    --need Sales:100 --need IT:50 --need Guest:10 --need Link:2
VLSM allocation inside 10.0.0.0/24:

  Name    Need  Subnet          Mask             Range                        Usable
  Sales    100  10.0.0.0/25     255.255.255.128  10.0.0.1 – 10.0.0.126        126
  IT        50  10.0.0.128/26   255.255.255.192  10.0.0.129 – 10.0.0.190      62
  Guest     10  10.0.0.192/28   255.255.255.240  10.0.0.193 – 10.0.0.206      14
  Link       2  10.0.0.208/30   255.255.255.252  10.0.0.209 – 10.0.0.210      2
```

If the requirements do not fit, it fails loudly with `InsufficientSpaceError`
instead of silently overlapping subnets.

### `summarize` — route aggregation

```console
$ python -m subnetcalc summarize 192.168.0.0/24 192.168.1.0/24
2 network(s) collapsed into 1:
  192.168.0.0/23
```

## Use it as a library

```python
from subnetcalc import analyze, vlsm, HostRequirement

info = analyze("192.168.1.0/24")
print(info.num_usable)          # 254

plan = vlsm("10.0.0.0/22", [
    HostRequirement("Office", 500),
    HostRequirement("Lab", 120),
])
for a in plan:
    print(a.requirement.name, a.network, a.usable)
```

## Networking concepts this demonstrates

- CIDR, prefix length, netmask ⇄ wildcard mask
- Network / broadcast addresses and usable-host accounting
- Subnetting and the power-of-two relationship between prefix bits and subnets
- **VLSM** — why requirements are allocated largest-first to stay aligned and
  avoid fragmentation
- Route **summarization / supernetting** (`collapse_addresses`)
- Edge cases: `/31` point-to-point links (RFC 3021) and `/32` host routes

## Tests

```bash
pip install pytest
python -m pytest
```

24 unit tests cover the calculator, including VLSM alignment and
out-of-space handling. CI runs them on every push via GitHub Actions.

## License

MIT — see [LICENSE](LICENSE).
