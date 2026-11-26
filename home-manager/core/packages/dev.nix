# Development tools, editors, and language runtimes.
{ pkgs, inputs, ... }:
{
  home.packages = with pkgs; [
    inputs.self.packages.${pkgs.stdenv.hostPlatform.system}.nvf-nvim
    bun
    cachix
    cargo
    clang
    claude-code
    docker-compose
    roc
    clojure
    janet
    godot
    kakoune
    javaPackages.compiler.temurin-bin.jdk-17
    nodejs_26
    podman-tui
    python313
    ruby_4_0
    tree-sitter
    uv
    zed-editor-fhs
    (aspellWithDicts (
      dicts: with dicts; [
        es
        en
      ]
    ))
    (texliveSmall.withPackages (texlive: [
      texlive.scheme-medium
      texlive.dirtytalk
      texlive.wrapfig
      texlive.capt-of
    ]))
  ];
}
