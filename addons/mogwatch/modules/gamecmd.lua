-- MogWatch addon: Game commands from the MogWatch app (PC and phone).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- What this does, and what it never does
--
-- The app can ask for a small, fixed set of things: send a chat line (say,
-- party, linkshell, tell), equip a piece of gear, use an item, answer a party
-- invite, or set a lockstyle. Each request becomes the normal slash command
-- a player would type (/p, /equip, /item, /join, /lockstyleset...), run once.
-- Nothing here repeats, loops or runs on a timer: one tap in the app is one
-- command in the game.
--
-- It's off until you turn it on in game with a PIN:
--   //mogwatch commands on <PIN>   (4 to 8 digits)
--   //mogwatch commands off
-- Every request must carry that PIN, and the app must be on this PC or the
-- local network. Wrong PINs lock it for a minute after 5 tries.
-- ---------------------------------------------------------------------------

game_commands = {}
local G = game_commands
local TAG = 'MOGCMD1'
local SEP = '\31'
local MIN_GAP = 0.4           -- seconds between two commands (a double tap runs once)
local MAX_FAILS, LOCK_FOR = 5, 60
local fails, locked_until, last_run = 0, -1e9, -1e9
local busy_until = -1e9       -- os.time() until the last command's steps are done
local busy_why = ''
local result = { n = 0 }      -- the last request's outcome, for the app
-- A later step of that request that went wrong (or put an item back):
-- { k = the request's number, ok =, m = } so the app can say so too.
local late_n = 0
local frozen_status, status_sig = nil, nil
local invite = nil            -- { name =, at = } while a party invite waits for an answer

-- On/off and the hashed PIN are kept for each character in data/gamecmd.txt
-- (pinstore.lua), not in settings.xml, so they survive logins and reloads.
local function stored()
    return pin_store.get()
end

local function hash_pin(salt, pin)
    local c = bridge.crypto
    if not c or not c.sha256 then return nil end
    return c.to_hex(c.sha256(salt .. ':' .. pin))
end

local function pin_ok(pin)
    local _on, hashed = stored()
    local salt, want = tostring(hashed or ''):match('^(%x+):(%x+)$')
    if not salt or type(pin) ~= 'string' or pin == '' then return false end
    return hash_pin(salt, pin) == want
end

local function enabled()
    local on, hashed = stored()
    return on == true and tostring(hashed or '') ~= ''
end

-- Private network ranges and this PC only.
function G.is_local_address(address)
    if type(address) ~= 'string' then return false end
    if address == 'localhost' or address == '::1' then return true end
    local a, b = address:match('^(%d+)%.(%d+)%.%d+%.%d+$')
    a, b = tonumber(a), tonumber(b)
    if not a then
        local low = address:lower()
        return low:sub(1, 4) == 'fe80' or low:sub(1, 2) == 'fc' or low:sub(1, 2) == 'fd'
    end
    return a == 127 or a == 10 or (a == 192 and b == 168) or (a == 172 and b >= 16 and b <= 31)
        or (a == 169 and b == 254)
end

local function finish(n, ok, message)
    result = { n = n, ok = ok, m = message }
    if not ok then
        windower.add_to_chat(207, 'MogWatch: ' .. message)
    end
    return true
end

-- ---------------------------------------------------------------------------
-- Turning the slash command into text: every value is checked first
-- ---------------------------------------------------------------------------
local CHANNELS = { say = '/s', party = '/p', linkshell = '/l', linkshell2 = '/l2', tell = '/t',
                   shout = '/sh', yell = '/yell', unity = '/unity', emote = '/em',
                   assistj = '/assistj', assiste = '/assiste' }
local SLOT_COMMAND = {
    [0] = 'main', [1] = 'sub', [2] = 'range', [3] = 'ammo', [4] = 'head', [5] = 'body', [6] = 'hands',
    [7] = 'legs', [8] = 'feet', [9] = 'neck', [10] = 'waist', [11] = 'ear1', [12] = 'ear2',
    [13] = 'ring1', [14] = 'ring2', [15] = 'back',
}
local SLOT_ID = {}
for id, name in pairs(SLOT_COMMAND) do SLOT_ID[name] = id end
local EQUIP_BAGS = { inventory = 0, wardrobe = 8, wardrobe2 = 10, wardrobe3 = 11, wardrobe4 = 12,
    wardrobe5 = 13, wardrobe6 = 14, wardrobe7 = 15, wardrobe8 = 16 }
local USE_BAGS = { inventory = 0, temporary = 3 }

local function clean_text(text)
    text = tostring(text or ''):gsub('[%z\1-\31\127]', ' '):gsub('^%s+', ''):gsub('%s+$', '')
    return text
end

-- The item's slots as a set of slot numbers (the resources library gives a
-- set; a plain number is a bit mask).
local function slot_set(item)
    local s = item and item.slots
    local out = {}
    if type(s) == 'table' then
        for k, v in pairs(s) do
            if v == true and type(k) == 'number' then out[k] = true
            elseif type(v) == 'number' then out[v] = true end
        end
    elseif type(s) == 'number' then
        for i = 0, 15 do
            if math.floor(s / 2 ^ i) % 2 == 1 then out[i] = true end
        end
    end
    return out
