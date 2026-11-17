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
dofile("nvf/lua/norg_tables.lua").setup()
eq(0, vim.fn.exists(":NorgTableFormat"))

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

print("Norg table tests passed")
