{ config, lib, pkgs, ... }:
let
  cfg = config.programs.lucid;
  lumen = lib.getExe' cfg.package "lucid-lumen";
  lens = lib.getExe' cfg.package "lucid-lens";
  clock = lib.getExe' cfg.package "lucid-clock";

  # Reject a stale/missing compositor environment or an existing notification
  # daemon. This is a safety check, not a replacement for removing the old
  # shell's Hyprland autostart before opting into the service.
  sessionCheck = pkgs.writeShellScript "lucid-session-check" ''
    set -eu
    if [[ -z ''${XDG_RUNTIME_DIR:-} || -z ''${HYPRLAND_INSTANCE_SIGNATURE:-} || -z ''${WAYLAND_DISPLAY:-} ]]; then
      echo "Lucid requires an imported Hyprland/Wayland session environment." >&2
      exit 1
    fi
    if [[ ! -S "$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock" ]]; then
      echo "Lucid cannot find the selected Hyprland instance socket." >&2
      exit 1
    fi
    reply=$(${pkgs.dbus}/bin/dbus-send --session --print-reply --reply-timeout=5000 \
      --dest=org.freedesktop.DBus /org/freedesktop/DBus \
      org.freedesktop.DBus.NameHasOwner string:org.freedesktop.Notifications)
    case "$reply" in
      *"boolean false"*) ;;
      *)
        echo "Lucid will not start alongside an existing notification daemon." >&2
        exit 1
        ;;
    esac
  '';
in
{
  options.programs.lucid = {
    enable = lib.mkEnableOption "the experimental Lucid shell and bundled applications";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../../packages/lucid { };
      defaultText = lib.literalExpression "pkgs.callPackage ../../packages/lucid { }";
      description = "The Lucid package to install and use for all launchers.";
    };

    desktopEntries.enable = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = ''
        Install application-menu entries for Lumen, Lens and Clock when Lucid
        is enabled. Does not set MIME defaults, register D-Bus services or
        change portal routing.
      '';
    };

    wallpaper.enable = lib.mkEnableOption ''
      static wallpaper selection and login restoration through Lucid's service.
      Uses the packaged awww backend, without application recoloring.
      Shell-only palette generation has its own wallpaper.colors.enable opt-in. Video wallpapers remain unsupported. Applies only to the
      Hyprland service, not other compositors or standalone invocations
    '';

    wallpaper.colors.enable = lib.mkEnableOption ''
      wallpaper-derived Matugen colors for Lucid only. Requires wallpaper.enable;
      writes only Lucid's palette/theme cache and never runs user Matugen
      templates, application hooks, or the general appearance integration
    '';

    locking.enable = lib.mkEnableOption ''
      password-based session locking in the Hyprland shell service. Requires
      the NixOS lucid-lock PAM service to be applied first. Does not enable
      idle timers or manage Hypridle
    '';

    systemd.enable = lib.mkEnableOption ''
      starting Lucid with Home Manager's hyprland-session.target. Requires
      Hyprland's Home Manager systemd integration. Remove the previous shell's
      Hyprland autostart first; the service does not stop other shells for you.
      This does not enable Lucid on niri or the general graphical-session target
    '';
  };

  config = lib.mkIf cfg.enable {
    home.packages = [ cfg.package ];

    xdg.desktopEntries = lib.mkIf cfg.desktopEntries.enable {
      "lucid.lumen" = {
        name = "Lumen";
        genericName = "File Manager";
        comment = "Browse files with Lucid's file manager";
        exec = "${lumen} %U";
        icon = "${cfg.package}/share/lucid/lucidlumen/lumen.svg";
        terminal = false;
        startupNotify = true;
        categories = [ "System" "FileTools" "FileManager" ];
        settings.StartupWMClass = "lucid.lumen";
        actions.new-window = {
          name = "New Window";
          exec = lumen;
        };
      };
      "lucid.lens" = {
        name = "Lens";
        genericName = "Image Viewer";
        comment = "View images with Lucid's image viewer";
        exec = "${lens} %U";
        icon = "${cfg.package}/share/lucid/lucidlens/lens.svg";
        terminal = false;
        startupNotify = true;
        categories = [ "Graphics" "Viewer" "Photography" ];
        settings.StartupWMClass = "lucid.lens";
      };
      "lucid.clock" = {
        name = "Clock";
        genericName = "Clock";
        comment = "Alarms, timers, stopwatch and reminders";
        exec = clock;
        icon = "${cfg.package}/share/lucid/lucidclock/clock.svg";
        terminal = false;
        startupNotify = true;
        categories = [ "Utility" "Clock" ];
        settings.StartupWMClass = "lucid.clock";
        actions = {
          alarms = { name = "Alarms"; exec = "${clock} alarms"; };
          timer = { name = "Timer"; exec = "${clock} timer"; };
          stopwatch = { name = "Stopwatch"; exec = "${clock} stopwatch"; };
          reminders = { name = "Reminders"; exec = "${clock} reminders"; };
        };
      };
    };

    assertions = [
      {
        assertion = !cfg.wallpaper.colors.enable || cfg.wallpaper.enable;
        message = "programs.lucid.wallpaper.colors.enable requires programs.lucid.wallpaper.enable.";
      }
    ] ++ lib.optionals cfg.systemd.enable [
      {
        assertion = config.wayland.windowManager.hyprland.enable
          && config.wayland.windowManager.hyprland.systemd.enable;
        message = "programs.lucid.systemd.enable requires wayland.windowManager.hyprland.enable and its systemd.enable option.";
      }
    ];

    systemd.user.services.lucid = lib.mkIf cfg.systemd.enable {
      Unit = {
        Description = "Lucid shell for Hyprland (experimental)";
        Documentation = "https://github.com/Sn3akyy1/lucid";
        After = [ "hyprland-session.target" ];
        PartOf = [ "hyprland-session.target" ];
        ConditionEnvironment = [ "WAYLAND_DISPLAY" "HYPRLAND_INSTANCE_SIGNATURE" ];
      };
      Service = {
        Type = "simple";
        ExecCondition = "${sessionCheck}";
        ExecStart = "${lib.getExe' cfg.package "lucid"} -n";
        Restart = "on-failure";
        RestartSec = 3;
        # Override inherited opt-ins. Wallpaper, colors and locking have
        # independent gates; other management integrations remain disabled.
        Environment = [
          "LUCID_MANAGE_WALLPAPER=${if cfg.wallpaper.enable then "1" else "0"}"
          "LUCID_ENABLE_WALLPAPER_COLORS=${if cfg.wallpaper.colors.enable then "1" else "0"}"
          "LUCID_ENABLE_LOCKING=${if cfg.locking.enable then "1" else "0"}"
        ]
          ++ map (name: "${name}=0") [
          "LUCID_MANAGE_APPEARANCE"
          "LUCID_MANAGE_HYPRLAND"
          "LUCID_MANAGE_IDLE"
          "LUCID_MANAGE_NIGHT_LIGHT"
          "LUCID_MANAGE_POLKIT"
          "LUCID_MANAGE_BLUETOOTH"
          "LUCID_ENABLE_LIVE_WALLPAPER"
        ];
      };
      Install.WantedBy = [ "hyprland-session.target" ];
    };
  };
}
