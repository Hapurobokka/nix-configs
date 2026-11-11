{ pkgs, ... }: {
  # Set your time zone.
  time.timeZone = "America/Mexico_City";

  # Select internationalisation properties.
  i18n.defaultLocale = "es_MX.UTF-8";
  console.keyMap = "la-latin1";
  services.xserver.xkb = {
    layout = "latam";
    variant = "";
  };
  fonts = {
    enableDefaultPackages = true;
    packages = with pkgs; [
      noto-fonts-cjk-sans
      noto-fonts-cjk-serif
      noto-fonts-color-emoji
      (stdenvNoCC.mkDerivation {
        pname = "tiny5mono";
        version = "0-unstable-36478e1";
        src = fetchFromGitHub {
          owner = "Gissio";
          repo = "font_Tiny5Mono";
          rev = "36478e1f5abba5f4215ec7d9e6e59888d4c97cb5";
          hash = "sha256-jXNwK3Ayp5dpfs2ucfqjvT3Akr7GUmlIhd7+ikiwILI=";
        };
        dontBuild = true;
        installPhase = ''
          runHook preInstall
          install -Dm644 fonts/ttf/*.ttf -t "$out/share/fonts/truetype"
          runHook postInstall
        '';
      })
    ];
  };
}
