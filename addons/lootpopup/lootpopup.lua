--[[
LootPopup - in-game overlay toasts for item drops

Shows a small panel (background + icon + name) near a fixed screen
position whenever show_item_popup(item_id, item_name) is called. Fades
in, holds, fades out. Multiple simultaneous popups stack vertically.

TESTING (no other addon needed):
    //lootpopup test          -- shows one fake popup
    //lootpopup test 3        -- shows 3 fake popups stacked

MOVING THE LIST:
    //lootpopup move      -- show a draggable yellow handle; drag it
                                 with the mouse, then run this again to
                                 lock the position in (auto-saved)
    //lootpopup mousedebug    -- if dragging doesn't respond right, turn
                                 this on and share the console output

BACKGROUND STYLE:
    //lootpopup style             -- list available styles
    //lootpopup style gold        -- switch style (saved)
    Options: steel, gold, shadow, royal, emerald

INSTALL:
    Put this whole 'lootpopup' folder into your Windower4/addons/ folder.
    Put your extracted icon PNGs (from extract_icons.py) into:
        addons/lootpopup/icons/<item_id>.png
    Then in game: //lua load lootpopup

INTEGRATION:
    From another addon, trigger this with:
        windower.send_command('lootpopup show '..item_id..' '..item_name)
]]

_addon.name = 'LootPopup'
_addon.author = 'wisdomcheese4'
_addon.version = '2.0.0'
_addon.commands = {'lootpopup'}

local config = require('config')

-- ============================================================
-- CONFIG - tweak these if you want, nothing else needs editing
-- ============================================================
local ROW_HEIGHT = 56       -- vertical spacing between stacked popups
local ICON_SIZE = 32        -- displayed icon size in pixels
local FADE_IN = 0.25        -- seconds
local HOLD = 3.0            -- seconds fully visible
local FADE_OUT = 0.6        -- seconds
local FONT_SIZE = 15        -- between the original 12 and the bumped-up 18
local PADDING = 8           -- space between panel edge and icon/text
local BORDER_PX = 2         -- panel border thickness
local ACCENT_PX = 4         -- width of the decorative left-edge accent bar
local FILL_ALPHA_MAX = 210               -- panel fill never goes fully opaque

-- A few named look-and-feel presets. Switch with //lootpopup style <name>.
local STYLES = {
    steel   = { border = { 130, 150, 190 }, fill = { 10, 12, 28 },  accent = { 180, 205, 235 } },
    gold    = { border = { 180, 140, 60 },  fill = { 25, 18, 8 },   accent = { 235, 195, 95 } },
    shadow  = { border = { 75, 75, 80 },    fill = { 5, 5, 8 },     accent = { 120, 120, 125 } },
    royal   = { border = { 150, 110, 200 }, fill = { 20, 10, 32 },  accent = { 195, 150, 235 } },
    emerald = { border = { 80, 170, 120 },  fill = { 8, 20, 14 },   accent = { 115, 225, 155 } },
}

local ICON_DIR = windower.addon_path .. 'icons\\'
local BG_TEXTURE = windower.addon_path .. 'assets\\white_pixel.png'

-- Anchor position and chosen style are persisted across sessions via the
-- config library.
local default_settings = {
    anchor_x = 100,
    anchor_y = 200,
    style = 'steel',
}
local settings = config.load(default_settings)

local function current_style()
    return STYLES[settings.style] or STYLES.steel
end

local function save_position()
    -- Previously this silently swallowed errors via pcall, which is
    -- almost certainly why we couldn't tell saving was failing. Now it
    -- reports exactly what happened so we can fix the real cause.
    local ok1, err1 = pcall(function() settings:save() end)
    if ok1 then
        return
    end
    local ok2, err2 = pcall(function() config.save(settings) end)
    if ok2 then
        return
    end
    windower.add_to_chat(167, 'LootPopup: position save failed.')
    windower.add_to_chat(167, '  settings:save() error: ' .. tostring(err1))
    windower.add_to_chat(167, '  config.save() error: ' .. tostring(err2))
end

-- ============================================================
-- Internal state
-- ============================================================
local active = {}   -- ordered list of active popups (oldest first)
local next_uid = 1

