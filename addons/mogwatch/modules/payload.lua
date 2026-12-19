-- MogWatch addon: Builds and sends the status frame to the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- How long each part of the last status frame took, so a slow frame can
-- say what was slow (see the prerender handler in mainloop.lua).
send_parts = {}
local clock = os.clock
local function timed(name, fn, ...)
    local t0 = clock()
    local a, b, c = fn(...)
    send_parts[name] = (send_parts[name] or 0) + (clock() - t0)
    return a, b, c
end

local function build_status()
    if not windower.ffxi.get_info().logged_in then
        player_valid_since = nil
        return nil
    end

    local player = windower.ffxi.get_player()
    if not player or not player.name or player.name == '' then
        player_valid_since = nil
        return nil
    end

    if not player_valid_since then
        player_valid_since = os.clock()
    end
    local warmed_up = (os.clock() - player_valid_since) >= status_warmup_seconds

    local info = windower.ffxi.get_info()
    local zoneName = get_zone_name(info.zone)
    local vitals = player.vitals or {}

    local playerX, playerY, elevation, playerHeading = nil, nil, nil, nil
    local activeBuffs = {}

    if warmed_up then
        -- Only touch entity memory (get_mob_by_target, buffs) once the
        -- warm-up delay has passed - see status_warmup_seconds above.
        local selfMob = windower.ffxi.get_mob_by_target('me')
        if selfMob then
            playerX = selfMob.x
            playerY = selfMob.y
            elevation = selfMob.z
            playerHeading = selfMob.heading
        end
        activeBuffs = timed('buffs', build_active_buffs, player)
        pcall(timed, 'gear stats', gearstats.tick, player)
    end

    local playerData = {
        name = player.name,
        job = get_job_name(player.main_job_id),
        subjob = get_job_name(player.sub_job_id),
        level = player.main_job_level or 0,
        currentHp = vitals.hp or 0,
        maxHp = vitals.max_hp or 0,
        currentMp = vitals.mp or 0,
        maxMp = vitals.max_mp or 0,
        hpp = vitals.hpp,
        mpp = vitals.mpp,
        tp = vitals.tp or 0,
        activeBuffs = activeBuffs,
        location = zoneName,
        zoneId = info.zone or 0,
        locationX = playerX,
        locationY = playerY,
        elevation = elevation,
        heading = playerHeading,
        entityReady = warmed_up,
    }

    local counter_ok, counter_data = pcall(timed, 'counter', build_counter_status)
    if not counter_ok then
        counter_data = nil
    end

    local status = {
        -- Whose frame this is, so one MogWatch can follow several
        -- characters (multi-boxing) and keep their data apart.
        charId = player.id,
        charName = player.name,
        player = playerData,
        stats = warmed_up and timed('gear stats', gearstats.frame) or nil,
        partyMembers = { playerData },
        target = warmed_up and timed('target', build_target, playerX, playerY) or nil,
        mapDots = warmed_up and timed('map dots', map_dots_for_frame, playerX, playerY, info.zone, player.id) or nil,
        widescan = warmed_up and build_widescan() or nil,
        wsTrack = warmed_up and build_widescan_track() or nil,
        partyMarks = warmed_up and build_party_markers(playerX, playerY) or nil,
        -- Lets the viewer's updater find this addon's folder, wherever
        -- Windower is installed, and know which version is loaded.
        -- Battle log lines since the last frame, recast timers, and for the
        -- current target: debuffs, what it's casting/readying, skillchain window.
        battle = battle.take_lines(),
        recasts = warmed_up and timed('recasts', battle.recasts) or nil,
        treasure = treasure.status(),
        inv = warmed_up and timed('inventory', inventory.frame) or nil,
        -- Temporary items (their own bag, tempitems.lua) and whether you're
        -- in your Mog House (Mog Safe, Storage and Locker moves, mhmove.lua).
        tmp = warmed_up and temp_items.frame() or nil,
        mh = mog_house.frame(),
        -- Game commands from the app: on or off, the last outcome, and a
        -- party invite waiting for an answer.
        gameCmd = game_commands.status(),
        autoLoot = auto_loot.status(),
        look = game_commands.look_frame(),
        -- EXP tracker, currencies and Records of Eminence (exptrack.lua,
        -- currency.lua, roe.lua): each changes only when something happens.
        xp = exp_tracker.frame(),
        cur = currency_tracker.frame(),
        curm = currency_menu.frame(),       -- every currency, as the game's menu lists them
        roe = roe_tracker.frame(),
        -- Crafting and the market (synthlog.lua, craftskills.lua, bagcount.lua,
        -- bazaarlog.lua, ahlist.lua): each only while it has something.
        syn = synth_log.frame(),
        csk = craft_skills.frame(),
        have = bag_count.frame(),
        baz = bazaar_log.frame(),
        ahl = ah_listings.frame(),
        -- Saved fights for the damage meter: mob levels from /check and defeats (fights.lua).
        fgt = fight_log.frame(),
        -- Live hits: your own hits one by one, and heals you gave an enemy (livehits.lua).
        lh = live_hits.frame(),
        -- 1.11.0: trusts you know (trustset.lua), the Raise you can cast (kowatch.lua),
        -- and time left in an instance (instancetimer.lua).
        tru = warmed_up and game_commands.trust_frame() or nil,
        tro = warmed_up and game_commands.trust_out_frame() or nil,
        kow = warmed_up and ko_watch.frame() or nil,
        itm = instance_timer.frame(),
        -- 1.12.0: quest and mission log, key items, learned spells for the Checklist (checklist.lua);
        -- only when one changes, and every 15 seconds.
        chk = checklist.frame(),
        -- Slow updates (over 50 ms), for the app's Menu > Slow updates (perfnotes.lua).
        perf = perf_notes.frame(),
        addonPath = windower.addon_path,
        ffxiPath = windower.ffxi_path,  -- the game's folder: the app reads item icons from its files
        addonVersion = _addon.version,
        counter = counter_data,
        chat = chat_buffer,
        level = playerData.level,
        zone = zoneName,
        zoneId = playerData.zoneId,
    }
    chat_buffer = {}

    if warmed_up then
        local tmob = windower.ffxi.get_mob_by_target('t')
        if tmob and tmob.id then
            status.targetInfo = battle.target_info(tmob.id)
            status.scWindow = battle.sc_window(tmob.id)
        end
    end

    if warmed_up then
        -- get_party() also reads live entity memory for each member -
        -- same reasoning as get_mob_by_target above.
        local party = timed('party', windower.ffxi.get_party)
        dot_scan.party = party          -- the map dots tell your party's claims apart with it (dotscan.lua)
        if party then
            for idx = 1, 5 do
                local memberData = build_party_member(party['p' .. idx])
                if memberData then
                    status.partyMembers[#status.partyMembers + 1] = memberData
                end
            end
        end
    end

    return status
end

function send_status()
    local now = os.clock()
    local secure = bridge.secure_required(host)

    if secure then
        if not client or not bridge.is_authenticated() then
            return
        end
    else
        if not connect_status_client() then
            return
        end
    end

    for k in pairs(send_parts) do send_parts[k] = nil end
    local payload = build_status()
    if not payload then
        return
    end
    if client and not secure and payload.charId and hello_sent_for ~= payload.charId then
        send_protocol_hello()
    end

    local encoded = timed('encoding', protocol_encode_frame, protocol_type_status, payload)
    if not encoded and json then
        encoded = json.encode(payload)
    end
    if not encoded then
        return
    end

    -- Byte-identical frames carry no new state, so normally skip the send
    -- to avoid spamming a quiet zone - but force one through periodically
    -- regardless, so a viewer app that's launched AFTER player state has
    -- already stabilized still gets data within full_status_interval
    -- seconds, instead of waiting indefinitely for something to change.
    local stale = (now - last_full_status) >= full_status_interval
    if encoded == last_sent_light_payload and not stale then
        return
    end

    if secure then
        local sealed = bridge.seal_frame(encoded)
        if not sealed then
            reject_connection('could not encrypt a status frame')
            return
        end
        local sent, sendErr = bridge.queue_send(client, sealed, bridge.max_out_buffer)
        if not sent then
            reject_connection(sendErr or 'send failed')
            return
        end
    else
        local ok, sendErr = status_client:send(encoded)
        if udp_send_debug_count < 5 then
            udp_send_debug_count = udp_send_debug_count + 1
            print(('MogWatch UDP DEBUG: send() to %s:%d returned %s (bytes=%s, err=%s)')
                :format(host, port, tostring(ok), tostring(ok), tostring(sendErr)))
        end
        if not ok then
            close_status_client()
            return
        end
    end

    last_sent_light_payload = encoded
    last_full_status = now
end

end }
