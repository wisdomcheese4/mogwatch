-- MogWatch addon: Player, party, target, nearby NPCs and map dots.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.3.1', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Game state -> status payload
--
-- This is the Windower replacement for the Ashita addon's build_status(),
-- build_party_member(), and build_active_buffs(). It intentionally covers a
-- smaller surface than the original (see the notes at the top of this file):
-- player vitals/position/buffs and party member vitals. Extend here.
-- ---------------------------------------------------------------------------

function get_job_name(id)
    id = tonumber(id) or 0
    if id <= 0 or not res then
        return ''
    end
    local job = res.jobs[id]
    if not job then
        return ''
    end
    return job.english_short or job.name or ''
end

function get_zone_name(id)
    id = tonumber(id) or 0
    if not res then
        return ''
    end
    local zone = res.zones[id]
    if not zone then
        return ''
    end
    return zone.name or zone.english or ''
end

local function get_buff_name(id)
    id = tonumber(id) or 0
    if id <= 0 or not res then
        return nil
    end
    local buff = res.buffs[id]
    if not buff then
        return nil
    end
    return buff.name or buff.english
end

-- ASSUMPTION, not fully verified: Windower's res.buffs entries are
-- expected to carry a 'type' field distinguishing "Buff" from "Debuff"
-- (a pattern seen elsewhere in Windower's resource tables), so that's
-- what this checks first. If real testing shows harmful/beneficial
-- effects coming out on the wrong side, this is the first thing to
-- re-examine -- defaults to "not a debuff" whenever the field isn't
-- present or doesn't match, so worst case something lands in the wrong
-- section rather than anything breaking.
-- Confirmed (not guessed) that Windower's res.buffs entries carry NO
-- buff/debuff classification field at all: a live diagnostic dump of
-- candidate field names (type, negative, harmful, flags, category, etc.)
-- against a real buff came back with only name/english/enl populated,
-- nothing else. So this classifies by matching the effect's NAME instead
-- of its ID -- deliberately, since an ID-based list already turned out to
-- be wrong once this session (buff ID 2 is Sleep, not Poison, as
-- assumed). This list is manually curated from general FFXI knowledge,
-- not verified against a single authoritative source, so it may be
-- incomplete or have mistakes -- if something shows up on the wrong side
-- after real testing, add/remove its name here.
-- Sourced from bg-wiki's "Category:Status Effects" / "Negative Status
-- Effects" listing (the user linked bg-wiki directly) -- these are the
-- real, official FFXI debuff category names, not names I recalled from
-- memory. A few specific spell/effect instance names are kept alongside
-- the general categories (e.g. "Dia III" alongside "Dia") since res.buffs
-- may use the specific instance name rather than the general one.
local KNOWN_DEBUFF_NAMES = {
    ['accuracy down'] = true, ['addle'] = true, ['amnesia'] = true,
    ['attack down'] = true, ['attribute down'] = true, ['bane'] = true,
    ['bind'] = true, ['bound'] = true, ['bio'] = true, ['bio ii'] = true,
    ['bio iii'] = true, ['blind'] = true, ['blindness'] = true,
    ['bust'] = true, ['chainbound'] = true, ['charm'] = true,
    ['charm ii'] = true, ['curse'] = true, ['curse ii'] = true,
    ['haunt'] = true, ['daze'] = true, ['debilitation'] = true,
    ['defense down'] = true, ['dia'] = true, ['dia ii'] = true,
    ['dia iii'] = true, ['disease'] = true, ['plague'] = true,
    ['doom'] = true, ['encumberance'] = true, ['encumberment'] = true,
    ['shock'] = true, ['rasp'] = true, ['choke'] = true, ['frost'] = true,
    ['burn'] = true, ['drown'] = true, ['evasion down'] = true,
    ['flash'] = true, ['gradual petrification'] = true,
    ['petrification'] = true, ['petrify'] = true, ['helix'] = true,
    ['impairment'] = true, ['level restriction'] = true,
    ['magic accuracy down'] = true, ['magic evasion down'] = true,
    ['magic attack down'] = true, ['magic defense down'] = true,
    ['max hp down'] = true, ['max mp down'] = true, ['max tp down'] = true,
    ['medicated'] = true, ['muddle'] = true, ['mute'] = true,
    ['silence'] = true, ['obliviscence'] = true, ['overload'] = true,
    ['paralysis'] = true, ['paralyze'] = true, ['poison'] = true,
    ['taint'] = true, ['sleep'] = true, ['sleepga'] = true,
    ['sleepga ii'] = true, ['nightmare'] = true, ['slow'] = true,
    ['stun'] = true, ['terror'] = true, ['weakness'] = true,
    ['weight'] = true, ['gravity'] = true,
    -- Specific spell/JA names not literally listed as a bg-wiki category,
    -- but well-established debuffs in FFXI common knowledge, kept from
    -- the earlier version of this list:
    ['requiem'] = true, ['elegy'] = true, ['threnody'] = true,
    ['lullaby'] = true, ['dispel'] = true, ['break'] = true,
    ['kaustra'] = true, ['yawn'] = true, ['old age'] = true,
    ['sandstorm'] = true, ['klimaform'] = true, ['galeforce'] = true,
    ['omerta'] = true, ['frazzle'] = true, ['distract'] = true,
    ['confusion'] = true, ['intimidate'] = true, ['flood'] = true,
}

local function is_debuff(id)
    id = tonumber(id) or 0
    if id <= 0 or not res then
        return false
    end
    local buff = res.buffs[id]
    if not buff then
        return false
    end
    local name = buff.name or buff.english or buff.enl
    if type(name) ~= 'string' then
        return false
    end
    return KNOWN_DEBUFF_NAMES[name:lower()] == true
end

-- --- Buff timers: packet 0x063 (MISCDATA), sub-type 0x09 (StatusIcons) ----
--
-- Verified against LandSandBoat's actual packet source
-- (0x063_miscdata_status_icons.h/.cpp), not guessed. Layout, confirmed:
--   offset 0-3   : standard FFXI packet header (id + size)
--   offset 4-5   : sub-type (uint16 LE) -- 0x09 for StatusIcons
--   offset 6-7   : unknown06 (uint16 LE) -- unused
--   offset 8-71  : icons[32]      (uint16 LE each) -- 0x00FF = empty slot
--   offset 72-199: timestamps[32] (uint32 LE each), index-matched to icons
--
-- Timer conversion, derived (not guessed) from LandSandBoat's actual
-- earth_time.h / timer.h source:
--
--   earth_time::vanadiel_timestamp() = floor(current_UTC_unix_time) -
--                                       1009810800   (a fixed custom epoch,
--                                       despite the name this is NOT scaled
--                                       to Vana'diel's 25x clock -- it's
--                                       plain real seconds)
--
--   packet raw value = (60 * (seconds_remaining + vanadiel_timestamp()))
--                       deliberately wrapped into a uint32 (mod 2^32)
--
-- To invert: compute what the packet WOULD read right at the instant a
-- buff expires (seconds_remaining = 0) using our own current time, then
-- the difference between that and the actual raw value -- taken modulo
-- 2^32 to correctly unwrap the overflow -- divided by 60, is the real
-- seconds remaining. (2^32/60 is ~827 days, far beyond any real buff
-- duration, so this unwrapping is unambiguous.)
VANADIEL_EPOCH_UNIX = 1009810800
MOD32 = 4294967296 -- 2^32

local function seconds_remaining_from_raw(raw_timestamp)
    if not raw_timestamp then
        return nil
    end
    local k = os.time() - VANADIEL_EPOCH_UNIX
    local expected_at_zero = (60 * k) % MOD32
    local diff = (raw_timestamp - expected_at_zero) % MOD32
    return diff / 60
end

local status_icon_timestamps = {}   -- icon id -> last seen raw timestamp
local status_icon_diag_seen = {}    -- icon id -> value already printed (avoid spam)

function read_u16_le(data, offset0)
    local b1, b2 = data:byte(offset0 + 1, offset0 + 2)
    if not b1 or not b2 then
        return nil
    end
    return b1 + b2 * 256
end

function read_u32_le(data, offset0)
    local b1, b2, b3, b4 = data:byte(offset0 + 1, offset0 + 4)
    if not b1 or not b2 or not b3 or not b4 then
        return nil
    end
    return b1 + b2 * 256 + b3 * 65536 + b4 * 16777216
end

windower.register_event('incoming chunk', function(id, data)
    if id ~= 0x063 or #data < 8 then
        return
    end
    local sub_type = read_u16_le(data, 4)
    if sub_type ~= 0x09 or #data < 4 + 196 then
        return
    end

    for i = 0, 31 do
        local icon = read_u16_le(data, 8 + i * 2)
        if icon and icon ~= 0x00FF and icon ~= 0 then
            local timestamp = read_u32_le(data, 72 + i * 4)
            if buff_debug_enabled and timestamp and status_icon_diag_seen[icon] ~= timestamp then
                local remaining = seconds_remaining_from_raw(timestamp)
                print(('MogWatch DIAG: buff icon %d -- raw=%.0f  =>  '
                    .. 'computed remaining=%.0fs (watch that this counts '
                    .. 'down at ~1/sec and hits ~0 right as the buff wears off)')
                    :format(icon, timestamp, remaining))
                status_icon_diag_seen[icon] = timestamp
            end
            status_icon_timestamps[icon] = timestamp
        end
    end
end)

-- --- Party member buffs and job info --------------------------------------
--
-- Party members' jobs come from packets 0xDD (party member update) and 0xDF
-- (char update), read with Windower's own packets library, which already
-- knows their fields. Their status effects come from packet 0x076, which
-- lists up to five other party members (your own effects come from 0x063
-- above). XivParty (Tylas11) showed which packets carry this; the reading
-- below is MogWatch's own.
packets = (function()
    local ok, lib = pcall(require, 'packets')
    return ok and lib or nil
end)()

local party_id_by_name = {}   -- name -> entity id, learned from 0xDD
local party_job_by_id = {}    -- id -> {mainJobId, mainJobLvl, subJobId, subJobLvl}
local party_buffs_by_id = {}  -- id -> list of up to 32 effect ids

local function apply_job_packet(packet)
    if not packet then
        return
    end
    local name = packet['Name']
    local id = packet['ID']
    local main_job = packet['Main job']
    local main_job_lvl = packet['Main job level']
    local sub_job = packet['Sub job']
    local sub_job_lvl = packet['Sub job level']
    if not id or id <= 0 then
        return
    end
    if name and name ~= '' then
        party_id_by_name[name] = id
    end
    -- Out-of-zone members can report odd job values; only take a job
    -- with a real level.
    if main_job and main_job_lvl and sub_job and sub_job_lvl and main_job_lvl > 0 then
        party_job_by_id[id] = {
            mainJobId = main_job, mainJobLvl = main_job_lvl,
            subJobId = sub_job, subJobLvl = sub_job_lvl,
        }
    end
end

-- Packet 0x076: five 48-byte member blocks after the 4-byte header.
--   +0  member's entity ID (4 bytes)
--   +8  8 bytes of 2-bit pieces: the top two bits of each of the 32 effect IDs
--   +16 32 bytes: the low eight bits of each effect ID
-- Effect IDs go above 255, hence the split. 255 means an empty slot.
local function read_party_effects(data)
    local found = {}
    for slot = 0, 4 do
        local base = 4 + slot * 48
        local member_id = read_u32_le(data, base)
        if member_id and member_id ~= 0 then
            local effects = {}
            for n = 0, 31 do
                local low = data:byte(base + 16 + n + 1)
                local tops = data:byte(base + 8 + math.floor(n / 4) + 1)
                if low and tops then
                    local top = math.floor(tops / 4 ^ (n % 4)) % 4
                    local effect = top * 256 + low
                    if effect ~= 255 then
                        effects[#effects + 1] = effect
                    end
                end
            end
            found[member_id] = effects
        end
    end
    return found
end

windower.register_event('incoming chunk', function(id, original)
    if not packets then
        return
    end

    if id == 0xDD or id == 0xDF then
        local ok, packet = pcall(packets.parse, 'incoming', original)
        if ok and packet then
            apply_job_packet(packet)
        end
        return
    end

    if id == 0x076 then
        for member_id, effects in pairs(read_party_effects(original)) do
            party_buffs_by_id[member_id] = effects
        end
    end
end)

-- Builds the same {id, name, ...} shape as build_active_buffs, for a party
-- member identified by entity id (from party_id_by_name / mob.id).
local function build_party_member_buffs(id)
    local activeBuffs = {}
    local buffs = id and party_buffs_by_id[id]
    if not buffs then
        return activeBuffs
    end
    for _, buffId in ipairs(buffs) do
        if buffId > 0 and buffId ~= 255 then
            local buff = { id = buffId, harmful = is_debuff(buffId) }
            local name = get_buff_name(buffId)
            if name then
                buff.name = name
            end
            table.insert(activeBuffs, buff)
        end
    end
    return activeBuffs
end

-- windower.ffxi.get_player().buffs is a flat array of active buff/status
-- IDs (255 or a repeated/blank slot marks "no buff" depending on client
-- state) -- the same ID space as the packet's icon IDs above (both use 255
-- as the "empty" sentinel), so they're matched directly by id.
function build_active_buffs(player)
    local activeBuffs = {}
    if not player or type(player.buffs) ~= 'table' then
        return activeBuffs
    end

    for _, buffId in ipairs(player.buffs) do
        buffId = tonumber(buffId) or 0
        if buffId > 0 and buffId < 255 then
            local buff = { id = buffId, harmful = is_debuff(buffId) }
            local name = get_buff_name(buffId)
            if name then
                buff.name = name
            end
            local rawTimestamp = status_icon_timestamps[buffId]
            if rawTimestamp then
                local remaining = seconds_remaining_from_raw(rawTimestamp)
                if remaining and remaining >= 0 and remaining < 24 * 3600 then
                    -- Sanity-bounded: anything absurdly large would mean
                    -- something about the unwrap assumption broke (e.g. a
                    -- buff that genuinely lasts over a day, or a server
                    -- clock far out of sync), rather than silently show a
                    -- nonsense countdown.
                    buff.secondsRemaining = math.floor(remaining)
                end
            end
            table.insert(activeBuffs, buff)
        end
    end

    return activeBuffs
end

-- FFXI's horizontal ground plane is X/Z; Y is vertical height/elevation.
-- (This trips people up because it's not X/Y -- worth calling out explicitly
-- since the map view below depends on getting this right.)
function build_party_member(party_entry)
    if type(party_entry) ~= 'table' or type(party_entry.name) ~= 'string'
        or party_entry.name == '' then
        return nil
    end

    local mob = party_entry.mob
    -- Windower axes: x/y are the ground plane, z is height (verified
    -- in game -- walking on flat ground changes x and y, z stays put).
    local locationX, locationY, elevation, heading = nil, nil, nil, nil
    if mob then
        locationX = mob.x
        locationY = mob.y
        elevation = mob.z
        heading = mob.heading
    end

    local currentHp = tonumber(party_entry.hp) or 0
    local currentMp = tonumber(party_entry.mp) or 0
    local hpp = tonumber(party_entry.hpp) or 0
    local mpp = tonumber(party_entry.mpp) or 0
    local tp = tonumber(party_entry.tp) or 0

    -- windower.ffxi.get_party() itself has no job/buff fields for other
    -- members (confirmed absent, not just unverified). Job comes from
    -- packets 0xDD/0xDF, buffs from packet 0x076 -- both tracked above,
    -- matched here by entity id (from the packets themselves, or from
    -- party_entry.mob.id when the member is in the same zone).
    local id = (mob and mob.id) or party_id_by_name[party_entry.name]
    local job, subjob = '', ''
    if id then
        local job_info = party_job_by_id[id]
        if job_info then
            job = get_job_name(job_info.mainJobId)
            subjob = get_job_name(job_info.subJobId)
        end
    end

    return {
        name = party_entry.name,
        job = job,
        subjob = subjob,
        location = get_zone_name(party_entry.zone),
        zoneId = tonumber(party_entry.zone) or 0,
        locationX = locationX,
        locationY = locationY,
        elevation = elevation,
        heading = heading,
        currentHp = currentHp,
        hpp = hpp,
        maxHp = hpp > 0 and math.floor(currentHp * 100 / hpp) or currentHp,
        currentMp = currentMp,
        maxMp = mpp > 0 and math.floor(currentMp * 100 / mpp) or currentMp,
        tp = tp,
        activeBuffs = build_party_member_buffs(id),
        -- trusts can't lot on treasure (and are healed like anyone else)
        trust = (mob and mob.spawn_type == 14) or nil,
    }
end

-- Current target frame. 't' is Windower's alias for "current target", same
-- as what /ma, /ja, etc. would act on. Returns nil when nothing is targeted.
-- Distance is computed from raw X/Z coordinates rather than trusting
-- mob.distance, since that field's exact units aren't something I could
-- confirm from documentation -- computing it ourselves from positions we
-- already have removes the ambiguity.
function build_target(player_x, player_y)
    local mob = windower.ffxi.get_mob_by_target('t')
    if not mob or not mob.name or mob.name == '' then
        return nil
    end

    local distance = nil
    if player_x and player_y and mob.x and mob.y then
        local dx = mob.x - player_x
        local dy = mob.y - player_y
        distance = math.sqrt(dx * dx + dy * dy)
    end

    return {
        name = mob.name,
        index = mob.index,
        hpp = mob.hpp or 0,
        distance = distance,
        isNpc = mob.is_npc and true or false,
        locationX = mob.x,
        locationY = mob.y,
        elevation = mob.z,
    }
end

-- Simple NPC/mob list for the viewer's NPC panel: everything nearby that
-- Windower currently considers a valid, relevant entity. get_mob_array()
-- also returns a lot of far-away/inactive entries, so this filters down to
-- things actually worth showing and caps the list length to keep frames
-- small. No map involvement -- this is a plain list, sorted by distance.
npc_list_max_range = 50
npc_list_max_count = 15

function build_nearby_npcs(player_x, player_y, player_z)
    if not player_x or not player_y then
        if npc_debug_enabled then
            print('MogWatch NPCDEBUG: player_x/player_y not available -- returning empty list.')
        end
        return {}
    end

    local mobs = windower.ffxi.get_mob_array()
    if not mobs then
        if npc_debug_enabled then
            print('MogWatch NPCDEBUG: get_mob_array() returned nil -- returning empty list.')
        end
        return {}
    end

    local total_mobs = 0
    for _ in pairs(mobs) do
        total_mobs = total_mobs + 1
    end

    -- Exclude self and party members -- get_mob_array() returns every
    -- nearby entity, players included, not just monsters/NPCs. Cross-
    -- referenced by name against the player's own name and the current
    -- party roster.
    local exclude_names = {}
    local ok_player, self_player = pcall(windower.ffxi.get_player)
    if ok_player and self_player and self_player.name then
        exclude_names[self_player.name] = true
    end
    local ok_party, party = pcall(windower.ffxi.get_party)
    if ok_party and party then
        for _, member in pairs(party) do
            if type(member) == 'table' and member.name then
                exclude_names[member.name] = true
            end
        end
    end

    local passed_basic_filter = 0
    local excluded_by_name = 0
    local passed_range = 0

    local candidates = {}
    for _, mob in pairs(mobs) do
        if mob.valid_target and mob.name and mob.name ~= '' and mob.x and mob.y then
            if exclude_names[mob.name] then
                excluded_by_name = excluded_by_name + 1
            else
                passed_basic_filter = passed_basic_filter + 1
                -- mob.distance is the SQUARED distance, not the actual
                -- distance -- confirmed directly from Windower's own
                -- official "Distance" addon source (_addon.author =
                -- 'Windower'), which explicitly does
                -- "t.distance:sqrt()" before using it. Explains both
                -- symptoms exactly: the earlier "all NPCs disappeared"
                -- (squared values compared directly against the 50-yalm
                -- range threshold, so only would-be-negative-yalm mobs
                -- could ever pass) and "NPCs only show up within ~7
                -- yalms" (sqrt(50) = 7.07 -- the exact cutoff observed).
                local distance = mob.distance
                if type(distance) == 'number' then
                    distance = math.sqrt(distance)
                else
                    -- Fallback in case this field is ever genuinely
                    -- absent in some context -- a real 3D calculation
                    -- (including elevation), not the original 2D-only
                    -- version of this code.
                    local dx = mob.x - player_x
                    local dy = mob.y - player_y
                    local dz = (mob.z and player_z) and (mob.z - player_z) or 0
                    distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                end
                if distance <= npc_list_max_range then
                    passed_range = passed_range + 1
                    table.insert(candidates, {
                        name = mob.name,
                        distance = distance,
                        hpp = mob.hpp,
                        isNpc = mob.is_npc and true or false,
                        x = mob.x,
                        y = mob.y,
                        z = mob.z,
                    })
                end
            end
        end
    end

    if npc_debug_enabled then
        print(('MogWatch NPCDEBUG: player=(%s,%s,%s) total_in_array=%d '
            .. 'passed_basic_filter=%d excluded_by_name=%d passed_range=%d '
            .. 'npc_list_max_range=%s'):format(
            tostring(player_x), tostring(player_y), tostring(player_z),
            total_mobs, passed_basic_filter, excluded_by_name, passed_range,
            tostring(npc_list_max_range)))
    end

    table.sort(candidates, function(a, b) return a.distance < b.distance end)

    local result = {}
    for i = 1, math.min(#candidates, npc_list_max_count) do
        result[i] = candidates[i]
    end
    return result
end

-- Everything nearby worth a dot on the viewer's map. Separate from the
-- NPC list above (which is a short, name-focused list): this one is wider
-- and compact, keyed with single letters since it's sent 5x a second.
--   t = kind:  'mob' | 'npc' (NPCs and clickable objects: ???, home points,
--              doors) | 'pc' (other players) | 'party' (party/alliance/trusts)
--   c = claim (mobs only): 1 = by you/your party, 2 = by someone else
-- Kinds come from spawn_type, using the same mapping as Windower's
-- InfoBar addon: 16 mob, 2/34 NPC/object, 1 player, 9/13 party/alliance,
-- 14 trust.
map_dots_max_range = 100
map_dots_max_count = 150

function round1(v)
    return math.floor(v * 10 + 0.5) / 10
end

function build_map_dots(player_x, player_y)
    if not player_x or not player_y then
        return {}
    end
    local mobs = windower.ffxi.get_mob_array()
    if not mobs then
        return {}
    end

    local self_id
    local ok_player, self_player = pcall(windower.ffxi.get_player)
    if ok_player and self_player then
        self_id = self_player.id
    end
    -- Ids of you + your party/alliance, to tell "claimed by us" apart
    -- from "claimed by someone else".
    local our_ids = {}
    if self_id then
        our_ids[self_id] = true
    end
    local ok_party, party = pcall(windower.ffxi.get_party)
    if ok_party and party then
        for _, member in pairs(party) do
            if type(member) == 'table' and member.mob and member.mob.id then
                our_ids[member.mob.id] = true
            end
        end
    end

    local max_sq = map_dots_max_range * map_dots_max_range
    local candidates = {}
    for _, mob in pairs(mobs) do
        if mob.valid_target and mob.x and mob.y and mob.id ~= self_id
            and mob.name and mob.name ~= '' then
            local dx, dy = mob.x - player_x, mob.y - player_y
            local d2 = dx * dx + dy * dy
            if d2 <= max_sq then
                local st = mob.spawn_type
                local kind
                if st == 16 then
                    kind = 'mob'
                elseif mob.in_party or mob.in_alliance or st == 9 or st == 13 or st == 14 then
                    kind = 'party'
                elseif st == 1 or not mob.is_npc then
                    kind = 'pc'
                else
                    kind = 'npc'
                end
                local dot = {
                    i = mob.index,
                    id = mob.id,
                    n = mob.name,
                    x = round1(mob.x),
                    y = round1(mob.y),
                    z = mob.z and round1(mob.z) or nil,
                    t = kind,
                    d2 = d2,
                }
                if kind == 'mob' then
                    dot.h = mob.hpp
                    local claim = tonumber(mob.claim_id) or 0
                    if claim ~= 0 then
                        dot.c = our_ids[claim] and 1 or 2
                    end
                end
                table.insert(candidates, dot)
            end
        end
    end

    table.sort(candidates, function(a, b) return a.d2 < b.d2 end)
    local result = {}
    for i = 1, math.min(#candidates, map_dots_max_count) do
        candidates[i].d2 = nil
        result[i] = candidates[i]
    end
    return result
end

end }
