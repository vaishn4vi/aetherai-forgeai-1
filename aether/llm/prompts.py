"""Prompt templates live in /prompts/*.md (committed, versioned, reviewable).

Template syntax: `{{variable}}`. A file may contain a `## SYSTEM` and a `## USER` section.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache

from aether.config import REPO_ROOT

PROMPT_DIR = REPO_ROOT / "prompts"
_VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    name: str
    system: str
    user: str
    sha: str

    def render(self, **kw: object) -> list[dict[str, str]]:
        def sub(t: str) -> str:
            def rep(m: re.Match[str]) -> str:
                k = m.group(1)
                if k not in kw:
                    raise KeyError(f"prompt '{self.name}' needs variable '{k}'")
                return str(kw[k])
            return _VAR.sub(rep, t)
        msgs = []
        if self.system.strip():
            msgs.append({"role": "system", "content": sub(self.system).strip()})
        msgs.append({"role": "user", "content": sub(self.user).strip()})
        return msgs


@lru_cache
def load_prompt(name: str) -> Prompt:
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode()).hexdigest()[:12]
    parts = re.split(r"^## (SYSTEM|USER)\s*$", text, flags=re.M)
    system, user = "", text
    if len(parts) > 1:
        sections = dict(zip(parts[1::2], parts[2::2]))
        system, user = sections.get("SYSTEM", ""), sections.get("USER", "")
    return Prompt(name=name, system=system, user=user, sha=sha)