end
G.slot_set = slot_set


-- What the app may offer for an item: '' nothing, 'u' use, 'e' equip,
-- 'eu' equip and use (gear with charges, like a Warp Ring).
function G.item_actions(item)
    if type(item) ~= 'table' then return '' end
    local equip = next(slot_set(item)) ~= nil and (item.category == 'Weapon' or item.category == 'Armor')
    local use
    if equip then
        use = (tonumber(item.max_charges) or 0) > 0
    else
        use = item.category == 'Usable' and item.type ~= 8          -- 8 = crystals
    end
    return (equip and 'e' or '') .. (use and 'u' or '')
end

local function find_in_bag(bag_key, bag_id, item_id)
    local ok, bag = pcall(windower.ffxi.get_items, bag_id)
    if not ok or type(bag) ~= 'table' then return false end
    for i = 1, math.min(tonumber(bag.max) or 80, 80) do
        local it = bag[i]
        if type(it) == 'table' and it.id == item_id and (tonumber(it.count) or 0) > 0 then
            return true
        end
    end
    return false
end

local function item_res(item_id)
    item_id = tonumber(item_id)
    return item_id and res and res.items and res.items[item_id] or nil, item_id
end

local function quoted_name(item)
    local name = item.en or item.english or item.name
    if type(name) ~= 'string' or name == '' or name:find('"', 1, true) then return nil end
    return '"' .. name .. '"'
end

