{ ... }:
{
  programs.kitty = {
    enable = true;
    font = {
      name = "JetBrainsMono Nerd Font";
      size = 11;
    };
    settings = {
      background_opacity = "0.8";
      custom_shaders = "shaders/transparent-crt";
      listen_on = "unix:/tmp/mykitty";
      allow_remote_control = "socket-only";
    };
    extraConfig = ''
      include current-theme.conf
    '';
  };

  xdg.configFile."kitty/current-theme.conf".source = ./kitty-kanagawa.conf;

  xdg.configFile."kitty/shaders/transparent-crt.slang".text = ''
    #language slang 2026

    import kitty_custom_shader_types;

    public float4
    fragment_main(float4 color, KittyTextures t, KittyCustomShaderData d) {
        float pixel_y = t.pos.y * float(d.viewport_size_pixels.y) * t.viewport.w;
        float darkness = abs(sin(pixel_y)) * 0.25f;
        return float4(color.rgb * (1.0f - darkness), color.a);
    }
  '';
}
