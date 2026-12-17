-- MogWatch addon: Counter: item drops, personal drops, gil, ammo and key items; addon commands.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Commands and lifecycle events
-- ---------------------------------------------------------------------------


-- ============================================================
-- Counter integration: item/gil/personal-drop tracking, merged
-- in directly (originally a separate addon, counter.lua, by
-- wisdomcheese4). Its own native on-screen display and mouse
-- handling were removed -- MogWatch's Counter tab replaced that
-- entirely, reading state via build_counter_status() below,
-- called from build_status() and sent out with every regular
-- status frame. Session-clock tracking was removed per request.
-- Everything else (detection, categorization, sets, settings
-- persistence, auto-add toggles, focus) is untouched from the original,
-- working addon. Counter writes nothing to the game's chat log.
-- ============================================================

local files = require('files')
res = res or require('resources')

-- This used to redraw Counter's own native on-screen display. That
-- display is gone now -- MogWatch's Counter tab replaced it, reading
-- state fresh on its own schedule (see build_counter_status() further
-- down, called from mogwatch.lua's regular status loop). Every call site
-- below still correctly mutates state before calling this; only the
-- drawing step is now a no-op, so nothing needed to change at each of the
-- ~45 call sites individually.
local function update_display() end

-- Initialize variables
local tracked_items = {}
local item_counts = {}
local saved_sets = {}
local debug_mode = false
local debug_all = false
local player_name = nil

-- Settings are stored per-character once we know who's logged in (falls
-- back to a shared file before that, or if the name can't be determined).
-- This is computed fresh each time rather than cached in a variable so it
-- automatically starts pointing at the right file the moment player_name
-- becomes known.
local function get_settings_filename()
    if player_name then
        return 'data/settings-' .. player_name:lower() .. '.lua'
    end
    return 'data/settings.lua'
end

-- Separate categories for items
local usable_items = {}
local ammo_items = {}
local key_items = {}
local personal_items = {}
local personal_counts = {}

-- Snapshot of lifetime counts taken once, the first time each item is
-- seen this session (addon load until reload/relog) -- lets each item show
-- "gained this session [lifetime total]" rather than just one number. This
-- is the original addon's actual session-tracking purpose (confirmed from
-- its own source comments); only the visible session clock/timer was
-- removed earlier, not this per-item count pairing. Bundled into one table
-- (rather than several separate locals) since Lua caps a single chunk at
-- 200 top-level locals, and this whole merged file is close to that limit.
-- run/visit: what you got this run. A run is one stay in a zone (one
-- Sortie, one Dynamis...). The count starts over at the first item you get
-- after changing zone, so last run's numbers stay up until the next run's
-- first drop.
-- run: Drops (and ammo); prun: Personal drops (1.11.0: kept apart, so an item
-- on both lists counts only where it came from).
-- run_zone: the zone this run is in. 1.11.0: the run counts are saved with it
-- (run_now in the settings file), so reloading the addon in the middle of a
-- run picks them up again instead of starting over from 0.
local session_baselines = { drop = {}, personal = {}, run = {}, prun = {}, visit = 0, run_visit = -1 }

-- Separate auto-add settings for each category
local auto_add_drop = false
local auto_add_personal = true  -- Personal drops are auto-tracked by default
local auto_add_gil = true  -- Gil is always auto-tracked
local auto_add_usable = false  -- No separate usable list: usable items count like other drops

-- Suppresses automatic drop/steal/mug/obtain chat announcements when true
-- (commands typed by the user still get their normal confirmation messages)

-- Remembered window position, so it survives a //lua reload
local window_x = nil
local window_y = nil

-- The currently "focused" item, pinned to the top of the display
local focus_item_name = nil
local focus_item_category = nil

-- Color tracking for recently dropped items
local item_drop_times = {}  -- Tracks when each item was last obtained
local GREEN_DURATION = 5    -- Seconds to stay green
local RED_DURATION = 5      -- Seconds to stay red for decrements

-- Tables for personal drops
local personal_drop_times = {}
local usable_drop_times = {}
local ammo_drop_times = {}
local key_drop_times = {}

-- New table to track recent increments
local recent_increments = {}  -- Stores {amount = X, time = os.time()} for each item

-- Cache for inventory counts
local inventory_cache = {}
local last_inventory_check = 0
local INVENTORY_CHECK_INTERVAL = 1  -- Check inventory every 1 second

-- Track previous inventory counts for decrease detection
local previous_inventory_counts = {}

-- Create a mapping of full names to short names
local full_to_short_map = {}
local short_to_full_map = {}

-- Track last equipped ammo
local last_equipped_ammo = nil

-- Counter never writes to the game's chat log: everything it tracks is
-- shown in the MogWatch app instead. Its old chat lines go through here
-- and are dropped.
local function counter_chat() end