local function file_exists(path)
    local f = io.open(path, 'rb')
    if f then f:close() return true end
    return false
end

local function clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end

-- Create the prims for one popup entry. Layering (back to front):
-- border panel -> fill panel -> icon -> text
local function create_popup(item_id, item_name)
    local uid = next_uid
    next_uid = next_uid + 1

    local border_name = 'lootpopup_border_' .. uid
    local fill_name = 'lootpopup_fill_' .. uid
    local accent_name = 'lootpopup_accent_' .. uid
    local icon_name = 'lootpopup_icon_' .. uid
    local text_name = 'lootpopup_text_' .. uid

    local icon_path = ICON_DIR .. tostring(item_id) .. '.png'
    local has_icon = file_exists(icon_path)

    windower.text.create(text_name)
    windower.text.set_text(text_name, item_name)
    windower.text.set_font_size(text_name, FONT_SIZE)
    windower.text.set_bg_visibility(text_name, false)
    windower.text.set_color(text_name, 0, 255, 255, 255)
    windower.text.set_visibility(text_name, true)

    windower.prim.create(border_name)
    windower.prim.set_texture(border_name, BG_TEXTURE)
    windower.prim.set_visibility(border_name, true)

    windower.prim.create(fill_name)
    windower.prim.set_texture(fill_name, BG_TEXTURE)
    windower.prim.set_visibility(fill_name, true)

    windower.prim.create(accent_name)
    windower.prim.set_texture(accent_name, BG_TEXTURE)
    windower.prim.set_visibility(accent_name, true)

    if has_icon then
        windower.prim.create(icon_name)
        windower.prim.set_texture(icon_name, icon_path)
        windower.prim.set_size(icon_name, ICON_SIZE, ICON_SIZE)
        windower.prim.set_fit_to_texture(icon_name, false)
        windower.prim.set_color(icon_name, 0, 255, 255, 255)
        windower.prim.set_visibility(icon_name, true)
    end

    return {
        uid = uid,
        border_name = border_name,
        fill_name = fill_name,
        accent_name = accent_name,
        icon_name = icon_name,
        text_name = text_name,
        has_icon = has_icon,
        -- Best-known text size. get_extents can return 0 on the very
        -- first frame before Windower has actually rendered the text
        -- object once, so this starts with a rough fallback and gets
        -- refreshed with the real measurement every frame in prerender
        -- below - it never gets "stuck" on a wrong initial guess.
        text_w = 100,
        text_h = FONT_SIZE,
        start_time = os.clock(),
        destroyed = false,
    }
end

local function destroy_popup(p)
    if p.destroyed then return end
    p.destroyed = true
    windower.prim.delete(p.border_name)
    windower.prim.delete(p.fill_name)
    windower.prim.delete(p.accent_name)
    if p.has_icon then
        windower.prim.delete(p.icon_name)
    end
    windower.text.delete(p.text_name)
end

-- Public entry point: call this when an item drops
function show_item_popup(item_id, item_name)
    local p = create_popup(item_id, item_name or ('Item ' .. tostring(item_id)))
    table.insert(active, p)
end

