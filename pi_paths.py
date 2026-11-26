#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Discover real pi agent paths on this machine."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List


def user_home() -> str:
    return os.path.expanduser("~")


def candidate_pi_roots() -> List[str]:
    home = user_home()
    roots = [
        os.path.join(home, ".pi"),
        os.path.join(home, ".config", "pi"),
    ]
    # Windows legacy / alternate locations
    appdata = os.environ.get("APPDATA")
    local = os.environ.get("LOCALAPPDATA")
    if appdata:
        roots.append(os.path.join(appdata, "pi"))
    if local:
        roots.append(os.path.join(local, "pi"))
    # macOS Application Support (if someone stored there)
    mac_app = os.path.join(home, "Library", "Application Support", "pi")
    roots.append(mac_app)
    # de-dup preserve order
    seen = set()
    out: List[str] = []
    for r in roots:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


@dataclass
class PiPaths:
    root: str
    agent_dir: str
    models_file: str
    settings_file: str
    packages_dir: str

    @property
    def exists(self) -> bool:
        return os.path.isdir(self.agent_dir)


def discover_pi_paths() -> PiPaths:
    """Pick the best existing pi root, preferring one that has models/settings."""
    best: PiPaths | None = None
    for root in candidate_pi_roots():
        agent = os.path.join(root, "agent")
        models = os.path.join(agent, "models.json")
        settings = os.path.join(agent, "settings.json")
        packages = os.path.join(agent, "npm", "node_modules")
        paths = PiPaths(
            root=root,
            agent_dir=agent,
            models_file=models,
            settings_file=settings,
            packages_dir=packages,
        )
        score = 0
        if os.path.isdir(agent):
            score += 2
        if os.path.isfile(models):
            score += 5
        if os.path.isfile(settings):
            score += 5
        if score > 0 and (best is None or score > _score(best)):
            best = paths
            best._score = score  # type: ignore[attr-defined]

    if best is not None:
        return best

    # fallback create default
    root = os.path.join(user_home(), ".pi")
    agent = os.path.join(root, "agent")
    return PiPaths(
        root=root,
        agent_dir=agent,
        models_file=os.path.join(agent, "models.json"),
        settings_file=os.path.join(agent, "settings.json"),
        packages_dir=os.path.join(agent, "npm", "node_modules"),
    )


def _score(p: PiPaths) -> int:
    return int(getattr(p, "_score", 0))
