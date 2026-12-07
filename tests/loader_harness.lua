-- Runs an installed mogwatch.lua the way Windower would, with Windower
-- stubbed out, and prints what it did, one fact per line:
--   WAITING / STARTED          whether it waited for files or started its modules
--   PROBLEM <text>             what it said was wrong
--   SENT <port> <ip> <hex>     each message it sent (hex of the bytes)
--   MODULES <n>                how many modules it started
--   RELOAD                     it asked Windower to reload it (after TICK)
-- usage: luajit loader_harness.lua <addon folder with trailing slash> [tick <go file>]
--   tick: once waiting, prints READY, waits for <go file> to exist, then runs
--   the addon's every-few-seconds check once (as Windower would).
local folder, tick, go = arg[1], arg[2] == 'tick', arg[3]
local clock = 100
os.clock = function() return clock end
local events, out = {}, {}
local function say(s) out[#out + 1] = s end
windower = {
    addon_path = folder,
    add_to_chat = function() end,
    register_event = function(name, fn) events[name] = fn end,
    send_command = function(c) if c == 'lua reload mogwatch' then say('RELOAD') end end,
}
_addon = {}
local real_print = print
print = function(...)
    local s = table.concat({ ... }, ' ')
    local p = s:match('^MogWatch addon: (modules/.*)$') or s:match('^MogWatch addon: (.*is from MogWatch.*)$')
    if p then say('PROBLEM ' .. p) end
end
local started = 0
local real_require = require
require = function(name)
    if name == 'socket' then
        return { udp = function()
            return {
                sendto = function(self, data, ip, port)
                    say(('SENT %d %s %s'):format(port, ip, (data:gsub('.', function(c) return ('%02x'):format(c:byte()) end))))
                end,
                close = function() end,
            }
        end }
    end
    if name:match('^modules%.') then
        started = started + 1
        return { run = function() end }
    end
    return real_require(name)
end
local ok, err = pcall(dofile, folder .. 'mogwatch.lua')
if not ok then say('ERROR ' .. tostring(err)) end
if events.prerender then
    say('WAITING')
    if tick then
        real_print('READY'); io.stdout:flush()
        local t0 = os.time()
        while os.time() - t0 < 30 do
            local f = io.open(go, 'rb')
            if f then f:close(); break end
        end
        clock = clock + 10
        events.prerender()
    end
else
    say(started > 0 and 'STARTED' or 'NOTHING')
end
say('MODULES ' .. started)
for _, line in ipairs(out) do real_print(line) end
