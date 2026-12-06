"""A small robots.txt reader for this agent's user-agent and for '*'."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RobotsRules:
    rules: tuple[tuple[str, bool], ...]
    crawl_delay: float | None = None

    def blocks(self, path: str) -> bool:
        target = path or "/"
        matches = [(len(rule), allowed) for rule, allowed in self.rules if target.startswith(rule)]
        if not matches:
            return False
        longest = max(length for length, _allowed in matches)
        winners = [allowed for length, allowed in matches if length == longest]
        return not any(winners)


def parse_robots(text: str, agent_token: str) -> RobotsRules:
    groups: list[tuple[list[str], list[tuple[str, bool]], float | None]] = []
    agents: list[str] = []
    rules: list[tuple[str, bool]] = []
    delay: float | None = None

    def flush() -> None:
        nonlocal agents, rules, delay
        if agents:
            groups.append((agents, rules, delay))
        agents, rules, delay = [], [], None

    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            flush()
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "user-agent":
            if rules or delay is not None:
                flush()
            agents.append(value.lower())
        elif key == "disallow":
            if value:
                rules.append((value, False))
        elif key == "allow":
            if value:
                rules.append((value, True))
        elif key == "crawl-delay":
            try:
                delay = float(value)
            except ValueError:
                continue
    flush()
    token = agent_token.lower()
    selected = _select(groups, token)
    if selected is None:
        selected = _select(groups, "*")
    if selected is None:
        return RobotsRules(())
    selected_rules, selected_delay = selected
    return RobotsRules(tuple(selected_rules), selected_delay)


def _select(
    groups: list[tuple[list[str], list[tuple[str, bool]], float | None]],
    token: str,
) -> tuple[list[tuple[str, bool]], float | None] | None:
    for agents, rules, delay in groups:
        if token in agents:
            return rules, delay
    return None
