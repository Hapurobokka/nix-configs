{ lib, ... }: {
  vim.mini = {
    ai.enable = true;
    animate.enable = true;
    bracketed.enable = true;
    bufremove.enable = true;
    extra.enable = true;
    icons.enable = true;
    jump.enable = true;
    jump2d.enable = true;
    map.enable = true;
    indentscope.enable = true;
    move.enable = true;
    notify = {
      enable = true;
      setupOpts.content.sort = lib.generators.mkLuaInline /* lua */ ''
        function(notifications)
          -- Add LSP client names here to hide their progress notifications.
          local quiet_clients = { ["jdt-language-server"] = true }
          local visible = vim.tbl_filter(function(notification)
            local data = notification.data
            return not (data.source == "lsp_progress" and quiet_clients[data.client_name])
          end, notifications)
          return MiniNotify.default_sort(visible)
        end
      '';
    };
    operators.enable = true;
    pairs.enable = true;
    pick.enable = true;
    starter.enable = true;
    statusline.enable = true;
    surround.enable = true;
    trailspace.enable = true;
  };
}
