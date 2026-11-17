local M = {}
local api = vim.api

-- Only a rectangular subset is editable. Keep Norg markup and escaped pipes
-- byte-for-byte; only the ASCII padding around each cell is normalized.
local function parse_grid(lines)
  local rows, indent, columns = {}
  for index, line in ipairs(lines) do
    local prefix, body = line:match("^([ \t]*)(|.-) *$")
    if not body or body:sub(-1) ~= "|" then
      return nil, "each grid row must start and end with a pipe"
    end
    if indent and prefix ~= indent then
      return nil, "grid rows have inconsistent indentation"
    end
    indent = prefix

    local cells, left, escaped, rules = {}, 1, false, 0
    for byte = 2, #body do
      local char = body:sub(byte, byte)
      if char == "|" and not escaped then
        local raw = body:sub(left + 1, byte - 1)
        if raw:find("\t", 1, true) then
          return nil, "tabs inside cells are not supported"
        end
        local padding, value = raw:match("^( *)(.-) *$")
        if value:match("^%-%-%-[-]*$") then
          rules = rules + 1
        end
        -- Neovim cursor columns are zero-based byte offsets.
        local col = #prefix + left + (value ~= "" and #padding or math.min(#raw, 1))
        cells[#cells + 1] = { text = value, col = col, from = #prefix + left, to = #prefix + byte - 1 }
        left = byte
      end
      escaped = char == "\\" and not escaped
    end
    if #cells == 0 or left ~= #body then
      return nil, "a closing pipe is missing or escaped"
    end
    if (columns and #cells ~= columns) or (rules ~= 0 and rules ~= #cells) then
      return nil, "merged or irregular grid rows are not supported"
    end
    columns = #cells
    rows[index] = { cells = cells, rule = rules > 0 }
  end

  if #rows == 0 then
    return nil, "the grid is empty"
  end
  return { rows = rows, indent = indent }
end

local function render_grid(grid)
  local widths = {}
  for _, row in ipairs(grid.rows) do
    for column, cell in ipairs(row.cells) do
      widths[column] = math.max(widths[column] or 3, row.rule and 0 or vim.fn.strdisplaywidth(cell.text))
    end
  end

  local lines = {}
  for index, row in ipairs(grid.rows) do
    local pieces = { grid.indent, "|" }
    for column, cell in ipairs(row.cells) do
      local width = widths[column]
      local padded = row.rule and string.rep("-", width)
        or (cell.text .. string.rep(" ", width - vim.fn.strdisplaywidth(cell.text)))
      pieces[#pieces + 1] = " " .. padded .. " |"
    end
    lines[index] = table.concat(pieces)
  end
  return lines
end

local function tell(message)
  vim.notify("Norg tables: " .. message, vim.log.levels.WARN)
end

local function tag_at(buf, row)
  local ok, parser = pcall(vim.treesitter.get_parser, buf, "norg")
  if not ok or not parser then
    return nil, "the Norg Tree-sitter parser is unavailable"
  end
  local tree = parser:parse()[1]
  local line = api.nvim_buf_get_lines(buf, row, row + 1, false)[1]
  local col = #(line:match("^[ \t]*"))
  local node = tree:root():named_descendant_for_range(row, col, row, col)
  while node do
    if node:type() == "ranged_verbatim_tag" or node:type() == "ERROR" then
      return node
    end
    node = node:parent()
  end
end

local function table_at_cursor(buf, row)
  local tag, err = tag_at(buf, row)
  if err then
    return nil, err
  end
  if not tag or tag:type() ~= "ranged_verbatim_tag" or tag:has_error() then
    return nil, "place the cursor inside a complete @table block"
  end
  local first, _, last = tag:range()
  local opening = api.nvim_buf_get_lines(buf, first, first + 1, false)[1]
  local closing = api.nvim_buf_get_lines(buf, last, last + 1, false)[1]
  if not opening:match("^[ \t]*@table[ \t]*$") or not closing or not closing:match("^[ \t]*@end[ \t]*$") then
    return nil, "place the cursor inside a plain @table … @end block"
  end
  local grid, parse_error = parse_grid(api.nvim_buf_get_lines(buf, first + 1, last, false))
  if not grid then
    return nil, parse_error
  end
  return { grid = grid, first = first, last = last }
end

local function format(buf)
  local row = api.nvim_win_get_cursor(0)[1] - 1
  local block, err = table_at_cursor(buf, row)
  if not block then
    return tell(err)
  end
  local lines = render_grid(block.grid)
  if not vim.deep_equal(lines, api.nvim_buf_get_lines(buf, block.first + 1, block.last, false)) then
    api.nvim_buf_set_lines(buf, block.first + 1, block.last, false, lines)
  end
end

local function move(buf, direction)
  local cursor = api.nvim_win_get_cursor(0)
  local row, col = cursor[1] - 1, cursor[2]
  local block, err = table_at_cursor(buf, row)
  if not block then
    return tell(err)
  end

  local rows = block.grid.rows
  for i = 1, #rows do
    local index = direction == 1 and i or #rows - i + 1
    local target_row, entry = block.first + index, rows[index]
    if not entry.rule and (target_row - row) * direction >= 0 then
      for j = 1, #entry.cells do
        local cell = entry.cells[direction == 1 and j or #entry.cells - j + 1]
        local edge = direction == 1 and cell.from or cell.to
        if target_row ~= row or (edge - col) * direction > 0 then
          api.nvim_win_set_cursor(0, { target_row + 1, cell.col })
          return
        end
      end
    end
  end
end

local function insert(buf, args)
  local columns, body_rows = tonumber(args[1] or "3"), tonumber(args[2] or "2")
  if #args > 2 or not (args[1] or "3"):match("^%d+$") or not (args[2] or "2"):match("^%d+$")
    or columns < 1 or columns > 50 or body_rows > 100 then
    return tell("usage: NorgTableNew [columns (1–50)] [body rows (0–100)]")
  end

  local row = api.nvim_win_get_cursor(0)[1] - 1
  local tag, err = tag_at(buf, row)
  if err then
    return tell(err)
  end
  if tag then
    local _, _, last = tag:range()
    if tag:type() == "ERROR" or row ~= last then
      return tell("cannot insert in the middle of a ranged verbatim tag or malformed syntax")
    end
  end

  local current = api.nvim_buf_get_lines(buf, row, row + 2, false)
  local indent = current[1]:match("^[ \t]*")
  local grid = { rows = {}, indent = indent }
  for i = 1, body_rows + 2 do
    local entry = { cells = {}, rule = i == 2 }
    for j = 1, columns do
      entry.cells[j] = { text = i == 1 and ("Column " .. j) or "" }
    end
    grid.rows[i] = entry
  end

  local blank = current[1]:match("^[ \t]*$") ~= nil
  local start = blank and row or row + 1
  local lines = {}
  if not blank then
    lines[#lines + 1] = ""
  end
  lines[#lines + 1] = indent .. "@table"
  vim.list_extend(lines, render_grid(grid))
  lines[#lines + 1] = indent .. "@end"
  if current[2] and not current[2]:match("^[ \t]*$") then
    lines[#lines + 1] = ""
  end
  api.nvim_buf_set_lines(buf, start, row + 1, false, lines)
  api.nvim_win_set_cursor(0, { start + (blank and 2 or 3), #indent + 2 })
end

function M.setup()
  local group = api.nvim_create_augroup("NorgTables", { clear = true })
  api.nvim_create_autocmd("FileType", {
    group = group,
    pattern = "norg",
    callback = function(event)
      local buf = event.buf
      local function command(name, callback, desc, nargs)
        api.nvim_buf_create_user_command(buf, name, callback, { desc = desc, nargs = nargs, force = true })
      end
      command("NorgTableNew", function(opts) insert(buf, opts.fargs) end, "Insert a Norg table", "*")
      command("NorgTableFormat", function() format(buf) end, "Align the current Norg table")
      command("NorgTableNext", function() move(buf, 1) end, "Jump to the next Norg table cell")
      command("NorgTablePrev", function() move(buf, -1) end, "Jump to the previous Norg table cell")
      vim.keymap.set("n", "<Plug>(NorgTableNext)", "<Cmd>NorgTableNext<CR>", { buffer = buf })
      vim.keymap.set("n", "<Plug>(NorgTablePrev)", "<Cmd>NorgTablePrev<CR>", { buffer = buf })
    end,
  })
end

return M
