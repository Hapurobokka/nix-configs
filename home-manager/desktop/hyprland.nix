{ config, pkgs, ... }:
{
  # Lucid owns Hyprland; Noctalia remains installed/autostarted for niri.
  programs.lucid = {
    enable = true;
    systemd.enable = true;
    wallpaper.enable = true;
    wallpaper.colors.enable = true;
    locking.enable = true;
  };

  programs.hyprlock.enable = false;
  # Declarative suspend bridge only. Lucid may not rewrite/start another idle
  # daemon, and there are deliberately no inactivity or suspend listeners.
  services.hypridle = {
    enable = true;
    systemdTarget = "hyprland-session.target";
    settings.general = {
      lock_cmd = "${config.programs.lucid.package}/bin/lucid-lock";
      before_sleep_cmd = "${config.programs.lucid.package}/bin/lucid-lock";
      inhibit_sleep = 3; # Wait for the compositor's lock notification.
    };
  };
  systemd.user.services.hypridle = {
    Unit = {
      After = [ "lucid.service" ];
      Requires = [ "lucid.service" ];
      PartOf = [ "lucid.service" ];
    };
    Service.ExecCondition = "${pkgs.writeShellScript "lucid-idle-session-check" ''
      case ":''${XDG_CURRENT_DESKTOP,,}:" in
        *:hyprland:*) ;;
        *) exit 1 ;;
      esac
      end=$((SECONDS + 5))
      while (( SECONDS < end )); do
        if ${pkgs.coreutils}/bin/timeout -k 1 1 ${config.programs.lucid.package}/bin/lucid ipc call -- lock status 2>/dev/null \
            | ${pkgs.jq}/bin/jq -e '.enabled and .pamAvailable' >/dev/null 2>&1; then
          exit 0
        fi
        ${pkgs.coreutils}/bin/sleep 0.1
      done
      exit 1
    ''}";
  };
  services.hyprpolkitagent.enable = true;

  programs.hyprshot = {
    enable = true;
    saveLocation = "$HOME/Imágenes/Capturas de pantalla";
  };

  wayland.windowManager.hyprland = {
    enable     = true;
    configType = "lua";
    # NixOS supplies the portal backend and routing for both compositors.
    portalPackage = null;

    extraLuaFiles."config" = {
      content  = ./hyprland.lua;
      autoLoad = true;
    };
  };
}
