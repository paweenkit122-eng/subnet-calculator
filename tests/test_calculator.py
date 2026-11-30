"""Unit tests for subnetcalc.calculator."""

import ipaddress

import pytest

from subnetcalc import calculator as calc


# --------------------------------------------------------------------------- #
# analyze
# --------------------------------------------------------------------------- #
def test_analyze_basic_c():
    info = calc.analyze("192.168.1.0/24")
    assert info.version == 4
    assert info.network_address == "192.168.1.0"
    assert info.broadcast_address == "192.168.1.255"
    assert info.netmask == "255.255.255.0"
    assert info.wildcard == "0.0.0.255"
    assert info.num_addresses == 256
    assert info.num_usable == 254
    assert info.first_host == "192.168.1.1"
    assert info.last_host == "192.168.1.254"
    assert info.is_private is True
    assert info.ip_class == "C"


def test_analyze_accepts_host_bits_set():
    # 192.168.1.42/24 should normalise to the 192.168.1.0/24 network.
    info = calc.analyze("192.168.1.42/24")
    assert info.cidr == "192.168.1.0/24"


def test_analyze_slash31_point_to_point():
    info = calc.analyze("10.0.0.0/31")
    assert info.num_addresses == 2
    assert info.num_usable == 2  # RFC 3021: both addresses usable
    assert info.first_host == "10.0.0.0"
    assert info.last_host == "10.0.0.1"


def test_analyze_slash32_host_route():
    info = calc.analyze("10.0.0.5/32")
    assert info.num_addresses == 1
    assert info.num_usable == 1


def test_analyze_public_class_a():
    info = calc.analyze("8.8.8.0/24")
    assert info.is_private is False
    assert info.ip_class == "A"


def test_analyze_ipv6():
    info = calc.analyze("2001:db8::/48")
    assert info.version == 6
    assert info.broadcast_address is None
    assert info.ip_class is None
    assert info.num_addresses == 2 ** (128 - 48)


# --------------------------------------------------------------------------- #
# split
# --------------------------------------------------------------------------- #
def test_split_by_prefix():
    subnets = calc.split_network("192.168.1.0/24", new_prefix=26)
    assert [str(s) for s in subnets] == [
        "192.168.1.0/26",
        "192.168.1.64/26",
        "192.168.1.128/26",
        "192.168.1.192/26",
    ]


def test_split_by_count_rounds_up_to_power_of_two():
    # 3 subnets -> needs 2 extra bits -> 4 subnets of /26
    subnets = calc.split_network("192.168.1.0/24", count=3)
    assert len(subnets) == 4
    assert subnets[0].prefixlen == 26


def test_split_count_one_returns_same_block():
    subnets = calc.split_network("10.0.0.0/8", count=1)
    assert len(subnets) == 1
    assert str(subnets[0]) == "10.0.0.0/8"


def test_split_requires_exactly_one_option():
    with pytest.raises(ValueError):
        calc.split_network("10.0.0.0/24")
    with pytest.raises(ValueError):
        calc.split_network("10.0.0.0/24", new_prefix=26, count=2)


def test_split_rejects_smaller_prefix():
    with pytest.raises(ValueError):
        calc.split_network("10.0.0.0/24", new_prefix=20)


# --------------------------------------------------------------------------- #
# prefix_for_hosts
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "hosts,expected_prefix",
    [
        (1, 30),    # min block
        (2, 30),    # 2 + 2 = 4 addresses
        (50, 26),   # 52 -> 64 addresses -> /26
        (100, 25),  # 102 -> 128 addresses -> /25
        (254, 24),  # 256 -> /24
        (500, 23),  # 502 -> 512 -> /23
    ],
)
def test_prefix_for_hosts_ipv4(hosts, expected_prefix):
    assert calc.prefix_for_hosts(hosts, version=4) == expected_prefix


def test_prefix_for_hosts_rejects_zero():
    with pytest.raises(ValueError):
        calc.prefix_for_hosts(0)


# --------------------------------------------------------------------------- #
# VLSM
# --------------------------------------------------------------------------- #
def test_vlsm_allocates_largest_first_and_aligned():
    reqs = [
        calc.HostRequirement("Sales", 100),
        calc.HostRequirement("IT", 50),
        calc.HostRequirement("Guest", 10),
        calc.HostRequirement("Link", 2),
    ]
    allocations = calc.vlsm("10.0.0.0/24", reqs)

    # Largest requirement first.
    assert allocations[0].requirement.name == "Sales"
    assert str(allocations[0].network) == "10.0.0.0/25"    # 128 addrs
    assert str(allocations[1].network) == "10.0.0.128/26"  # 64 addrs
    assert str(allocations[2].network) == "10.0.0.192/28"  # 16 addrs
    assert str(allocations[3].network) == "10.0.0.208/30"  # 4 addrs

    # Every allocation stays inside the base and holds enough usable hosts.
    base = ipaddress.ip_network("10.0.0.0/24")
    for a in allocations:
        assert a.network.subnet_of(base)
        assert a.usable >= a.requirement.hosts


def test_vlsm_no_overlap():
    reqs = [
        calc.HostRequirement("A", 60),
        calc.HostRequirement("B", 60),
        calc.HostRequirement("C", 28),
    ]
    allocations = calc.vlsm("172.16.0.0/24", reqs)
    nets = [a.network for a in allocations]
    for i, left in enumerate(nets):
        for right in nets[i + 1 :]:
            assert not left.overlaps(right)


def test_vlsm_raises_when_too_big():
    reqs = [
        calc.HostRequirement("Huge", 200),
        calc.HostRequirement("AlsoHuge", 200),
    ]
    with pytest.raises(calc.InsufficientSpaceError):
        calc.vlsm("10.0.0.0/24", reqs)


# --------------------------------------------------------------------------- #
# contains / summarize
# --------------------------------------------------------------------------- #
def test_contains():
    assert calc.contains("192.168.0.0/16", "192.168.5.5") is True
    assert calc.contains("192.168.0.0/16", "10.0.0.1") is False


def test_summarize_collapses_adjacent():
    result = calc.summarize(["192.168.0.0/24", "192.168.1.0/24"])
    assert [str(n) for n in result] == ["192.168.0.0/23"]


def test_summarize_leaves_disjoint_alone():
    result = calc.summarize(["10.0.0.0/24", "10.0.2.0/24"])
    assert len(result) == 2
