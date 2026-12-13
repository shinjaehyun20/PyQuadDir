"""Use the same version in source, frozen applications and Windows resources."""
from pathlib import Path
import tomllib

with Path(__file__).with_name("pyproject.toml").open("rb") as stream:
    APP_VERSION = tomllib.load(stream)["project"]["version"]
