# k3s-lab modpack

The modpack for the k3s-lab Minecraft server (NeoForge 1.21.1). Players import the `.mrpack` from
[Releases](../../releases) into the Modrinth App; the server installs the same release.

- `pack.toml`: every mod, resource pack and shader, pinned by Modrinth version ID.
- `build.py`: checks the pins (right project, NeoForge 1.21.1, no missing dependency) and writes `dist/*.mrpack`.
- Release: push a tag `vX.Y.Z`; the `release` workflow builds and publishes it.
