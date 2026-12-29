# k3s-lab modpack

The modpack for the k3s-lab Minecraft server (NeoForge 1.21.1). Players import the `.mrpack` from
[Releases](../../releases) into the Modrinth App; the server installs the same release.

- `pack.toml`: every mod, resource pack and shader, pinned by Modrinth version ID.
- `overrides/`: config for both sides; `server-overrides/`: config for the server only.
- `build.py`: checks the pins (right project, NeoForge 1.21.1, no missing dependency) and writes `dist/*.mrpack`.
- Release: push a tag `vX.Y.Z`; the `release` workflow builds and publishes it.

## Install (macOS)

```sh
brew install --cask modrinth
url=$(curl -s https://api.github.com/repos/p4radi53/k3s-lab-modpack/releases/latest | grep -o 'https://[^"]*\.mrpack')
curl -LO "$url"
open -a "Modrinth App" "${url##*/}"
```

The Modrinth App opens and creates a `k3s-lab-<version>` instance; launch it and join the server from
the multiplayer list.
