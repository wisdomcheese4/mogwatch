-- MogWatch addon: Party map markers.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- Party map markers. When the in-game map is open, the server sends 0x0A0
-- with the position of each party/alliance member who is more than 50'
-- away (it isn't sent for anyone closer). Each marker is kept for
-- party_marker_max_age seconds, or until that person is back in live
-- range, where their live dot takes over.
party_marker_max_age = 600

local party_markers = {}  -- member id -> {n, x, y, z, zone, clock}

local function party_member_name(member_id)
    local ok, party = pcall(windower.ffxi.get_party)
    if ok and type(party) == 'table' then
        for _, m in pairs(party) do
            if type(m) == 'table' and (m.id == member_id or (m.mob and m.mob.id == member_id))
                and type(m.name) == 'string' and m.name ~= '' then
                return m.name
            end
        end
    end
    local mob = windower.ffxi.get_mob_by_id(member_id)
    if mob and mob.name and mob.name ~= '' then
        return mob.name
    end
    return nil
end

windower.register_event('incoming chunk', function(id, original)
    if id ~= 0x0A0 or not packets then
        return
    end
    local ok, packet = pcall(packets.parse, 'incoming', original)
    if not ok or not packet or not packet['ID'] or not packet['X'] or not packet['Y'] then
        return
    end
    local member_id = packet['ID']
    local known = party_markers[member_id]
    party_markers[member_id] = {
        n = (known and known.n) or party_member_name(member_id) or '?',
        -- Windower labels the floats X, Z, Y with Z as height, as in its mob tables.
        x = packet['X'], y = packet['Y'], z = packet['Z'],
        zone = packet['Zone'],
        clock = os.clock(),
    }
end)

windower.register_event('zone change', function()
    party_markers = {}
end)

function build_party_markers(player_x, player_y)
    local info = windower.ffxi.get_info()
    local zone = info and info.zone
    local list = {}
    local now = os.clock()
    for member_id, m in pairs(party_markers) do
        local live = windower.ffxi.get_mob_by_id(member_id)
        local in_live_range = live and live.valid_target and live.x and live.y and player_x and player_y
            and (live.x - player_x) ^ 2 + (live.y - player_y) ^ 2 <= map_dots_max_range ^ 2
        if now - m.clock > party_marker_max_age or in_live_range then
            party_markers[member_id] = nil
        elseif m.zone == nil or m.zone == zone then
            if m.n == '?' then
                m.n = party_member_name(member_id) or '?'
            end
            list[#list + 1] = {
                n = m.n, x = round1(m.x), y = round1(m.y),
                z = m.z and round1(m.z) or nil,
                s = math.floor(now - m.clock),
            }
        end
    end
    if #list == 0 then
        return nil
    end
    return list
end

end }
