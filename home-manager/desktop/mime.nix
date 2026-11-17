{ config, lib, pkgs, ... }:
let
  # The image/video types advertised by the pinned Lens launcher. Keep these
  # user-wide defaults separate from the reusable, opt-in Lucid module.
  lensMimeTypes = [
    "image/png"
    "image/jpeg"
    "image/pjpeg"
    "image/gif"
    "image/webp"
    "image/bmp"
    "image/x-bmp"
    "image/x-ms-bmp"
    "image/tiff"
    "image/svg+xml"
    "image/svg+xml-compressed"
    "image/x-icon"
    "image/vnd.microsoft.icon"
    "image/x-icns"
    "image/x-tga"
    "image/x-portable-bitmap"
    "image/x-portable-graymap"
    "image/x-portable-pixmap"
    "image/x-portable-anymap"
    "image/x-xbitmap"
    "image/x-xpixmap"
    "image/vnd.wap.wbmp"
    "image/avif"
    "image/heic"
    "image/heif"
    "image/jxl"
    "image/qoi"
    "image/x-exr"
    "image/x-dds"
    "video/mp4"
    "video/x-m4v"
    "video/x-matroska"
    "video/webm"
    "video/quicktime"
    "video/x-msvideo"
    "video/vnd.avi"
    "video/x-ms-wmv"
    "video/x-flv"
    "video/mpeg"
    "video/3gpp"
    "video/3gpp2"
    "video/ogg"
    "video/mp2t"
  ];
in
{
  config = lib.mkIf (config.programs.lucid.enable && config.programs.lucid.desktopEntries.enable) {
    # mimeapps.list is an existing, user-writable file containing unrelated
    # browser/PDF/URL-handler choices. Update only these keys on activation;
    # enabling xdg.mimeApps here would replace that file with a store symlink.
    home.activation.lensMimeDefaults = lib.hm.dag.entryAfter [ "linkGeneration" "installPackages" ] ''
      run env XDG_CONFIG_HOME=${lib.escapeShellArg config.xdg.configHome} \
        ${pkgs.xdg-utils}/bin/xdg-mime default lucid.lens.desktop ${lib.escapeShellArgs lensMimeTypes}
    '';

    # Advertise the same formats in Open With menus; keep the packaged %U wrapper.
    xdg.desktopEntries."lucid.lens".mimeType = lensMimeTypes;
  };
}
