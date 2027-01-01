"""Update opted-in, single-asset GitHub release casks without evaluating Ruby."""
import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

MARKER = "  # update: github-release"
VERSION = r"[0-9]+(?:\.[0-9]+)*"
URL = (r'  url "https://github\.com/([\w.-]+/[\w.-]+)/releases/download/'
       r'(v?)#\{version\}/([a-zA-Z0-9_.+-]+(?:#\{version\}[a-zA-Z0-9_.+-]*)?)"')


def one(pattern, text):
    matches = re.findall("^" + pattern + "$", text, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one match for {pattern}")
    return matches[0]


def latest(repo):
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


def checksum(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        return hashlib.file_digest(response, "sha256").hexdigest()


def updated(text, verify=False):
    if MARKER not in text.splitlines():
        return text
    current = one(rf'  version "({VERSION})"', text)
    old_hash = one(r'  sha256 "([a-f0-9]{64})"', text)
    repo, prefix, template = one(URL, text)
    release = latest(repo)
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(prefix + VERSION, tag):
        raise ValueError(f"Unexpected release {tag!r}")
    version = tag.removeprefix(prefix)
    if tuple(map(int, version.split("."))) < tuple(map(int, current.split("."))):
        raise ValueError(f"Refusing downgrade {current} -> {version}")

    name = template.replace("#{version}", version)
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    assets = [a for a in release["assets"] if a["name"] == name and a["state"] == "uploaded"]
    if len(assets) != 1 or assets[0]["browser_download_url"] != url:
        raise ValueError(f"Missing or unexpected asset for {url}")
    digest = assets[0].get("digest") or ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError(f"Missing GitHub SHA-256 for {name}")
    new_hash = digest.removeprefix("sha256:")
    if current == version and old_hash != new_hash:
        raise ValueError(f"Asset changed for existing version {version}. Review manually.")
    if (verify or current != version) and checksum(url) != new_hash:
        raise ValueError(f"Downloaded SHA-256 mismatch for {name}")
    print(f"{repo}  {current} -> {version}", flush=True)
    return (text.replace(f'  version "{current}"\n', f'  version "{version}"\n')
                .replace(f'  sha256 "{old_hash}"', f'  sha256 "{new_hash}"'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Download even unchanged assets")
    parser.add_argument("--check", action="store_true", help="Report pending updates without writing")
    args = parser.parse_args()
    changes = {}
    failed = False
    for path in sorted(Path("Casks").glob("*.rb")):
        try:
            original = path.read_text()
            result = updated(original, args.verify)
            if result != original:
                changes[path] = result
        except (ValueError, KeyError, OSError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            failed = True
    if not args.check:
        for path, result in changes.items():
            path.write_text(result)
    return int(failed or (args.check and bool(changes)))


if __name__ == "__main__":
    sys.exit(main())
