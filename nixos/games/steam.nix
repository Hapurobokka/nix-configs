{ pkgs, ... }:
{
  hardware.steam-hardware.enable = true;

  services.udev.extraRules = ''
    # Keep the DualSense touchpad available to games, but not as a desktop pointer.
    # Match the touchpad input node on both USB and Bluetooth.
    ACTION!="remove", SUBSYSTEM=="input", KERNEL=="event*", ATTRS{id/vendor}=="054c", ATTRS{name}=="*DualSense*Touchpad", ENV{LIBINPUT_IGNORE_DEVICE}="1"
  '';

  programs.steam = {
    package = pkgs.steam;
    enable = true;
    remotePlay.openFirewall = true;
    dedicatedServer.openFirewall = true;
    localNetworkGameTransfers.openFirewall = true;
    gamescopeSession.enable = true;
    extraCompatPackages = [ pkgs.proton-ge-bin ];
  };
  programs.gamemode.enable = true;
  environment.systemPackages = [ pkgs.mangohud ];
}
