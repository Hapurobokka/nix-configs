{ pkgs, ... }:
{
  vim = {
    theme = {
      enable = true;
      name = "catppuccin";
      style = "frappe";
    };
    git.gitsigns.enable = true;
    presence.neocord.enable = true;
    utility = {
      oil-nvim.enable = true;
    };
    binds = {
      whichKey = {
        enable = true;
        setupOpts = {
          preset = "helix";
        };
      };
    };
    autocomplete.blink-cmp = {
      enable = true;
      friendly-snippets.enable = true;
      setupOpts = {
        keymap = {
          preset = "none";
          "<C-n>" = [ "select_next" "fallback" ];
          "<Tab>" = [ "select_next" "fallback" ];
          "<Down>" = [ "select_next" "fallback" ];
          "<C-p>" = [ "select_prev" "fallback" ];
          "<S-Tab>" = [ "select_prev" "fallback" ];
          "<Up>" = [ "select_prev" "fallback" ];
          "<CR>" = [ "accept" "fallback" ];
        };
        cmdline.keymap = {
          preset = "none";
          "<C-n>" = [ "select_next" "fallback" ];
          "<Tab>" = [ "show_and_insert_or_accept_single" "select_next" ];
          "<Down>" = [ "select_next" "fallback" ];
          "<C-p>" = [ "select_prev" "fallback" ];
          "<S-Tab>" = [ "show_and_insert_or_accept_single" "select_prev" ];
          "<Up>" = [ "select_prev" "fallback" ];
          "<CR>" = [ "accept" "fallback" ];
        };
      };
    };
    lazy.plugins = with pkgs.vimPlugins; {
      "jj.nvim" = {
        package = jj-nvim;
        setupModule = "jj";
        keys = [
          {
            action = ":J log<cr>";
            key = "<leader>ojj";
            mode = "n";
            silent = true;
            desc = "Open Jujutsu Log";
          }
          {
            action = ":J status<cr>";
            key = "<leader>ojs";
            mode = "n";
            silent = true;
            desc = "Open Jujutsu Log";
          }
        ];
      };
      undotree = {
        package = undotree;
        keys = [
          {
            action = ":UndotreeToggle<cr>";
            key = "<leader>ou";
            desc = "Open Undotree";
            mode = "n";
            silent = true;
          }
        ];
      };
    };
    extraPlugins = with pkgs.vimPlugins; {
      plenary = {
        package = plenary-nvim;
      };
      markview = {
        package = markview-nvim;
        setup = /* lua */ ''
          require('markview').setup({})
        '';
      };
      typst-preview = {
        package = typst-preview-nvim;
        setup = /* lua */ "require 'typst-preview'.setup {}";
      };
      kanagawa = {
        package = kanagawa-nvim;
        setup = /* lua */ ''
          require('kanagawa').setup({ transparent = true; })
          vim.cmd 'colorscheme kanagawa'
        '';
      };
    };
  };
}