-- Forward declarations: remove_item and reset_item are defined further
-- down (they're used by //counter remove/reset), but the item context
-- menu built near update_display needs to call them too.
local remove_item
local reset_item

-- Forward declaration: save_settings is defined further down, but several
-- functions above it need to call it when their state changes.
local save_settings

-- Forward declaration: build_name_mappings also now builds a name->resource
-- cache (see below) that is_ammo_item/is_usable_item need, but it's
-- defined after them since it was originally a "mappings only" helper.
local build_name_mappings

-- Cache of item name (short or full/name_log) -> resource entry and id,
-- built once by build_name_mappings() instead of being re-scanned from
-- res.items (several thousand entries) on every lookup.
local item_by_name = {}
local item_id_by_name = {}
local name_cache_built = false

local function get_player_name()
    local player = windower.ffxi.get_player()
    if player then
        player_name = player.name
        return true
    end
    return false
end

-- Normalize item name for consistent storage
local function normalize_item_name(item_name)
    -- Capitalize first letter of each word, but leave the rest of the
    -- word exactly as-is. Previously this force-lowercased everything
    -- after the first letter, which mangled roman numerals and acronyms
    -- (e.g. "Moglophone II" was coming out as "Moglophone Ii").
    local name = item_name:gsub("(%a)([%w_']*)", function(first, rest)
        return first:upper() .. rest
    end)
    -- Drop messages say "a pair of koga kyahan", but the item's log name is
    -- just "koga kyahan" (1.10.0): use the real item's name, so the Counter
    -- shows its short name and picture like the inventory does. Names whose
    -- own log name starts with "pair of" are left alone.
    if name:find('^Pairs? Of ') then
        if name_cache_built == false then build_name_mappings() end
        local rest = name:match('^Pairs? Of (.+)$')
        if name_cache_built == true and not item_id_by_name[name] and item_id_by_name[rest] then
            return rest
        end
    end
    return name
end

-- Convert short name to full name if mapping exists
local function get_full_name(item_name)
    -- "Pair Of Koga Kyahan" saved by older versions: the same name a new
    -- drop of it gets now ("Koga Kyahan"), so both are one row (1.10.0)
    if item_name:find('^[Pp]airs? [Oo]f ') then
        local fixed = normalize_item_name(item_name)
        if not fixed:find('^Pairs? Of ') then return fixed end
    end
    -- The game's log name is often just the short name in lower case
    -- ("sparkling stone"), but drop messages are stored capitalized
    -- ("Sparkling Stone"). Return the capitalized form, the same name a
    -- drop gets, or the item's drops never match its row and its current
    -- run stays at 0 (1.10.0).
    local full_name = short_to_full_map[item_name]
    if full_name then
        return normalize_item_name(full_name)
    end

    -- Check normalized version
    local normalized = normalize_item_name(item_name)
    full_name = short_to_full_map[normalized]
    if full_name then
        return normalize_item_name(full_name)
    end
    
    -- Return original if no mapping found
    return item_name
end

-- Get short name for display
local function get_display_name(full_name)
    -- Check if we have a mapping to short name
    local short_name = full_to_short_map[full_name]
    if short_name then
        return short_name
    end
    
    -- Check normalized version
    local normalized = normalize_item_name(full_name)
    short_name = full_to_short_map[normalized]
    if short_name then
        return short_name
    end
    
    -- Fall back to the resource library's own casing when we can resolve
    -- an id, rather than returning our own reconstructed casing as-is -
    -- this is what fixes roman numerals/acronyms ("Moglophone II" instead
    -- of "Moglophone ii").
    local id = item_id_by_name[full_name] or item_id_by_name[normalized]
    if id and res.items[id] then
        return res.items[id].name_log or res.items[id].name or full_name
    end
    
    -- Return original if no mapping
    return full_name
end

-- Can this item go in the ammo slot (slot 3)? Windower's resources give
-- slots as a set of slot numbers ({[3]=true}); the raw data file as a bit
-- mask (8). Items with no slots (crystals, food, materials) can't.
local AMMO_SLOT = 3
local function fits_ammo_slot(item_resource)
    local slots = item_resource.slots
    if type(slots) == 'table' then
        return slots[AMMO_SLOT] == true or slots[AMMO_SLOT] == AMMO_SLOT
    elseif type(slots) == 'number' then
        return math.floor(slots / 2 ^ AMMO_SLOT) % 2 == 1
    end
    return false
end

-- Check equipped ammo and update tracking
local function check_equipped_ammo()
    -- Just the equipment, not every bag (get_items() with no bag copies them all).
    local ok_eq, equipment = pcall(windower.ffxi.get_items, 'equipment')
    if not ok_eq or type(equipment) ~= 'table' then
        equipment = windower.ffxi.get_items().equipment
    end
    if equipment and equipment.ammo and equipment.ammo > 0 then
        local item = windower.ffxi.get_items(equipment.ammo_bag, equipment.ammo)
        if item and item.id > 0 then
            local item_resource = res.items[item.id]
            if item_resource then
                -- Only stackable items that go in the ammo slot (arrows,
                -- bolts, bullets, shuriken...). The ammo slot's index can
                -- point at an inventory slot that now holds something else
                -- (a crystal, food...), so the item itself is checked too.
                if item_resource.stack and item_resource.stack > 1 and fits_ammo_slot(item_resource) then
                    local full_name = item_resource.name_log or item_resource.name
                    
                    -- If this is different ammo than before, clear old ammo tracking
                    if last_equipped_ammo and last_equipped_ammo ~= full_name then
                        ammo_items = {}
                        ammo_drop_times = {}
                    end
                    
                    -- Track the new ammo
                    ammo_items[full_name] = true
                    last_equipped_ammo = full_name
                    return true
                end
            end
        end
    end
    
    -- No ammo equipped, clear ammo tracking if we had something before
    if last_equipped_ammo then
        ammo_items = {}
        ammo_drop_times = {}
        last_equipped_ammo = nil
    end
    
    return false
end

-- Check if item is ammo
local function is_ammo_item(item_name)
    build_name_mappings()
    local item = item_by_name[item_name]
    if not item then
        return false
    end

    -- Check if it's ammo (type 10)
    if item.type == 10 then
        return true
    end

    -- Check for ranged items that are consumable (like shurikens)
    if item.type == 11 and item.stack and item.stack > 1 then
        return true
    end

    return false
end

-- Expanded list of known usable item IDs. Built once as a module-level
-- constant instead of being re-created inside is_usable_item on every call.
local USABLE_ITEM_IDS = {
    -- Medicines
    [4146] = true, -- Panacea
    [4148] = true, -- Antidote
    [4150] = true, -- Eye Drops
    [4151] = true, -- Echo Drops
    [4154] = true, -- Holy Water
    [4155] = true, -- Remedy
    [4157] = true, -- Poison Potion
    [4164] = true, -- Prism Powder
    [4165] = true, -- Silent Oil
    [5419] = true, -- Electuary
    [5328] = true, -- Hi-Elixir
    [5411] = true, -- Elixir

    -- Ethers and Potions
    [4128] = true, -- Ether
    [4129] = true, -- Ether +1
    [4130] = true, -- Ether +2
    [4131] = true, -- Ether +3
    [4144] = true, -- Hi-Ether
    [4145] = true, -- Hi-Ether +1
    [4112] = true, -- Potion
    [4113] = true, -- Potion +1
    [4114] = true, -- Potion +2
    [4115] = true, -- Potion +3
    [4116] = true, -- Hi-Potion
    [4117] = true, -- Hi-Potion +1
    [4118] = true, -- Hi-Potion +2
    [4119] = true, -- Hi-Potion +3
    [4120] = true, -- X-Potion
    [4121] = true, -- X-Potion +1
    [4122] = true, -- X-Potion +2
    [4123] = true, -- X-Potion +3

    -- Tools
    [5869] = true, -- Ram Mantle
    [5314] = true, -- Toolbag (Shihei)
    [5315] = true, -- Toolbag (Uchitake)
    [5316] = true, -- Toolbag (Tsurara)
    [5317] = true, -- Toolbag (Kawahori-Ogi)
    [5318] = true, -- Toolbag (Makibishi)
    [5319] = true, -- Toolbag (Hiraishin)
    [5734] = true, -- Toolbag (Sanjaku-Tenugui)

    -- Other consumables
    [4172] = true, -- Reraiser
    [5685] = true, -- Rabbit's Foot
    [5686] = true, -- Cheer
}

-- Check if item is usable (items that show as yellow in inventory)
local function is_usable_item(item_name)
    build_name_mappings()
    local item = item_by_name[item_name]
    if not item then
        return false
    end
    local id = item_id_by_name[item_name]

    -- Check if it's food (has a food effect) - type 7
    if item.type == 7 then
        return true
    end

    -- Check for items with yellow inventory color
    -- Yellow items typically have specific flags
    if item.flags then
        local flag_value = item.flags
        -- Handle case where flags might be a table
        if type(flag_value) == "table" then
            if flag_value[1] then
                flag_value = flag_value[1]
            else
                flag_value = nil
            end
        end

        if flag_value and type(flag_value) == "number" then
            -- Flag 0x200 (512) indicates usable items
            -- Flag 0x400 (1024) indicates some consumables
            -- Flag 0x800 (2048) indicates other usables
            if bit.band(flag_value, 0x200) > 0 or
               bit.band(flag_value, 0x400) > 0 or
               bit.band(flag_value, 0x800) > 0 then
                -- Additional check - make sure it's not equipment
                if item.type ~= 4 and item.type ~= 5 and item.type ~= 6 then
                    return true
                end
            end
        end
    end

    -- Check for specific item types that are always usable
    -- Type 1 is general items, type 2 is usable items
    if item.type == 1 or item.type == 2 then
        -- Check if it has a "use delay" which indicates it's usable
        if item.cast_delay and item.cast_delay > 0 then
            return true
        end

        -- Check if item has a recast delay (another indicator)
        if item.recast_delay and item.recast_delay > 0 then
            return true
        end

        -- Check for items that can be "used" based on their category
        -- Category 57 is often usable items
        if item.category and item.category == 57 then
            return true
        end
    end

    if USABLE_ITEM_IDS[id] then
        return true
    end

    return false
end

-- Build name mappings from resources, plus a name->resource cache used by
-- is_ammo_item/is_usable_item. This used to re-scan the entire res.items
-- table (several thousand entries) on every call - now it only does that
-- scan once per addon load and every other call is a no-op.
function build_name_mappings()
    if name_cache_built then
        return
    end
    name_cache_built = 'building'     -- normalize_item_name doesn't start another build meanwhile

    full_to_short_map = {}
    short_to_full_map = {}
    item_by_name = {}
    item_id_by_name = {}

    for id, item in pairs(res.items) do
        if item.name then
            item_by_name[item.name] = item
            item_id_by_name[item.name] = id
            item_id_by_name[normalize_item_name(item.name)] = id
        end
        if item.name_log then
            item_by_name[item.name_log] = item
            item_id_by_name[item.name_log] = id
            item_id_by_name[normalize_item_name(item.name_log)] = id
        end

        if item.name and item.name_log and item.name ~= item.name_log then
            -- name = short name (in inventory)
            -- name_log = full name (in drop messages)
            full_to_short_map[item.name_log] = item.name
            short_to_full_map[item.name] = item.name_log

            -- Also store normalized versions
            local full_normalized = normalize_item_name(item.name_log)
            local short_normalized = normalize_item_name(item.name)
            full_to_short_map[full_normalized] = item.name
            short_to_full_map[short_normalized] = item.name_log
        end
    end

    -- Add some common manual mappings that might not be in resources
    full_to_short_map["One Hundred Byne Bill"] = "100 Byne Bill"
    short_to_full_map["100 Byne Bill"] = "One Hundred Byne Bill"

    full_to_short_map["One Byne Bill"] = "1 Byne Bill"
    short_to_full_map["1 Byne Bill"] = "One Byne Bill"

    full_to_short_map["Ten Thousand Byne Bill"] = "10000 Byne Bill"
    short_to_full_map["10000 Byne Bill"] = "Ten Thousand Byne Bill"

    full_to_short_map["Lungo-Nango Jadeshell"] = "L. Jadeshell"
    short_to_full_map["L. Jadeshell"] = "Lungo-Nango Jadeshell"

    name_cache_built = true
end

-- Get total count of item across all inventory types
-- Live item counts across all bags, from the shared bag reader (see
-- inventory.lua): only bags the reader has re-read since last time are
-- counted again, so this costs next to nothing between reads. One table
-- holds the state, to stay well under Lua's 200-locals limit.
local inv_state = {
    seen = {},       -- bag key -> reader stamp last counted
    per_bag = {},    -- bag key -> { name = count }
    norm = {},       -- name -> normalize_item_name(name), worked out once
    pending = {},    -- name -> { was = count, sweep = n }: a drop in count waiting to be confirmed
    last_ammo_check = -1e9,
}

local function refresh_inventory_counts()
    bags.tick()
    local st = inv_state
    local changed = false
    for _, b in ipairs(bags.ids) do
        local key = b[2]
        local stamp = bags.stamp(key)
        if st.seen[key] ~= stamp then
            st.seen[key] = stamp
            changed = true
            local counts = {}
            local bag = bags.get(key)
            if bag and bag.enabled ~= false then
                for i = 1, tonumber(bag.max) or 80 do
                    local item = bag[i]
                    if item and item.id and item.id > 0 and item.id ~= 65535 and (item.count or 0) > 0 then
                        local item_resource = res.items[item.id]
                        if item_resource then
                            local full_name = item_resource.name_log or item_resource.name
                            counts[full_name] = (counts[full_name] or 0) + item.count
                        end
                    end
                end
            end
            st.per_bag[key] = counts
        end
    end
    if not changed then
        return
    end
    build_name_mappings()

    previous_inventory_counts = inventory_cache
    inventory_cache = {}
    for _, counts in pairs(st.per_bag) do
        for full_name, n in pairs(counts) do
            inventory_cache[full_name] = (inventory_cache[full_name] or 0) + n
        end
    end
    -- Also under the normalized name (worked out once per name).
    local extra = {}
    for full_name, n in pairs(inventory_cache) do
        local norm = st.norm[full_name]
        if not norm then
            norm = normalize_item_name(full_name)
            st.norm[full_name] = norm
        end
        if norm ~= full_name then
            extra[norm] = n
        end
    end
    for k, n in pairs(extra) do
        inventory_cache[k] = n
    end
    -- 1.11.0: Counter adds from how much each tracked item's count went up
    -- (counteradd.lua), not from each drop message.
    if counter_add then
        counter_add.saw(st.per_bag, counter_inv_tracked, counter_inv_gain, counter_inv_norm)
    end

    -- A count that went down: wait until every bag has been read again
    -- before showing it as used up, so moving an item to another bag
    -- (read a few seconds later) doesn't flash as a loss.
    local sweep = bags.sweeps()
    for item_name, prev_count in pairs(previous_inventory_counts) do
        if (inventory_cache[item_name] or 0) < prev_count and not st.pending[item_name] then
            st.pending[item_name] = { was = prev_count, sweep = sweep }
        end
    end
    for item_name, p in pairs(st.pending) do
        local now_count = inventory_cache[item_name] or 0
        if now_count >= p.was then
            st.pending[item_name] = nil
        elseif sweep > p.sweep then
            st.pending[item_name] = nil
            recent_increments[item_name] = { amount = now_count - p.was, time = os.time() }
        end
    end
end

local function get_inventory_count(item_name)
    local current_time = os.time()
    if current_time - last_inventory_check >= INVENTORY_CHECK_INTERVAL then
        last_inventory_check = current_time
        refresh_inventory_counts()
        -- Equipped ammo: a light check (equipment only), every few seconds.
        if os.clock() - inv_state.last_ammo_check >= 3 or os.clock() < inv_state.last_ammo_check then
            inv_state.last_ammo_check = os.clock()
            check_equipped_ammo()
        end
    end
    return inventory_cache[item_name] or 0
end

-- counteradd.lua reads the bags every second through this, so counts keep
-- coming while the app is closed.
function counter_refresh_inventory()
    get_inventory_count('Gil')
end

function counter_inv_norm(raw)
    local norm = inv_state.norm[raw]
    if not norm then
        norm = normalize_item_name(raw)
        inv_state.norm[raw] = norm
    end
    return norm
end

-- Save settings to file
function save_settings()
    counter_status_changed()
    local data = 'return {\n'
    data = data .. '    tracked_items = {\n'
    for item, _ in pairs(tracked_items) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = true,\n'
    end
    data = data .. '    },\n'
    data = data .. '    item_counts = {\n'
    for item, count in pairs(item_counts) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = ' .. count .. ',\n'
    end
    data = data .. '    },\n'
    data = data .. '    usable_items = {\n'
    for item, _ in pairs(usable_items) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = true,\n'
    end
    data = data .. '    },\n'
    data = data .. '    key_items = {\n'
    for item, _ in pairs(key_items) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = true,\n'
    end
    data = data .. '    },\n'
    data = data .. '    personal_items = {\n'
    for item, _ in pairs(personal_items) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = true,\n'
    end
    data = data .. '    },\n'
    data = data .. '    personal_counts = {\n'
    for item, count in pairs(personal_counts) do
        data = data .. '        ["' .. item:gsub('"', '\\"') .. '"] = ' .. count .. ',\n'
    end
    data = data .. '    },\n'
    data = data .. '    saved_sets = {\n'
    for set_name, set_data in pairs(saved_sets) do
        data = data .. '        ["' .. set_name:gsub('"', '\\"') .. '"] = {\n'
        for _, category in ipairs({'drop', 'personal', 'usable'}) do
            data = data .. '            ' .. category .. ' = {\n'
            for item, _ in pairs(set_data[category] or {}) do
                data = data .. '                ["' .. item:gsub('"', '\\"') .. '"] = true,\n'
            end
            data = data .. '            },\n'
        end
        data = data .. '        },\n'
    end
    data = data .. '    },\n'
    data = data .. '    auto_add_drop = ' .. tostring(auto_add_drop) .. ',\n'
    data = data .. '    auto_add_gil = ' .. tostring(auto_add_gil) .. ',\n'
    data = data .. '    auto_add_personal = ' .. tostring(auto_add_personal) .. ',\n'
    data = data .. '    auto_add_usable = ' .. tostring(auto_add_usable) .. ',\n'
    data = data .. '    window_x = ' .. tostring(window_x) .. ',\n'
    data = data .. '    window_y = ' .. tostring(window_y) .. ',\n'
    data = data .. '    focus_item_name = ' .. (focus_item_name and ('"' .. focus_item_name:gsub('"', '\\"') .. '"') or 'nil') .. ',\n'
    data = data .. '    focus_item_category = ' .. (focus_item_category and ('"' .. focus_item_category .. '"') or 'nil') .. ',\n'
    -- This run's counts (1.11.0), so a reload in the middle of a run keeps them.
    local sb = session_baselines
    if sb.run_zone and (next(sb.run) or next(sb.prun)) then
        data = data .. '    run_now = { zone = ' .. tonumber(sb.run_zone) .. ', at = ' .. os.time()
            .. ', stale = ' .. tostring(sb.run_visit ~= sb.visit) .. ',\n'
        for _, part in ipairs({ 'run', 'prun' }) do
            data = data .. '        ' .. part .. ' = {\n'
            for item, count in pairs(sb[part]) do
                data = data .. '            ["' .. item:gsub('"', '\\"') .. '"] = ' .. count .. ',\n'
            end
            data = data .. '        },\n'
        end
        data = data .. '    },\n'
    end
    data = data .. '}'

    local file = files.new(get_settings_filename())
    file:write(data)
end

-- Load settings from file. Tries the per-character file first; if that
-- doesn't exist yet but the old shared file does, it migrates from the
-- shared file once (so upgrading doesn't look like losing your data).
-- Pass silent=true to suppress the migration chat message (used when
-- re-loading after the player's name becomes known post-login).
local function load_settings(silent)
    local filename = get_settings_filename()
    local file = files.new(filename)
    local used_legacy = false

    if not file:exists() and player_name then
        local legacy = files.new('data/settings.lua')
        if legacy:exists() then
            filename = 'data/settings.lua'
            file = legacy
            used_legacy = true
        end
    end

    if file:exists() then
        local loaded = loadfile(windower.addon_path .. filename)
        if loaded then
            local success, data = pcall(loaded)
            if success and data then
                tracked_items = data.tracked_items or {}
                item_counts = data.item_counts or {}
                usable_items = data.usable_items or {}
                -- Don't load ammo_items from file since we auto-detect equipped ammo
                key_items = data.key_items or {}
                personal_items = data.personal_items or data.obtained_items or {}
                personal_counts = data.personal_counts or data.obtained_counts or {}
                saved_sets = data.saved_sets or {}
                -- Migrate old flat-format sets ({item = true, ...}) to the
                -- new {drop = {...}, personal = {...}, usable = {...}}
                -- structure. A set from before this update won't have any
                -- of those three sub-tables, so treat its entries as drops.
                for existing_set_name, set_data in pairs(saved_sets) do
                    if not (set_data.drop or set_data.personal or set_data.usable) then
                        saved_sets[existing_set_name] = {drop = set_data, personal = {}, usable = {}}
                    end
                end
                -- Load auto-add settings, maintaining backward compatibility
                if data.auto_add ~= nil then
                    -- Old single auto_add setting - apply to drops only
                    auto_add_drop = data.auto_add
                else
                    -- New separate settings
                    auto_add_drop = data.auto_add_drop or false
                    auto_add_gil = data.auto_add_gil ~= false  -- Default true
                    auto_add_personal = data.auto_add_personal or data.auto_add_obtain or true
                    auto_add_usable = data.auto_add_usable ~= false  -- Default true
                end
                window_x = data.window_x
                window_y = data.window_y
                focus_item_name = data.focus_item_name
                focus_item_category = data.focus_item_category
                -- 1.11.0: reloaded in the middle of a run (same zone, no zone
                -- change since it was saved): carry on with its counts.
                local rn, sb = data.run_now, session_baselines
                if type(rn) == 'table' and not rn.stale and tonumber(rn.at)
                        and os.time() - rn.at < 6 * 3600 and not next(sb.run) and not next(sb.prun) then
                    local ok, info = pcall(windower.ffxi.get_info)
                    if ok and type(info) == 'table' and info.zone and info.zone == rn.zone then
                        sb.run = type(rn.run) == 'table' and rn.run or {}
                        sb.prun = type(rn.prun) == 'table' and rn.prun or {}
                        sb.run_visit, sb.run_zone = sb.visit, rn.zone
                    end
                end

                -- Convert any short names to full names in tracked items
                build_name_mappings()
                -- Saved sets and the focus item get the same names too
                for _, set_data in pairs(saved_sets) do
                    for _, kind in ipairs({ 'drop', 'personal', 'usable' }) do
                        local fixed = {}
                        for item in pairs(set_data[kind] or {}) do fixed[get_full_name(item)] = true end
                        set_data[kind] = fixed
                    end
                end
                if focus_item_name then focus_item_name = get_full_name(focus_item_name) end
                local items_to_convert = {}
                for item_name, _ in pairs(tracked_items) do
                    local full_name = get_full_name(item_name)
                    if full_name ~= item_name then
                        items_to_convert[item_name] = full_name
                    end
                end

                -- Convert tracked items
                for short_name, full_name in pairs(items_to_convert) do
                    tracked_items[short_name] = nil
                    tracked_items[full_name] = true

                    -- Also move counts
                    if item_counts[short_name] then
                        item_counts[full_name] = (item_counts[full_name] or 0) + item_counts[short_name]
                        item_counts[short_name] = nil
                    end
                end

                -- Do the same for personal items
                items_to_convert = {}
                for item_name, _ in pairs(personal_items) do
                    local full_name = get_full_name(item_name)
                    if full_name ~= item_name then
                        items_to_convert[item_name] = full_name
                    end
                end

                for short_name, full_name in pairs(items_to_convert) do
                    personal_items[short_name] = nil
                    personal_items[full_name] = true

                    if personal_counts[short_name] then
                        personal_counts[full_name] = (personal_counts[full_name] or 0) + personal_counts[short_name]
                        personal_counts[short_name] = nil
                    end
                end

                -- There's no separate "usable items" list any more: usable
                -- items are counted like any other drop. Anything an older
                -- version filed there moves to Personal Drops.
                for item_name, _ in pairs(usable_items) do
                    if not tracked_items[item_name] then
                        personal_items[item_name] = true
                    end
                end
                usable_items = {}
                auto_add_usable = false

                if used_legacy and player_name and not silent then
                    counter_chat('Counter: Migrated shared settings to a per-character file for ' .. player_name .. '.')
                    save_settings()
                end

                return true
            end
        end
    end
    return false
end

-- Sort items alphabetically
local function sort_items_alphabetically(item_list)
    table.sort(item_list, function(a, b)
        local display_a = get_display_name(a)
        local display_b = get_display_name(b)
        return display_a:lower() < display_b:lower()
    end)
    return item_list
end

-- Snapshots all tracked state into a plain table for MogWatch. Item sets
-- (tracked_items, usable_items, etc) are Lua tables used as sets (item
-- name -> true) -- converted to arrays here since that's what the wire
-- protocol's encoder expects for list-shaped data, and what's actually
-- convenient to iterate on the receiving (Python) side.
local function set_to_sorted_array(item_set)
    local out = {}
    for item_name in pairs(item_set) do
        table.insert(out, item_name)
    end
    table.sort(out)
    return out
end

-- The app gets Counter's lists 5x a second, but they only change when an
-- item does: rebuild at most twice a second (or right after a drop), and
-- send the same table, encoded once, in between.
local counter_status_cache = { at = -1e9 }

function counter_status_changed()
    counter_status_cache.at = -1e9
end

function build_counter_status()
    local now = os.clock()
    local cache = counter_status_cache
    if cache.value and now - cache.at < 0.5 and now >= cache.at then
        return cache.value
    end
    cache.value = protocol_freeze(build_counter_status_now())
    cache.at = now
    return cache.value
end

function build_counter_status_now()
    -- First number: what you got this run (see session_baselines above).
    local function gain(personal, item_name)
        return (personal and session_baselines.prun or session_baselines.run)[item_name] or 0
    end
    -- The item's number, so the app can show its icon (the same icons as
    -- the Treasure pool and Inventory); nil when the name isn't an item.
    local function id_of(item_name)
        build_name_mappings()
        return item_id_by_name[item_name] or item_id_by_name[normalize_item_name(item_name)]
    end

    local drop_list = {}
    for _, item_name in ipairs(set_to_sorted_array(tracked_items)) do
        local inv_count = get_inventory_count(item_name)
        table.insert(drop_list, {
            name = item_name,
            displayName = get_display_name(item_name),
            id = id_of(item_name),
            count = inv_count,
            sessionCount = gain(nil, item_name),
        })
    end

    local personal_list = {}
    for _, item_name in ipairs(set_to_sorted_array(personal_items)) do
        local inv_count = get_inventory_count(item_name)
        table.insert(personal_list, {
            name = item_name,
            displayName = get_display_name(item_name),
            id = id_of(item_name),
            count = inv_count,
            sessionCount = gain(true, item_name),
        })
    end

    local usable_list = {}
    for _, item_name in ipairs(set_to_sorted_array(usable_items)) do
        table.insert(usable_list, {
            name = item_name,
            displayName = get_display_name(item_name),
            id = id_of(item_name),
            inventoryCount = get_inventory_count(item_name),
        })
    end

    local ammo_list = {}
    for _, item_name in ipairs(set_to_sorted_array(ammo_items)) do
        table.insert(ammo_list, {
            name = item_name,
            displayName = get_display_name(item_name),
            id = id_of(item_name),
            inventoryCount = get_inventory_count(item_name),
        })
    end

    local key_list = {}
    for _, item_name in ipairs(set_to_sorted_array(key_items)) do
        table.insert(key_list, {
            name = item_name,
            displayName = item_name:gsub('^Key Item:%s*', ''),
        })
    end

    local set_names = {}
    for set_name in pairs(saved_sets) do
        table.insert(set_names, set_name)
    end
    table.sort(set_names)

    return {
        playerName = player_name or '',
        gil = item_counts['Gil'] or 0,
        dropItems = drop_list,
        personalItems = personal_list,
        usableItems = usable_list,
        ammoItems = ammo_list,
        keyItems = key_list,
        savedSets = set_names,
        share = counter_share and counter_share.status() or nil,     -- Export / Import (countershare.lua)
        autoAddDrop = auto_add_drop,
        autoAddPersonal = auto_add_personal,
        autoAddUsable = auto_add_usable,
        autoAddGil = auto_add_gil,
        focusItemName = focus_item_name or '',
    }
end

-- Track recent increment
local function track_increment(item_name, amount, personal)
    counter_status_changed()
    if amount > 0 and item_name ~= 'Gil' then
        local sb = session_baselines
        if sb.run_visit ~= sb.visit then
            sb.run, sb.prun, sb.run_visit = {}, {}, sb.visit
        end
        local ok, info = pcall(windower.ffxi.get_info)
        if ok and type(info) == 'table' and info.zone then sb.run_zone = info.zone end
        local run = personal and sb.prun or sb.run
        run[item_name] = (run[item_name] or 0) + amount
    end
    if recent_increments[item_name] then
        -- If there's already a recent increment, add to it
        local current_time = os.time()
        if current_time - recent_increments[item_name].time <= GREEN_DURATION then
            recent_increments[item_name].amount = recent_increments[item_name].amount + amount
            recent_increments[item_name].time = current_time
        else
            recent_increments[item_name] = {amount = amount, time = current_time}
        end
    else
        recent_increments[item_name] = {amount = amount, time = os.time()}
    end

    -- Focus item alert: every drop/obtain/steal/mug path funnels through
    -- here, so this is the one place that needs to know about it, rather
    -- than adding a check at each individual detection site.
    if amount > 0 and focus_item_name == item_name then
        counter_chat('\\cs(255,215,0)*** FOCUS ITEM: ' .. item_name .. ' (+' .. amount .. ')! ***\\cr')
    end
end

-- Determine which category an item belongs to
local function get_item_category(item_name)
    if usable_items[item_name] then
        return "usable"
    elseif ammo_items[item_name] then
        return "ammo"
    elseif tracked_items[item_name] then
        return "drop"
    elseif personal_items[item_name] then
        return "personal"
    elseif key_items[item_name] then
        return "key"
    end
    return nil
end

-- 1.11.0 (counteradd.lua): the name a bag item is on the Counter under (or
-- nil), and its list when it's on just one (nil when it's on Drops and
-- Personal both: then only a message can say which).
function counter_inv_tracked(raw)
    local norm = counter_inv_norm(raw)
    for _, name in ipairs({ norm, raw, get_full_name(norm) }) do
        local lists = {}
        if tracked_items[name] then lists[#lists + 1] = 'drop' end
        if personal_items[name] then lists[#lists + 1] = 'personal' end
        if ammo_items[name] then lists[#lists + 1] = 'ammo' end
        if usable_items[name] then lists[#lists + 1] = 'usable' end
        if #lists > 0 then return name, (#lists == 1 and lists[1] or nil) end
    end
    return nil
end

-- 1.11.0 (counteradd.lua): `n` more of an item came into your bags for
-- `list`: Drops ('drop'), Personal ('personal'), ammo or usable. Added only
-- there, and only if the item is on that list: a party drop never counts
-- under Personal, an item you obtain never under Drops.
function counter_inv_gain(item_name, n, list)
    local t = os.time()
    if list == 'drop' and tracked_items[item_name] then
        item_counts[item_name] = (item_counts[item_name] or 0) + n
        item_drop_times[item_name] = t
    elseif list == 'personal' and personal_items[item_name] then
        personal_counts[item_name] = (personal_counts[item_name] or 0) + n
        personal_drop_times[item_name] = t
    elseif list == 'usable' and usable_items[item_name] then
        usable_drop_times[item_name] = t
    elseif list == 'ammo' and ammo_items[item_name] then
        ammo_drop_times[item_name] = t
    else
        return
    end
    track_increment(item_name, n, list == 'personal')
    save_settings()
    update_display()
end

-- 1.11.0: a drop message: `n` of an item for `list` ('drop' for a party drop,
-- 'personal' for one you obtain, 'ammo'). True when the inventory count does
-- the adding (counteradd.lua): the message only says where its rise counts.
-- False (the message adds, as before) for anything that isn't an item, or
-- right after zoning while the bags load.
function counter_from_message(item_name, list, n)
    if not (counter_add and counter_add.ready()) then return false end
    build_name_mappings()
    if not (item_id_by_name[item_name] or item_id_by_name[normalize_item_name(item_name)]) then
        return false
    end
    counter_add.expect(item_name, list, n or 1)
    return true
end

-- Add item to tracking list
local function add_item(item_name)
    if not item_name or item_name == '' then
        counter_chat('Counter: Please specify an item name.')
        return
    end
    
    -- Check if trying to add gil
    if item_name:lower() == 'gil' then
        counter_chat('Counter: Gil is automatically tracked and cannot be manually added.')
        return
    end
    
    -- Build mappings if needed
    build_name_mappings()
    
    -- Normalize the item name
    item_name = normalize_item_name(item_name)
    
    -- Convert to full name if it's a short name
    local full_name = get_full_name(item_name)
    
    -- Check if item is already tracked anywhere
    if tracked_items[full_name] or usable_items[full_name] or ammo_items[full_name] or personal_items[full_name] or key_items[full_name] then
        counter_chat('Counter: "' .. full_name .. '" is already being tracked.')
        return
    end
    
    -- Don't allow manual adding of ammo - it's auto-detected from equipped
    if is_ammo_item(full_name) then
        counter_chat('Counter: Ammo is automatically tracked when equipped. Cannot manually add.')
        return
    end
    
    -- Determine category based on item type
    if is_usable_item(full_name) then
        -- Add to usable items
        usable_items[full_name] = true
        counter_chat('Counter: Now tracking "' .. full_name .. '" as a usable item.')
    else
        -- Add to regular tracked items. Baselined at whatever's currently
        -- in inventory (not reduced by 1, unlike the auto-add-on-drop
        -- path) -- nothing was just dropped here, so the session gain
        -- should start at 0 and only reflect actual future drops.
        tracked_items[full_name] = true
        item_counts[full_name] = 0
        session_baselines.drop[full_name] = get_inventory_count(full_name)
        counter_chat('Counter: Now tracking "' .. full_name .. '".')
    end
    
    save_settings()
    update_display()
end

-- Remove item from tracking list
function remove_item(item_name)
    if not item_name or item_name == '' then
        counter_chat('Counter: Please specify an item name.')
        return
    end
    
    -- Check if trying to remove gil
    if item_name:lower() == 'gil' then
        counter_chat('Counter: Gil cannot be manually removed.')
        return
    end
    
    -- Build mappings if needed
    build_name_mappings()
    
    local original_arg = item_name
    local full_name = counter_tracked_name(item_name)
    item_name = full_name

    if command_debug_enabled then
        print('MogWatch CMDDEBUG remove_item: received="' .. original_arg
            .. '" normalized="' .. item_name .. '" full_name="' .. full_name .. '"')
        print('MogWatch CMDDEBUG remove_item: in tracked_items=' .. tostring(tracked_items[full_name] ~= nil)
            .. ' in usable_items=' .. tostring(usable_items[full_name] ~= nil)
            .. ' in ammo_items=' .. tostring(ammo_items[full_name] ~= nil)
            .. ' in personal_items=' .. tostring(personal_items[full_name] ~= nil))
    end
    
    -- Check all categories
    if tracked_items[full_name] then
        tracked_items[full_name] = nil
        item_counts[full_name] = nil
        item_drop_times[full_name] = nil
        recent_increments[full_name] = nil
        counter_chat('Counter: Stopped tracking "' .. full_name .. '".')
        save_settings()
        update_display()
    elseif usable_items[full_name] then
        usable_items[full_name] = nil
        usable_drop_times[full_name] = nil
        recent_increments[full_name] = nil
        counter_chat('Counter: Stopped tracking usable item "' .. full_name .. '".')
        save_settings()
        update_display()
    elseif ammo_items[full_name] then
        counter_chat('Counter: Cannot manually remove equipped ammo. Unequip it to stop tracking.')
    elseif personal_items[full_name] then
        personal_items[full_name] = nil
        personal_counts[full_name] = nil
        personal_drop_times[full_name] = nil
        recent_increments[full_name] = nil
        counter_chat('Counter: Stopped tracking personal item "' .. full_name .. '".')
        save_settings()
        update_display()
    elseif key_items[full_name] then
        key_items[full_name] = nil
        key_drop_times[full_name] = nil
        counter_chat('Counter: Stopped tracking key item "' .. full_name .. '".')
        save_settings()
        update_display()
    else
        counter_chat('Counter: "' .. full_name .. '" is not being tracked.')
    end
end

-- The tracked name a command means. The app sends the name exactly as the
-- Counter lists it ("Pinch of Pixie Dust"), so that's tried first; then the
-- short-name mapping and the capitalized form (for names typed in chat);
-- then any tracked name that matches ignoring case.
function counter_tracked_name(name)
    -- the app puts the name in double quotes, so an apostrophe can't split it
    name = name:gsub('^%s*"(.*)"%s*$', '%1')
    local lists = { tracked_items, personal_items, usable_items, ammo_items, key_items }
    local function known(n)
        for _, l in ipairs(lists) do if n and l[n] then return true end end
        return false
    end
    build_name_mappings()
    local normalized = normalize_item_name(name)
    for _, n in ipairs({ name, get_full_name(name), normalized, get_full_name(normalized) }) do
        if known(n) then return n end
    end
    local lower = name:lower()
    for _, l in ipairs(lists) do
        for n in pairs(l) do
            if type(n) == 'string' and n:lower() == lower then return n end
        end
    end
    return get_full_name(normalized)
end

-- Reset count for a specific item
function reset_item(item_name)
    if not item_name or item_name == '' then
        counter_chat('Counter: Please specify an item name.')
        return
    end
    
    -- Check if trying to reset gil
    if item_name:lower() == 'gil' then
        counter_chat('Counter: Use "//cnt gil reset" to reset gil.')
        return
    end
    
    local full_name = counter_tracked_name(item_name)
    if tracked_items[full_name] or personal_items[full_name] then
        -- The first number the Counter shows is what you got this run
        -- (session_baselines.run): that's the count Reset count puts back
        -- to 0. The number in [ ] is what you have, so it stays.
        session_baselines.run[full_name] = nil
        session_baselines.prun[full_name] = nil
        counter_status_changed()
    end
    if tracked_items[full_name] then
        item_counts[full_name] = 0
        item_drop_times[full_name] = nil
        recent_increments[full_name] = nil
        counter_chat('Counter: Reset count for "' .. full_name .. '" to 0.')
        save_settings()
        update_display()
    elseif personal_items[full_name] then
        personal_counts[full_name] = 0
        personal_drop_times[full_name] = nil
        recent_increments[full_name] = nil
        counter_chat('Counter: Reset count for personal item "' .. full_name .. '" to 0.')
        save_settings()
        update_display()
    else
        counter_chat('Counter: "' .. full_name .. '" is not being tracked with a counter.')
    end
end

-- List all tracked items
local function list_items()
    counter_chat('Counter: Currently tracking:')
    
    -- Show usable items
    if next(usable_items) then
        counter_chat('  Usable Items:')
        local sorted_usable = {}
        for item_name, _ in pairs(usable_items) do
            table.insert(sorted_usable, item_name)
        end
        sorted_usable = sort_items_alphabetically(sorted_usable)
        
        for i, item_name in ipairs(sorted_usable) do
            local inv_count = get_inventory_count(item_name)
            counter_chat(string.format('    %d. %s (Inventory: %d)', i, item_name, inv_count))
        end
    end
    
    -- Show ammo
    if next(ammo_items) then
        counter_chat('  Equipped Ammo:')
        local sorted_ammo = {}
        for item_name, _ in pairs(ammo_items) do
            table.insert(sorted_ammo, item_name)
        end
        sorted_ammo = sort_items_alphabetically(sorted_ammo)
        
        for i, item_name in ipairs(sorted_ammo) do
            local inv_count = get_inventory_count(item_name)
            counter_chat(string.format('    %d. %s (Inventory: %d)', i, item_name, inv_count))
        end
    end
    
    -- Show dropped items
    if next(tracked_items) then
        counter_chat('  Item Drops:')
        local sorted_drops = {}
        for item_name, _ in pairs(tracked_items) do
            table.insert(sorted_drops, item_name)
        end
        sorted_drops = sort_items_alphabetically(sorted_drops)
        
        for i, item_name in ipairs(sorted_drops) do
            local item_count = item_counts[item_name] or 0
            local inv_count = get_inventory_count(item_name)
            counter_chat(string.format('    %d. %s (Count: %d, Inventory: %d)', i, item_name, item_count, inv_count))
        end
    end
    
    -- Show personal drops
    if next(personal_items) then
        counter_chat('  Personal Drops:')
        local sorted_personal = {}
        for item_name, _ in pairs(personal_items) do
            table.insert(sorted_personal, item_name)
        end
        sorted_personal = sort_items_alphabetically(sorted_personal)
        
        for i, item_name in ipairs(sorted_personal) do
            local item_count = personal_counts[item_name] or 0
            local inv_count = get_inventory_count(item_name)
            counter_chat(string.format('    %d. %s (Count: %d, Inventory: %d)', i, item_name, item_count, inv_count))
        end
    end
    
    -- Show gil
    local gil = item_counts["Gil"] or 0
    if gil > 0 then
        counter_chat('  Gil: ' .. gil)
    end
    
    -- Show key items
    if next(key_items) then
        counter_chat('  Key Items:')
        local sorted_keys = {}
        for item_name, _ in pairs(key_items) do
            table.insert(sorted_keys, item_name)
        end
        sorted_keys = sort_items_alphabetically(sorted_keys)
        
        for i, item_name in ipairs(sorted_keys) do
            local display_name = item_name:gsub("^Key Item:%s*", "")
            counter_chat(string.format('    %d. %s', i, display_name))
        end
    end
end

-- Save current tracked items as a set
-- Sets store three categories together: Item Drops, Personal Drops, and
-- Usable Items, so a single "farming loadout" can include more than just
-- what enemies drop.
local function save_set(set_name)
    if not set_name or set_name == '' then
        counter_chat('Counter: Please specify a set name.')
        return
    end

    local drop_snapshot, personal_snapshot, usable_snapshot = {}, {}, {}
    local count = 0
    for item in pairs(tracked_items) do
        drop_snapshot[item] = true
        count = count + 1
    end
    for item in pairs(personal_items) do
        personal_snapshot[item] = true
        count = count + 1
    end
    for item in pairs(usable_items) do
        usable_snapshot[item] = true
        count = count + 1
    end

    if count == 0 then
        counter_chat('Counter: No items to save. Add items before creating a set.')
        return
    end

    saved_sets[set_name] = {drop = drop_snapshot, personal = personal_snapshot, usable = usable_snapshot}

    counter_chat('Counter: Saved set "' .. set_name .. '" with ' .. count .. ' items (drops/personal/usable).')
    save_settings()
end

-- Load a saved set. Item Drops are replaced (matching the original
-- behavior, so switching farming spots doesn't accumulate old targets).
-- Personal Drops and Usable Items are merged in additively instead of
-- replacing, since those categories are often auto-populated and a set
-- shouldn't wipe tracking that has nothing to do with it.
local function load_set(set_name)
    if not set_name or set_name == '' then
        counter_chat('Counter: Please specify a set name.')
        return
    end

    local set_data = saved_sets[set_name]
    if not set_data then
        counter_chat('Counter: Set "' .. set_name .. '" not found.')
        return
    end

    tracked_items = {}
    item_drop_times = {}
    recent_increments = {}

    -- Names as a drop stores them (sets saved by older versions can hold
    -- lower-case log names such as "sparkling stone", see get_full_name).
    build_name_mappings()
    for _, kind in ipairs({ 'drop', 'personal', 'usable' }) do
        local fixed = {}
        for item in pairs(set_data[kind] or {}) do fixed[get_full_name(item)] = true end
        set_data[kind] = fixed
    end

    local count = 0
    for item in pairs(set_data.drop or {}) do
        tracked_items[item] = true
        if not item_counts[item] then
            item_counts[item] = 0
        end
        count = count + 1
    end
    for item in pairs(set_data.personal or {}) do
        if not personal_items[item] then
            personal_items[item] = true
            if not personal_counts[item] then
                personal_counts[item] = 0
            end
            count = count + 1
        end
    end
    for item in pairs(set_data.usable or {}) do
        if not usable_items[item] then
            usable_items[item] = true
            count = count + 1
        end
    end

    counter_chat('Counter: Loaded set "' .. set_name .. '" (' .. count .. ' items - drops replaced, personal/usable merged in).')
    save_settings()
    update_display()
end

-- List all saved sets
local function list_sets()
    counter_chat('Counter: Saved sets:')
    
    -- Create a sorted list of set names
    local sorted_sets = {}
    for set_name, _ in pairs(saved_sets) do
        table.insert(sorted_sets, set_name)
    end
    table.sort(sorted_sets)
    
    if #sorted_sets > 0 then
        for i, set_name in ipairs(sorted_sets) do
            local set_data = saved_sets[set_name]
            local drop_count, personal_count, usable_count = 0, 0, 0
            for _ in pairs(set_data.drop or {}) do drop_count = drop_count + 1 end
            for _ in pairs(set_data.personal or {}) do personal_count = personal_count + 1 end
            for _ in pairs(set_data.usable or {}) do usable_count = usable_count + 1 end
            counter_chat('  ' .. i .. '. ' .. set_name .. ' (drops: ' .. drop_count .. ', personal: ' .. personal_count .. ', usable: ' .. usable_count .. ')')
        end
    else
        counter_chat('  No saved sets.')
    end
end

-- Delete a saved set
local function delete_set(set_name)
    if not set_name or set_name == '' then
        counter_chat('Counter: Please specify a set name.')
        return
    end
    
    if saved_sets[set_name] then
        saved_sets[set_name] = nil
        counter_chat('Counter: Deleted set "' .. set_name .. '".')
        save_settings()
    else
        counter_chat('Counter: Set "' .. set_name .. '" not found.')
    end
end

-- Export / Import of the saved sets (1.10.0): modules/countershare.lua
-- reads and adds sets through these.
if counter_share then
    counter_share.sets = function() return saved_sets end
    counter_share.save = function() save_settings() end
end

-- Strip FFXI text formatting codes
local function strip_format(text)
    -- Remove auto-translate brackets and other formatting
    text = text:gsub(string.char(0xEF)..string.char(0x27), '')
    text = text:gsub(string.char(0xEF)..string.char(0x28), '')
    
    -- Remove color codes and other formatting codes
    text = text:gsub(string.char(0x1F)..'[%z\1-\255]', '')
    text = text:gsub(string.char(0x1E)..'[%z\1-\255]', '')
    text = text:gsub(string.char(0x7F)..'[%z\1-\255]', '')
    
    -- Remove any other control characters
    text = text:gsub('%c', '')
	    return text
end

-- Parse text for item drops
local function set_auto_add(category, value)
    local label
    if category == 'drop' then auto_add_drop = value; label = 'drops'
    elseif category == 'usable' then return
    elseif category == 'gil' then auto_add_gil = value; label = 'gil'
    elseif category == 'personal' then auto_add_personal = value; label = 'personal drops'
    else return
    end
    local color = value and '\\cs(0,255,0)' or '\\cs(255,0,0)'
    counter_chat('Counter: Auto-add for ' .. label .. ' is now ' .. color .. (value and 'ON' or 'OFF') .. '\\cr.')
    save_settings()
    update_display()
end

local announce = counter_chat

local function check_for_drops(message, mode)
    -- Never read what players type (1.10.0): say, shout, yell, tell, party,
    -- linkshell, emote (9-15, and 1-7 for your own), linkshell 2, unity and
    -- assist (211-214, 219-222). A line like "...steal and see what it gets"
    -- in someone's chat was being counted as a personal drop.
    if (mode >= 1 and mode <= 15 and mode ~= 8) or (mode >= 211 and mode <= 214) or (mode >= 219 and mode <= 222) then
        return
    end
    -- Skip our own messages and debug messages
    if message:find("^Counter:") or message:find("^DEBUG ALL:") or message:find("^Counter DEBUG:") then
        return
    end
    
    -- Try to get player name if we don't have it yet
    if not player_name then
        get_player_name()
    end
    
    -- Debug all messages if enabled
    if debug_all then
        counter_chat(string.format('DEBUG ALL: Mode=%d, Message=%s', mode, message))
    end
    
    -- Strip formatting for all messages
    local clean_message = strip_format(message)
    local lower_message = clean_message:lower()

    -- More flexible Steal detection - look for "steal" and item pattern
    -- Uses word-boundary frontiers so this only matches the standalone word
    -- "steal"/"steals", not substrings like "stealthy".
    if lower_message:find("%f[%a]steals?%f[%A]") and auto_add_personal then
        -- Try various patterns that might contain steal
        local item_name = nil
        
        -- Look for parentheses first (most reliable for item names)
        item_name = clean_message:match("%(([^%)]+)%)")
        
        if not item_name then
            -- Pattern: "steal <item> from"
            item_name = clean_message:match("[Ss]teals?%s+(.-)%s+from")
        end
        
        if not item_name then
            -- Pattern: Looking for text between "steal" and a mob name pattern
            local steal_part = clean_message:match("[Ss]teal%s+(.+)")
            if steal_part then
                -- Try to identify where the mob name starts (usually contains hyphens or specific patterns)
                item_name = steal_part:match("^(.-)%s+%w+%-?%w*$")
                if not item_name then
                    -- If no mob pattern found, just take the first few words
                    item_name = steal_part:match("^([%w%s]+)")
                end
            end
        end
        
        if item_name then
            -- Clean up the item name
            item_name = item_name:gsub("[%.!%?]+$", ""):gsub("^%s+", ""):gsub("%s+$", "")
            
            -- Skip if empty or if it's the player name
            if item_name ~= "" and item_name ~= player_name then
                item_name = normalize_item_name(item_name)
                
                if debug_mode then
                    counter_chat(string.format('Counter DEBUG: Steal detected: "%s"', item_name))
                end
                
                -- Check if it's a usable item
                if auto_add_usable and is_usable_item(item_name) then
                    if not usable_items[item_name] then
                        usable_items[item_name] = true
                    end
                    usable_drop_times[item_name] = os.time()
                    track_increment(item_name, 1)
                    announce('Counter: Stole usable item - ' .. get_display_name(item_name) .. '!')
                else
                    -- Add to personal drops
                    if not personal_items[item_name] then
                        personal_items[item_name] = true
                    end
                    
                    if not counter_from_message(item_name, 'personal', 1) then
                        personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                        personal_drop_times[item_name] = os.time()
                        track_increment(item_name, 1, true)
                    end
                    announce('Counter: Steal - ' .. get_display_name(item_name) .. '! Total: ' .. (personal_counts[item_name] or 0))
                end
                
                save_settings()
                update_display()
                return
            end
        end
    end
    
    -- More flexible Mug detection - look for "mug" and gil amount
    -- Uses word-boundary frontiers so "smug"/"mugwort"/etc. don't false-trigger
    -- (plain string.find("smug", "mug") would otherwise match).
    if lower_message:find("%f[%a]mugs?%f[%A]") and auto_add_gil then
        -- Try to find gil amount near "mug"
        local gil_amount = nil
        
        -- Pattern 1: number followed by gil
        gil_amount = clean_message:match("(%d[%d,]*) gil")
        if not gil_amount then
            -- Pattern 2: gil followed by number
            gil_amount = clean_message:match("gil%s*:%s*(%d[%d,]*)")
        end
        if not gil_amount then
            -- Pattern 3: just a number near mug
            gil_amount = clean_message:match("[Mm]ug%s*:?%s*(%d[%d,]*)")
        end
        
        if gil_amount then
            -- Remove commas from gil amount
            local clean_gil = gil_amount:gsub(",", "")
            gil_amount = tonumber(clean_gil)
            
            if gil_amount and gil_amount > 0 then
                if debug_mode then
                    counter_chat(string.format('Counter DEBUG: Mug detected: %d gil', gil_amount))
                end
                
                item_counts["Gil"] = (item_counts["Gil"] or 0) + gil_amount
                item_drop_times["Gil"] = os.time()
                track_increment("Gil", gil_amount)
                announce('Counter: Mugged ' .. gil_amount .. ' gil! Total: ' .. item_counts["Gil"])
                save_settings()
                update_display()
                return
            end
        end
    end
    
    -- Check for "You obtain (x) <item>" pattern
    local obtain_count, obtain_item = clean_message:match("^You obtain (%d+) (.+)%.$")
    if not obtain_count then
        obtain_count, obtain_item = clean_message:match("^You obtain (%d+) (.+)$")
    end
    
    if obtain_count and obtain_item and auto_add_personal then
        local count = tonumber(obtain_count)
        if count then
            local item_name = normalize_item_name(obtain_item)
            
            if debug_mode then
                counter_chat(string.format('Counter DEBUG: You obtain %d %s', count, item_name))
            end

            build_name_mappings()

            -- Check if it's a usable item
            if auto_add_usable and is_usable_item(item_name) then
                if not usable_items[item_name] then
                    usable_items[item_name] = true
                end
                usable_drop_times[item_name] = os.time()
                track_increment(item_name, count)
                announce('Counter: Obtained ' .. count .. ' usable item - ' .. get_display_name(item_name) .. '!')
            else
                -- Add to personal drops
                if not personal_items[item_name] then
                    personal_items[item_name] = true
                end
                
                if not counter_from_message(item_name, 'personal', count) then
                    personal_counts[item_name] = (personal_counts[item_name] or 0) + count
                    personal_drop_times[item_name] = os.time()
                    track_increment(item_name, count, true)
                end
                announce('Counter: Obtained ' .. count .. ' ' .. get_display_name(item_name) .. '! Total: ' .. (personal_counts[item_name] or 0))
            end
            
            save_settings()
            update_display()
            return
        end
    end
    
    -- Check for "Obtained:" items (from chests/NPCs) - handle various formats
    if auto_add_personal then
        local obtained_item = nil
        
        -- Try different patterns
        obtained_item = clean_message:match("^Obtained:%s*(.+)$")
        if not obtained_item then
            obtained_item = clean_message:match("^You obtained:%s*(.+)$")
        end
        if not obtained_item then
            obtained_item = clean_message:match("^Obtained%s+(.+)$")
        end
        -- Records of Eminence bonus rewards: "As a special bonus for your
        -- valiant efforts, you have been awarded Plovid Effluvium." Only
        -- the special-bonus line counts, so sparks, experience and other
        -- "awarded" lines aren't mistaken for items.
        local obtained_amount = 1
        if not obtained_item and lower_message:find("special bonus", 1, true) then
            obtained_item = clean_message:match("[Yy]ou have been awarded%s+(.+)$")
            if obtained_item then
                local n, rest = obtained_item:match("^(%d+)%s+(.+)$")
                if n then obtained_amount, obtained_item = tonumber(n), rest end
                obtained_item = obtained_item:gsub("^[Aa]n?%s+", ""):gsub("^[Tt]he%s+", "")
            end
        end

        if obtained_item then
            -- Clean up the item name
            obtained_item = obtained_item:gsub("%.+$", "")
            obtained_item = obtained_item:gsub("!+$", "")
            obtained_item = obtained_item:gsub("^%s+", "")
            obtained_item = obtained_item:gsub("%s+$", "")

            -- Skip if it's empty or just punctuation
            if obtained_item == "" or obtained_item:match("^[%.!%s]+$") then
                return
            end
            
            local item_name = normalize_item_name(obtained_item)
            
            if debug_mode and not message:find("^Counter:") then
                counter_chat(string.format('Counter DEBUG: Found personal drop: "%s" -> "%s"', obtained_item, item_name))
            end

            build_name_mappings()

            -- Check if it's a key item
            if item_name:find("^Key Item:") then
                if not key_items[item_name] then
                    key_items[item_name] = true
                    key_drop_times[item_name] = os.time()
                    announce('Counter: Key item obtained - ' .. get_display_name(item_name):gsub("^Key Item:%s*", "") .. '!')
                end
            -- Check if it's a usable item
            elseif auto_add_usable and is_usable_item(item_name) then
                if not usable_items[item_name] then
                    usable_items[item_name] = true
                    usable_drop_times[item_name] = os.time()
                    track_increment(item_name, 1)
                    announce('Counter: Usable item obtained - ' .. get_display_name(item_name) .. '!')
                end
            else
                -- Regular personal item
                if not personal_items[item_name] then
                    personal_items[item_name] = true
                end

                if not counter_from_message(item_name, 'personal', obtained_amount) then
                    personal_counts[item_name] = (personal_counts[item_name] or 0) + obtained_amount
                    personal_drop_times[item_name] = os.time()
                    track_increment(item_name, obtained_amount, true)
                end
                announce('Counter: Personal drop - ' .. get_display_name(item_name) .. '! Total: ' .. (personal_counts[item_name] or 0))
            end
            
            save_settings()
            update_display()
            return
        end
    end
    
    -- Mode 121: a separate message channel that at least some monsters
    -- use for what are semantically PERSONAL drops (same "<Player>
    -- obtains <item>" text shape as mode 127's enemy loot, but belongs
    -- in personal_items/personal_counts - the Personal tab - not
    -- tracked_items/the Drops tab). Found via //counter debugall on a
    -- drop mode 127 was silently missing.
    if mode == 121 and auto_add_personal then
        local player, item_match = clean_message:match("^(%w+) obtains? an? (.+)%.$")
        if not player then
            player, item_match = clean_message:match("^(%w+) obtains? (.+)%.$")
        end
        if not player then
            player, item_match = clean_message:match("^(%w+) obtains? an? (.+)$")
        end
        if not player then
            player, item_match = clean_message:match("^(%w+) obtains? (.+)$")
        end

        if player and item_match and (not player_name or player == player_name) then
            -- Temporary items show as "obtains the temporary item: X!"
            -- rather than the normal "obtains a X." - strip that
            -- descriptive prefix so we get the real item name.
            item_match = item_match:gsub("^[Tt]he [Tt]emporary [Ii]tem:%s*", "")
            item_match = item_match:gsub("[%.!%?]+$", ""):gsub("^%s+", ""):gsub("%s+$", "")
            local item_name = normalize_item_name(item_match)

            if debug_mode then
                counter_chat(string.format('Counter DEBUG: Mode 121 personal drop - Player: "%s", Item: "%s" -> "%s"', player, item_match, item_name))
            end

            build_name_mappings()

            if auto_add_usable and is_usable_item(item_name) then
                if not usable_items[item_name] then
                    usable_items[item_name] = true
                end
                usable_drop_times[item_name] = os.time()
                track_increment(item_name, 1)
                announce('Counter: Usable item obtained - ' .. get_display_name(item_name) .. '!')
            else
                if not personal_items[item_name] then
                    personal_items[item_name] = true
                end
                if not counter_from_message(item_name, 'personal', 1) then
                    personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                    personal_drop_times[item_name] = os.time()
                    track_increment(item_name, 1, true)
                end
                announce('Counter: Personal drop - ' .. get_display_name(item_name) .. '! Total: ' .. (personal_counts[item_name] or 0))
            end

            save_settings()
            update_display()
            return
        end
    end

    -- Special handling for mode 127 (drops)
    if mode == 127 then
        if debug_mode then
            counter_chat(string.format('Counter DEBUG: Mode %d detected!', mode))
            counter_chat(string.format('Counter DEBUG: Cleaned message: "%s"', clean_message))
            if player_name then
                counter_chat(string.format('Counter DEBUG: Tracking drops for: %s', player_name))
            end
        end
        
        -- Check if this is an obtain message
        if clean_message:lower():find("obtain") then
            -- Check for gil first
            local gil_amount = nil
            local player = nil
            
            -- Try different gil patterns
            player, gil_amount = clean_message:match("^(%w+) obtains? ([%d,]+) gil%.?$")
            if not player then
                gil_amount = clean_message:match("^You obtain ([%d,]+) gil%.?$")
                player = player_name
            end
            
            if gil_amount and player then
                -- Only count if it's our character's drops and auto-add gil is on
                if player_name and player == player_name and auto_add_gil then
                    -- Remove commas from gil amount
                    local clean_gil = gil_amount:gsub(",", "")
                    -- Convert to number without passing the count from gsub
                    gil_amount = tonumber(clean_gil)
                    if gil_amount then
                        item_counts["Gil"] = (item_counts["Gil"] or 0) + gil_amount
                        item_drop_times["Gil"] = os.time()
                        track_increment("Gil", gil_amount)
                        announce('Counter: Gained ' .. gil_amount .. ' gil! Total: ' .. item_counts["Gil"])
                        save_settings()
                        update_display()
                    end
                end
                return
            end
            
            -- Try to extract player name and item
            local item_match = nil
            player, item_match = clean_message:match("^(%w+) obtains? an? (.+)%.$")
            if not player then
                player, item_match = clean_message:match("^(%w+) obtains? (.+)%.$")
            end
            if not player then
                player, item_match = clean_message:match("^(%w+) obtains? an? (.+)$")
            end
            if not player then
                player, item_match = clean_message:match("^(%w+) obtains? (.+)$")
            end
            
            if player and item_match then
                -- Only count if it's our character's drops
                if player_name and player ~= player_name then
                    if debug_mode then
                        counter_chat(string.format('Counter DEBUG: Drop by %s ignored (not %s)', player, player_name))
                    end
                    return
                end
                
                -- Remove any trailing punctuation or whitespace
                item_match = item_match:gsub("[%.!%?]+$", ""):gsub("^%s+", ""):gsub("%s+$", "")
                
                -- Normalize the item name
                local normalized_item = normalize_item_name(item_match)
                
                if debug_mode then
                    counter_chat(string.format('Counter DEBUG: Found - Player: "%s", Item: "%s" -> "%s"', player, item_match, normalized_item))
                end
                
                build_name_mappings()
                
                -- Check if it's a usable item and auto-add is on
                if auto_add_usable and is_usable_item(normalized_item) and not usable_items[normalized_item] then
                    usable_items[normalized_item] = true
                    usable_drop_times[normalized_item] = os.time()
                    track_increment(normalized_item, 1)
                    announce('Counter: Auto-added "' .. get_display_name(normalized_item) .. '" to usable items.')
                    save_settings()
                    update_display()
                    return
                end
                
                -- Auto-add functionality for drops
                if auto_add_drop and not tracked_items[normalized_item] and not usable_items[normalized_item] and not ammo_items[normalized_item] then
                    -- Snapshot the session baseline BEFORE this item is
                    -- marked as tracked, so this one drop (not any
                    -- inventory the player already had) is what shows as
                    -- the session gain. Confirmed this matters: a report
                    -- showed an item auto-added mid-session starting its
                    -- session count at the player's full current
                    -- inventory total instead of just the new drop.
                    -- Deliberately computed as (current inventory - 1)
                    -- rather than reading the cache directly -- the
                    -- inventory cache's 1-second refresh could race with
                    -- this chat-triggered detection either way, so
                    -- explicitly accounting for this one drop is more
                    -- reliable than hoping the cache hasn't updated yet.
                    session_baselines.drop[normalized_item] = math.max(0, get_inventory_count(normalized_item) - 1)
                    -- Check if it's ammo - ammo dropped from enemies goes to item drops with auto-add
                    if is_ammo_item(normalized_item) then
                        tracked_items[normalized_item] = true
                        item_counts[normalized_item] = 0
                        announce('Counter: Auto-added ammo "' .. get_display_name(normalized_item) .. '" to item drops.')
                    else
                        tracked_items[normalized_item] = true
                        item_counts[normalized_item] = 0
                        announce('Counter: Auto-added "' .. get_display_name(normalized_item) .. '" to tracking list.')
                    end
                end
                
                -- 1.11.0: a party drop: its rise counts under Drops (or the
                -- equipped ammo), never Personal, even when it isn't on Drops.
                local by_bag = counter_from_message(normalized_item,
                    (ammo_items[normalized_item] and not tracked_items[normalized_item]) and 'ammo' or 'drop', 1)

                -- Check if we're tracking this item
                if tracked_items[normalized_item] then
                    if not by_bag then
                        item_counts[normalized_item] = (item_counts[normalized_item] or 0) + 1
                        item_drop_times[normalized_item] = os.time()  -- Record drop time for color
                        track_increment(normalized_item, 1)
                    end
                    announce('Counter: ' .. get_display_name(normalized_item) .. ' dropped! Total: ' .. (item_counts[normalized_item] or 0))
                    save_settings()
                    update_display()
                elseif usable_items[normalized_item] then
                    usable_drop_times[normalized_item] = os.time()
                    track_increment(normalized_item, 1)
                    announce('Counter: Usable item ' .. get_display_name(normalized_item) .. ' dropped!')
                    save_settings()
                    update_display()
                elseif ammo_items[normalized_item] then
                    if not by_bag then
                        ammo_drop_times[normalized_item] = os.time()
                        track_increment(normalized_item, 1)
                    end
                    announce('Counter: Ammo ' .. get_display_name(normalized_item) .. ' dropped!')
                    save_settings()
                    update_display()
                else
                    if debug_mode then
                        counter_chat('Counter DEBUG: Item "' .. normalized_item .. '" not in tracking list')
                        counter_chat('Counter DEBUG: Tracked items:')
                        for tracked, _ in pairs(tracked_items) do
                            counter_chat('  - "' .. tracked .. '"')
                        end
                    end
                end
            elseif debug_mode then
                counter_chat('Counter DEBUG: Failed to parse obtain message')
            end
        end
    end
end

-- Each zone change starts a new stay (run) for the per-run counts.
windower.register_event('zone change', function()
    session_baselines.visit = session_baselines.visit + 1
    -- the saved run counts belong to the run just left (see run_now)
    if next(session_baselines.run) or next(session_baselines.prun) then save_settings() end
end)

-- Timer to update display colors
windower.register_event('time change', function()
    -- Check if any items need color updates
    local needs_update = false
    local current_time = os.time()
    
    for item_name, drop_time in pairs(item_drop_times) do
        if current_time - drop_time > GREEN_DURATION then
            needs_update = true
            break
        end
    end
    
    for item_name, drop_time in pairs(personal_drop_times) do
        if current_time - drop_time > GREEN_DURATION then
            needs_update = true
            break
        end
    end
    
    for item_name, drop_time in pairs(usable_drop_times) do
        if current_time - drop_time > GREEN_DURATION then
            needs_update = true
            break
        end
    end
    
    for item_name, drop_time in pairs(ammo_drop_times) do
        if current_time - drop_time > GREEN_DURATION then
            needs_update = true
            break
        end
    end
    
    for item_name, drop_time in pairs(key_drop_times) do
        if current_time - drop_time > GREEN_DURATION then
            needs_update = true
            break
        end
    end
    
    for item_name, increment_data in pairs(recent_increments) do
        if current_time - increment_data.time > RED_DURATION then
            needs_update = true
            break
        end
    end
    
    -- Also update if inventory might have changed
    if current_time - last_inventory_check >= INVENTORY_CHECK_INTERVAL then
        needs_update = true
    end
    
    if needs_update then
        update_display()
    end
end)

-- Register for incoming text event
windower.register_event('incoming text', function(original, modified, original_mode, modified_mode)
    check_for_drops(original, original_mode)
end)

-- Register for login event to get player name
windower.register_event('login', function()
    -- Delay slightly to ensure player data is available
    windower.send_command('@wait 1; mogwatch get_player_name')
end)

-- Register for equipment change event to update ammo tracking
windower.register_event('status change', function()
    -- Check equipped ammo whenever status changes
    check_equipped_ammo()
    update_display()
end)

-- Also check ammo on job change
windower.register_event('job change', function()
    check_equipped_ammo()
    update_display()
end)

-- Command handler
local function handle_counter_command(...)
    local args = {...}
    local command = args[1]
    
    if command then
        command = command:lower()
        table.remove(args, 1)
        
        if command == 'get_player_name' then
            -- Internal command to get player name after login
            local had_name = player_name ~= nil
            get_player_name()
            if player_name then
                counter_chat('Counter: Now tracking drops for ' .. player_name)
                if not had_name then
                    -- We loaded before the character was known and used the
                    -- shared fallback file; now that we know who this is,
                    -- switch to (and possibly migrate into) their own file.
                    load_settings(true)
                end
                update_display()
            end
        elseif command == 'auto' then
            local category = args[1]
            local setting = args[2]
            
            if category then
                category = category:lower()
                
                if category == 'drop' then
                    if setting then
                        setting = setting:lower()
                        if setting == 'on' then
                            auto_add_drop = true
                            counter_chat('Counter: Auto-add for drops is now \\cs(0,255,0)ON\\cr.')
                        elseif setting == 'off' then
                            auto_add_drop = false
                            counter_chat('Counter: Auto-add for drops is now \\cs(255,0,0)OFF\\cr.')
                        else
                            counter_chat('Counter: Use "//counter auto drop on" or "//counter auto drop off".')
                        end
                        save_settings()
                        update_display()
                    else
                        local color = auto_add_drop and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        counter_chat('Counter: Auto-add for drops is currently ' .. color .. (auto_add_drop and 'ON' or 'OFF') .. '\\cr')
                    end
                    
                elseif category == 'usable' then
                    if setting then
                        setting = setting:lower()
                        if setting == 'on' then
                            auto_add_usable = false
                            counter_chat('Counter: Auto-add for usable items is now \\cs(0,255,0)ON\\cr.')
                        elseif setting == 'off' then
                            auto_add_usable = false
                            counter_chat('Counter: Auto-add for usable items is now \\cs(255,0,0)OFF\\cr.')
                        else
                            counter_chat('Counter: Use "//counter auto usable on" or "//counter auto usable off".')
                        end
                        save_settings()
                        update_display()
                    else
                        local color = auto_add_usable and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        counter_chat('Counter: Auto-add for usable items is currently ' .. color .. (auto_add_usable and 'ON' or 'OFF') .. '\\cr')
                    end
                    
                elseif category == 'gil' then
                    if setting then
                        setting = setting:lower()
                        if setting == 'on' then
                            auto_add_gil = true
                            counter_chat('Counter: Auto-add for gil is now \\cs(0,255,0)ON\\cr.')
                        elseif setting == 'off' then
                            auto_add_gil = false
                            counter_chat('Counter: Auto-add for gil is now \\cs(255,0,0)OFF\\cr.')
                        else
                            counter_chat('Counter: Use "//counter auto gil on" or "//counter auto gil off".')
                        end
                        save_settings()
                        update_display()
                    else
                        local color = auto_add_gil and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        counter_chat('Counter: Auto-add for gil is currently ' .. color .. (auto_add_gil and 'ON' or 'OFF') .. '\\cr')
                    end
                    
                elseif category == 'personal' or category == 'obtain' then  -- Support both for backward compatibility
                    if setting then
                        setting = setting:lower()
                        if setting == 'on' then
                            auto_add_personal = true
                            counter_chat('Counter: Auto-add for personal drops is now \\cs(0,255,0)ON\\cr.')
                        elseif setting == 'off' then
                            auto_add_personal = false
                            counter_chat('Counter: Auto-add for personal drops is now \\cs(255,0,0)OFF\\cr.')
                        else
                            counter_chat('Counter: Use "//counter auto personal on" or "//counter auto personal off".')
                        end
                        save_settings()
                        update_display()
                    else
                        local color = auto_add_personal and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        counter_chat('Counter: Auto-add for personal drops is currently ' .. color .. (auto_add_personal and 'ON' or 'OFF') .. '\\cr')
                    end
                    
                elseif category == 'all' then
                    if setting then
                        setting = setting:lower()
                        if setting == 'on' then
                            auto_add_drop = true
                            auto_add_gil = true
                            auto_add_personal = true
                            auto_add_usable = false
                            counter_chat('Counter: Auto-add for all categories is now \\cs(0,255,0)ON\\cr.')
                        elseif setting == 'off' then
                            auto_add_drop = false
                            auto_add_gil = false
                            auto_add_personal = false
                            auto_add_usable = false
                            counter_chat('Counter: Auto-add for all categories is now \\cs(255,0,0)OFF\\cr.')
                        else
                            counter_chat('Counter: Use "//counter auto all on" or "//counter auto all off".')
                        end
                        save_settings()
                        update_display()
                    else
                        counter_chat('Counter: Auto-add status:')
                        local drop_color = auto_add_drop and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        local usable_color = auto_add_usable and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        local personal_color = auto_add_personal and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        local gil_color = auto_add_gil and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                        counter_chat('  Drops: ' .. drop_color .. (auto_add_drop and 'ON' or 'OFF') .. '\\cr')
                        counter_chat('  Usable: ' .. usable_color .. (auto_add_usable and 'ON' or 'OFF') .. '\\cr')
                        counter_chat('  Personal: ' .. personal_color .. (auto_add_personal and 'ON' or 'OFF') .. '\\cr')
                        counter_chat('  Gil: ' .. gil_color .. (auto_add_gil and 'ON' or 'OFF') .. '\\cr')
                    end
                    
                else
                    counter_chat('Counter: Valid auto categories: drop, usable, gil, personal, all')
                    counter_chat('Counter: Example: "//counter auto drop on" or "//counter auto all off"')
                end
            else
                counter_chat('Counter: Auto-add status:')
                local drop_color = auto_add_drop and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                local usable_color = auto_add_usable and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                local personal_color = auto_add_personal and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                local gil_color = auto_add_gil and '\\cs(0,255,0)' or '\\cs(255,0,0)'
                counter_chat('  Drops: ' .. drop_color .. (auto_add_drop and 'ON' or 'OFF') .. '\\cr')
                counter_chat('  Usable: ' .. usable_color .. (auto_add_usable and 'ON' or 'OFF') .. '\\cr')
                counter_chat('  Personal: ' .. personal_color .. (auto_add_personal and 'ON' or 'OFF') .. '\\cr')
                counter_chat('  Gil: ' .. gil_color .. (auto_add_gil and 'ON' or 'OFF') .. '\\cr')
                counter_chat('Counter: Use "//counter auto <category> on/off" where category is: drop, usable, gil, personal, or all')
            end
        elseif command == 'ammo' then
            -- For ammo, just show what's currently equipped
            counter_chat('Counter: Equipped Ammo:')
            if next(ammo_items) then
                for item_name, _ in pairs(ammo_items) do
                    local inv_count = get_inventory_count(item_name)
                    counter_chat(string.format('  %s (Inventory: %d)', item_name, inv_count))
                end
            else
                counter_chat('  No ammo currently equipped.')
            end
            counter_chat('Counter: Ammo is automatically tracked when equipped.')
        elseif command == 'gil' then
            local subcmd = args[1]
            if subcmd then
                subcmd = subcmd:lower()
                if subcmd == 'reset' then
                    item_counts["Gil"] = 0
                    item_drop_times["Gil"] = nil
                    recent_increments["Gil"] = nil
                    counter_chat('Counter: Gil reset to 0.')
                    save_settings()
                    update_display()
                elseif subcmd == 'clear' then
                    item_counts["Gil"] = 0
                    item_drop_times["Gil"] = nil
                    recent_increments["Gil"] = nil
                    counter_chat('Counter: Gil cleared.')
                    save_settings()
                    update_display()
                else
                    counter_chat('Counter: Unknown gil command. Use "reset" or "clear".')
                end
            else
                local gil = item_counts["Gil"] or 0
                counter_chat('Counter: Gil obtained: ' .. gil)
            end
        elseif command == 'use' then
            local subcmd = args[1]
            if subcmd then
                subcmd = subcmd:lower()
                if subcmd == 'clear' then
                    -- Clear increments for the items being removed BEFORE
                    -- wiping usable_items, otherwise this check is always
                    -- false and recent_increments never gets cleaned up.
                    for item, _ in pairs(usable_items) do
                        recent_increments[item] = nil
                    end
                    usable_items = {}
                    usable_drop_times = {}
                    counter_chat('Counter: Usable items list cleared.')
                    save_settings()
                    update_display()
                elseif subcmd == 'list' then
                    counter_chat('Counter: Usable Items:')
                    local sorted = {}
                    for item_name, _ in pairs(usable_items) do
                        table.insert(sorted, item_name)
                    end
                    sorted = sort_items_alphabetically(sorted)
                    if #sorted > 0 then
                        for i, item_name in ipairs(sorted) do
                            local inv_count = get_inventory_count(item_name)
                            counter_chat(string.format('  %d. %s (Inventory: %d)', i, item_name, inv_count))
                        end
                    else
                        counter_chat('  No usable items tracked.')
                    end
                else
                    counter_chat('Counter: Unknown use command. Use "clear" or "list".')
                end
            else
                -- Show usable list
                counter_chat('Counter: Usable Items:')
                local sorted = {}
                for item_name, _ in pairs(usable_items) do
                    table.insert(sorted, item_name)
                end
                sorted = sort_items_alphabetically(sorted)
                if #sorted > 0 then
                    for i, item_name in ipairs(sorted) do
                        local inv_count = get_inventory_count(item_name)
                        counter_chat(string.format('  %d. %s (Inventory: %d)', i, item_name, inv_count))
                    end
                else
                    counter_chat('  No usable items tracked.')
                end
            end
        elseif command == 'key' then
            local subcmd = args[1]
            if subcmd then
                subcmd = subcmd:lower()
                if subcmd == 'clear' then
                    key_items = {}
                    key_drop_times = {}
                    counter_chat('Counter: Key items list cleared.')
                    save_settings()
                    update_display()
                elseif subcmd == 'list' then
                    counter_chat('Counter: Key Items:')
                    local sorted = {}
                    for item_name, _ in pairs(key_items) do
                        table.insert(sorted, item_name)
                    end
                    sorted = sort_items_alphabetically(sorted)
                    if #sorted > 0 then
                        for i, item_name in ipairs(sorted) do
                            local display_name = item_name:gsub("^Key Item:%s*", "")
                            counter_chat(string.format('  %d. %s', i, display_name))
                        end
                    else
                        counter_chat('  No key items tracked.')
                    end
                else
                    counter_chat('Counter: Unknown key command. Use "clear" or "list".')
                end
            else
                -- Show key list
                counter_chat('Counter: Key Items:')
                local sorted = {}
                for item_name, _ in pairs(key_items) do
                    table.insert(sorted, item_name)
                end
                sorted = sort_items_alphabetically(sorted)
                if #sorted > 0 then
                    for i, item_name in ipairs(sorted) do
                        local display_name = item_name:gsub("^Key Item:%s*", "")
                        counter_chat(string.format('  %d. %s', i, display_name))
                    end
                else
                    counter_chat('  No key items tracked.')
                end
            end
        elseif command == 'drop' then
            local subcmd = args[1]
            if subcmd then
                subcmd = subcmd:lower()
                if subcmd == 'reset' then
                    for item in pairs(tracked_items) do
                        item_counts[item] = 0
                        item_drop_times[item] = nil
                        recent_increments[item] = nil
                    end
                    counter_chat('Counter: All dropped item counts reset to 0.')
                    save_settings()
                    update_display()
                elseif subcmd == 'clear' then
                    -- First clear the counts and timers
                    for item in pairs(tracked_items) do
                        item_counts[item] = nil
                        item_drop_times[item] = nil
                        recent_increments[item] = nil
                    end
                    -- Then clear the tracked items
                    tracked_items = {}
                    counter_chat('Counter: Dropped items list cleared.')
                    save_settings()
                    update_display()
                elseif subcmd == 'list' then
                    counter_chat('Counter: Item Drops:')
                    local sorted = {}
                    for item_name, _ in pairs(tracked_items) do
                        table.insert(sorted, item_name)
                    end
                    sorted = sort_items_alphabetically(sorted)
                    if #sorted > 0 then
                        for i, item_name in ipairs(sorted) do
                            local count = item_counts[item_name] or 0
                            local inv_count = get_inventory_count(item_name)
                            counter_chat(string.format('  %d. %s: %d (Inventory: %d)', i, item_name, count, inv_count))
                        end
                    else
                        counter_chat('  No items tracked.')
                    end
                else
                    counter_chat('Counter: Unknown drop command. Use "reset", "clear", or "list".')
                end
            else
                -- Show drop list
                counter_chat('Counter: Item Drops:')
                local sorted = {}
                for item_name, _ in pairs(tracked_items) do
                    table.insert(sorted, item_name)
                end
                sorted = sort_items_alphabetically(sorted)
                if #sorted > 0 then
                    for i, item_name in ipairs(sorted) do
                        local count = item_counts[item_name] or 0
                        local inv_count = get_inventory_count(item_name)
                        counter_chat(string.format('  %d. %s: %d (Inventory: %d)', i, item_name, count, inv_count))
                    end
                else
                    counter_chat('  No items tracked.')
                end
            end
        elseif command == 'personal' or command == 'obtain' then  -- Support both commands
            local subcmd = args[1]
            if subcmd then
                subcmd = subcmd:lower()
                if subcmd == 'reset' then
                    for item in pairs(personal_items) do
                        personal_counts[item] = 0
                        personal_drop_times[item] = nil
                        recent_increments[item] = nil
                    end
                    counter_chat('Counter: All personal drop counts reset to 0.')
                    save_settings()
                    update_display()
                elseif subcmd == 'clear' then
                    -- Clear increments for the items being removed BEFORE
                    -- wiping personal_items, otherwise this check is always
                    -- false and recent_increments never gets cleaned up.
                    for item, _ in pairs(personal_items) do
                        recent_increments[item] = nil
                    end
                    personal_items = {}
                    personal_counts = {}
                    personal_drop_times = {}
                    counter_chat('Counter: Personal drops list cleared.')
                    save_settings()
                    update_display()
                elseif subcmd == 'list' then
                    counter_chat('Counter: Personal Drops:')
                    local sorted = {}
                    for item_name, _ in pairs(personal_items) do
                        table.insert(sorted, item_name)
                    end
                    sorted = sort_items_alphabetically(sorted)
                    if #sorted > 0 then
                        for i, item_name in ipairs(sorted) do
                            local count = personal_counts[item_name] or 0
                            local inv_count = get_inventory_count(item_name)
                            counter_chat(string.format('  %d. %s: %d (Inventory: %d)', i, item_name, count, inv_count))
                        end
                    else
                        counter_chat('  No personal drops.')
                    end
                else
                    counter_chat('Counter: Unknown personal command. Use "reset", "clear", or "list".')
                end
            else
                -- Show personal list
                counter_chat('Counter: Personal Drops:')
                local sorted = {}
                for item_name, _ in pairs(personal_items) do
                    table.insert(sorted, item_name)
                end
                sorted = sort_items_alphabetically(sorted)
                if #sorted > 0 then
                    for i, item_name in ipairs(sorted) do
                        local count = personal_counts[item_name] or 0
                        local inv_count = get_inventory_count(item_name)
                        counter_chat(string.format('  %d. %s: %d (Inventory: %d)', i, item_name, count, inv_count))
                    end
                else
                    counter_chat('  No personal drops.')
                end
            end
        elseif command == 'add' then
            local full_arg = table.concat(args, ' ')
            if full_arg:find(',') then
                -- Batch add: "//counter add ItemA, ItemB, ItemC"
                for item_name in full_arg:gmatch('([^,]+)') do
                    item_name = item_name:gsub('^%s+', ''):gsub('%s+$', '')
                    if item_name ~= '' then
                        add_item(item_name)
                    end
                end
            else
                add_item(full_arg)
            end
        elseif command == 'remove' then
            local item_name = table.concat(args, ' ')
            remove_item(item_name)
        elseif command == 'list' then
            list_items()
        elseif command == 'clear' then
            -- Clear everything
            tracked_items = {}
            item_counts = {["Gil"] = 0}
            item_drop_times = {}
            personal_items = {}
            personal_counts = {}
            personal_drop_times = {}
            usable_items = {}
            usable_drop_times = {}
            -- Don't clear ammo_items as they're auto-detected from equipment
            key_items = {}
            key_drop_times = {}
            recent_increments = {}
            counter_chat('Counter: All lists cleared.')
            save_settings()
            update_display()
        elseif command == 'reset' then
            -- Handle both old (reset all) and new (reset specific) functionality
            local item_name = table.concat(args, ' ')
            if item_name == '' then
                -- No item specified, reset all (the run counts too: see reset_item)
                session_baselines.run, session_baselines.prun = {}, {}
                counter_status_changed()
                item_counts["Gil"] = 0
                item_drop_times["Gil"] = nil
                recent_increments["Gil"] = nil
                for item in pairs(tracked_items) do
                    item_counts[item] = 0
                    item_drop_times[item] = nil
                    recent_increments[item] = nil
                end
                for item in pairs(personal_items) do
                    personal_counts[item] = 0
                    personal_drop_times[item] = nil
                    recent_increments[item] = nil
                end
                counter_chat('Counter: All counters reset to 0.')
            else
                -- Reset specific item
                reset_item(item_name)
            end
            save_settings()
            update_display()
        elseif command == 'resetitem' then
            -- Alternative command specifically for resetting single items
            local item_name = table.concat(args, ' ')
            reset_item(item_name)
        elseif command == 'addset' then
            local set_name = table.concat(args, ' ')
            save_set(set_name)
        elseif command == 'set' then
            local set_name = table.concat(args, ' ')
            load_set(set_name)
        elseif command == 'listsets' then
            list_sets()
        elseif command == 'exportsets' then
            if counter_share then counter_share.export(args[1]) end
        elseif command == 'importsets' then
            if counter_share then counter_share.import() end
        elseif command == 'deleteset' then
            local set_name = table.concat(args, ' ')
            delete_set(set_name)
        elseif command == 'focus' then
            local item_name = table.concat(args, ' ')
            if item_name == '' then
                if focus_item_name then
                    counter_chat('Counter: Currently focused on "' .. focus_item_name .. '". Use "//counter unfocus" to clear it.')
                else
                    counter_chat('Counter: No item is currently focused. Usage: //counter focus <item name>')
                end
            else
                build_name_mappings()
                item_name = normalize_item_name(item_name)
                local full_name = get_full_name(item_name)
                local category = nil
                if tracked_items[full_name] then category = 'drop'
                elseif personal_items[full_name] then category = 'personal'
                elseif usable_items[full_name] then category = 'usable'
                elseif key_items[full_name] then category = 'key'
                end
                if category then
                    focus_item_name = full_name
                    focus_item_category = category
                    counter_chat('Counter: "' .. full_name .. '" is now focused.')
                    save_settings()
                    update_display()
                else
                    counter_chat('Counter: "' .. full_name .. '" is not being tracked, so it can\'t be focused.')
                end
            end
        elseif command == 'unfocus' then
            focus_item_name = nil
            focus_item_category = nil
            counter_chat('Counter: Focus cleared.')
            save_settings()
            update_display()
        elseif command == 'export' then
            local lines_out = {}
            table.insert(lines_out, 'Counter export for ' .. (player_name or 'unknown') .. ' - ' .. os.date('%Y-%m-%d %H:%M:%S'))
            table.insert(lines_out, string.rep('=', 50))
            table.insert(lines_out, '')
            table.insert(lines_out, 'Gil (lifetime): ' .. (item_counts["Gil"] or 0))
            table.insert(lines_out, '')

            local function dump_section(title, items, counts)
                local names = {}
                for item_name, _ in pairs(items) do
                    table.insert(names, item_name)
                end
                if #names == 0 then return end
                table.insert(lines_out, title .. ':')
                names = sort_items_alphabetically(names)
                for _, item_name in ipairs(names) do
                    local count = counts and (counts[item_name] or 0) or nil
                    local line = '  ' .. item_name
                    if count then
                        line = line .. ': ' .. count
                    end
                    table.insert(lines_out, line)
                end
                table.insert(lines_out, '')
            end

            dump_section('Item Drops', tracked_items, item_counts)
            dump_section('Personal Drops', personal_items, personal_counts)
            dump_section('Usable Items', usable_items, nil)
            dump_section('Key Items', key_items, nil)

            local export_file = files.new('data/export-' .. (player_name or 'shared') .. '.txt')
            export_file:write(table.concat(lines_out, '\n'))
            counter_chat('Counter: Exported to Windower/addons/mogwatch/data/export-' .. (player_name or 'shared') .. '.txt')
        elseif command == 'debug' then
            debug_mode = not debug_mode
            debug_all = false
            counter_chat('Counter: Debug mode ' .. (debug_mode and 'ON' or 'OFF'))
        elseif command == 'debugall' then
            debug_all = not debug_all
            debug_mode = false
            counter_chat('Counter: Debug ALL mode ' .. (debug_all and 'ON - showing all messages' or 'OFF'))
        elseif command == 'testpersonal' or command == 'testobtain' then  -- Support both
            -- Test command to manually add a personal drop
            local item_name = table.concat(args, ' ')
            if item_name ~= '' then
                item_name = normalize_item_name(item_name)
                personal_items[item_name] = true
                personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                personal_drop_times[item_name] = os.time()
                track_increment(item_name, 1, true)
                counter_chat('Counter: TEST - Added personal drop ' .. item_name .. '. Total: ' .. (personal_counts[item_name] or 0))
                save_settings()
                update_display()
            end
        elseif command == 'testgil' then
            -- Test command to manually add gil
            local amount = tonumber(args[1])
            if amount then
                item_counts["Gil"] = (item_counts["Gil"] or 0) + amount
                item_drop_times["Gil"] = os.time()
                track_increment("Gil", amount)
                counter_chat('Counter: TEST - Added ' .. amount .. ' gil. Total: ' .. item_counts["Gil"])
                save_settings()
                update_display()
            else
                counter_chat('Counter: TEST - Please specify an amount: //cnt testgil 100')
            end
        elseif command == 'test' then
            -- Test increment for debugging
            local item_name = table.concat(args, ' ')
            if item_name ~= '' then
                -- Build mappings if needed
                build_name_mappings()
                
                item_name = normalize_item_name(item_name)
                
                -- Convert to full name if it's a short name
                local full_name = get_full_name(item_name)
                
                if tracked_items[full_name] then
                    item_counts[full_name] = (item_counts[full_name] or 0) + 1
                    item_drop_times[full_name] = os.time()  -- Mark as recently dropped for color
                    track_increment(full_name, 1)
                    counter_chat('Counter: TEST - Incremented ' .. full_name .. ' to ' .. item_counts[full_name])
                    save_settings()
                    update_display()
                else
                    counter_chat('Counter: TEST - Item "' .. full_name .. '" not tracked')
                end
            end
        elseif command == 'show' or command == 'hide' then
            counter_chat('Counter: no longer has its own on-screen display -- open the Counter tab '
                .. 'in the MogWatch viewer instead.')
        elseif command == 'help' then
            counter_chat('=== Counter Commands ===')
            counter_chat('  //counter add <item name> - Add item to tracking (auto-categorized)')
            counter_chat('  //counter add ItemA, ItemB, ItemC - Add multiple items at once')
            counter_chat('  //counter remove <item name> - Remove item from tracking')
            counter_chat('  //counter list - List all tracked items in chat')
            counter_chat('  //counter clear - Clear all lists')
            counter_chat('  //counter reset - Reset all counters to 0')
            counter_chat('  //counter reset <item name> - Reset specific item counter to 0')
            counter_chat('  //counter resetitem <item name> - Reset specific item counter to 0')
            counter_chat('  //counter auto - Show auto-add status for all categories')
            counter_chat('  //counter auto drop on/off - Toggle auto-add for drops')
            counter_chat('  //counter auto usable on/off - Toggle auto-add for usable items')
            counter_chat('  //counter auto gil on/off - Toggle auto-add for gil')
            counter_chat('  //counter auto personal on/off - Toggle auto-add for personal drops')
            counter_chat('  //counter auto all on/off - Toggle auto-add for all categories')
            counter_chat('  //counter gil - Show gil total')
            counter_chat('  //counter gil reset/clear - Reset/clear gil')
            counter_chat('  //counter use - Show usable items')
            counter_chat('  //counter use clear/list - Manage usable items')
            counter_chat('  //counter ammo - Show equipped ammo')
            counter_chat('  //counter drop - Show dropped items')
            counter_chat('  //counter drop reset/clear/list - Manage dropped items')
            counter_chat('  //counter personal - Show personal drops')
            counter_chat('  //counter personal reset/clear/list - Manage personal drops')
            counter_chat('  //counter key - Show key items')
            counter_chat('  //counter key clear/list - Manage key items')
            counter_chat('  //counter addset <name> - Save current drops/personal/usable as a set')
            counter_chat('  //counter set <name> - Load a set (replaces drops, merges personal/usable)')
            counter_chat('  //counter listsets - List all saved sets')
            counter_chat('  //counter deleteset <name> - Delete a saved set')
            counter_chat('  //counter focus <item name> - Pin an item at the top of the display')
            counter_chat('  //counter unfocus - Clear the focused item')
            counter_chat('  //counter export - Write a summary to a text file in the addon\'s data folder')
            counter_chat('  //counter debug - Toggle debug mode for obtain messages')
            counter_chat('  //counter debugall - Show ALL chat messages (warning: spammy!)')
            counter_chat('  //counter test <item name> - Manually increment counter')
            counter_chat('  //counter testpersonal <item name> - Test personal drop')
            counter_chat('  //counter testgil <amount> - Test gil addition')
            counter_chat('  //counter show - Show the display window')
            counter_chat('  //counter hide - Hide the display window')
            counter_chat('  //counter help - Show this help message')
            counter_chat('  Note: You can also use //cnt instead of //counter')
            counter_chat('  Note: Usable items appear in magenta, ammo in yellow, key items in blue')
            counter_chat('  Note: Items are sorted alphabetically within each category')
            counter_chat('  Note: Ammo is automatically tracked when equipped')
            counter_chat('  Note: Steal and Mug actions are automatically tracked')
            counter_chat('  Note: Click any toggle row to flip it, or click an item for a menu of actions')
            counter_chat('  Note: Right-click an item to remove it instantly, skipping the menu')
        else
            counter_chat('Counter: Unknown command "' .. command .. '". Use //counter help for commands.')
        end
    else
        counter_chat('Counter: Use //counter help for commands.')
    end
end

windower.register_event('addon command', function(...)
    local args = {...}
    local sub = args[1] and args[1]:lower() or nil

    if sub == 'port' then
        local new_port = tonumber(args[2])
        if new_port and new_port >= 1 and new_port <= 65535 and new_port == math.floor(new_port) then
            apply_bridge_target(nil, new_port)
            print(('MogWatch addon: bridge port set to %d.'):format(port))
        else
            print('MogWatch addon: invalid port. Usage: //mogwatch port <1-65535>')
        end
        return
    end

    if sub == 'host' then
        local new_host = args[2]
        if type(new_host) == 'string' and #new_host > 0 then
            apply_bridge_target(new_host, nil)
            print(('MogWatch addon: bridge host set to %s.'):format(host))
        else
            print('MogWatch addon: invalid host. Usage: //mogwatch host <address>')
        end
        return
    end

    if sub == 'pair' then
        local code = table.concat(args, '', 2)
        local ok, err = bridge.set_pairing_code(code)
        if ok then
            bridge.last_reject_reason = nil
            save_bridge_settings()
            close_connection()
            was_connected = false
            print('MogWatch addon: pairing code accepted.')
        else
            print(('MogWatch addon: %s. Usage: //mogwatch pair <code from the app>'):format(err))
        end
        return
    end

    if sub == 'unpair' then
        bridge.set_pairing_code(nil)
        save_bridge_settings()
        close_connection()
        was_connected = false
        print('MogWatch addon: pairing cleared.')
        return
    end

    if sub == 'chatdebug' then
        chat_debug_enabled = not chat_debug_enabled
        print(('MogWatch addon: chat debug %s. %s'):format(
            chat_debug_enabled and 'ON' or 'OFF',
            chat_debug_enabled and 'Trigger the problem message (e.g. let a '
                .. 'buff wear off, or synthesize an item) and check the '
                .. 'console for a hex dump.' or ''))
        return
    end

    if sub == 'buffdebug' then
        buff_debug_enabled = not buff_debug_enabled
        print(('MogWatch addon: buff timer debug %s.'):format(
            buff_debug_enabled and 'ON' or 'OFF'))
        return
    end

    if sub == 'chatmode' then
        local mode_num = tonumber(args[2])
        local action = args[3] and args[3]:lower()
        if not mode_num or (action ~= 'on' and action ~= 'off') then
            print('MogWatch addon: usage: //mogwatch chatmode <number> on|off')
            print('  The chat relay only shows modes explicitly turned "on" '
                .. 'here -- everything else stays muted, labeled or not. '
                .. 'Use //mogwatch chatname to give a mode a readable label.')
            local shown = {}
            for m, v in pairs(settings.chat_channel_modes or {}) do
                if v then
                    table.insert(shown, m)
                end
            end
            table.sort(shown)
            print('MogWatch addon: currently shown modes: '
                .. (#shown > 0 and table.concat(shown, ', ') or '(none)'))
            return
        end
        settings.chat_channel_modes = settings.chat_channel_modes or {}
        if action == 'on' then
            settings.chat_channel_modes[mode_num] = true
            print(('MogWatch addon: mode %d will show in chat relay.'):format(mode_num))
        else
            settings.chat_channel_modes[mode_num] = nil
            print(('MogWatch addon: mode %d hidden from chat relay.'):format(mode_num))
        end
        if config then
            pcall(function() settings:save() end)
        end
        return
    end

    if sub == 'chatname' then
        local mode_num = tonumber(args[2])
        if not mode_num then
            print('MogWatch addon: usage: //mogwatch chatname <number> <label>')
            print('  //mogwatch chatname <number> clear   -- remove a label')
            print('  Example: //mogwatch chatname 211 Linkshell')
            settings.chat_mode_names = settings.chat_mode_names or {}
            local any = false
            for m, label in pairs(settings.chat_mode_names) do
                print(('  mode %d -> %s'):format(m, label))
                any = true
            end
            if not any then
                print('  (no labels set yet)')
            end
            return
        end
        settings.chat_mode_names = settings.chat_mode_names or {}
        local label = table.concat(args, ' ', 3)
        if label == '' or label:lower() == 'clear' then
            settings.chat_mode_names[mode_num] = nil
            print(('MogWatch addon: cleared label for mode %d.'):format(mode_num))
        else
            settings.chat_mode_names[mode_num] = label
            print(('MogWatch addon: mode %d will now show as "%s".'):format(mode_num, label))
        end
        if config then
            pcall(function() settings:save() end)
        end
        return
    end

    if sub == 'commands' then
        game_commands.command(args[2], args[3])
        return
    end

    if sub == 'commandtest' then
        print('MogWatch addon: forcing a fresh command-channel connection attempt...')
        if client then
            print('MogWatch addon: command channel already connected.')
            return
        end
        last_command_connect_attempt = 0
        last_connect_diag = nil
        local connected = connect_client()
        if connected then
            print('MogWatch addon: command channel connected successfully.')
        else
            print('MogWatch addon: command channel still not connected -- see the '
                .. '"command channel:" diagnostic line above (or check the viewer '
                .. 'is actually running and its status bar shows no error).')
        end
        return
    end

    if sub == 'commanddebug' then
        command_debug_enabled = not command_debug_enabled
        print(('MogWatch addon: command channel debug %s.'):format(
            command_debug_enabled and 'ON' or 'OFF'))
        return
    end

    if sub == 'npcdebug' then
        npc_debug_enabled = not npc_debug_enabled
        print(('MogWatch addon: map dots debug %s (how many dots and how long each list took).'):format(
            npc_debug_enabled and 'ON' or 'OFF'))
        return
    end

    if sub == 'buffinfo' then
        local buff_id = tonumber(args[2])
        if not buff_id then
            print('MogWatch addon: usage: //mogwatch buffinfo <id>  (e.g. //mogwatch buffinfo 2 for Poison)')
            return
        end
        if not res then
            print('MogWatch addon: resources library not available.')
            return
        end
        local buff = res.buffs[buff_id]
        if not buff then
            print(('MogWatch addon: no res.buffs entry for id %d.'):format(buff_id))
            return
        end
        -- pairs() doesn't work here -- Windower's resource tables are
        -- metatable-backed (confirmed: an earlier attempt at dumping via
        -- pairs() produced zero output despite the table being non-nil),
        -- so this checks specific candidate field names directly instead,
        -- which works correctly through a metatable's __index.
        print(('MogWatch BUFFINFO: res.buffs[%d] (%s) -- candidate fields:')
            :format(buff_id, tostring(buff.name or buff.english or '?')))
        local candidates = {
            'name', 'english', 'enl', 'ens', 'type', 'negative', 'harmful',
            'debuff', 'category', 'flag', 'flags', 'kind', 'group',
            'beneficial', 'positive', 'sub_type', 'status_type',
        }
        for _, field in ipairs(candidates) do
            local ok, value = pcall(function() return buff[field] end)
            if ok and value ~= nil then
                print(('  %s = %s (%s)'):format(field, tostring(value), type(value)))
            end
        end
        return
    end

    if sub == nil then
        local state
        if bridge.secure_required(host) then
            state = bridge.is_authenticated() and 'paired and encrypted'
                or (bridge.secret and 'waiting to pair' or 'NOT PAIRED')
        else
            state = 'same device, unencrypted'
        end
        print(('MogWatch addon: bridge target is %s:%d (%s).'):format(host, port, state))
        print('MogWatch addon: usage: //mogwatch host <address> | port <number> | pair <code> | unpair')
        return
    end

    -- Not one of MogWatch's own subcommands -- try Counter's command set
    -- instead (this is what makes //counter and //cnt work: since this is
    -- now one merged addon, ALL registered prefixes route here with the
    -- same argument structure, so whichever set actually recognizes the
    -- first word handles it). Counter's own handler has its own complete
    -- "unknown command" fallback if neither set matches.
    handle_counter_command(...)
end)

-- Counter's original top-level load-time statements (get player name,
-- load saved settings, report what was restored, check equipped ammo),
-- unchanged from the original addon.

-- Try to get player name on load (before loading settings, so we pick the
-- right per-character file immediately if the character is already known)
get_player_name()
if player_name then
    counter_chat('Counter: Tracking drops for ' .. player_name)
end

-- Load settings on startup
if load_settings() then
    local count = 0
    for _ in pairs(tracked_items) do
        count = count + 1
    end
    if count > 0 then
        counter_chat('Counter: Loaded ' .. count .. ' tracked items from previous session.')
    end
    
    local usable_count = 0
    for _ in pairs(usable_items) do
        usable_count = usable_count + 1
    end
    if usable_count > 0 then
        counter_chat('Counter: Loaded ' .. usable_count .. ' usable items from previous session.')
    end
    
    local personal_count = 0
    for _ in pairs(personal_items) do
        personal_count = personal_count + 1
    end
    if personal_count > 0 then
        counter_chat('Counter: Loaded ' .. personal_count .. ' personal drops from previous session.')
    end
    
    local key_count = 0
    for _ in pairs(key_items) do
        key_count = key_count + 1
    end
    if key_count > 0 then
        counter_chat('Counter: Loaded ' .. key_count .. ' key items from previous session.')
    end
    
    local gil = item_counts["Gil"] or 0
    if gil > 0 then
        counter_chat('Counter: Loaded gil total: ' .. gil)
    end
    
    -- Show auto-add status with colors
    counter_chat('Counter: Auto-add status:')
    local drop_color = auto_add_drop and '\\cs(0,255,0)' or '\\cs(255,0,0)'
    local usable_color = auto_add_usable and '\\cs(0,255,0)' or '\\cs(255,0,0)'
    local personal_color = auto_add_personal and '\\cs(0,255,0)' or '\\cs(255,0,0)'
    local gil_color = auto_add_gil and '\\cs(0,255,0)' or '\\cs(255,0,0)'
    counter_chat('  Drops: ' .. drop_color .. (auto_add_drop and 'ON' or 'OFF') .. '\\cr')
    counter_chat('  Usable: ' .. usable_color .. (auto_add_usable and 'ON' or 'OFF') .. '\\cr')
    counter_chat('  Personal: ' .. personal_color .. (auto_add_personal and 'ON' or 'OFF') .. '\\cr')
    counter_chat('  Gil: ' .. gil_color .. (auto_add_gil and 'ON' or 'OFF') .. '\\cr')
end

-- Session baselines for every item that existed BEFORE this session
-- started (i.e. loaded from the settings file above) need to be snapshot
-- right here, once, before any new-this-session change can occur. Without
-- this, an item's baseline would only ever get established the first time
-- build_counter_status() happens to look at it -- but a genuinely NEW
-- item only ever appears in tracked_items at the same moment its count
-- becomes 1, so that lazy approach could never tell "existed already"
-- apart from "just got its first drop", making the first drop of any new
-- item invisible to the session counter (confirmed: this is exactly what
-- was observed -- brand new items showed session count 0 instead of 1).
-- Snapshots live inventory counts specifically (not the item_counts/
-- personal_counts event tallies) -- confirmed against the real original
-- source that the bracketed "total" was always meant to be live
-- inventory, not a cumulative drop-detection tally.
for item_name in pairs(tracked_items) do
    session_baselines.drop[item_name] = get_inventory_count(item_name)
end
for item_name in pairs(personal_items) do
    session_baselines.personal[item_name] = get_inventory_count(item_name)
end

-- Check for equipped ammo on load
check_equipped_ammo()

-- Initialize display
update_display()

counter_chat('Counter v1.1.1 loaded successfully! Use //counter help for commands.')
end }
