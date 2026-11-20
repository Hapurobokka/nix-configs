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

local function norg_root(buf)
  local ok, parser = pcall(vim.treesitter.get_parser, buf, "norg")
  if not ok or not parser then
    return nil, "the Norg Tree-sitter parser is unavailable"
  end
  return parser:parse()[1]:root()
end

local function node_at(buf, row)
  local root, err = norg_root(buf)
  if not root then return nil, err end
  local line = api.nvim_buf_get_lines(buf, row, row + 1, false)[1]
  local col = #(line:match("^[ \t]*"))
  return root:named_descendant_for_range(row, col, row, col)
end

local function tag_at(buf, row)
  local node, err = node_at(buf, row)
  while node do
    if node:type() == "ranged_verbatim_tag" or node:type() == "ERROR" then
      return node
    end
    node = node:parent()
  end
  return nil, err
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

local function address(text)
  local letters, digits = text:match("^([A-Z]+)(%d+)$")
  if not letters then
    return nil
  end
  local col = 0
  for i = 1, #letters do
    col = col * 26 + letters:byte(i) - string.byte("A") + 1
    if col > 50 then
      return nil
    end
  end
  local row = tonumber(digits)
  if row < 1 or row > 100 then
    return nil
  end
  return row, col
end

local function resolve_motion(target, grid, row, col)
  local function occupied(r, c)
    return grid.owners[r] and grid.owners[r][c]
  end
  local function leftmost(r, limit)
    for c = 1, limit do if occupied(r, c) then return c end end
  end
  local function topmost(c, limit)
    for r = 1, limit do if occupied(r, c) then return r end end
  end

  local offset, steps = 1, 0
  while offset <= #target do
    local digits, motion, next_offset = target:match("^(%d*)([.<>^v_/])()", offset)
    local count = digits and (digits == "" and 1 or tonumber(digits))
    if not count or count < 1 or steps + count > 500 then
      return nil, "invalid motion or repetition count (maximum 500 steps)"
    end
    steps, offset = steps + count, next_offset
    for _ = 1, count do
      if motion == "." then
        row, col = 1, 1
      elseif not row then
        return nil, "a relative motion needs a preceding cell or a root motion (.)"
      elseif motion == ">" then
        col = col + 1
      elseif motion == "v" then
        row = row + 1
      elseif motion == "^" then
        row = row - 1
      elseif motion == "_" then
        -- When nothing has been placed to the left in the new row, keep
        -- the source row's left margin (or use column A if it has none).
        row, col = row + 1, leftmost(row + 1, col) or leftmost(row, col) or 1
      elseif motion == "/" then
        col, row = col + 1, topmost(col + 1, row) or topmost(col, row) or 1
      elseif col > 1 then -- <
        col = col - 1
      else
        row, col = row - 1, nil
        for c = grid.cols, 1, -1 do
          if occupied(row, c) then col = c; break end
        end
        if not col then
          return nil, "left-edge underflow needs a populated preceding row"
        end
      end
      if row < 1 or row > 100 or col < 1 or col > 50 then
        return nil, "motion leaves the supported bounds A1:AX100"
      end
    end
  end
  return row, col
end

local function is_motion(token)
  return token:match("^[%d.<>^v_/]+$") ~= nil
end

local function resolve_target(target, grid, row, col)
  if is_motion(target) then return resolve_motion(target, grid, row, col) end
  local r, c = address(target)
  if not r then return nil, "expected an absolute address or relative motion within A1:AX100" end
  return r, c
end

local function source_end(node)
  local _, _, row, col = node:range()
  return col == 0 and row - 1 or row
end

