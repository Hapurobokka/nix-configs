-- From the repo root, with a Norg Tree-sitter parser on the runtime path:
-- nvim --headless -u NONE -i NONE -n --noplugin -l nvf/tests/norg_tables.lua
local api = vim.api
local notices = {}
vim.notify = function(message) notices[#notices + 1] = message end
local function eq(expected, actual)
  assert(vim.deep_equal(expected, actual), "expected " .. vim.inspect(expected) .. ", got " .. vim.inspect(actual))
end
local function buffer(lines, row, col)
  vim.cmd.enew({ bang = true })
  api.nvim_buf_set_lines(0, 0, -1, false, lines)
  vim.bo.filetype = "norg"
  api.nvim_win_set_cursor(0, { row, col or 0 })
  vim.cmd("let &undolevels = &undolevels") -- isolate command edits from fixture setup
  notices = {}
end
local function contents()
  return api.nvim_buf_get_lines(0, 0, -1, false)
end
local function unchanged(command, diagnostic)
  local before = api.nvim_buf_get_changedtick(0)
  vim.cmd(command)
  eq(before, api.nvim_buf_get_changedtick(0))
  assert(notices[#notices]:find(diagnostic, 1, true), vim.inspect(notices))
end

assert(vim.treesitter.language.add("norg"), "Norg Tree-sitter parser required")
vim.g.mapleader = " "
dofile("nvf/lua/norg_tables.lua").setup()
eq(0, vim.fn.exists(":NorgTableFormat"))
vim.bo.filetype = "text"
eq("", vim.fn.maparg("<leader>tp", "n"))

local source = { "  @table", [[  |界界| a\|b|]], "  |-------|---|", "  |é| |", "  @end", "After" }
buffer(source, 1)
vim.cmd.NorgTableFormat()
local aligned = { "  @table", [[  | 界界 | a\|b |]], "  | ---- | ---- |", "  | é    |      |", "  @end", "After" }
eq(aligned, contents())
local tick = api.nvim_buf_get_changedtick(0)
vim.cmd.NorgTableFormat()
eq(tick, api.nvim_buf_get_changedtick(0))
vim.cmd("silent undo")
eq(source, contents())
vim.cmd("silent redo")
eq(aligned, contents())

api.nvim_win_set_cursor(0, { 1, 0 })
vim.cmd.NorgTableNext()
eq({ 2, 4 }, api.nvim_win_get_cursor(0))
vim.cmd.NorgTableNext()
eq({ 2, 13 }, api.nvim_win_get_cursor(0))
vim.cmd.NorgTableNext()
eq({ 4, 4 }, api.nvim_win_get_cursor(0))
vim.cmd.NorgTableNext()
local last_cell = api.nvim_win_get_cursor(0)
eq(4, last_cell[1])
vim.cmd.NorgTableNext()
eq(last_cell, api.nvim_win_get_cursor(0))
api.nvim_win_set_cursor(0, { 2, 16 }) -- inside the second cell, not just at its start
vim.cmd.NorgTablePrev()
eq({ 2, 4 }, api.nvim_win_get_cursor(0))

buffer({ "* Heading", "", "Next paragraph" }, 2)
vim.cmd("NorgTableNew 2 1")
eq({ "* Heading", "@table", "| Column 1 | Column 2 |", "| -------- | -------- |", "|          |          |",
  "@end", "", "Next paragraph" }, contents())
eq({ 3, 2 }, api.nvim_win_get_cursor(0))
vim.cmd.NorgTableFormat()
eq({}, notices)
vim.cmd("silent undo")
eq({ "* Heading", "", "Next paragraph" }, contents())

buffer({ "" }, 1)
vim.cmd.NorgTableNew()
eq(6, #contents())
eq({ 2, 2 }, api.nvim_win_get_cursor(0))
unchanged("NorgTableNew 51 1", "usage:")

buffer({ "@table", "| Head a    |    Head b |   Head c  |", "| --------- | --------- | --------- |",
  "| multi     | multi col cell        |", "| row       | --------- | --------- |",
  "| cell      |    Cell 5 |    Cell 6 |", "| --------- | --------- | --------- |", "@end" }, 2)
unchanged("NorgTableFormat", "merged or irregular")
unchanged("NorgTableNext", "merged or irregular")

buffer({ "@table", "| header | other |", "| multi  | ----- |", "@end" }, 4)
unchanged("NorgTableFormat", "merged or irregular")

buffer({ "@code norg", "@table", "| a| b |", [[\@end]], "@end" }, 3)
unchanged("NorgTableFormat", "plain @table")
unchanged("NorgTableNew", "middle of a ranged verbatim tag")

buffer({ "@table", "| a| b|" }, 2)
unchanged("NorgTableFormat", "complete @table")

local function check_preview(expected, open)
  local src = api.nvim_get_current_buf()
  local original = contents()
  local original_tick = api.nvim_buf_get_changedtick(src)
  local cursor = api.nvim_win_get_cursor(0)
  local open_preview = open or vim.cmd.NorgTablePreview
  open_preview()
  local scratch = api.nvim_get_current_buf()
  assert(scratch ~= src, vim.inspect(notices))
  eq(expected, contents())
  eq("nofile", vim.bo.buftype)
  eq(false, vim.bo.modifiable)
  eq(true, vim.bo.readonly)
  eq(false, vim.wo.wrap)
  local width = vim.fn.strdisplaywidth(expected[1])
  for _, line in ipairs(contents()) do eq(width, vim.fn.strdisplaywidth(line)) end
  vim.cmd.close()
  eq(false, api.nvim_buf_is_valid(scratch))
  eq(src, api.nvim_get_current_buf())
  eq(original_tick, api.nvim_buf_get_changedtick(src))
  eq(original, contents())
  eq(cursor, api.nvim_win_get_cursor(0))
end

vim.o.ambiwidth = "single"
local merged_preview = { "┌────────────────┬────────┬────────┐", "│ Head a         │ Head b │ Head c │",
  "├────────────────┼────────┴────────┤", "│ multi row cell │ multi col cell  │", "│                ├────────┬────────┤",
  "│                │ Cell 5 │ Cell 6 │", "└────────────────┴────────┴────────┘" }
buffer({ "* Example", "  : A1 : Head a", "  : B1 : Head b", "  : C1 : Head c", "  : A2-A3 : multi row cell",
  "  : B2-C2 : multi col cell", "  : B3 : Cell 5", "  : C3 : Cell 6", "", "  : A1 : Separate table" }, 5, 8)
local preview_map = vim.fn.maparg("<leader>tp", "n", false, true)
eq(1, preview_map.buffer)
check_preview(merged_preview, function() api.nvim_feedkeys(" tp", "mx", false) end)
vim.cmd.enew({ bang = true })
vim.bo.filetype = "text"
eq("", vim.fn.maparg("<leader>tp", "n"))

local relative_example = { ": . : Head a", ": > : Head b", ": > : Head c", ": A2-A3 : multi row cell",
  ": B2-C2 : multi col cell", ": _> : Cell 5", ": > : Cell 6" }
for _, cursor in ipairs({ 1, 2, 7 }) do
  buffer(relative_example, cursor)
  check_preview(merged_preview)
end
local indented = { "* Example" }
for _, line in ipairs(relative_example) do indented[#indented + 1] = "  " .. line end
vim.list_extend(indented, { "", ": A1 : separate table" })
buffer(indented, 4)
check_preview(merged_preview)
local wrapped = { "|example", "  @table", "  | plain sample |", "  @end", "" }
for _, line in ipairs(relative_example) do wrapped[#wrapped + 1] = "  " .. line end
wrapped[#wrapped + 1] = "|end"
buffer(wrapped, #wrapped - 1)
check_preview(merged_preview)

-- Use the absolute renderer as an oracle for motion resolution; the exact
-- rendered output and the scratch/source invariants are tested above.
local function equivalent(absolute, relative)
  buffer(absolute, 1)
  vim.cmd.NorgTablePreview()
  local expected = contents()
  vim.cmd.close()
  buffer(relative, #relative)
  check_preview(expected)
end

equivalent({ ": A1 : a", ": D1 : b", ": F2 : c", ": E2 : d", ": E1 : e", ": F3 : f" },
  { ": . : a", ": 3> : b", ": 2>v : c", ": < : d", ": ^ : e", ": 2_> : f" })
equivalent({ ": C2 : a", ": D2 : b", ": C3 : c", ": D3 : d", ": E2 : e" },
  { ": C2 : a", ": > : b", ": _ : c", ": > : d", ": / : e" })
equivalent({ ": C2 : a", ": A3 : b", ": B2 : c", ": A1 : d", ": C1 : e" },
  { ": C2 : a", ": A3 : b", ": << : c", ": . : d", ": 2/ : e" })
equivalent({ ": B2 : start", ": C1 : top", ": B3 : here", ": C2 : landed" },
  { ": B2 : start", ": C1 : top", ": B3 : here", ": /v : landed" })
equivalent({ ": A1 : start", ": A2 : next", ": A4 : later", ": B5 : finish" },
  { ": . : start", ": v : next", ": 2v : later", ": _> : finish" })

for _, target in ipairs({ "_-2>", "A2-2>", "_-C2" }) do
  equivalent({ ": A1 : heading", ": A2-C2 : merged", ": C3 : below the end" },
    { ": . : heading", ": " .. target .. " : merged", ": v : below the end" })
end
equivalent({ ": A1 : heading", ": A2-D2 : merged" }, { ": . : heading", ": _-3> : merged" })
equivalent({ ": A1 : heading", ": A2-C3 : merged", ": C4 : below the end" },
  { ": . : heading", ": _-2>v : merged", ": v : below the end" })
equivalent({ ": A1 : A heading", ": B1 : Another heading", ": C1 : Final heading", ": A2-B2 : Content",
    ": C2 : Lonely content" },
  { ": . : A heading", ": > : Another heading", ": > : Final heading", ": _-> : Content", ": > : Lonely content" })
equivalent({ ": A1-B1 : Content", ": C1 : Next" }, { ": A1-B1 : Content", ": > : Next" })
equivalent({ ": A1 : heading", ": B1 : next", ": C1-D1 : merged" },
  { ": . : heading", ": > : next", ": >-> : merged" })

buffer({ ": B02 : 界界", ": A1 : *bold* : note" }, 2)
check_preview({ "┌───────────────┬──────┐", "│ *bold* : note │      │", "├───────────────┼──────┤",
  "│               │ 界界 │", "└───────────────┴──────┘" })

buffer({ ": A1-B2 : 界界-wide-cell", ": C1 : x", ": C2 : y" }, 1)
check_preview({ "┌────────────────┬─────┐", "│ 界界-wide-cell │ x   │", "│                ├─────┤",
  "│                │ y   │", "└────────────────┴─────┘" })

-- A tall cell on the right needs a ┤ where the row divider stops.
buffer({ ": A1 : x", ": A2 : y", ": B1-B2 : tall" }, 1)
check_preview({ "┌─────┬──────┐", "│ x   │ tall │", "├─────┤      │", "│ y   │      │", "└─────┴──────┘" })

vim.o.ambiwidth = "double"
buffer({ ": A1 : a", ": B1 : b" }, 1)
check_preview({ "+-----+-----+", "| a   | b   |", "+-----+-----+" })
eq("double", vim.o.ambiwidth)
vim.o.ambiwidth = "single"

local function refused_preview(diagnostic)
  local windows = #api.nvim_tabpage_list_wins(0)
  unchanged("NorgTablePreview", diagnostic)
  eq(windows, #api.nvim_tabpage_list_wins(0))
end

buffer({ ": A1-B2 : box", ": B2 : overlaps" }, 1)
refused_preview("overlapping cells")
for _, target in ipairs({ "A0", "AY1", "A101" }) do
  buffer({ ": " .. target .. " : test" }, 1)
  refused_preview("expected an absolute address")
end
for _, target in ipairs({ "B2-A1", "_-^", "B2-<" }) do
  buffer({ ": A1 : heading", ": " .. target .. " : reversed" }, 2)
  refused_preview("a range must end at or below and to the right")
end
buffer({ ": A1 : heading", ": _-50> : out of bounds" }, 2)
refused_preview("motion leaves the supported bounds")
buffer({ ": B2 : already occupied", ": A1 : heading", ": _-2> : overlap" }, 3)
refused_preview("overlapping cells")
buffer({ ": _-2> : no predecessor" }, 1)
refused_preview("needs a preceding cell")
buffer({ ": A1 : heading", ": _--2> : malformed range" }, 2)
refused_preview("expected an absolute address")
buffer({ ": A1 : " .. string.rep("x", 501) }, 1)
refused_preview("exceed 500 display columns")
for _, case in ipairs({ { "^", "leaves the supported bounds" }, { "50>", "leaves the supported bounds" },
  { "<", "left-edge underflow" }, { "0>", "invalid motion" }, { "501>", "invalid motion" },
  { "2", "invalid motion" }, { "v^", "overlapping cells" } }) do
  buffer({ ": A1 : first", ": " .. case[1] .. " : next" }, 2)
  refused_preview(case[2])
end
buffer({ ": > : no predecessor", ": C1 : valid" }, 1)
refused_preview("needs a preceding cell")
buffer({ ": A1 : first", "", ": > : separate table" }, 3)
refused_preview("needs a preceding cell")
buffer({ ": A1 : first", ": invalid : broken", ": C1 : last" }, 3)
refused_preview("expected an absolute address")
buffer({ ": A1 : first", "  second line", ": > : next", "  界界" }, 4)
check_preview({ "┌─────────────┬──────┐", "│ first       │ next │", "│ second line │ 界界 │", "└─────────────┴──────┘" })

buffer({ ": A1", "  first", "  second", ": >", "  next" }, 3)
check_preview({ "┌────────┬──────┐", "│ first  │ next │", "│ second │      │", "└────────┴──────┘" })

local ranged = { ":: .", "  One", "", "  Two", "::", ": > : next" }
for _, cursor in ipairs({ 2, 3, 5, 6 }) do
  buffer(ranged, cursor)
  check_preview({ "┌─────┬──────┐", "│ One │ next │", "│     │      │", "│ Two │      │", "└─────┴──────┘" })
end

buffer({ ":: A1-B2", "one", "two", "three", "::", ": C1 : x", ": C2 : y" }, 3)
check_preview({ "┌───────────┬─────┐", "│ one       │ x   │", "│           ├─────┤", "│ two       │ y   │",
  "│ three     │     │", "└───────────┴─────┘" })

buffer({ ": . : h1", ": > : h2", ": > : h3", ":: _->", "  First", "", "    Indented", "::",
  ": > : Next", "", "Outside the table" }, 6)
check_preview({ "┌─────┬──────┬──────┐", "│ h1  │ h2   │ h3   │", "├─────┴──────┼──────┤", "│ First      │ Next │",
  "│            │      │", "│   Indented │      │", "└────────────┴──────┘" })

buffer({ ":: A1", "missing closer", ": B1 : not a separate cell" }, 3)
refused_preview("a ranged cell must end with ::")
buffer({ "@code norg", ": A1 : not a table", ": > : not a table either", "@end" }, 3)
refused_preview("place the cursor in a table")

print("Norg table tests passed")
