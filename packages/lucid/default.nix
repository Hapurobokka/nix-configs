{
  lib,
  stdenvNoCC,
  fetchgit,
  makeWrapper,
  wrapGAppsHook3,
  qt6,
  quickshell,
  python3,
  bash,
  coreutils,
  findutils,
  gnugrep,
  gnused,
  gawk,
  procps,
  util-linux,
  psmisc,
  jq,
  curl,
  glib,
  gtk3,
  gdk-pixbuf,
  librsvg,
  gsettings-desktop-schemas,
  xkeyboard-config,
  sound-theme-freedesktop,
  networkmanager,
  bluez,
  pulseaudio,
  pipewire,
  wireplumber,
  brightnessctl,
  upower,
  hyprland,
  hyprpicker,
  grim,
  wf-recorder,
  ffmpeg,
  wl-clipboard,
  wtype,
  cliphist,
  tesseract,
  imagemagick,
  cava,
  songrec,
  libnotify,
  xdg-utils,
  xdg-terminal-exec,
  inotify-tools,
  ffmpegthumbnailer,
  libjpeg,
  exiv2,
  fastfetch,
}:
let
  python = python3.withPackages (ps: with ps; [
    pygobject3
    pycairo
    pillow
    numpy
    fonttools
  ]);
  runtimeInputs = [
    python bash coreutils findutils gnugrep gnused gawk procps util-linux psmisc
    jq curl glib networkmanager bluez pulseaudio pipewire wireplumber brightnessctl
    upower hyprland hyprpicker grim wf-recorder ffmpeg wl-clipboard wtype cliphist
    tesseract imagemagick cava songrec libnotify xdg-utils xdg-terminal-exec
    inotify-tools ffmpegthumbnailer libjpeg exiv2 fastfetch quickshell
  ];
in
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "lucid";
  version = "1.21-unstable-2026-11-13";

  # A normal GitHub archive includes over 1 GiB of optional wallpapers. A
  # partial, sparse fetch downloads the application without that collection.
  src = fetchgit {
    url = "https://github.com/Sn3akyy1/lucid.git";
    rev = "d1bcf8a69ddf76e8ed4be6bd4fc351b67ace3e00";
    hash = "sha256-FDOGADIEuN2n9BdyYUXTg+WpF4fvKGEQB2jFjgsTECc=";
    fetchSubmodules = false;
    sparseCheckout = [ "/*" "!/wallpapers/" ];
    nonConeMode = true;
  };

  nativeBuildInputs = [
    makeWrapper
    python3
    qt6.wrapQtAppsHook
    wrapGAppsHook3
  ];
  buildInputs = [
    python
    quickshell
    qt6.qtbase
    qt6.qtdeclarative
    qt6.qtwayland
    qt6.qt5compat
    qt6.qtmultimedia
    # QtQuick.Pdf is shipped by qtwebengine in this nixpkgs revision.
    qt6.qtwebengine
    qt6.qtimageformats
    qt6.qtsvg
    glib
    gtk3
    gdk-pixbuf
    librsvg
    gsettings-desktop-schemas
  ];

  dontBuild = true;
  dontConfigure = true;
  dontWrapQtApps = true;
  dontWrapGApps = true;
  doCheck = true;

  postPatch = ''
    python3 ${./patch-source.py} .
    substituteInPlace Xkb.qml \
      --replace-fail /usr/share/X11/xkb/rules/evdev.lst \
        ${xkeyboard-config}/share/X11/xkb/rules/evdev.lst
    substituteInPlace Audio.qml \
      --replace-fail /usr/share/sounds/freedesktop/stereo/ \
        ${sound-theme-freedesktop}/share/sounds/freedesktop/stereo/
  '';

  checkPhase = ''
    runHook preCheck
    python3 ${./.}/test-port.py . --patched
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/share/lucid/support" "$out/libexec" "$out/bin"
    cp -r -- *.qml lucid*/ assets VERSION LICENSE CHANGELOG.md "$out/share/lucid/"
    cp -r -- support/{cava,lucid,wallpaper,matugen} "$out/share/lucid/support/"
    # These are installer entry points, not part of an immutable application.
    rm -f "$out/share/lucid/installer.qml" "$out/share/lucid/lucidupdate/updater.py"
    substitute ${./launcher.sh} "$out/libexec/lucid-launcher" \
      --subst-var-by out "$out" \
      --subst-var-by bash ${bash} \
      --subst-var-by version ${finalAttrs.version}
    chmod +x "$out/libexec/lucid-launcher"
    PATH=${lib.makeBinPath [ python bash ]}:$PATH patchShebangs --host "$out/share/lucid"
    runHook postInstall
  '';

  postFixup = ''
    for app in shell lumen lens clock; do
      if [ "$app" = shell ]; then name=lucid; else name=lucid-$app; fi
      makeWrapper "$out/libexec/lucid-launcher" "$out/bin/$name" \
        --add-flags "$app" \
        --prefix PATH : ${lib.makeBinPath runtimeInputs} \
        "''${qtWrapperArgs[@]}" "''${gappsWrapperArgs[@]}"
    done
  '';

  meta = {
    description = "Quickshell desktop shell for Hyprland (initial Nix port)";
    homepage = "https://github.com/Sn3akyy1/lucid";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "lucid";
  };
})
