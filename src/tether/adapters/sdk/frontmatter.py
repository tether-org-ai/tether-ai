"""SKILL.md front matter: a YAML block between two lines of three dashes."""

from typing import Any

import yaml

_FENCE = "---"


def parse(text: str) -> tuple[dict[str, Any], str]:
    """Split a document into its front matter (a dict, empty when there is none or it is invalid) and its body."""
    lines = text.lstrip("﻿").splitlines(keepends=True)
    if not lines or lines[0].strip() != _FENCE:
        return {}, text
    for index in range(1, len(lines)):
        if lines[index].strip() == _FENCE:
            try:
                data = yaml.safe_load("".join(lines[1:index]))
            except yaml.YAMLError:
                data = None
            return (data if isinstance(data, dict) else {}), "".join(lines[index + 1 :])
    return {}, text
