"""Every path the Pi programs use, in one place. Tests point GSB_ROOT at a temp folder (nothing real is touched).

On the box:
  /opt/gsb/factory/                 the software that came with the image (read-only system)
  /srv/gsb-data/                    the writable SSD part: quizzes, config, saves, trash, app/
  /srv/gsb-data/app/releases/<v>/   installed updates;  app/state.json = which one runs (+ the previous one)
  /run/gsb/                         status files (memory only): update.json, update-request, power-request
"""
from __future__ import annotations

import os


def _root() -> str:
    return os.environ.get("GSB_ROOT", "/")


def p(*parts: str) -> str:
    return os.path.join(_root(), *parts)


def factory() -> str:
    return os.environ.get("GSB_FACTORY") or p("opt", "gsb", "factory")


def data() -> str:
    return os.environ.get("GSB_DATA") or p("srv", "gsb-data")


def config() -> str:
    return os.path.join(data(), "config")


def app() -> str:
    return os.path.join(data(), "app")


def releases() -> str:
    return os.path.join(app(), "releases")


def state_file() -> str:
    return os.path.join(app(), "state.json")


def run() -> str:
    return os.environ.get("GSB_RUN_DIR") or p("run", "gsb")


def update_status() -> str:
    return os.path.join(run(), "update.json")


def update_request() -> str:
    return os.path.join(run(), "update-request")


def public_key() -> str:
    """The release signing key's PUBLIC half (the private half stays with the owner, never in the repo)."""
    return os.environ.get("GSB_PUBKEY") or os.path.join(factory(), "pi", "keys", "release-public.pem")


def hub_url() -> str:
    return os.environ.get("GSB_HUB_URL", "http://127.0.0.1:80")
