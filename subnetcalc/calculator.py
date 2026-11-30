"""Core subnetting logic.

Built on Python's standard-library :mod:`ipaddress` for correctness, with a
few network-engineering helpers layered on top:

* :func:`analyze`        – full breakdown of a CIDR block (mask, hosts, range…)
* :func:`split_network`  – divide a block into equal subnets
* :func:`vlsm`           – Variable-Length Subnet Masking allocation
* :func:`summarize`      – aggregate (supernet) a list of networks
* :func:`contains`       – membership test

Everything works for both IPv4 and IPv6.
"""

from __future__ import annotations

import ipaddress
import math
from dataclasses import dataclass
from typing import Iterable, Optional, Union

IPNetwork = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]

__all__ = [
    "SubnetInfo",
    "HostRequirement",
    "Allocation",
    "analyze",
    "split_network",
    "prefix_for_hosts",
    "vlsm",
    "summarize",
    "contains",
    "InsufficientSpaceError",
]


class InsufficientSpaceError(Exception):
    """Raised when requested subnets do not fit inside the base network."""


# --------------------------------------------------------------------------- #
# analyze
# --------------------------------------------------------------------------- #
@dataclass
class SubnetInfo:
    """A human-friendly summary of one network block."""

    cidr: str
    version: int
    network_address: str
    broadcast_address: Optional[str]
    netmask: str
    wildcard: str
    prefixlen: int
    num_addresses: int
    num_usable: int
    first_host: Optional[str]
    last_host: Optional[str]
    is_private: bool
    is_global: bool
    ip_class: Optional[str]  # legacy classful label (IPv4 only)


def _ipv4_class(network: ipaddress.IPv4Network) -> str:
    """Return the legacy classful label (A–E) for an IPv4 network.

    Classful addressing is obsolete in practice, but still asked about in
    coursework and interviews, so we surface it for reference.
    """
    first_octet = int(network.network_address.packed[0])
    if first_octet < 128:
        return "A"
    if first_octet < 192:
        return "B"
    if first_octet < 224:
        return "C"
    if first_octet < 240:
        return "D (multicast)"
    return "E (reserved)"


def analyze(cidr: str) -> SubnetInfo:
    """Return a :class:`SubnetInfo` for ``cidr`` (e.g. ``"192.168.1.0/24"``).

    Host bits that are set are tolerated (``strict=False``) so a user can pass
    an address inside the block, e.g. ``192.168.1.42/24``.
    """
    network = ipaddress.ip_network(cidr, strict=False)

    # Usable-host accounting. IPv4 /31 and /32 are special (RFC 3021 / host
    # route); for everything else usable = total - network - broadcast.
    if network.version == 4:
        if network.prefixlen >= 31:
            num_usable = network.num_addresses  # /31 point-to-point, /32 host
            first_host = str(network.network_address)
            last_host = str(network.broadcast_address)
        else:
            num_usable = network.num_addresses - 2
            hosts = list(network.hosts())
            first_host = str(hosts[0])
            last_host = str(hosts[-1])
        broadcast = str(network.broadcast_address)
        ip_class: Optional[str] = _ipv4_class(network)
    else:
        # IPv6 has no broadcast; "usable" is simply the whole block.
        num_usable = network.num_addresses
        first_host = str(network.network_address)
        last_host = str(network[-1])
        broadcast = None
        ip_class = None

    return SubnetInfo(
        cidr=str(network),
        version=network.version,
        network_address=str(network.network_address),
        broadcast_address=broadcast,
        netmask=str(network.netmask),
        wildcard=str(network.hostmask),
        prefixlen=network.prefixlen,
        num_addresses=network.num_addresses,
        num_usable=num_usable,
        first_host=first_host,
        last_host=last_host,
        is_private=network.is_private,
        is_global=network.is_global,
        ip_class=ip_class,
    )


