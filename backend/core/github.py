"""The few GitHub calls Launchpad needs, signed in as the GitHub App."""
import base64
import time

import httpx
import jwt

from core import config
from core.errors import NotYet, Permanent

# Everyday rights. The App may also archive and delete repos, but only admin=True asks for that, for one repo at a time.
EVERYDAY = {"actions": "read", "contents": "write", "metadata": "read", "repository_creation": "write",
            "workflows": "write"}


class GitHubError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def branch(repo):
    return config.GITOPS_BRANCH if repo == config.GITOPS_REPO else "main"


class GitHub:
    def __init__(self, transport=None):
        self.http = httpx.Client(base_url="https://api.github.com", timeout=20, transport=transport, follow_redirects=True,
                                 headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        self.token, self.token_until = "", 0.0
        self.seen = {}   # path -> (etag, answer): an unchanged answer costs nothing from the rate limit

    def _new_token(self, **limits):
        now = int(time.time())
        app = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": config.GITHUB_APP_ID},
                         config.GITHUB_KEY_FILE.read_text(), algorithm="RS256")
        answer = self.http.post(f"/app/installations/{config.GITHUB_INSTALLATION_ID}/access_tokens", json=limits,
                                headers={"Authorization": f"Bearer {app}"})
        return self._check(answer)["token"]

    def _everyday_token(self):
        if time.time() > self.token_until:
            self.token, self.token_until = self._new_token(permissions=EVERYDAY), time.time() + 3000   # it lasts an hour
        return self.token

    def _check(self, r):
        if r.is_success:
            return r.json() if r.content else {}
        try:
            message = r.json().get("message", "")
        except ValueError:
            message = r.text[:200]
        if r.status_code in (403, 429) and (r.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in r.headers
                                            or "rate limit" in message.lower()):
            wait = int(r.headers.get("retry-after") or 0) or int(r.headers.get("x-ratelimit-reset", 0)) - time.time()
            raise NotYet("GitHub's rate limit is used up, waiting", max(60, wait))
        if r.status_code == 401:
            self.token_until = 0
        text = f"GitHub refused {r.request.method} {r.request.url.path}: {r.status_code} {message}"
        if r.status_code == 403:
            raise Permanent(text)
        raise GitHubError(r.status_code, text)

    def call(self, method, path, body=None, admin_of=None, all_rights=False):
        if admin_of:
            token = self._new_token(repositories=[admin_of], permissions={"administration": "write", "metadata": "read"})
        elif all_rights:
            token = self._new_token()
        else:
            token = self._everyday_token()
        return self._check(self.http.request(method, path, json=body, headers={"Authorization": f"Bearer {token}"}))

    def get(self, path):
        """The answer, or None if it doesn't exist."""
        try:
            return self.call("GET", path)
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise

    def poll(self, path):
        """Like get, for questions asked again and again."""
        etag, known = self.seen.get(path, ("", None))
        r = self.http.get(path, headers={"Authorization": f"Bearer {self._everyday_token()}", "If-None-Match": etag})
        if r.status_code == 304:
            return known
        if r.status_code == 404:
            return None
        answer = self._check(r)
        self.seen[path] = (r.headers.get("etag", ""), answer)
        return answer

    # ---- repos and files ----
    def can_reach(self, name):
        """Is this repo on the App's list? GitHub only gives out a token for one that is."""
        try:
            return bool(self._new_token(repositories=[name]))
        except GitHubError as exc:
            if exc.status == 422:
                return False
            raise

    def repo(self, name):
        return self.get(f"/repos/{config.ORG}/{name}")

    def head(self, repo):
        return self.call("GET", f"/repos/{config.ORG}/{repo}/git/ref/heads/{branch(repo)}")["object"]["sha"]

    def read(self, repo, path, commit):
        found = self.get(f"/repos/{config.ORG}/{repo}/contents/{path}?ref={commit}")
        return base64.b64decode(found["content"]).decode() if found else None

    def commit(self, repo, parent, files, message):
        """One commit on the repo's branch with all the files; None deletes one. Refused if it has moved on since `parent`."""
        base = f"/repos/{config.ORG}/{repo}/git"
        tree = [{"path": path, "mode": "100644", "type": "blob"} | ({"sha": None} if text is None else {"content": text})
                for path, text in files.items()]
        base_tree = self.call("GET", f"{base}/commits/{parent}")["tree"]["sha"]
        new_tree = self.call("POST", f"{base}/trees", {"base_tree": base_tree, "tree": tree})["sha"]
        sha = self.call("POST", f"{base}/commits", {"message": message, "tree": new_tree, "parents": [parent]})["sha"]
        self.call("PATCH", f"{base}/refs/heads/{branch(repo)}", {"sha": sha, "force": False})
        return sha

    def jobs(self, repo, build_id):
        return (self.poll(f"/repos/{config.ORG}/{repo}/actions/runs/{build_id}/jobs") or {"jobs": []})["jobs"]

    def log(self, repo, job_id):
        """The text, or None: GitHub has no log for a job that still runs."""
        r = self.http.get(f"/repos/{config.ORG}/{repo}/actions/jobs/{job_id}/logs",
                          headers={"Authorization": f"Bearer {self._everyday_token()}"})
        return r.text if r.is_success else None

    def builds(self, repo, query, event="push"):
        found = self.poll(f"/repos/{config.ORG}/{repo}/actions/workflows/build.yml/runs?event={event}&{query}")
        return found["workflow_runs"] if found else []
