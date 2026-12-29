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
    sections = {"mods": "mods", "client": "mods", "resourcepacks": "resourcepacks", "shaderpacks": "shaderpacks"}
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
        client = env(p["client_side"]) if sec in ("mods", "client") else "required"
        server = env(p["server_side"]) if sec == "mods" else "unsupported"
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

    # Modrinth sides are per project; a library must go wherever a mod that needs it goes.
    by_project = {versions[vid]["project_id"]: f for (_, _, vid), f in zip(entries, files)}
    changed = True
    while changed:
        changed = False
        for (_, _, vid), f in zip(entries, files):
            for dep in versions[vid]["dependencies"]:
                lib = by_project.get(dep.get("project_id")) if dep["dependency_type"] == "required" else None
                for side in ("client", "server"):
                    if lib and f["env"][side] != "unsupported" and lib["env"][side] == "unsupported":
                        lib["env"][side] = "required"
                        changed = True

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
        z.writestr("overrides/servers.dat", servers_dat(pack["server"]["name"], pack["server"]["address"]))
        for path in sorted((ROOT / "overrides").rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(ROOT).as_posix())
    print(f"{out.name}: {len(files)} files")


if __name__ == "__main__":
    main()
