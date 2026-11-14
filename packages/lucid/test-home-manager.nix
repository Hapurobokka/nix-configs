{ pkgs, home-manager }:
let
  inherit (pkgs) lib;
  module = ../../home-manager/desktop/lucid.nix;
  evaluate = withModule: extra:
    (home-manager.lib.homeManagerConfiguration {
      inherit pkgs;
      modules = lib.optional withModule module ++ [
        {
          home.username = "lucid-test";
          home.homeDirectory = "/home/lucid-test";
          home.stateVersion = "26.05";
          wayland.windowManager.hyprland.extraLuaFiles.test = {
            content = "-- Evaluation fixture only; never activated.";
            autoLoad = true;
          };
        }
        extra
      ];
    }).config;
  baseline = evaluate false { };
  disabled = evaluate true { };
  installed = evaluate true { programs.lucid.enable = true; };
  noEntries = evaluate true {
    programs.lucid = { enable = true; desktopEntries.enable = false; };
  };
  strayService = evaluate true { programs.lucid.systemd.enable = true; };
  service = evaluate true {
    programs.lucid = { enable = true; systemd.enable = true; };
    wayland.windowManager.hyprland.enable = true;
  };
  wallpaper = evaluate true {
    programs.lucid = { enable = true; systemd.enable = true; wallpaper.enable = true; };
    wayland.windowManager.hyprland.enable = true;
  };
  colors = evaluate true {
    programs.lucid = {
      enable = true;
      systemd.enable = true;
      wallpaper = { enable = true; colors.enable = true; };
    };
    wayland.windowManager.hyprland.enable = true;
  };
  colorsWithoutWallpaper = evaluate true {
    programs.lucid = { enable = true; wallpaper.colors.enable = true; };
  };
  noHyprland = evaluate true {
    programs.lucid = { enable = true; systemd.enable = true; };
  };
  noSessionTarget = evaluate true {
    programs.lucid = { enable = true; systemd.enable = true; };
    wayland.windowManager.hyprland = { enable = true; systemd.enable = false; };
  };
  custom = evaluate true {
    programs.lucid = {
      enable = true;
      package = pkgs.hello;
      systemd.enable = true;
    };
    wayland.windowManager.hyprland.enable = true;
  };
  entries = installed.xdg.desktopEntries;
  unit = service.systemd.user.services.lucid;
  desktopPackages = lib.filter
    (package: lib.elem package.name [ "lucid.clock.desktop" "lucid.lens.desktop" "lucid.lumen.desktop" ])
    installed.home.packages;
  python = pkgs.python3.withPackages (ps: [ ps.dbus-next ]);
  valid = c: lib.all (a: a.assertion) c.assertions;
  paths = packages: map toString packages;
  tests = {
    disabledByDefault = !disabled.programs.lucid.enable;
    wallpaperDisabledByDefault = !disabled.programs.lucid.wallpaper.enable;
    colorsDisabledByDefault = !disabled.programs.lucid.wallpaper.colors.enable;
    disabledPackagesUnchanged = paths disabled.home.packages == paths baseline.home.packages;
    disabledServicesUnchanged = disabled.systemd.user.services == baseline.systemd.user.services;
    disabledFilesUnchanged = builtins.attrNames disabled.home.file == builtins.attrNames baseline.home.file;
    disabledEntriesUnchanged = disabled.xdg.desktopEntries == baseline.xdg.desktopEntries;
    disabledEnvironmentUnchanged = disabled.home.sessionVariables == baseline.home.sessionVariables;
    disabledAssertionsValid = valid disabled;
    packageInstalled = lib.elem (toString installed.programs.lucid.package) (paths installed.home.packages);
    defaultPackageMatchesRecipe = installed.programs.lucid.package.drvPath == (pkgs.callPackage ./. { }).drvPath;
    installationAssertionsValid = valid installed;
    serviceIsSeparateOptIn = !(installed.systemd.user.services ? lucid);
    serviceIgnoredWhileDisabled = !(strayService.systemd.user.services ? lucid);
    desktopEntriesCanBeDisabled = noEntries.xdg.desktopEntries == baseline.xdg.desktopEntries;
    desktopEntryIdentities = builtins.attrNames entries == [ "lucid.clock" "lucid.lens" "lucid.lumen" ];
    desktopEntryPackagesGenerated = builtins.length desktopPackages == 3;
    serviceUnitGenerated = service.xdg.configFile ? "systemd/user/lucid.service";
    desktopEntriesUseWrappedExecutables = lib.all
      (app: entries."lucid.${app}".exec == "${installed.programs.lucid.package}/bin/lucid-${app}${lib.optionalString (app != "clock") " %U"}")
      [ "lumen" "lens" "clock" ];
    desktopEntriesUseStoreIcons = lib.all
      (app: entries."lucid.${app}".icon == "${installed.programs.lucid.package}/share/lucid/lucid${app}/${app}.svg")
      [ "lumen" "lens" "clock" ];
    desktopEntriesHaveNoMimeTypes = lib.all (entry: entry.mimeType == null) (builtins.attrValues entries);
    mimeDefaultsUnchanged = installed.xdg.mimeApps.defaultApplications == baseline.xdg.mimeApps.defaultApplications;
    noPortalOrDbusFiles = builtins.attrNames installed.xdg.dataFile == builtins.attrNames baseline.xdg.dataFile
      && builtins.attrNames installed.xdg.configFile == builtins.attrNames baseline.xdg.configFile;
    clockActionsUseWrapper = entries."lucid.clock".actions.timer.exec == "${installed.programs.lucid.package}/bin/lucid-clock timer";
    serviceAssertionsValid = valid service;
    serviceRequiresHyprland = !(builtins.tryEval noHyprland).success;
    serviceRequiresSessionTarget = !(builtins.tryEval noSessionTarget).success;
    serviceStartsOnlyWithHyprland = unit.Install.WantedBy == [ "hyprland-session.target" ];
    serviceStopsWithHyprland = unit.Unit.PartOf == [ "hyprland-session.target" ];
    serviceChecksEnvironment = unit.Unit.ConditionEnvironment == [ "WAYLAND_DISPLAY" "HYPRLAND_INSTANCE_SIGNATURE" ];
    serviceHasStartupGuard = lib.hasSuffix "-lucid-session-check" unit.Service.ExecCondition;
    serviceUsesWrappedForegroundShell = unit.Service.ExecStart == [ "${service.programs.lucid.package}/bin/lucid -n" ];
    serviceKeepsUnvalidatedFeaturesOff = lib.sort builtins.lessThan unit.Service.Environment == lib.sort builtins.lessThan [
      "LUCID_MANAGE_APPEARANCE=0" "LUCID_MANAGE_HYPRLAND=0"
      "LUCID_MANAGE_WALLPAPER=0" "LUCID_MANAGE_IDLE=0"
      "LUCID_MANAGE_NIGHT_LIGHT=0" "LUCID_MANAGE_POLKIT=0"
      "LUCID_MANAGE_BLUETOOTH=0" "LUCID_ENABLE_LOCKING=0"
      "LUCID_ENABLE_LIVE_WALLPAPER=0" "LUCID_ENABLE_WALLPAPER_COLORS=0"
    ];
    wallpaperHasIndependentOptIn = lib.elem "LUCID_MANAGE_WALLPAPER=1" wallpaper.systemd.user.services.lucid.Service.Environment;
    wallpaperDoesNotEnableAppearance = lib.elem "LUCID_MANAGE_APPEARANCE=0" wallpaper.systemd.user.services.lucid.Service.Environment;
    wallpaperDoesNotEnableVideo = lib.elem "LUCID_ENABLE_LIVE_WALLPAPER=0" wallpaper.systemd.user.services.lucid.Service.Environment;
    wallpaperDoesNotChangeSessionEnvironment = wallpaper.home.sessionVariables == service.home.sessionVariables;
    wallpaperChangesOnlyItsOwnGate =
      lib.filter (value: !lib.hasPrefix "LUCID_MANAGE_WALLPAPER=" value) wallpaper.systemd.user.services.lucid.Service.Environment
      == lib.filter (value: !lib.hasPrefix "LUCID_MANAGE_WALLPAPER=" value) unit.Service.Environment;
    colorsAssertionsValid = valid colors;
    colorsRequireWallpaper = !(builtins.tryEval colorsWithoutWallpaper).success;
    colorsHaveIndependentOptIn = lib.elem "LUCID_ENABLE_WALLPAPER_COLORS=1" colors.systemd.user.services.lucid.Service.Environment;
    colorsChangeOnlyTheirOwnGate =
      lib.filter (value: !lib.hasPrefix "LUCID_ENABLE_WALLPAPER_COLORS=" value) colors.systemd.user.services.lucid.Service.Environment
      == lib.filter (value: !lib.hasPrefix "LUCID_ENABLE_WALLPAPER_COLORS=" value) wallpaper.systemd.user.services.lucid.Service.Environment;
    colorsDoNotChangeSessionEnvironment = colors.home.sessionVariables == wallpaper.home.sessionVariables;
    customPackageUsedForInstallation = lib.elem (toString pkgs.hello) (paths custom.home.packages);
    customPackageUsedForDesktopEntries = custom.xdg.desktopEntries."lucid.lumen".exec == "${pkgs.hello}/bin/lucid-lumen %U";
    customPackageUsedForService = custom.systemd.user.services.lucid.Service.ExecStart == [ "${pkgs.hello}/bin/lucid -n" ];
  };
  failures = builtins.attrNames (lib.filterAttrs (_: passed: !passed) tests);
in
assert lib.assertMsg (failures == [ ]) "Lucid Home Manager checks failed: ${lib.concatStringsSep ", " failures}";
pkgs.runCommand "lucid-home-manager-check" {
  nativeBuildInputs = [ python pkgs.desktop-file-utils pkgs.lua ];
  passthru = { inherit tests; };
} ''
  ${lib.concatMapStringsSep "\n" (package: ''
    desktop-file-validate ${package}/share/applications/${package.name}
  '') desktopPackages}
  ${lib.concatMapStringsSep "\n" (entry: "test -r ${entry.icon}") (builtins.attrValues entries)}
  python3 ${./test-home-manager.py} \
    ${unit.Service.ExecCondition} \
    ${service.xdg.configFile."systemd/user/lucid.service".source} \
    ${pkgs.dbus}/bin/dbus-daemon
  lua ${./test-hyprland.lua} ${../../home-manager/desktop/hyprland.lua}
  mkdir -p "$out"
  printf '%s\n' '${builtins.toJSON tests}' > "$out/results.json"
''
