-- MogWatch addon: Keeps game commands on, with their PIN, across logins and reloads.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- Game commands used to be kept in data/settings.xml, through Windower's
-- settings library. That library writes an empty value as an empty block
-- and reads it back as a table, and it only keeps a character's own value
-- when it has the same kind as the global one. So once the global PIN had
-- become a table, a character's PIN (text) was quietly dropped on every
-- save, and after a reload or login game commands said "off" until you
-- typed //mogwatch commands on <PIN> again.
--
-- Now each character's on/off and PIN live in a file of their own,
-- data/gamecmd.txt, one line per character:
--     name <tab> on|off <tab> salt:sha256
-- The PIN itself is never stored, only the salted hash. A PIN saved the old
-- way is moved over the first time that character is seen.

pin_store = (function()
    local FILE = 'data/gamecmd.txt'
    local entries = nil          -- lowercase name -> { on = bool, pin = 'salt:hash' }

    local function path() return windower.addon_path .. FILE end

    local function read_all()
        local out = {}
        local f = io.open(path(), 'rb')
        if not f then return out end
        for line in (f:read('*a') or ''):gmatch('[^\r\n]+') do
            local name, on, pin = line:match('^([^\t]+)\t(%a+)\t(%x*:?%x*)$')
            if name and (pin == '' or pin:match('^%x+:%x+$')) then
                out[name:lower()] = { on = on == 'on', pin = pin }
            end
        end
        f:close()
        return out
    end

    local function write_all()
        local names = {}
        for name in pairs(entries) do names[#names + 1] = name end
        table.sort(names)
        local lines = {}
        for _, name in ipairs(names) do
            local e = entries[name]
            lines[#lines + 1] = ('%s\t%s\t%s'):format(name, e.on and 'on' or 'off', e.pin or '')
        end
        local tmp = path() .. '.new'
        local f = io.open(tmp, 'wb')
        if not f then return false end
        f:write(table.concat(lines, '\n') .. '\n')
        f:close()
        os.remove(path())
        return os.rename(tmp, path()) and true or false
    end

    local last_name = nil      -- while zoning the player can be missing for a moment
    local function me()
        local ok, p = pcall(windower.ffxi.get_player)
        local name = ok and type(p) == 'table' and p.name or nil
        if type(name) == 'string' and name ~= '' then last_name = name:lower() end
        return last_name
    end

    -- The old settings.xml values, when they're usable: only a real hashed PIN counts.
    local function old_value()
        local s = settings or {}
        local pin = s.game_pin
        if type(pin) == 'string' and pin:match('^%x+:%x+$') then
            return { on = s.game_commands == true, pin = pin }
        end
        return nil
    end

    local function entry()
        local name = me()
        if not name then return nil end
        if entries == nil then entries = read_all() end
        local e = entries[name]
        if e == nil then
            local old = old_value()
            if old then
                entries[name] = old
                write_all()
                e = old
            end
        end
        return e
    end

    -- Whether game commands are on for the character logged in, and its hashed PIN.
    local function get()
        local e = entry()
        if not e then return false, '' end
        return e.on and e.pin ~= '', e.pin or ''
    end

    -- Turn them on with a hashed PIN, or off (which forgets the PIN).
    local function set(on, hashed)
        local name = me()
        if not name then return false end
        entries = read_all()         -- fresh: another character's addon may have written since
        if on and type(hashed) == 'string' and hashed:match('^%x+:%x+$') then
            entries[name] = { on = true, pin = hashed }
        else
            entries[name] = { on = false, pin = '' }
        end
        return write_all()
    end

    -- Read the file again (another copy of the addon may have changed it).
    local function reload() entries, last_name = nil, nil end
    windower.register_event('login', reload)

    return { get = get, set = set, reload = reload }
end)()

end }
