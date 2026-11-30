"""Command-line interface for subnetcalc.

Run with ``python -m subnetcalc <command>`` or, after install, ``subnetcalc``.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from . import calculator as calc


def _print_info(cidr: str) -> None:
    info = calc.analyze(cidr)
    rows = [
        ("CIDR", info.cidr),
        ("IP version", f"IPv{info.version}"),
        ("Network address", info.network_address),
        ("Broadcast", info.broadcast_address or "—"),
        ("Netmask", info.netmask),
        ("Wildcard", info.wildcard),
        ("Prefix length", f"/{info.prefixlen}"),
        ("Total addresses", f"{info.num_addresses:,}"),
        ("Usable hosts", f"{info.num_usable:,}"),
        ("Host range", f"{info.first_host} – {info.last_host}"),
        ("Scope", "private" if info.is_private else "public"),
    ]
    if info.ip_class:
        rows.append(("Legacy class", info.ip_class))

    width = max(len(k) for k, _ in rows)
    for key, value in rows:
        print(f"{key.ljust(width)} : {value}")


def _print_split(cidr: str, new_prefix: Optional[int], count: Optional[int]) -> None:
    subnets = calc.split_network(cidr, new_prefix=new_prefix, count=count)
    print(f"{calc.analyze(cidr).cidr} split into {len(subnets)} subnet(s):\n")
    for i, net in enumerate(subnets, 1):
        info = calc.analyze(str(net))
        print(
            f"{i:>3}. {str(net):<20} "
            f"hosts {info.first_host} – {info.last_host} "
            f"({info.num_usable:,} usable)"
        )


def _print_vlsm(base: str, needs: Sequence[str]) -> None:
    requirements = []
    for spec in needs:
        if ":" not in spec:
            raise SystemExit(f"bad --need value {spec!r}; expected NAME:HOSTS")
        name, _, hosts = spec.rpartition(":")
        try:
            requirements.append(calc.HostRequirement(name=name, hosts=int(hosts)))
        except ValueError:
            raise SystemExit(f"bad host count in {spec!r}")

    allocations = calc.vlsm(base, requirements)
    name_w = max(len(a.requirement.name) for a in allocations)
    print(f"VLSM allocation inside {calc.analyze(base).cidr}:\n")
    print(
        f"  {'Name'.ljust(name_w)}  {'Need':>5}  {'Subnet':<20} "
        f"{'Mask':<16} {'Range':<32} Usable"
    )
    for a in allocations:
        info = calc.analyze(str(a.network))
        rng = f"{info.first_host} – {info.last_host}"
        print(
            f"  {a.requirement.name.ljust(name_w)}  "
            f"{a.requirement.hosts:>5}  "
            f"{str(a.network):<20} "
            f"{info.netmask:<16} "
            f"{rng:<32} "
            f"{a.usable:,}"
        )


def _print_summarize(cidrs: Sequence[str]) -> None:
    result = calc.summarize(cidrs)
    print(f"{len(cidrs)} network(s) collapsed into {len(result)}:")
    for net in result:
        print(f"  {net}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="subnetcalc",
        description="A small IPv4/IPv6 subnet calculator and VLSM planner.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="show a full breakdown of a CIDR block")
    p_info.add_argument("cidr", help="e.g. 192.168.1.0/24 or 2001:db8::/48")

    p_split = sub.add_parser("split", help="split a block into equal subnets")
    p_split.add_argument("cidr")
    g = p_split.add_mutually_exclusive_group(required=True)
    g.add_argument("--prefix", type=int, help="target prefix, e.g. 26")
    g.add_argument("--count", type=int, help="number of equal subnets")

    p_vlsm = sub.add_parser("vlsm", help="variable-length subnet allocation")
    p_vlsm.add_argument("base", help="base network, e.g. 10.0.0.0/22")
    p_vlsm.add_argument(
        "--need",
        action="append",
        required=True,
        metavar="NAME:HOSTS",
        help="a subnet requirement; repeatable (e.g. --need Sales:100)",
    )

    p_contains = sub.add_parser("contains", help="is an IP inside a network?")
    p_contains.add_argument("cidr")
    p_contains.add_argument("ip")

    p_sum = sub.add_parser("summarize", help="collapse networks into supernets")
    p_sum.add_argument("cidrs", nargs="+", help="one or more CIDR blocks")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "info":
            _print_info(args.cidr)
        elif args.command == "split":
            _print_split(args.cidr, args.prefix, args.count)
        elif args.command == "vlsm":
            _print_vlsm(args.base, args.need)
        elif args.command == "contains":
            inside = calc.contains(args.cidr, args.ip)
            print(f"{args.ip} is {'IN' if inside else 'NOT in'} {args.cidr}")
            return 0 if inside else 1
        elif args.command == "summarize":
            _print_summarize(args.cidrs)
    except (ValueError, calc.InsufficientSpaceError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
