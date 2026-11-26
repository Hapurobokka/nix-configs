{pkgs, ...}: let
  revoGrammar = pkgs.tree-sitter.buildGrammar {
    language = "revo";
    version = "0.1.0";
    src = pkgs.fetchzip {
      url = "https://codeberg.org/doomy/tree-sitter-revo/archive/610fa6a4ff0fecd9cc81806e5e85ea61c92091b4.tar.gz";
      sha256 = "0m4n5nbpkbq99a743ysn4x5knf1q8zcjr9clrzp9pfk77vwkpsqm";
    };
  };
in {
  xdg.configFile."helix/runtime/grammars/revo.so".source = "${revoGrammar}/parser";
  xdg.configFile."helix/runtime/queries/revo".source = "${revoGrammar}/queries";

  programs.helix = {
    enable = true;

    extraPackages = [
      pkgs.nimlangserver
      pkgs.ruff
      pkgs.ty
    ];

    settings = {
      theme = "kanagawa";
      editor = {
        soft-wrap.enable = true;
        true-color = true;
        line-number = "relative";
        cursor-shape = {
          normal = "block";
          insert = "bar";
          select = "underline";
        };
      };
    };

    languages = {
      language-server.revo = {
        command = "revo";
        args = [ "lsp" ];
      };
      language-server.rubocop = {
        command = "rubocop";
        args = [ "--lsp" ];
      };
      language-server.ruff = {
        command = "ruff";
        args = [ "server" ];
      };
      language-server.ty = {
        command = "ty";
        args = [ "server" ];
      };
      language = [
        {
          name = "revo";
          scope = "source.revo";
          file-types = [ "rv" ];
          comment-tokens = "#";
          indent = { tab-width = 2; unit = "  "; };
          language-servers = [ "revo" ];
          grammar = "revo";
        }
        {
          name = "ruby";
          file-types = [
            "rb"
            "rake"
            "gemspec"
          ];
          language-servers = [ "rubocop" ];
        }
        {
          name = "python";
          language-servers = [ "ruff" "ty" ];
        }
      ];
    };
  };
}
