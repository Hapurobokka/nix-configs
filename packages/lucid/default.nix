{
  lib,
  stdenvNoCC,
  fetchgit,
  makeWrapper,
  wrapGAppsHook3,
  gobject-introspection,
  qt6,
  quickshell,
  python3,
  bash,
  coreutils,
  matugen,
  findutils,
  gnugrep,
  gnused,
  gawk,
  procps,
  util-linux,
  psmisc,
  pam,
  jq,
  curl,
  libarchive,
  openssl,
  qrencode,
  systemd,
  udisks2,
  smartmontools,
  zenity,
  glib,
  gtk3,
  gdk-pixbuf,
  librsvg,
  gsettings-desktop-schemas,
  xkeyboard-config,
  libxkbcommon,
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
  awww,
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
    python bash coreutils findutils gnugrep gnused gawk procps util-linux psmisc pam matugen
    jq curl libarchive openssl qrencode systemd udisks2 smartmontools zenity
    librsvg glib networkmanager bluez pulseaudio pipewire wireplumber brightnessctl
    upower hyprland hyprpicker grim wf-recorder ffmpeg wl-clipboard wtype cliphist
    tesseract imagemagick cava songrec libnotify xdg-utils xdg-terminal-exec
    inotify-tools ffmpegthumbnailer libjpeg exiv2 fastfetch quickshell awww
  ];
in
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "lucid";
  version = "1.21.1";

  # A normal GitHub archive includes over 1 GiB of optional wallpapers. A
  # partial, sparse fetch downloads the application without that collection.
  src = fetchgit {
    url = "https://github.com/Sn3akyy1/lucid.git";
    rev = "15f13429bc59b4a97223bcfe5592735cb1eb92be"; # v1.21.1
    hash = "sha256-oA1iPLUmWG9UMLWzOHdNpCyf+GCU5lhh1K39IzF2fTo=";
    fetchSubmodules = false;
    sparseCheckout = [ "/*" "!/wallpapers/" ];
    nonConeMode = true;
  };

  nativeBuildInputs = [
    makeWrapper
    python3
    gobject-introspection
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
  doInstallCheck = true;

  postPatch = ''
    python3 ${./.}/patch-source.py .
    substituteInPlace Xkb.qml \
      --replace-fail /usr/share/X11/xkb/rules/evdev.lst \
        ${xkeyboard-config}/share/X11/xkb/rules/evdev.lst
    substituteInPlace lucidkeys/keymap.py \
      --replace-fail '"libxkbcommon.so.0"' '"${lib.getLib libxkbcommon}/lib/libxkbcommon.so.0"'
    substituteInPlace Audio.qml \
      --replace-fail /usr/share/sounds/freedesktop/stereo/ \
        ${sound-theme-freedesktop}/share/sounds/freedesktop/stereo/
    # Tests execute a few upstream scripts before install/fixup. Patch their
    # interpreters now: /usr/bin/env is absent from the build sandbox.
    PATH=${lib.makeBinPath [ python bash ]}:$PATH patchShebangs --host .
  '';

  checkPhase = ''
    runHook preCheck
    python3 ${./.}/test-port.py . --patched
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/share/lucid/support" "$out/libexec" "$out/bin"
    cp -r -- *.qml I18nCore.js i18n/ lucid*/ assets VERSION LICENSE CHANGELOG.md "$out/share/lucid/"
    cp -r -- support/{cava,lucid,wallpaper,matugen} "$out/share/lucid/support/"
    # These are installer entry points, not part of an immutable application.
    rm -f "$out/share/lucid/installer.qml" "$out/share/lucid/lucidupdate/updater.py"
    # Upstream includes an unused, empty shell.qml in the preferences directory.
    # Fail closed if it ever becomes a real component rather than silently omit it.
    test ! -s lucidprefs/shell.qml
    rm "$out/share/lucid/lucidprefs/shell.qml"
    substitute ${./launcher.sh} "$out/libexec/lucid-launcher" \
      --subst-var-by out "$out" \
      --subst-var-by bash ${bash} \
      --subst-var-by version ${finalAttrs.version}
    chmod +x "$out/libexec/lucid-launcher"
    substitute ${./lock.sh} "$out/bin/lucid-lock" \
      --subst-var-by out "$out" \
      --subst-var-by bash ${bash} \
      --subst-var-by coreutils ${coreutils} \
      --subst-var-by jq ${jq}
    chmod +x "$out/bin/lucid-lock"
    substitute ${./check-runtime.py} "$out/libexec/lucid-check-runtime.py" \
      --subst-var-by qmlimportscanner ${qt6.qtdeclarative}/libexec/qmlimportscanner \
      --subst-var-by qmlcachegen ${qt6.qtdeclarative}/libexec/qmlcachegen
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

  installCheckPhase = ''
    runHook preInstallCheck
    checkHome=$(mktemp -d)
    checkEnv=(env -i HOME="$checkHome"
      XDG_CONFIG_HOME="$checkHome/config" XDG_CACHE_HOME="$checkHome/cache"
      XDG_STATE_HOME="$checkHome/state" XDG_DATA_HOME="$checkHome/data"
      LC_ALL=C.UTF-8)
    for app in lucid lucid-lumen lucid-lens lucid-clock; do
      "''${checkEnv[@]}" "$out/bin/$app" --version
    done
    "''${checkEnv[@]}" "$out/bin/lucid" --check-runtime
    # Diagnostics must not generate preferences or other per-user files.
    test -z "$(find "$checkHome" -mindepth 1 -print -quit)"
    python3 ${./.}/test-palette.py "$out/share/lucid" --matugen ${lib.getExe matugen}
    runHook postInstallCheck
  '';

  meta = {
    description = "Quickshell desktop shell for Hyprland (initial Nix port)";
    homepage = "https://github.com/Sn3akyy1/lucid";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "lucid";
  };
})
