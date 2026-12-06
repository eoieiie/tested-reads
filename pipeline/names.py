"""Human-readable display names for VALORANT identifiers."""

from __future__ import annotations


_AGENTS = {"kay/o": "KAY/O"}
_ABILITIES = {
    "zero-point": "ZERO/POINT",
    "trapwire": "Trapwire",
    "alarmbot": "Alarmbot",
    "turret": "Turret",
    "recon-bolt": "Recon Bolt",
    "spycam": "Spycam",
    "nanoswarm": "Nanoswarm",
    "owl-drone": "Owl Drone",
    "haunt": "Haunt",
    "prowler": "Prowler",
    "razorvine": "Razorvine",
    "shear": "Shear",
    "arc-rose": "Arc Rose",
    "sonic-sensor": "Sonic Sensor",
    "gravnet": "GravNet",
    "trademark": "Trademark",
    "stealth-drone": "Stealth Drone",
}


def agent_name(identifier: str) -> str:
    """Return the display name for an agent identifier."""
    key = identifier.strip().lower()
    return _AGENTS.get(key, key.replace("-", " ").title())


def ability_name(identifier: str) -> str:
    """Return the display name for an ability identifier."""
    key = identifier.strip().lower()
    return _ABILITIES.get(key, key.replace("-", " ").title())


def map_name(identifier: str) -> str:
    """Return the title-cased display name for a map identifier."""
    return identifier.strip().replace("-", " ").title()


def possessive_name(name: str) -> str:
    """Return a grammatical possessive form, including names ending in s."""
    return f"{name}'" if name.lower().endswith("s") else f"{name}'s"