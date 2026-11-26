{ lib, pkgs, ... }:
{
  vim = {
    extraPackages = [ pkgs.netcat-openbsd ];
    luaConfigRC.godotLsp = lib.nvim.dag.entryAnywhere /* lua */ ''
      vim.lsp.config("gdscript", {
        cmd = { "nc", "127.0.0.1", "6005" },
        filetypes = { "gdscript" },
        root_markers = { "project.godot" },
      })
      vim.lsp.enable("gdscript")
    '';
    lsp = {
      enable = true;
      inlayHints.enable = false;
      lightbulb.enable = true;
      lspconfig.enable = false;
      lspkind.enable = true;
    };
    formatter.conform-nvim = {
      enable = true;
      setupOpts.formatters_by_ft = {
        python = [ "ruff" ];
        cpp = [ "clang-format" ];
        rust = [ "rustfmt" ];
      };
    };
    treesitter = {
      grammars = pkgs.vimPlugins.nvim-treesitter.allGrammars;
      highlight.enable = true;
    };
    languages = {
      enableFormat = true;
      go = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
      };
      nix = {
        enable = true;
        extraDiagnostics.enable = true;
        format.enable = true;
        treesitter.enable = true;
        lsp = {
          enable = true;
          servers = [ "nixd" ];
        };
      };
      nim = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
      };
      gdscript = {
        enable = true;
        lsp.enable = false;
        treesitter.enable = true;
      };
      rust = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
        format.enable = true;
      };
      clang = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
      };
      scala = {
        enable = false;
        lsp.enable = true;
        treesitter.enable = true;
      };
      odin = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
      };
      java = {
        enable = true;
        treesitter.enable = true;
        lsp.enable = true;
      };
      python = {
        enable = true;
        treesitter.enable = true;
        format.enable = true;
        lsp = {
          enable = true;
          servers = [
            "ty"
            "ruff"
          ];
        };
      };
      ruby.enable = true;
      typst = {
        enable = true;
        lsp.enable = true;
        treesitter.enable = true;
      };
    };
  };
}
