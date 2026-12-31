"""The licences of everything the installation contains, from one list: licences/components.json.

    python tools/licences.py                      writes THIRD_PARTY_NOTICES.md
    python tools/licences.py --sbom FILE          writes the bill of materials (CycloneDX 1.6, JSON)
    python tools/licences.py --built APP --pyz TOC   (build.ps1) compares the list with what was really built and
                                                  stops when something is missing, new, of another version or not approved

Copyright (C) 2026 Tihomir Veselinovi\u0107 - GPL-3.0-or-later
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(ROOT, "licences", "components.json")
TEXTS = os.path.join(ROOT, "licences", "texts")
NOTICES = os.path.join(ROOT, "THIRD_PARTY_NOTICES.md")
OWN = ("xmetrica/*", "docs/*", "examples/*", "LICENSE", "VALIDATION.md")         # files of Xmetrica itself
NAMES = {"LicenseRef-Public-Domain": "public domain", "blessing": "public domain (SQLite)", "LicenseRef-Unlimited": "unlimited use",
         "LicenseRef-Microsoft-Visual-Cpp-Runtime": "Microsoft redistributable"}
BASE_R = {"base", "compiler", "datasets", "graphics", "grDevices", "grid", "methods", "parallel", "splines", "stats", "stats4",
          "tcltk", "tools", "utils"}
R_LICENCES = {"MIT + file LICENSE": "MIT", "Unlimited": "LicenseRef-Unlimited", "GPL-2 | GPL-3": "GPL-2.0-only OR GPL-3.0-only",
              "GPL (>= 2)": "GPL-2.0-or-later", "GPL (>= 2) | file LICENCE": "GPL-2.0-or-later", "GPL": "GPL-2.0-or-later",
              "LGPL (>= 2)": "LGPL-2.0-or-later"}


def load() -> dict:
    with open(LIST, encoding="utf-8") as f:
        return json.load(f)


def version() -> str:
    with open(os.path.join(ROOT, "xmetrica", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'__version__ = "(.+)"', f.read()).group(1)


def pinned() -> dict[str, str]:
    """The versions build.ps1 asks for: {'numpy': '2.1.3', ..., 'python': ..., 'r': ...}."""
    with open(os.path.join(ROOT, "build", "build.ps1"), encoding="utf-8") as f:
        text = f.read()
    out = {m[0].lower(): m[1] for m in re.findall(r'"([\w-]+)==([\w.]+)"', text)}
    out["python"] = re.search(r'\$PyVersion = "(.+)"', text).group(1)
    out["r"] = re.search(r'\$RVersion\s*= "(.+)"', text).group(1)
    return out


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def problems(tidy: bool = True) -> list[str]:
    """What is wrong with the list itself; checked by the tests on every change."""
    d, out = load(), []
    used = set()
    for c in d["components"]:
        if c["licence"] not in d["approved"]:
            out.append(f"{c['name']}: the licence {c['licence']} is not approved")
        if not c["texts"] and not c.get("note"):
            out.append(f"{c['name']}: no licence text")
        for t in c["texts"]:
            used.add(t)
            if not os.path.isfile(os.path.join(TEXTS, t)) or os.path.getsize(os.path.join(TEXTS, t)) < 300:
                out.append(f"{c['name']}: the licence text {t} is missing")
    if tidy:                             # an extra text does no harm in a build folder that was updated by hand
        out += [f"licences/texts/{t} belongs to no component" for t in sorted(set(os.listdir(TEXTS)) - used)]
    have = {_key(n): c["version"] for c in d["components"] for n in c.get("dist", [])}
    have.update({c["name"].lower(): c["version"] for c in d["components"] if c["name"] in ("Python", "R")})
    for name, v in pinned().items():
        if _key(name) not in have:
            out.append(f"{name} {v} is in build.ps1 but not in licences/components.json")
        elif have[_key(name)] != v:
            out.append(f"{name}: {v} in build.ps1, {have[_key(name)]} in licences/components.json")
    out += [f"{n} {v} is not pinned in build.ps1" for n, v in have.items() if n not in {_key(p) for p in pinned()}
            and n not in ("pyside6-essentials", "pyside6-addons", "shiboken6")]
    return out


def built(app: str, pyz: str) -> list[str]:
    """What is in the built program but not in the list, or in another version."""
    d, out = load(), problems(tidy=False)
    inside = os.path.join(app, "_internal")
    patterns = list(OWN) + [p for c in d["components"] for p in c.get("files", [])]
    for folder, _dirs, files in os.walk(inside):
        for f in files:
            rel = os.path.relpath(os.path.join(folder, f), inside).replace(os.sep, "/")
            if not any(fnmatch.fnmatch(rel.lower(), p.lower()) for p in patterns):
                out.append(f"_internal/{rel} belongs to no component of the list")
    from importlib import metadata                    # run with the Python that built the program
    dists = {_key(n): c for c in d["components"] for n in c.get("dist", [])}
    owners = metadata.packages_distributions()
    with open(pyz, encoding="utf-8") as f:
        toc = ast.literal_eval(f.read())
    entries = next(x for x in toc if isinstance(x, list) and x and isinstance(x[0], tuple))
    tops = {str(name).split(".")[0] for name, path, _kind in entries if "site-packages" in str(path).lower()}
    seen = set()
    for top in sorted(tops):
        for dist in owners.get(top, ["pyinstaller" if top.startswith("_pyi") else f"module {top}"]):
            if dist in seen:
                continue
            seen.add(dist)
            c = dists.get(_key(dist))
            if c is None:
                out.append(f"the Python package {dist} is in the program but not in the list")
            elif metadata.version(dist) != c["version"]:
                out.append(f"{dist}: {metadata.version(dist)} was built, the list says {c['version']}")
    listed = {c["name"]: c for c in d["components"] if c.get("r_package")}
    library = os.path.join(app, "R", "library")
    found = set(os.listdir(library)) if os.path.isdir(library) else set()
    if not found:
        out.append("R was not found in the built program")
    for p in sorted(found - BASE_R):
        info = _description(os.path.join(library, p, "DESCRIPTION"))
        c = listed.get(p)
        if c is None:
            out.append(f"the R package {p} is in the program but not in the list")
        elif info["Version"] != c["version"] or R_LICENCES.get(info["License"]) != c["licence"]:
            out.append(f"R package {p}: {info['Version']}, {info['License']} was built; the list says {c['version']}, {c['licence']}")
    out += [f"the R package {p} is in the list but not in the program" for p in sorted(set(listed) - found) if found]
    for name in ("THIRD_PARTY_NOTICES.md", "licences"):
        if not os.path.exists(os.path.join(app, name)):
            out.append(f"{name} is not in the program folder")
    return out


def _description(path: str) -> dict:
    with open(path, encoding="utf-8", errors="replace") as f:
        return dict(re.findall(r"^(\w+): (.+)$", f.read(), re.M))


def notices() -> str:
    d = load()
    out = ["# Third-party notices", "",
           "Xmetrica is free software under the GNU General Public License, version 3 or later (see `LICENSE`). Its installation also "
           "contains the software in this list. Each part stays under its own licence; the full texts are in the folder "
           "`licences/texts`.", "",
           "Written by `python tools/licences.py` from `licences/components.json`; do not edit by hand.", "",
           "| Component | Version | Licence | Texts | Part of |", "|---|---|---|---|---|"]
    for c in d["components"]:
        texts = ", ".join(f"[{t}](licences/texts/{t})" for t in c["texts"]) or "-"
        out.append(f"| [{c['name']}]({c['url']}) | {c['version']} | {NAMES.get(c['licence'], c['licence'])} | {texts} | "
                   f"{c.get('inside') or ('R' if c.get('r_package') else 'Xmetrica')} |")
    out += ["", "## Notes", ""] + [f"- **{c['name']}**: {c['note']}" for c in d["components"] if c.get("note")]
    out += ["", "## Source code", "",
            "The source code of Xmetrica is at https://github.com/tihomirveselinovic/Xmetrica. Xmetrica does not change the software in "
            "this list. The source code of the parts under the GPL and the LGPL, in exactly the versions of the installation:", ""]
    out += [f"- {c['name']} {c['version']}: {c['source']}" for c in d["components"] if c.get("source")]
    out += ["- R packages: `https://cran.r-project.org/package=NAME`, older versions in the Archive folder of CRAN", "",
            "If you cannot get the source code from these addresses, write in the user group "
            "(https://groups.google.com/g/xmetrica) and you will get it.", ""]
    return "\n".join(out)


def sbom() -> dict:
    d, v = load(), version()
    parts, inside = [], {}
    for c in d["components"]:
        ref = c.get("purl") or f"component:{_key(c['name'])}"
        item = {"type": "library", "bom-ref": ref, "name": c["name"], "version": c["version"],
                "licenses": [{"expression": c["licence"]}],
                "externalReferences": [{"type": "website", "url": c["url"]}]}
        if c.get("purl"):
            item["purl"] = c["purl"]
        if c.get("source"):
            item["externalReferences"].append({"type": "source-distribution", "url": c["source"]})
        if c.get("inside"):
            item["properties"] = [{"name": "xmetrica:part-of", "value": c["inside"]}]
        parts.append(item)
        inside[ref] = c
    top = f"pkg:github/tihomirveselinovic/Xmetrica@v{v}"
    return {"$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json", "bomFormat": "CycloneDX", "specVersion": "1.6",
            "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, top)}", "version": 1,
            "metadata": {"timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "component": {"type": "application", "bom-ref": top, "name": "Xmetrica", "version": v, "purl": top,
                                       "licenses": [{"expression": "GPL-3.0-or-later"}],
                                       "externalReferences": [{"type": "vcs", "url": "https://github.com/tihomirveselinovic/Xmetrica"}]}},
            "components": parts, "dependencies": [{"ref": top, "dependsOn": [p["bom-ref"] for p in parts]}]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sbom")
    ap.add_argument("--built")
    ap.add_argument("--pyz")
    a = ap.parse_args()
    bad = built(a.built, a.pyz) if a.built else problems(tidy=False)
    for b in bad:
        print("  LICENCES:", b)
    if bad:
        print("Correct licences/components.json (and licences/texts) before the program is given to anybody.")
        return 1
    if a.sbom:
        with open(a.sbom, "w", encoding="utf-8", newline="\n") as f:
            json.dump(sbom(), f, indent=1, ensure_ascii=False)
        print(f"  {a.sbom}")
    elif not a.built:
        with open(NOTICES, "w", encoding="utf-8", newline="\n") as f:
            f.write(notices())
        print(f"written {NOTICES}")
    if a.built:
        print(f"  Licences: {len(load()['components'])} components, all listed, with approved licences and texts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