-- The slots an item goes in, as /equip names in the equipment screen's
-- order ('ring1 ring2').
local SLOT_SCREEN_ORDER = { 0, 1, 2, 3, 4, 9, 11, 12, 5, 6, 13, 14, 15, 10, 7, 8 }
function G.item_slots(item)
    local set, out = slot_set(item), {}
    for _, slot in ipairs(SLOT_SCREEN_ORDER) do
        if set[slot] then out[#out + 1] = SLOT_COMMAND[slot] end
    end
    return table.concat(out, ' ')
end

-- For other game-command files (lookset.lua).
G.SLOT_ID, G.EQUIP_BAGS, G.find_in_bag, G.item_res, G.quoted_name = SLOT_ID, EQUIP_BAGS, find_in_bag, item_res, quoted_name
G.clean_text = clean_text

-- What each action becomes: one command, or steps
-- { steps = { ... }, gap = seconds, last_gap = seconds, what = text,
--   busy = text } -- run once each, in order, `gap` apart (`last_gap`
-- before the last one). A step is a command to type, or a function that
-- does one thing in the game (lot an item, move an item to a bag) and
-- returns true, or false and why. The game takes one line per frame, so
-- steps never go in together. `what` is what the app is told was done
-- (else the typed commands); `busy` what other commands are told until
-- the steps are done. Other files add their own (partytarget.lua,
-- lookset.lua, lotpass.lua, bagmove.lua, toss.lua, widescancmd.lua).
local build = {}
G.actions = build

function build.chat(channel, a2, a3)
    local prefix = CHANNELS[channel]
    if not prefix then return nil, 'unknown chat channel' end
    local text = clean_text(channel == 'tell' and a3 or a2)
    if text == '' then return nil, 'nothing to say' end
    if #text > 200 then return nil, 'that message is too long' end
    if channel == 'tell' then
        local name = tostring(a2 or '')
        if not name:match('^%a+$') or #name < 3 or #name > 15 then
            return nil, 'not a character name: ' .. name
        end
        return ('/t %s %s'):format(name, text)
    end
    return prefix .. ' ' .. text
end

function build.equip(bag_key, item_id, slot_name)
    local bag_id = EQUIP_BAGS[bag_key]
    if not bag_id then return nil, 'gear can only be equipped from your inventory or a wardrobe' end
    local item
    item, item_id = item_res(item_id)
    if not item or not G.item_actions(item):find('e', 1, true) then return nil, 'that item is not gear' end
    local slot = SLOT_ID[slot_name]
    if not slot or not slot_set(item)[slot] then return nil, 'that item does not go in that slot' end
    if not find_in_bag(bag_key, bag_id, item_id) then return nil, 'that item is not in that bag any more' end
    local name = quoted_name(item)
    if not name then return nil, 'unknown item' end
    return ('/equip %s %s'):format(slot_name, name)
end

function build.use(bag_key, item_id)
    local item
    item, item_id = item_res(item_id)
    local acts = G.item_actions(item)
    if not item or not acts:find('u', 1, true) then return nil, 'that item cannot be used' end
    if acts:find('e', 1, true) then
        if not EQUIP_BAGS[bag_key] then return nil, 'equip that item first, then use it' end
    elseif not USE_BAGS[bag_key] then
        return nil, 'items are used from your inventory'
    end
    local bag_id = EQUIP_BAGS[bag_key] or USE_BAGS[bag_key]
    if not find_in_bag(bag_key, bag_id, item_id) then return nil, 'that item is not in that bag any more' end
    local name = quoted_name(item)
    if not name then return nil, 'unknown item' end
    local targets = item.targets
    local self_ok = targets == nil or (type(targets) == 'table' and targets.Self)
        or (type(targets) == 'number' and targets % 2 == 1)
    return ('/item %s %s'):format(name, self_ok and '<me>' or '<t>')
end

function build.invite(answer)
    if not invite then return nil, 'there is no party invite to answer' end
    if answer == 'accept' then return '/join' end
    if answer == 'decline' then return '/decline' end
    return nil, 'unknown answer'
end

function build.lockstyle(set)
    if set == 'off' then return '/lockstyle off' end
    if set == 'on' then return '/lockstyle on' end      -- locks the look of what you're wearing now
    local n = tonumber(set)
    if not n or n ~= math.floor(n) or n < 1 or n > 200 then return nil, 'lockstyle sets are 1 to 200' end
    return '/lockstyleset ' .. n
end

-- ---------------------------------------------------------------------------
-- Requests from the app
-- ---------------------------------------------------------------------------
local function split(line)
    local parts, from = {}, 1
    while true do
        local at = line:find(SEP, from, true)
        if not at then parts[#parts + 1] = line:sub(from); break end
        parts[#parts + 1] = line:sub(from, at - 1)
        from = at + 1
    end
    return parts
end

local function run(command)
    if type(command) == 'function' then
        local ok, done, why = pcall(command)
        if not ok then return false, done end
        if done == false then return false, why end
        return true
    end
    if text_encoding then
        command = text_encoding.utf8_to_shiftjis(command)
    end
    local ok, err = pcall(windower.chat.input, command)
    return ok, err
end

-- A line from the app. Returns true when it was a game-command request
-- (run or refused); false for anything else.
function G.handle_line(line)
    if type(line) ~= 'string' or line:sub(1, #TAG + 1) ~= TAG .. SEP then
        return false
    end
    local p = split(line)
    local n = tonumber(p[2]) or 0
    local now = os.clock()
    if not enabled() then
        return finish(n, false, 'game commands are off. Turn them on in game with //mogwatch commands on <PIN>.')
    end
    if not G.is_local_address(host) then
        return finish(n, false, 'game commands only work with MogWatch on this PC or your local network.')
    end
    if now < locked_until then
        return finish(n, false, ('too many wrong PINs; try again in %d s.'):format(math.ceil(locked_until - now)))
    end
    if not pin_ok(p[3]) then
        fails = fails + 1
        if fails >= MAX_FAILS then
            fails, locked_until = 0, now + LOCK_FOR
            return finish(n, false, 'wrong PIN. Game commands are locked for a minute.')
        end
        return finish(n, false, 'wrong PIN for game commands.')
    end
    fails = 0
    if now - last_run < MIN_GAP and now >= last_run then
        return finish(n, false, 'one command at a time, please.')
    end
    if os.time() < busy_until then
        return finish(n, false, busy_why ~= '' and busy_why or 'still busy with the last command; try again in a few seconds.')
    end
    local maker = build[p[4]]
    if not maker then
        return finish(n, false, 'unknown game command: ' .. tostring(p[4]))
    end
    local command, why = maker(p[5], p[6], p[7], p[8])
    if not command then
        return finish(n, false, why)
    end
    last_run = now
    if p[4] == 'invite' then invite = nil end
    if type(command) == 'table' then
        -- several steps asked for once by the player (put on a saved look
        -- and lock it, lot everything, move an item through the inventory).
        -- The first step goes now, each other one on its own frame a little
        -- later (several typed lines in one frame get dropped by the game,
        -- and can crash it).
        local steps = command.steps or {}
        if #steps == 0 then return finish(n, false, 'nothing to do') end
        local ok, err = run(steps[1])
        if not ok then
            return finish(n, false, (type(steps[1]) == 'function' and '' or 'the game did not take the command: ')
                                    .. tostring(err))
        end
        local at, gap = 0, tonumber(command.gap) or 1
        for i = 2, #steps do
            at = at + (i == #steps and (tonumber(command.last_gap) or gap) or gap)
            local c = steps[i]
            coroutine.schedule(function()
                local ok2, err2 = run(c)
                if not ok2 and type(c) == 'function' then
                    windower.add_to_chat(207, 'MogWatch: ' .. tostring(err2))
                    G.late(false, tostring(err2))
                end
            end, at)
        end
        if #steps > 1 then
            busy_until = os.time() + math.ceil(at) + 1
            busy_why = command.busy or 'still busy with the last command; try again in a few seconds.'
        end
        local typed = {}
        for _, c in ipairs(steps) do if type(c) == 'string' then typed[#typed + 1] = c end end
        return finish(n, true, command.what or table.concat(typed, ', '))
    end
    local ok, err = run(command)
    if not ok then
        return finish(n, false, 'the game did not take the command: ' .. tostring(err))
    end
    return finish(n, true, command)
end

-- Lines that aren't game-command requests: only MogWatch's own commands
-- (Counter's buttons, reloading the addon) run without the PIN.
function G.plain_allowed(line)
    local low = tostring(line or ''):lower()
    return low:match('^//counter%s') ~= nil or low:match('^//cnt%s') ~= nil
        or low == '//lua r mogwatch' or low == '//lua reload mogwatch'
end

-- What a later step of the last request came to (put back, or why it
-- stopped), for the app: shown under the button that asked for it.
function G.late(ok, message)
    late_n = late_n + 1
    result.late = { k = result.n, ok = ok and true or false, m = tostring(message or ''), i = late_n }
end

-- For the status frame: whether commands are on, the last outcome, and a
-- party invite waiting for an answer.
function G.status()
    if invite and os.clock() - invite.at > 600 then invite = nil end
    local on = enabled()
    local sig = tostring(on) .. '|' .. result.n .. '|' .. tostring(result.ok) .. '|' .. (invite and invite.name or '')
                .. '|' .. late_n
    if sig ~= status_sig then
        status_sig = sig
        frozen_status = protocol_freeze({ on = on, n = result.n, ok = result.ok, m = result.m,
                                          invite = invite and invite.name or nil, late = result.late })
    end
    return frozen_status
end

-- //mogwatch commands [on <PIN> | off]
function G.command(action, pin)
    action = action and action:lower() or nil
    if action == 'on' then
        pin = tostring(pin or '')
        if not pin:match('^%d%d%d%d%d?%d?%d?%d?$') then
            print('MogWatch addon: usage: //mogwatch commands on <PIN>  (a PIN of 4 to 8 digits)')
            return
        end
        local c = bridge.crypto
        local salt = c and c.random_bytes and c.random_bytes(8)
        salt = salt and c.to_hex(salt) or ('%x%x'):format(os.time(), math.floor(os.clock() * 1e6))
        local hashed = hash_pin(salt, pin)
        if not hashed then
            print('MogWatch addon: game commands need the LuaJIT bit library, which is not available here.')
            return
        end
        if not pin_store.set(true, salt .. ':' .. hashed) then
            print('MogWatch addon: could not save game commands to data/gamecmd.txt; they stay on until the addon reloads.')
        end
        fails, locked_until = 0, -1e9
        windower.add_to_chat(207, 'MogWatch: game commands are ON. Enter the same PIN in the MogWatch app\'s settings.')
    elseif action == 'off' then
        pin_store.set(false)
        windower.add_to_chat(207, 'MogWatch: game commands are OFF.')
    else
        print(('MogWatch addon: game commands are %s.'):format(enabled() and 'ON' or 'OFF'))
        print('MogWatch addon: usage: //mogwatch commands on <PIN> | off')
    end
end

-- A party or alliance invite (packet 0x0DC: inviter's name at byte 13), and
-- answering it in game (outgoing 0x074) or joining a party clears it.
windower.register_event('incoming chunk', function(id, data)
    if id == 0x0DC and type(data) == 'string' and #data >= 28 then
        local name = data:sub(13, 28):match('^[^%z]*')
        if name and name ~= '' then
            invite = { name = name, at = os.clock() }
        end
    end
end)
windower.register_event('outgoing chunk', function(id)
    if id == 0x074 then invite = nil end
end)
windower.register_event('zone change', function() invite = nil end)

end }