-- Bare motions can be parsed as an ERROR prefix followed by a paragraph.
-- Only recover when the parser actually recognized that cell prefix.
local function source_cell(root, line_at, row)
  local line = line_at(row)
  if not line then return nil end
  local function at(r, col)
    return root:named_descendant_for_range(r, col, r, col + (col < #line_at(r) and 1 or 0))
  end
  local function recovery_col(r)
    local indent, target = line_at(r):match("^([ \t]*):[ \t]+()")
    if not indent then return nil end
    local prefix = at(r, #indent)
    if prefix and prefix:type() == "single_table_cell_prefix" and prefix:parent():type() == "ERROR" then
      return target - 1
    end
  end

  local node = at(row, #line:match("^[ \t]*"))
  local actual, paragraph
  local function visit(ancestor)
    while ancestor do
      local kind = ancestor:type()
      if kind == "ranged_verbatim_tag" then return false end
      if kind == "single_table_cell" or kind == "multi_table_cell" then actual = ancestor end
      if kind == "paragraph" and recovery_col(ancestor:start()) then paragraph = ancestor end
      ancestor = ancestor:parent()
    end
    return true
  end
  if not visit(node) then return nil end
  local col = recovery_col(row)
  if not actual and col and not visit(at(row, col)) then return nil end
  if not actual and not paragraph and not col then return nil end

  local body = actual or paragraph
  local first = body and body:start() or row
  local last = body and source_end(body) or row
  local ranged = actual ~= nil and actual:type() == "multi_table_cell"
  if not ranged then
    -- Older Norg grammars can attach |example's |end to the last paragraph.
    for r = first + 1, last do
      if line_at(r):match("^[ \t]*|end[ \t]*$") then last = r - 1; break end
    end
    while last > first and line_at(last):match("^[ \t]*$") do last = last - 1 end
  end
  if row < first or row > last then return nil end
  return { first = first, last = last, ranged = ranged, recovered = not actual }
end

local function cell_content(source, line_at)
  local marker, target, suffix = line_at(source.first):match("^[ \t]*(::?)[ \t]+([^ \t]+)(.*)$")
  if not target or (marker == "::") ~= source.ranged then
    return nil, "expected a Norg cell address"
  end
  local inline, body_end = nil, source.last
  if source.ranged then
    if body_end <= source.first or not line_at(body_end):match("^[ \t]*::[ \t]*$") then
      return nil, "a ranged cell must end with ::"
    end
    body_end = body_end - 1
  elseif not suffix:match("^[ \t]*$") then
    inline = suffix:match("^[ \t]+:[ \t]+(.-)[ \t]*$") or (suffix:match("^[ \t]+:[ \t]*$") and "")
    if inline == nil then return nil, "expected : before inline cell content" end
    suffix = ""
  end
  if not suffix:match("^[ \t]*$") then return nil, "expected cell content on the following lines" end

  local content, margin = {}, nil
  if inline and inline ~= "" then content[1] = inline end
  for r = source.first + 1, body_end do
    local line = line_at(r)
    if not line:match("^[ \t]*$") then
      local indent = line:match("^[ \t]*")
      margin = margin or indent
      while margin ~= indent:sub(1, #margin) do margin = margin:sub(1, -2) end
    end
  end
  for r = source.first + 1, body_end do
    local line = line_at(r)
    content[#content + 1] = line:sub(#(margin or "") + 1):gsub("[ \t]+$", "")
  end
  local width = 0
  for _, line in ipairs(content) do
    if line:find("%c") then return nil, "cell content contains control characters" end
    width = math.max(width, vim.fn.strdisplaywidth(line))
  end
  return { target = target, lines = content, width = width }
end

local function coordinate_grid(buf, row)
  local root, err = norg_root(buf)
  if not root then return nil, err end
  local function line_at(r)
    return r >= 0 and api.nvim_buf_get_lines(buf, r, r + 1, false)[1] or nil
  end
  local function looks_like_cell(r)
    local line = line_at(r)
    return line and line:match("^[ \t]*::?[ \t]")
  end
  local current = source_cell(root, line_at, row)
  if not current then return nil, "place the cursor in a table of : A1 : … cells" end
  local first = current
  while true do
    local before = source_cell(root, line_at, first.first - 1)
    if not before or before.last ~= first.first - 1 then break end
    first = before
  end
  if looks_like_cell(first.first - 1) then return nil, "could not parse the preceding cell" end

  local grid = { rows = 0, cols = 0, cells = {}, owners = {} }
  local previous_row, previous_col
  local source = first
  while source do
    local location = " (line " .. (source.first + 1) .. ")"
    local content, content_error = cell_content(source, line_at)
    if not content then return nil, content_error .. location end
    local target = content.target
    local start, finish = target:match("^([^-]+)%-([^-]+)$")
    start = start or target
    if source.recovered and not (is_motion(start) or (finish and is_motion(finish))) then
      return nil, "could not parse the cell address" .. location
    end
    local r1, c1 = resolve_target(start, grid, previous_row, previous_col)
    if not r1 then return nil, c1 .. location end
    local r2, c2 = r1, c1
    if finish then
      -- Preview extension: a relative endpoint starts at the resolved start,
      -- not at the previous cell. Neither endpoint is occupied by this range yet.
      r2, c2 = resolve_target(finish, grid, r1, c1)
      if not r2 then return nil, c2 .. location end
      if r2 < r1 or c2 < c1 then
        return nil, "a range must end at or below and to the right of its start" .. location
      end
    end
    -- Continue from the last occupied address, so > after A2-B2 lands at C2.
    previous_row, previous_col = r2, c2
    local cell = { r1 = r1, c1 = c1, r2 = r2, c2 = c2, lines = content.lines, width = content.width }
    for r = r1, r2 do
      local owners = grid.owners[r] or {}
      grid.owners[r] = owners
      for c = c1, c2 do
        if owners[c] then
          return nil, "overlapping cells" .. location
        end
        owners[c] = cell
      end
    end
    grid.cells[#grid.cells + 1] = cell
    grid.rows, grid.cols = math.max(grid.rows, r2), math.max(grid.cols, c2)
    local next_row = source.last + 1
    source = source_cell(root, line_at, next_row)
    if source and source.first ~= next_row then source = nil end
    if not source and looks_like_cell(next_row) then return nil, "could not parse the next cell" end
  end
  return grid
end

-- Connection bits are up, down, left, right. A border intersection can
-- have different neighbors on each side when either cell spans rows/columns.
local junctions = { [0] = " ", "╵", "╷", "│", "╴", "┘", "┐", "┤", "╶", "└", "┌", "├", "─", "┴", "┬", "┼" }

local function render_coordinates(grid)
  -- Box-drawing glyphs may be configured as double-width. Keep the grid
  -- aligned in that case without changing any editor options.
  local unicode = vim.fn.strdisplaywidth(table.concat(junctions)) == #junctions
  local h, v = unicode and "─" or "-", unicode and "│" or "|"
  local function junction(up, down, left, right)
    if unicode then
      return junctions[(up and 1 or 0) + (down and 2 or 0) + (left and 4 or 0) + (right and 8 or 0)]
    end
    local horizontal = left or right
    return (up or down) and (horizontal and "+" or "|") or (horizontal and "-" or " ")
  end

  local widths = {}
  for c = 1, grid.cols do widths[c] = 3 end
  for _, cell in ipairs(grid.cells) do
    if cell.c1 == cell.c2 then
      widths[cell.c1] = math.max(widths[cell.c1], cell.width)
    end
  end
  local function span_width(first, last)
    local width = (last - first) * 3
    for c = first, last do width = width + widths[c] end
    return width
  end
  for _, cell in ipairs(grid.cells) do
    local extra = cell.width - span_width(cell.c1, cell.c2)
    if extra > 0 then widths[cell.c2] = widths[cell.c2] + extra end
  end

  if span_width(1, grid.cols) + 4 > 500 then
    return nil, "the rendered table would exceed 500 display columns"
  end

  local function owner(r, c)
    return (grid.owners[r] or {})[c]
  end
  local function vertical(r, c)
    local left = owner(r, c)
    return not left or left ~= owner(r, c + 1)
  end
  local function border(r)
    local edges, parts = {}, {}
    for c = 1, grid.cols do
      local above = owner(r, c)
      edges[c] = not above or above ~= owner(r + 1, c)
    end
    for c = 0, grid.cols do
      local up = r > 0 and vertical(r, c)
      local down = r < grid.rows and vertical(r + 1, c)
      parts[#parts + 1] = junction(up, down, edges[c], edges[c + 1])
      if c < grid.cols then
        parts[#parts + 1] = string.rep(edges[c + 1] and h or " ", widths[c + 1] + 2)
      end
    end
    return table.concat(parts)
  end

  local heights, offsets = {}, { [1] = 0 }
  for r = 1, grid.rows do heights[r] = 1 end
  for _, cell in ipairs(grid.cells) do
    if cell.r1 == cell.r2 then heights[cell.r1] = math.max(heights[cell.r1], #cell.lines) end
  end
  for _, cell in ipairs(grid.cells) do
    local available = 0
    for r = cell.r1, cell.r2 do available = available + heights[r] end
    -- A vertical span uses each covered row's content lines, not the dividers.
    heights[cell.r2] = heights[cell.r2] + math.max(0, #cell.lines - available)
  end
  for r = 1, grid.rows do offsets[r + 1] = offsets[r] + heights[r] end
  if offsets[grid.rows + 1] + grid.rows + 1 > 1000 then
    return nil, "the rendered table would exceed 1000 lines"
  end

  local lines = { border(0) }
  for r = 1, grid.rows do
    for index = 1, heights[r] do
      local parts, c = { v }, 1
      while c <= grid.cols do
        local cell = owner(r, c)
        local last = cell and cell.c2 or c
        local text = cell and cell.lines[offsets[r] - offsets[cell.r1] + index] or ""
        parts[#parts + 1] = " " .. text .. string.rep(" ", span_width(c, last) - vim.fn.strdisplaywidth(text)) .. " " .. v
        c = last + 1
      end
      lines[#lines + 1] = table.concat(parts)
    end
    lines[#lines + 1] = border(r)
  end
  return lines
end

local function preview(buf)
  local grid, err = coordinate_grid(buf, api.nvim_win_get_cursor(0)[1] - 1)
  if not grid then
    return tell(err)
  end
  local lines, render_error = render_coordinates(grid)
  if not lines then
    return tell(render_error)
  end
  vim.cmd("botright new")
  local scratch = api.nvim_get_current_buf()
  vim.bo[scratch].buftype = "nofile"
  vim.bo[scratch].bufhidden = "wipe"
  vim.bo[scratch].swapfile = false
  api.nvim_buf_set_lines(scratch, 0, -1, false, lines)
  vim.bo[scratch].modified = false
  vim.bo[scratch].modifiable = false
  vim.bo[scratch].readonly = true
  vim.wo.wrap = false
  vim.keymap.set("n", "q", "<Cmd>close<CR>", { buffer = scratch, nowait = true })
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
      command("NorgTablePreview", function() preview(buf) end, "Preview a Norg coordinate table")
      vim.keymap.set("n", "<leader>tp", "<Cmd>NorgTablePreview<CR>", { buffer = buf, desc = "Preview Norg table" })
      vim.keymap.set("n", "<Plug>(NorgTableNext)", "<Cmd>NorgTableNext<CR>", { buffer = buf })
      vim.keymap.set("n", "<Plug>(NorgTablePrev)", "<Cmd>NorgTablePrev<CR>", { buffer = buf })
    end,
  })
end

return M