-- ============================================================
-- Animation / layout loop
-- ============================================================
windower.register_event('prerender', function()
    if #active == 0 then return end

    local now = os.clock()
    local total_life = FADE_IN + HOLD + FADE_OUT

    for i = #active, 1, -1 do
        local p = active[i]
        local elapsed = now - p.start_time

        if elapsed >= total_life then
            destroy_popup(p)
            table.remove(active, i)
        else
            -- compute alpha for fade in / hold / fade out
            local alpha
            if elapsed < FADE_IN then
                alpha = 255 * (elapsed / FADE_IN)
            elseif elapsed < FADE_IN + HOLD then
                alpha = 255
            else
                local fade_elapsed = elapsed - FADE_IN - HOLD
                alpha = 255 * (1 - (fade_elapsed / FADE_OUT))
            end
            alpha = clamp(alpha, 0, 255)
            local style = current_style()
            local fill_alpha = math.floor(alpha * (FILL_ALPHA_MAX / 255))
            local border_alpha = math.floor(alpha)
            local content_alpha = math.floor(alpha)

            -- Refresh the measured text size every frame. get_extents
            -- is only reliable once the object has actually rendered,
            -- so keep the last good reading rather than trusting a
            -- possible 0 on any single frame.
            local measured_w, measured_h = windower.text.get_extents(p.text_name)
            if measured_w and measured_w > 0 then p.text_w = measured_w end
            if measured_h and measured_h > 0 then p.text_h = measured_h end

            local icon_block_w = p.has_icon and (ICON_SIZE + PADDING) or 0
            local box_w = PADDING + icon_block_w + p.text_w + PADDING
            local box_h = math.max(ICON_SIZE, p.text_h) + PADDING * 2

            local slot = i - 1
            local box_x = settings.anchor_x
            local box_y = settings.anchor_y + slot * ROW_HEIGHT

            windower.prim.set_position(p.border_name, box_x, box_y)
            windower.prim.set_size(p.border_name, box_w, box_h)
            windower.prim.set_color(p.border_name, border_alpha, style.border[1], style.border[2], style.border[3])

            windower.prim.set_position(p.fill_name, box_x + BORDER_PX, box_y + BORDER_PX)
            windower.prim.set_size(p.fill_name, box_w - BORDER_PX * 2, box_h - BORDER_PX * 2)
            windower.prim.set_color(p.fill_name, fill_alpha, style.fill[1], style.fill[2], style.fill[3])

            windower.prim.set_position(p.accent_name, box_x, box_y)
            windower.prim.set_size(p.accent_name, ACCENT_PX, box_h)
            windower.prim.set_color(p.accent_name, border_alpha, style.accent[1], style.accent[2], style.accent[3])

            local content_x = box_x + PADDING + ACCENT_PX
            local content_y = box_y + (box_h - ICON_SIZE) / 2

            if p.has_icon then
                windower.prim.set_position(p.icon_name, content_x, content_y)
                windower.prim.set_color(p.icon_name, content_alpha, 255, 255, 255)
                content_x = content_x + ICON_SIZE + PADDING
            end

            windower.text.set_location(p.text_name, content_x, box_y + (box_h - FONT_SIZE) / 2 - 2)
            windower.text.set_color(p.text_name, content_alpha, 255, 255, 255)
        end
    end
end)

-- ============================================================
-- Move mode: drag the popup anchor with the mouse
-- ============================================================
local move_mode = false
local dragging = false
local drag_offset_x, drag_offset_y = 0, 0
local HANDLE_W, HANDLE_H = 260, 56
local handle = nil  -- { border_name, fill_name, text_name }

local function handle_box()
    return settings.anchor_x, settings.anchor_y, HANDLE_W, HANDLE_H
end

local function create_handle()
    if handle then return end
    local border_name, fill_name, text_name = 'lootpopup_handle_border', 'lootpopup_handle_fill', 'lootpopup_handle_text'

    windower.prim.create(border_name)
    windower.prim.set_texture(border_name, BG_TEXTURE)
    windower.prim.set_visibility(border_name, true)

    windower.prim.create(fill_name)
    windower.prim.set_texture(fill_name, BG_TEXTURE)
    windower.prim.set_visibility(fill_name, true)

    windower.text.create(text_name)
    windower.text.set_text(text_name, 'Drag me, then //lootpopup move to lock in')
    windower.text.set_font_size(text_name, 12)
    windower.text.set_bg_visibility(text_name, false)
    windower.text.set_color(text_name, 255, 255, 255, 255)
    windower.text.set_visibility(text_name, true)

    handle = { border_name = border_name, fill_name = fill_name, text_name = text_name }
end

local function destroy_handle()
    if not handle then return end
    windower.prim.delete(handle.border_name)
    windower.prim.delete(handle.fill_name)
    windower.text.delete(handle.text_name)
    handle = nil
end

