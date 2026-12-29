"""Build the .mrpack from pack.toml: python3 build.py <version>"""

import json
import struct
import sys
import tomllib
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

API = "https://api.modrinth.com/v2"
ROOT = Path(__file__).parent


def get(path, **params):
    query = urllib.parse.urlencode({k: json.dumps(v) for k, v in params.items()})
    req = urllib.request.Request(f"{API}/{path}?{query}", headers={"User-Agent": "k3s-lab-modpack-build"})
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def nbt_string(value):
    data = value.encode()
    return struct.pack(">H", len(data)) + data


def servers_dat(name, address):
    """Uncompressed NBT: {servers: [{name, ip}]}"""
    entry = b"\x08" + nbt_string("name") + nbt_string(name) + b"\x08" + nbt_string("ip") + nbt_string(address) + b"\x00"
    servers = b"\x09" + nbt_string("servers") + b"\x0a" + struct.pack(">i", 1) + entry
    return b"\x0a" + nbt_string("") + servers + b"\x00"


def env(side):
    return side if side in ("required", "optional", "unsupported") else "required"


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else "dev"
    pack = tomllib.loads((ROOT / "pack.toml").read_text())
    sections = {"mods": "mods", "server": "mods", "client": "mods", "resourcepacks": "resourcepacks", "shaderpacks": "shaderpacks"}
    pinned = {"server": "client", "client": "server", "resourcepacks": "server", "shaderpacks": "server"}
    entries = [(sec, slug, vid) for sec in sections for slug, vid in pack.get(sec, {}).items()]

    versions = {v["id"]: v for v in get("versions", ids=[vid for _, _, vid in entries])}
    projects = {p["id"]: p for p in get("projects", ids=sorted({v["project_id"] for v in versions.values()}))}
    in_pack = {versions[vid]["project_id"] for _, _, vid in entries if vid in versions}

    errors, files = [], []
    for sec, slug, vid in entries:
        v = versions.get(vid)
        if not v:
            errors.append(f"{slug}: version {vid} not found")
            continue
        p = projects[v["project_id"]]
        if p["slug"] != slug:
            errors.append(f"{slug}: version {vid} belongs to {p['slug']}")
        if sections[sec] == "mods":
            if "neoforge" not in v["loaders"] or pack["minecraft"] not in v["game_versions"]:
                errors.append(f"{slug}: {v['version_number']} is not for NeoForge {pack['minecraft']}")
            for dep in v["dependencies"]:
                if dep["dependency_type"] == "required" and dep.get("project_id") and dep["project_id"] not in in_pack:
                    errors.append(f"{slug}: required dependency {dep['project_id']} is missing")
        client = {"mods": env(p["client_side"]), "client": env(p["client_side"]), "server": "unsupported"}.get(sec, "required")
        server = {"mods": env(p["server_side"]), "server": "required"}.get(sec, "unsupported")
        f = next((f for f in v["files"] if f["primary"]), v["files"][0])
        files.append({
            "path": f"{sections[sec]}/{f['filename']}",
            "hashes": {"sha1": f["hashes"]["sha1"], "sha512": f["hashes"]["sha512"]},
            "env": {"client": client, "server": server},
            "downloads": [f["url"]],
            "fileSize": f["size"],
        })
    if errors:
        sys.exit("\n".join(errors))

    # Modrinth sides are per project; a library must go wherever a mod that needs it goes,
    # unless pack.toml keeps it off that side on purpose.
    by_project = {versions[vid]["project_id"]: (slug, sec, f) for (sec, slug, vid), f in zip(entries, files)}
    changed = True
    while changed:
        changed = False
        for (_, slug, vid), f in zip(entries, files):
            for dep in versions[vid]["dependencies"]:
                if dep["dependency_type"] != "required" or dep.get("project_id") not in by_project:
                    continue
                lib_slug, lib_sec, lib = by_project[dep["project_id"]]
                for side in ("client", "server"):
                    if f["env"][side] == "unsupported" or lib["env"][side] != "unsupported":
                        continue
                    if pinned.get(lib_sec) == side:
                        errors.append(f"{slug} needs {lib_slug} on the {side}, but [{lib_sec}] keeps it off")
                    else:
                        lib["env"][side] = "required"
                        changed = True
    if errors:
        sys.exit("\n".join(sorted(set(errors))))

    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": version,
        "name": pack["name"],
        "summary": pack["summary"],
        "files": files,
        "dependencies": {"minecraft": pack["minecraft"], "neoforge": pack["neoforge"]},
    }
    out = ROOT / "dist" / f"{pack['name']}-{version}.mrpack"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("modrinth.index.json", json.dumps(index, indent=1))
        z.writestr("overrides/servers.dat", servers_dat(pack["multiplayer"]["name"], pack["multiplayer"]["address"]))
        for path in sorted([*(ROOT / "overrides").rglob("*"), *(ROOT / "server-overrides").rglob("*")]):
            if path.is_file():
                z.write(path, path.relative_to(ROOT).as_posix())
    print(f"{out.name}: {len(files)} files")


if __name__ == "__main__":
    main()