# --------------------------------------------------------------------------- #
# split
# --------------------------------------------------------------------------- #
def split_network(
    cidr: str,
    *,
    new_prefix: Optional[int] = None,
    count: Optional[int] = None,
) -> list[IPNetwork]:
    """Split ``cidr`` into equal-sized subnets.

    Provide exactly one of:

    * ``new_prefix`` – target prefix length (e.g. split a /24 into /26s), or
    * ``count``      – number of equal subnets (rounded up to a power of two).

    Returns the list of subnet objects, in order.
    """
    network = ipaddress.ip_network(cidr, strict=False)

    if (new_prefix is None) == (count is None):
        raise ValueError("pass exactly one of new_prefix or count")

    if count is not None:
        if count < 1:
            raise ValueError("count must be >= 1")
        # Each extra prefix bit doubles the number of subnets.
        extra_bits = math.ceil(math.log2(count)) if count > 1 else 0
        new_prefix = network.prefixlen + extra_bits

    if new_prefix < network.prefixlen:
        raise ValueError(
            f"new prefix /{new_prefix} is larger than the block /{network.prefixlen}"
        )
    max_prefix = network.max_prefixlen
    if new_prefix > max_prefix:
        raise ValueError(f"new prefix /{new_prefix} exceeds /{max_prefix}")

    return list(network.subnets(new_prefix=new_prefix))


# --------------------------------------------------------------------------- #
# VLSM
# --------------------------------------------------------------------------- #
@dataclass
class HostRequirement:
    """A named subnet requirement: ``name`` needs at least ``hosts`` usable IPs."""

    name: str
    hosts: int


@dataclass
class Allocation:
    """One VLSM result row: a requirement mapped to the network it got."""

    requirement: HostRequirement
    network: IPNetwork

    @property
    def usable(self) -> int:
        if self.network.version == 4 and self.network.prefixlen < 31:
            return self.network.num_addresses - 2
        return self.network.num_addresses


def prefix_for_hosts(hosts: int, version: int = 4) -> int:
    """Smallest prefix length whose block holds ``hosts`` *usable* addresses.

    For IPv4 this reserves the network and broadcast addresses (so 100 hosts
    needs 102 total → a /25). Minimum returned prefix is /30 for IPv4 so every
    allocation has a real network/broadcast pair.
    """
    if hosts < 1:
        raise ValueError("hosts must be >= 1")

    max_prefix = 32 if version == 4 else 128
    needed = hosts + 2 if version == 4 else hosts  # v4 reserves net + broadcast
    host_bits = max(math.ceil(math.log2(needed)), 1)
    prefix = max_prefix - host_bits

    if version == 4:
        prefix = min(prefix, 30)  # never hand out /31 or /32 from VLSM
    return prefix


def vlsm(base: str, requirements: Iterable[HostRequirement]) -> list[Allocation]:
    """Allocate variable-length subnets for ``requirements`` inside ``base``.

    Requirements are satisfied largest-first (the classic VLSM ordering), which
    keeps every block aligned to its own size and avoids fragmentation. Raises
    :class:`InsufficientSpaceError` if the requirements do not fit.
    """
    base_net = ipaddress.ip_network(base, strict=False)
    reqs = sorted(requirements, key=lambda r: r.hosts, reverse=True)

    allocations: list[Allocation] = []
    cursor = base_net.network_address

    for req in reqs:
        prefix = prefix_for_hosts(req.hosts, base_net.version)
        try:
            candidate = ipaddress.ip_network((cursor, prefix), strict=True)
        except ValueError as exc:  # cursor not aligned to this prefix
            raise InsufficientSpaceError(
                f"cannot align a /{prefix} for {req.name!r} at {cursor}"
            ) from exc

        if not candidate.subnet_of(base_net):
            raise InsufficientSpaceError(
                f"ran out of space allocating {req.name!r} "
                f"(needs {req.hosts} hosts → /{prefix}) inside {base_net}"
            )

        allocations.append(Allocation(requirement=req, network=candidate))
        cursor = candidate.broadcast_address + 1  # next address after this block

    return allocations


# --------------------------------------------------------------------------- #
# misc helpers
# --------------------------------------------------------------------------- #
def contains(cidr: str, ip: str) -> bool:
    """Return ``True`` if ``ip`` falls inside the ``cidr`` block."""
    network = ipaddress.ip_network(cidr, strict=False)
    address = ipaddress.ip_address(ip)
    return address in network


def summarize(cidrs: Iterable[str]) -> list[IPNetwork]:
    """Collapse a list of networks into the minimal set of CIDR blocks."""
    networks = [ipaddress.ip_network(c, strict=False) for c in cidrs]
    return list(ipaddress.collapse_addresses(networks))
