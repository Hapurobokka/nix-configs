-- Execute the real config against a recorder, never a live compositor API.
local bindings, startup, events = {}, {}, {}
local function recorder(name)
  return setmetatable({}, {
    __index = function(self, key)
      local value = recorder(name .. "." .. key)
      rawset(self, key, value)
      return value
    end,
    __call = function(_, ...)
      local args = { ... }
      if name == "hl.bind" then
        assert(not bindings[args[1]], "Duplicate binding: " .. args[1])
        bindings[args[1]] = { action = args[2], options = args[3] or {} }
      elseif name == "hl.on" then
        events[args[1]] = events[args[1]] or {}
        table.insert(events[args[1]], args[2])
      elseif name == "hl.exec_cmd" then
        table.insert(startup, args[1])
      end
      return { method = name, args = args }
    end,
  })
end

hl = recorder("hl")
dofile(assert(arg[1], "Pass the Hyprland Lua configuration path"))
for _, callback in ipairs(events["hyprland.start"] or {}) do callback() end
assert(#startup == 1 and startup[1] == "emacs --daemon",
  "Shell startup belongs to systemd; preserve the existing Emacs startup only")

local expected = {
  ["ALT + Space"] = "lucid ipc call -- launcher toggle",
  ["SUPER + Space"] = "lucid ipc call -- controlcentre toggle",
  ["SUPER + SHIFT + Space"] = "lucid ipc call -- settings toggle",
  ["SUPER + E"] = "kitty",
  ["SUPER + Y"] = "kitty yazi",
  ["SUPER + SHIFT + B"] = "lucid-lock",
  ["Print"] = "lucid ipc call -- snap region",
  ["SUPER + PRINT"] = "lucid ipc call -- snap window",
  ["XF86AudioRaiseVolume"] = "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+",
  ["XF86AudioLowerVolume"] = "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-",
  ["XF86AudioMute"] = "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
  ["XF86AudioMicMute"] = "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle",
  ["XF86MonBrightnessUp"] = "brightnessctl -e4 -n2 set 5%+",
  ["XF86MonBrightnessDown"] = "brightnessctl -e4 -n2 set 5%-",
}
local checked = 0
for key, command in pairs(expected) do
  local binding = assert(bindings[key], "Missing binding: " .. key)
  assert(binding.action.method == "hl.dsp.exec_cmd" and binding.action.args[1] == command,
    "Unexpected command for " .. key)
  if key:match("^XF86") then
    assert(binding.options.locked and binding.options.repeating,
      "Preserve media-key repeat/locked flags: " .. key)
  end
  checked = checked + 1
end
assert(bindings["SUPER + L"].action.method == "hl.dsp.focus"
  and bindings["SUPER + L"].action.args[1].direction == "right",
  "Super+L must remain rightward focus, not locking")
for key, binding in pairs(bindings) do
  if binding.action.method == "hl.dsp.exec_cmd" then
    assert(not binding.action.args[1]:find("noctalia", 1, true), "Old shell IPC remains: " .. key)
  end
end
print("PASS: real Hyprland Lua config loads; " .. checked .. " Lucid bindings verified")
print("PASS: no old-shell autostart/IPC; Super+Shift+B locks, Super+L remains focus; no commands executed")
