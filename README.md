# hapu's NixOS configuration

Personal NixOS and standalone Home Manager configuration for the `nixos` host
(`x86_64-linux`) and the `hapu` user. This is a host-specific setup, not a generic
installation template.

## What's configured

- **Desktops:** Hyprland and niri, with Noctalia.
- **Shell:** Nushell, with Home Manager-managed shell integrations and completions.
- **Editors:** nixCats Neovim, an alternate nvf Neovim package, Emacs, and Helix.
- **Appearance:** Stylix with the Base16 Stella theme, with per-application overrides.
- **Music:** MPD with PipeWire output.

Both compositor setups and all four editor configurations are intentional.

## Layout

```text
flake.nix                         Inputs and flake-parts outputs
flake.lock                        Pinned dependencies
nixos/
  flake-modules.nix                NixOS configuration entry point
  core/                           Boot, networking, locale, and users
  desktop/                        Display/login setup, audio, and portals
  hardware/                       Hardware settings and generated configuration
  dev/                            System development support
  games/                          Steam configuration
home-manager/
  flake-module.nix                 Standalone Home Manager entry point
  core/                           Home settings and package categories
  shell/                          Nushell and shell-tool modules
    nushell/                      jj and nb completion files
  desktop/                        Compositors, Noctalia, theming, and udiskie
  dev/                            Emacs, Helix, and Git
  media/                          MPD
nixcats/                          Local flake and Lua for the main Neovim package
nvf/                              Alternate Neovim flake module, config, and Lua
packages/lucid/                   Experimental Lucid package, integration and checks
```

NixOS, Home Manager, and nvf use `import-tree` within their configured module
subtrees. New `.nix` modules in those scopes are discovered automatically. The
generated hardware configuration is imported explicitly.

## Validate

Run these commands from the repository root. They evaluate the configurations
without building or activating them:

```bash
nix flake check --no-build --no-write-lock-file
nix eval --raw '.#nixosConfigurations.nixos.config.system.build.toplevel.drvPath' --no-write-lock-file
nix eval --raw '.#homeConfigurations."hapu@nixos".activationPackage.drvPath' --no-write-lock-file
```

## Build the editors

```bash
# Main Neovim configuration: nixcats/init.lua and nixcats/lua/
nix build .#nixcats-nvim

# Alternate configuration: nvf/config/ and nvf/lua/
nix build .#nvf-nvim
```

These build packages; they do not activate a NixOS or Home Manager generation.

### Norg tables in nvf

Put the cursor in a `: A1 : cell` and run `:NorgTablePreview` to open a read-only
grid (`q` closes it). A cell can continue on following lines; for multiple
paragraphs, open with `:: A1` and close with `::` on a line by itself. The preview
preserves line breaks, including blank lines between paragraphs.

The preview supports absolute ranges and motions. As a local extension to Norg,
either end of a range can also be a motion:

```norg
: . : Heading
: _-3> : A merged cell spanning A2 through D2
```

The start moves from the previous cell; the end moves from the resolved start.
Both ends are included, so `_-2>` would span `A2-C2` in this example. Mixed forms
such as `A2-2>` and `_-C2` work too. The next cell's motion starts from the
resolved end: after `A2-B2`, `>` lands on `C2`. Other Norg tools may not interpret
these relative ranges.

## Experimental Lucid package

The flake exposes `.#lucid` and `homeModules.lucid`. This repository now selects
Lucid for Hyprland, through Home Manager's Hyprland-session service.
Noctalia remains installed and configured for niri.
Still-image wallpaper selection/restoration and Matugen colors for Lucid are
enabled separately; application recoloring outside Lucid stays disabled.
Print and Super+Print use LucidShot for region/window capture.
Lens is the default image/video viewer for this user in both desktops, through
`home-manager/desktop/mime.nix`; audio and document associations are unchanged.
Password-based Lucid locking is configured on **Super+Shift+B** and before sleep,
without inactivity timers or automatic suspend. Super+L remains window focus.
The dedicated PAM policy requires applying **NixOS first, then Home Manager**;
activation may restart Lucid, so apply only while unlocked and after saving work.

**The agent has not activated locking.** Keep the session attended until you have
applied both configurations and verified your real account can unlock it.
See [the activation, locking and recovery notes](packages/lucid/README.md) for
commands, isolated checks and remaining live-service validation boundaries.

## Apply changes

```bash
sudo nixos-rebuild switch --flake .#nixos
home-manager switch --flake '.#hapu@nixos'
```

NixOS and Home Manager are separate outputs. Changes spanning both layers require
both switches. For portal ownership changes, apply NixOS first, then Home Manager,
and start a fresh desktop session before testing capture in each compositor.

## Configuration conventions

- Add user packages to `home-manager/core/packages/{cli,desktop,dev,gaming}.nix`.
  Check whether an enabled module already installs the same package first.
- Keep `pkgs-stable` in Home Manager for the documented `rar` workaround.
- Nushell completion files are referenced through Nix paths and sourced from the
  Nix store. Apply Home Manager again after editing them.
- NixOS owns portal routing in `nixos/desktop/portals.nix`: Hyprland handles its own
  capture, while niri keeps its module-provided GNOME/GTK routing. Home Manager's
  Hyprland `portalPackage = null` prevents a second portal setup.
- Ly and the KDE application packages live in `nixos/desktop/display.nix`; this
  does not enable the Plasma desktop.
- Keep dependency updates separate from structural cleanup. Use
  `nix flake update <input-name>` for a deliberate single-input update.
