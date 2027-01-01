-- MogWatch Windower Addon
--
-- Sends live player and party status from Windower to a MogWatch companion
-- viewer (desktop app now, Android planned) over a small binary UDP/TCP
-- protocol, with an optional paired/encrypted mode for non-loopback use.
--
-- MogWatch started as a Windower-side rebuild of the ideas in the Ashita
-- addon VanaDeck (https://github.com/Zensenshi/Vanadeck), but is its own
-- project from here: the wire protocol below is MogWatch's own, not
-- VanaDeck's, so it will not talk to the VanaDeck app or vice versa.
--
-- STATUS (read this before reporting a "missing feature"):
--   Implemented:  pairing/encryption handshake, binary status protocol,
--                 player vitals/position/buffs, party member vitals,
--                 receiving chat/macro text from a viewer and typing it in.
--   Not yet built: target frame, cast bar, npc/mob map layer, macro book
--                 display + remote macro execution, in-game chat log
--                 relay, ctrl+arrow subtarget paging.
--   Each of these needs its own Windower packet/memory work (see the
--   comments near build_status() in modules/payload.lua for where the
--   status frame is built). New features go in their own file in the
--   modules folder: see Files below.
--
-- Usage:
--   //mogwatch                  -- show current bridge target/state
--   //mogwatch host <address>   -- set the app's IP (loopback needs no pairing)
--   //mogwatch port <number>    -- set the bridge port (must match the app)
--   //mogwatch pair <code>      -- pair using the code shown in the app
--   //mogwatch unpair           -- clear pairing
--   //mogwatch chatdebug        -- toggle a hex dump of captured chat lines
--                                  to the console, for diagnosing garbled
--                                  text (system-message color markup, etc.)
--   //mogwatch buffdebug        -- toggle console logging of raw buff-timer
--                                  packet values (off by default -- this is
--                                  only useful if a timer ever looks wrong)
--   //mogwatch chatmode <N> on|off -- show/hide a chat mode number in the
--                                  relay -- only player chat, Unity, and
--                                  confirmed system modes are shown by
--                                  default (see chat_channel_modes)
--   //mogwatch chatmode          -- list currently shown chat modes
--   //mogwatch chatname <N> <label> -- label a chat mode with its real
--                                  channel name (e.g. "Linkshell"), once
--                                  you've identified it -- shown in the
--                                  viewer instead of "Mode N"
--   //mogwatch chatname          -- list currently assigned labels
--   //mogwatch buffinfo <id>     -- dump all real fields of a res.buffs
--                                  entry (e.g. buffinfo 2 for Poison) --
--                                  for fixing the buff/debuff classification
--   //mogwatch commandtest       -- force a fresh command-channel connect
--                                  attempt with guaranteed console output --
--                                  useful if Counter tab buttons say
--                                  "not connected" and the reason isn't
--                                  obvious from the normal one-time log line
--   //mogwatch commanddebug      -- toggle detailed logging of every stage
--                                  of receiving/executing a command sent
--                                  from the viewer (raw bytes in, line
--                                  extracted, chat.input result) -- for
--                                  diagnosing "nothing happens when I
--                                  click a Counter tab button"

_addon.name = 'MogWatch'
_addon.author = 'wisdomcheese4'
_addon.version = '1.12.3'
_addon.commands = {'mogwatch', 'counter', 'cnt'}

-- ---------------------------------------------------------------------------
-- Files
--
-- The addon's code is in the modules folder next to this file, one file per
-- part (battle log, treasure pool, gear stats, Counter...). Each runs with
-- one shared table as its globals, so what one part makes for another
-- (settings, the connection, name lookups...) is a field of that table and
-- everything else stays local to its own file. That keeps every file well
-- under Lua's limit of 200 locals per function.
--
-- New features go in a new file in modules, added to MODULES below in the
-- place it should run. Every file carries the addon's version: if one is
-- missing or from another version (an update that only replaced this
-- file), nothing else runs and the addon waits for the MogWatch app to put
-- the right files in place, then reloads itself.
-- ---------------------------------------------------------------------------

local MODULES = {
    'perfwatch',     -- first: it wraps the handlers the others register (//mogwatch perf)
    'text', 'protocol', 'crypto', 'transport', 'bridge', 'connection', 'status', 'dotscan', 'widescan',
    'partymarkers', 'battle', 'fights', 'livehits', 'treasure', 'inventory', 'pinstore', 'gamecmd', 'partytarget', 'lookset', 'trustset', 'kowatch', 'instancetimer', 'checklist', 'lotpass', 'bagmove',
    'toss', 'putback', 'mhmove', 'tossany', 'autoloot', 'tempitems', 'widescancmd', 'partymapcmd', 'autosort', 'exptrack', 'capacity', 'exemplar', 'currency', 'currencymenu', 'roe', 'roecmd', 'synthlog', 'craftskills',
    'synthcmd', 'bagcount', 'bazaarlog', 'bazaarcmd', 'ahlist', 'gearstats', 'perfnotes', 'payload',
    'countershare', 'counteradd', 'counter', 'chat',
    'mainloop',
}

-- What's wrong with the module files, or nil when they're all there and
-- from this version.
local function modules_problem()
    for _, name in ipairs(MODULES) do
        local f = io.open(windower.addon_path .. 'modules/' .. name .. '.lua', 'rb')
        if not f then
            return 'modules/' .. name .. '.lua is missing'
        end
        local head = f:read(2048) or ''
        f:close()
        local version = head:match("return { version = '([^']*)'")
        if version ~= _addon.version then
            return ('modules/%s.lua is from MogWatch %s, not %s'):format(name, version or '?', _addon.version)
        end
    end
    return nil
end

local problem = modules_problem()
if problem then
    -- Usually an update from MogWatch 1.3.0, whose updater only replaced
    -- mogwatch.lua. The new MogWatch app brings the module files with it and
    -- adds them when it starts; check every few seconds and reload once
    -- they're in place.
    local message = 'MogWatch: finishing the update to ' .. _addon.version
        .. '. Open the MogWatch app on this PC (it adds the addon\'s new files), and the addon starts by itself.'
    windower.add_to_chat(207, message)
    print('MogWatch addon: ' .. problem .. ' (in ' .. windower.addon_path .. ')')
    print('MogWatch addon: or unzip MogWatch-Addon.zip from the MogWatch download page into Windower\'s addons folder.')
    -- Tell the MogWatch app on this PC where this folder is, so it can add
    -- the files even when Windower isn't anywhere it would look. A short
    -- message to 127.0.0.1 only, on the app's port (the one saved in
    -- data/settings.xml, and the usual 8099), every few seconds while
    -- waiting. Nothing else is sent, and nothing goes off this PC.
    local function app_ports()
        local ports, seen = {}, {}
        local f = io.open(windower.addon_path .. 'data/settings.xml', 'rb')
        if f then
            local text = f:read('*a') or ''
            f:close()
            for p in text:gmatch('<port>%s*(%d+)%s*</port>') do
                p = tonumber(p)
                if p and p > 0 and p < 65536 and not seen[p] then seen[p] = true; ports[#ports + 1] = p end
            end
        end
        if not seen[8099] then ports[#ports + 1] = 8099 end
        return ports
    end
    local function tell_app()
        local ok, socket = pcall(require, 'socket')
        if not ok or type(socket) ~= 'table' or not socket.udp then return end
        local udp = socket.udp()
        if not udp then return end
        local note = 'MOGWATCH-WAITING\31' .. _addon.version .. '\31' .. windower.addon_path
        for _, port in ipairs(app_ports()) do
            pcall(udp.sendto, udp, note, '127.0.0.1', port)
        end
        pcall(udp.close, udp)
    end
    pcall(tell_app)
    local next_check, next_tell = os.clock() + 3, os.clock() + 9
    windower.register_event('prerender', function()
        if os.clock() < next_check then
            return
        end
        next_check = os.clock() + 3
        if os.clock() >= next_tell then
            next_tell = os.clock() + 9
            pcall(tell_app)
        end
        if not modules_problem() then
            next_check = math.huge
            windower.send_command('lua reload mogwatch')
        end
    end)
    windower.register_event('addon command', function()
        windower.add_to_chat(207, message)
        local now_problem = modules_problem()
        if now_problem then print('MogWatch addon: ' .. now_problem) end
    end)
else
    local mw = setmetatable({}, { __index = _G })
    for k, v in pairs(_G) do
        mw[k] = v     -- the usual globals, one lookup away instead of two
    end
    mw._G = _G
    for _, name in ipairs(MODULES) do
        local ok, part = pcall(require, 'modules.' .. name)
        if not ok or type(part) ~= 'table' then
            -- require only looks in the addon's own folder when Windower
            -- has put it on the search path; load the file directly if not.
            part = assert(loadfile(windower.addon_path .. 'modules/' .. name .. '.lua'))()
        end
        part.run(mw)
    end
end