local function draw_handle()
    if not handle then return end
    local x, y, w, h = handle_box()
    windower.prim.set_position(handle.border_name, x, y)
    windower.prim.set_size(handle.border_name, w, h)
    windower.prim.set_color(handle.border_name, 255, 255, 220, 80)  -- yellow border while unlocked

    windower.prim.set_position(handle.fill_name, x + BORDER_PX, y + BORDER_PX)
    windower.prim.set_size(handle.fill_name, w - BORDER_PX * 2, h - BORDER_PX * 2)
    windower.prim.set_color(handle.fill_name, 200, current_style().fill[1], current_style().fill[2], current_style().fill[3])

    windower.text.set_location(handle.text_name, x + PADDING, y + PADDING)
end

windower.register_event('prerender', function()
    if move_mode then
        draw_handle()
    end
end)

-- Diagnostic: prints once per distinct mouse event "type" value seen
-- while move mode is on, so if dragging doesn't work first try we have
-- real data instead of guessing again.
local seen_mouse_types = {}
local mouse_debug = false

windower.register_event('mouse', function(type, x, y, delta, blocked)
    if not move_mode then return blocked end

    if mouse_debug and not seen_mouse_types[type] then
        seen_mouse_types[type] = true
        windower.add_to_chat(207, ('LootPopup MOUSE DEBUG: type=%s x=%s y=%s'):format(tostring(type), tostring(x), tostring(y)))
    end

    -- Common Windower convention: 0 = move, 1 = left button down, 2 = left button up.
    if type == 1 then
        local hx, hy, hw, hh = handle_box()
        if x >= hx and x <= hx + hw and y >= hy and y <= hy + hh then
            dragging = true
            drag_offset_x = x - hx
            drag_offset_y = y - hy
            return true
        end
    elseif type == 2 then
        if dragging then
            dragging = false
            return true
        end
    elseif type == 0 then
        if dragging then
            settings.anchor_x = x - drag_offset_x
            settings.anchor_y = y - drag_offset_y
            save_position()
            return true
        end
    end

    return blocked
end)

-- ============================================================
-- Commands:
--   //lootpopup test [count]
--   //lootpopup show <item_id> <item name...>   -- called by other addons
--   //lootpopup move                        -- toggle drag-to-move
--   //lootpopup mousedebug                      -- toggle raw mouse event logging
-- ============================================================
windower.register_event('addon command', function(...)
    local args = {...}
    if args[1] == 'test' then
        local count = tonumber(args[2]) or 1
        for i = 1, count do
            coroutine.schedule(function()
                show_item_popup(4102 + i, 'Test Item ' .. i)
            end, (i - 1) * 0.3)
        end
    elseif args[1] == 'show' then
        local item_id = tonumber(args[2])
        if item_id then
            local name_parts = {}
            for i = 3, #args do
                table.insert(name_parts, args[i])
            end
            local item_name = table.concat(name_parts, ' ')
            show_item_popup(item_id, item_name)
        end
    elseif args[1] == 'move' then
        move_mode = not move_mode
        if move_mode then
            create_handle()
            windower.add_to_chat(207, 'LootPopup: move mode ON. Left-click and drag the yellow box, then run //lootpopup move again to lock it in.')
        else
            destroy_handle()
            save_position()
            windower.add_to_chat(207, ('LootPopup: move mode OFF. Position saved at %d, %d.'):format(settings.anchor_x, settings.anchor_y))
        end
    elseif args[1] == 'style' then
        local name = args[2] and args[2]:lower()
        if name and STYLES[name] then
            settings.style = name
            save_position()
            windower.add_to_chat(207, 'LootPopup: style set to "' .. name .. '" (saved).')
        else
            local names = {}
            for k in pairs(STYLES) do table.insert(names, k) end
            table.sort(names)
            windower.add_to_chat(207, 'LootPopup: current style is "' .. settings.style .. '". Options: ' .. table.concat(names, ', '))
        end
    elseif args[1] == 'mousedebug' then
        mouse_debug = not mouse_debug
        seen_mouse_types = {}
        windower.add_to_chat(207, 'LootPopup: mouse debug ' .. (mouse_debug and 'ON' or 'OFF'))
    end
end)

-- Clean up any leftover prims if the addon is unloaded mid-animation
windower.register_event('unload', function()
    for _, p in ipairs(active) do
        destroy_popup(p)
    end
    active = {}
end)
