from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from typing import Iterable

import requests


@dataclass(slots=True)
class GitHubRepoRef:
    owner: str
    repo: str

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"


@dataclass(slots=True)
class GitHubSnapshot:
    repo: GitHubRepoRef
    default_branch: str = ""
    root_files: list[str] = None  # type: ignore[assignment]
    readme_text: str = ""
    fetched_files: dict[str, str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.root_files is None:
            self.root_files = []
        if self.fetched_files is None:
            self.fetched_files = {}


class GitHubLightFetcher:
    def __init__(self, token: str = "", timeout_seconds: int = 10):
        self.token = token
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()

    def fetch_snapshot(
        self,
        code_url: str,
        *,
        extra_files: Iterable[str] = (),
    ) -> GitHubSnapshot | None:
        repo = parse_github_repo(code_url)
        if not repo:
            return None
        headers = {"Accept": "application/vnd.github+json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        snapshot = GitHubSnapshot(repo=repo)
        info = self._get_json(f"https://api.github.com/repos/{repo.slug}", headers=headers)
        if isinstance(info, dict):
            snapshot.default_branch = str(info.get("default_branch") or "")

        contents = self._get_json(f"https://api.github.com/repos/{repo.slug}/contents/", headers=headers)
        if isinstance(contents, list):
            snapshot.root_files = [str(item.get("name") or "") for item in contents if isinstance(item, dict)]

        readme = self._get_json(f"https://api.github.com/repos/{repo.slug}/readme", headers=headers)
        if isinstance(readme, dict):
            content = readme.get("content")
            if isinstance(content, str):
                try:
                    snapshot.readme_text = base64.b64decode(content).decode("utf-8", errors="ignore")
                except Exception:
                    snapshot.readme_text = ""

        for name in extra_files:
            if name in snapshot.root_files:
                text = self.fetch_text_file(repo, name, headers=headers)
                if text is not None:
                    snapshot.fetched_files[name] = text

        return snapshot

    def fetch_text_file(self, repo: GitHubRepoRef, path: str, *, headers: dict[str, str] | None = None) -> str | None:
        headers = headers or {"Accept": "application/vnd.github+json"}
        url = f"https://api.github.com/repos/{repo.slug}/contents/{path.lstrip('/')}"
        body = self._get_json(url, headers=headers)
        if not isinstance(body, dict):
            return None
        content = body.get("content")
        if not isinstance(content, str):
            return None
        try:
            return base64.b64decode(content).decode("utf-8", errors="ignore")
        except Exception:
            return None

    def _get_json(self, url: str, *, headers: dict[str, str]) -> object:
        try:
            resp = self.session.get(url, headers=headers, timeout=self.timeout_seconds)
            if resp.status_code >= 400:
                return {}
            return resp.json()
        except Exception:
            return {}


def parse_github_repo(url: str) -> GitHubRepoRef | None:
    raw = (url or "").strip()
    if not raw:
        return None
    # Accept common forms:
    # - https://github.com/owner/repo
    # - https://github.com/owner/repo/
    # - https://github.com/owner/repo/tree/main/...
    # - git@github.com:owner/repo.git
    # - https://github.com/owner/repo.git
    m = re.search(r"github\.com[:/]+(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)", raw)
    if not m:
        return None
    owner = m.group("owner")
    repo = m.group("repo")
    repo = repo.removesuffix(".git")
    return GitHubRepoRef(owner=owner, repo=repo)

