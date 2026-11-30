"""subnetcalc — a small IPv4/IPv6 subnet calculator and VLSM planner."""

from .calculator import (
    Allocation,
    HostRequirement,
    InsufficientSpaceError,
    SubnetInfo,
    analyze,
    contains,
    prefix_for_hosts,
    split_network,
    summarize,
    vlsm,
)

__version__ = "0.1.0"

__all__ = [
    "Allocation",
    "HostRequirement",
    "InsufficientSpaceError",
    "SubnetInfo",
    "analyze",
    "contains",
    "prefix_for_hosts",
    "split_network",
    "summarize",
    "vlsm",
    "__version__",
]
