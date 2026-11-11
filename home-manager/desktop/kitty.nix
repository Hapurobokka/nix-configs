{ ... }:
{
  programs.kitty = {
    enable = true;
    font = {
      name = "Tiny5 Mono";
      size = 11;
    };
    settings = {
      background_opacity = "0.8";
      listen_on = "unix:/tmp/mykitty";
      allow_remote_control = "socket-only";
    };
    extraConfig = ''
      include current-theme.conf
    '';
  };

  xdg.configFile."kitty/current-theme.conf".source = ./kitty-kanagawa.conf;
}
