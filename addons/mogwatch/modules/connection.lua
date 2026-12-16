-- MogWatch addon: Connecting to the app, and commands typed in the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Connection management (mirrors the Ashita addon's bridge lifecycle)
-- ---------------------------------------------------------------------------

function close_connection()
    if client then
        pcall(function() client:close() end)
        client = nil
    end
    command_receive_buffer = ''
    bridge.reset_session()
end

function bridge.reset_sent_state()
    last_sent_light_payload = nil
    -- Force the next frame to be a full one rather than waiting out the
    -- interval, so a reconnecting app gets fresh data immediately.
    last_full_status = 0
end

function close_status_client()
    if status_client then
        pcall(function() status_client:close() end)
        status_client = nil
    end
    bridge.reset_sent_state()
end

function save_bridge_settings()
    if not config then
        return
    end
    settings.host = host
    settings.port = port
    settings.pair = bridge.pairing_code or ''
    pcall(function() settings:save() end)
end

function apply_bridge_target(new_host, new_port)
    local previous_host = host
    host = new_host or host
    port = new_port or port
    save_bridge_settings()
    close_connection()
    close_status_client()
    was_connected = false

    if new_host and new_host ~= previous_host and bridge.secure_required(new_host) then
        if not bridge.secret then
            print('MogWatch addon: this is a network address and needs pairing. '
                .. 'Run //mogwatch pair <code> with the code from the app.')
        end
    end
end

function connect_status_client()
    if status_client then
        return true
    end
    -- Status rides the authenticated TCP session on a network bridge. UDP is
    -- connectionless and unauthenticated, so it stays on loopback only.
    if bridge.secure_required(host) then
        return false
    end
    if not socket or not socket.udp then
        return false
    end

    local s = socket.udp()
    if not s then
        return false
    end

    if s.settimeout then
        pcall(function() s:settimeout(0) end)
    end

    local ok = nil
    if s.setpeername then
        ok = s:setpeername(host, port)
    end
    if not ok then
        pcall(function() s:close() end)
        return false
    end

    status_client = s
    return true
end

-- The hello also says which character this game window is playing, so
-- the app can send each character's commands to the right window when
-- several are connected. Sent again once the character is known (or
-- changes), since the connection can come up before you're logged in.
hello_sent_for = nil

function send_protocol_hello()
    if not client or not client.send then
        return
    end

    local hello = {
        protocol = 'mogwatch',
        version = protocol_version,
    }
    local ok, player = pcall(windower.ffxi.get_player)
    if ok and player and player.id and player.name and player.name ~= '' then
        hello.charId = player.id
        hello.charName = player.name
    end
    local frame = protocol_encode_frame(protocol_type_hello, hello)
    if frame then
        pcall(function() client:send(frame) end)
        hello_sent_for = hello.charId
    end
end

last_connect_diag = nil
local function report_connect_diag(msg)
    if msg ~= last_connect_diag then
        last_connect_diag = msg
        print('MogWatch addon: ' .. msg)
    end
end

-- Finishes setting up a socket that has just successfully connected,
-- whether that happened immediately or after being polled across
-- several frames. Factored out so both paths in connect_client() below
-- share the exact same post-connect logic.
local function finish_connect(s)
    s:settimeout(0)
    client = s
    command_receive_buffer = ''

    if bridge.secure_required(host) then
        local challenge, err = bridge.begin_session()
        if not challenge then
            if bridge.last_error ~= err then
                bridge.last_error = err
                print(('MogWatch addon: cannot pair with %s:%d: %s.'):format(host, port, err))
            end
            close_connection()
            return false
        end
        local sent = bridge.queue_send(s, challenge, bridge.max_out_buffer)
        if not sent then
            close_connection()
            return false
        end
        bridge.last_error = nil
        return true
    end

    send_protocol_hello()
    if not was_connected then
        print(('MogWatch addon: connected to app on %s:%d.'):format(host, port))
        was_connected = true
    end
    return true
end

local pending_connect_socket = nil
local pending_connect_start = 0

function connect_client()
    if client then
        return true
    end

    -- Poll an already-in-progress non-blocking connect. A 0 timeout on
    -- select() returns immediately either way (that's what makes this
    -- safe to call every frame) - this replaces an earlier version that
    -- called select() with a 1 SECOND timeout instead. That sounds like
    -- a reasonable bound, but it isn't safe to block for even a bounded
    -- amount of time inside a per-frame render callback: it was stealing
    -- a full second of wall-clock time on EVERY frame for as long as
    -- nothing was listening, which is effectively ~1 FPS - completely
    -- indistinguishable from a freeze, and confirmed by the CONNTIMING
    -- diagnostic output showing exactly this pattern repeating forever.
    -- Spreading the same 1-second budget across many non-blocking polls
    -- (one per frame, each effectively instant) fixes this properly.
    if pending_connect_socket then
        local s = pending_connect_socket
        local elapsed = os.clock() - pending_connect_start
        local _, writable = socket.select(nil, { s }, 0)
        if writable and #writable > 0 then
            pending_connect_socket = nil
            print(('MogWatch RETRYDEBUG: connect succeeded at t=%.3f'):format(os.clock()))
            return finish_connect(s)
        elseif elapsed >= 1.0 then
            print(('MogWatch RETRYDEBUG: pending attempt timed out at t=%.3f'):format(os.clock()))
            report_connect_diag('command channel: connect timed out waiting for a response.')
            pcall(function() s:close() end)
            pending_connect_socket = nil
        end
        return false
    end

    if not socket then
        report_connect_diag('command channel: socket library not available at all.')
        return false
    end
    if not socket.tcp then
        report_connect_diag('command channel: socket.tcp is not available in this environment '
            .. '(only UDP may be supported here).')
        return false
    end
    if not socket.select then
        report_connect_diag('command channel: this transport has no select() to poll a '
            .. 'non-blocking connect with - treating as unsupported rather than risking a hang.')
        return false
    end

    local now = os.clock()
    if (now - last_command_connect_attempt) < command_connect_interval then
        return false
    end
    last_command_connect_attempt = now
    print(('MogWatch RETRYDEBUG: starting a fresh connect attempt at t=%.3f'):format(now))

    local s = socket.tcp()
    if not s then
        report_connect_diag('command channel: socket.tcp() returned nil.')
        return false
    end

    s:settimeout(0)
    local ok, err = s:connect(host, port)

    if ok then
        return finish_connect(s)
    end

    if err ~= 'timeout' then
        report_connect_diag(('command channel: connect to %s:%d failed: %s')
            :format(host, port, tostring(err)))
        pcall(function() s:close() end)
        return false
    end

    -- Genuinely in progress - store it and poll on subsequent frames
    -- above, rather than waiting inside this one.
    pending_connect_socket = s
    pending_connect_start = now
    return false
end

-- Runs text typed/composed in the app exactly as if the player had typed it
-- into the FFXI chat box: slash commands, tells, party chat, macros bound to
-- text, all of it. This is simpler than the Ashita addon's approach (which
-- has to simulate key presses for macro-bar execution) because Windower can
-- hand a line straight to the chat input.
local function queue_game_command(command)
    if type(command) ~= 'string' then
        return
    end

    command = command:gsub('^%s+', ''):gsub('%s+$', '')
    if command == '' or #command > max_command_length then
        return
    end

    -- Chat, equip, use, invites and lockstyle from the app: checked (PIN,
    -- local network) and turned into a slash command in modules/gamecmd.lua.
    if game_commands.handle_line(command) then
        return
    end
    -- The app asking for the currency lists (modules/currencymenu.lua): read only.
    if currency_menu and currency_menu.handle_line(command) then
        return
    end
    -- Other read-only requests from the app (bag counts for the recipe lookup: bagcount.lua).
    for _, handle in ipairs(app_requests or {}) do
        if handle(command) then return end
    end
    -- Anything else runs only if it's one of MogWatch's own commands.
    if not game_commands.plain_allowed(command) then
        if command_debug_enabled or not refused_note_shown then
            refused_note_shown = true
            print('MogWatch addon: ignored a line from the app that is not a MogWatch command '
                .. '(game commands go through the PIN-checked path).')
        end
        return
    end

    if command_debug_enabled then
        print('MogWatch CMDDEBUG: about to chat.input: ' .. command)
    end

    if text_encoding then
        command = text_encoding.utf8_to_shiftjis(command)
    end

    local ok, err = pcall(function() windower.chat.input(command) end)
    if not ok then
        print('MogWatch addon: chat.input failed for command "' .. command .. '": ' .. tostring(err))
    elseif command_debug_enabled then
        print('MogWatch CMDDEBUG: chat.input call completed without error.')
    end
end
local function queue_protocol_command_payload(payload)
    local queued = 0
    if type(payload) == 'string' then
        queue_game_command(payload)
        return 1
    end
    if type(payload) ~= 'table' then
        return 0
    end

    for index = 1, #payload do
        if type(payload[index]) == 'string' then
            queue_game_command(payload[index])
            queued = queued + 1
            if queued >= max_commands_per_frame then
                return queued
            end
        end
    end
    return queued
end

-- Drops the link and says why. On a paired bridge every failure here means
-- the peer is not the app we paired with, so nothing from the frame runs.
-- Ashita unloads an addon whose event handler raises. Nothing the bridge does
-- is worth that, so its two entry points run under this: report the error once
-- and drop the connection, then let the normal retry bring it back.
function bridge.guard_tick(label, fn)
    local ok, err = pcall(fn)
    if ok then
        return
    end

    local text = tostring(err)
    if bridge.last_tick_error ~= text then
        bridge.last_tick_error = text
        print(('MogWatch addon: bridge error in %s: %s'):format(label, text))
        print('MogWatch addon: the connection was dropped and will retry. '
            .. 'Please report this message.')
    end
    was_connected = false
    pcall(close_connection)
end

function reject_connection(reason)
    -- The addon retries every second, so an unchanging cause would otherwise
    -- fill the console once a second and read like the addon malfunctioning.
    if bridge.last_reject_reason ~= reason then
        bridge.last_reject_reason = reason
        print(('MogWatch addon: dropped the connection to %s:%d (%s).')
            :format(host, port, reason))
        if reason:find('prove the pairing code', 1, true) then
            print('MogWatch addon: the code here does not match the app. '
                .. 'Re-enter it with //mogwatch pair <code from the app>.')
        end
    end
    was_connected = false
    close_connection()
end
local function process_command_receive_buffer()
    local processed = 0
    local secure = bridge.secure_required(host)

    while processed < max_commands_per_frame and #command_receive_buffer > 0 do
        if not protocol_buffer_has_magic_prefix(command_receive_buffer) then
            if secure then
                reject_connection('plaintext data on a paired link')
                return processed
            end

            local newline = command_receive_buffer:find('\n', 1, true)
            if not newline then
                if #command_receive_buffer > max_command_buffer_size then
                    command_receive_buffer = ''
                end
                return processed
            end

            local line = command_receive_buffer:sub(1, newline - 1):gsub('\r$', '')
            command_receive_buffer = command_receive_buffer:sub(newline + 1)
            if command_debug_enabled then
                print('MogWatch CMDDEBUG: extracted plain-text line: "' .. line .. '"')
            end
            queue_game_command(line)
            processed = processed + 1
        else
            if #command_receive_buffer < protocol_header_size then
                return processed
            end

            local frameVersion = command_receive_buffer:byte(4)
            local messageType = command_receive_buffer:byte(5)
            local knownType = messageType == protocol_type_status
                or messageType == protocol_type_command
                or messageType == protocol_type_hello
                or messageType == bridge.type_auth_challenge
                or messageType == bridge.type_auth_response
                or messageType == bridge.type_sealed

            if frameVersion ~= protocol_version or not knownType then
                if secure then
                    reject_connection('unsupported frame')
                    return processed
                end

                local newline = command_receive_buffer:find('\n', 1, true)
                if not newline then
                    return processed
                end

                local line = command_receive_buffer:sub(1, newline - 1):gsub('\r$', '')
                command_receive_buffer = command_receive_buffer:sub(newline + 1)
                queue_game_command(line)
                processed = processed + 1
            else
                local payloadLength = protocol_decode_uint32_be(command_receive_buffer, 7)
                if not payloadLength or payloadLength > protocol_max_payload_size then
                    if secure then
                        reject_connection('impossible frame length')
                    else
                        command_receive_buffer = ''
                    end
                    return processed
                end

                local frameLength = protocol_header_size + payloadLength
                if #command_receive_buffer < frameLength then
                    return processed
                end

                local frameData = command_receive_buffer:sub(1, frameLength)
                command_receive_buffer = command_receive_buffer:sub(frameLength + 1)

                if secure then
                    local wasAuthenticated = bridge.is_authenticated()
                    local reply, inner, err = bridge.process_frame(messageType, frameData)
                    if err then
                        reject_connection(err)
                        return processed
                    end
                    if reply and client then
                        local sent, sendErr = bridge.queue_send(
                            client, reply, bridge.max_out_buffer)
                        if not sent then
                            reject_connection(sendErr or 'send failed')
                            return processed
                        end
                    end
                    if not wasAuthenticated and bridge.is_authenticated() then
                        bridge.last_reject_reason = nil
                        bridge.last_tick_error = nil
                        bridge.reset_sent_state()
                        if not was_connected then
                            print(('MogWatch addon: paired with app on %s:%d (encrypted).')
                                :format(host, port))
                            was_connected = true
                        end
                    end
                    if inner and inner.messageType == protocol_type_command then
                        processed = processed + queue_protocol_command_payload(inner.payload)
                    end
                else
                    local frame = protocol_decode_frame(frameData)
                    if frame and frame.messageType == protocol_type_command then
                        processed = processed + queue_protocol_command_payload(frame.payload)
                    end
                end
            end
        end
    end
    return processed
end

function receive_commands()
    if not client then
        connect_client()
    end
    if not client or not client.receive then
        return
    end

    if client and bridge.secure_required(host) and bridge.out_buffer ~= '' then
        local flushed, flushErr = bridge.flush_send(client, bridge.max_out_buffer)
        if not flushed then
            reject_connection(flushErr or 'send failed')
            return
        end
    end

    -- Processing can drop the connection: a frame that fails to authenticate
    -- closes it and clears `client`. Every call below therefore re-checks it
    -- before touching the socket again.
    local processed = process_command_receive_buffer()
    if not client or processed >= max_commands_per_frame then
        return
    end

    for _ = 1, max_commands_per_frame do
        if not client then
            return
        end

        local chunk, err, partial = client:receive(4096)
        local data = chunk
        if (not data or data == '') and type(partial) == 'string' and #partial > 0 then
            data = partial
        end

        if command_debug_enabled and data and #data > 0 then
            print(('MogWatch CMDDEBUG: received %d raw bytes: %s'):format(#data, data))
        end

        if data and #data > 0 then
            command_receive_buffer = command_receive_buffer .. data
            if #command_receive_buffer > max_command_buffer_size then
                command_receive_buffer = ''
                return
            end
            processed = processed + process_command_receive_buffer()
            if not client or processed >= max_commands_per_frame then
                return
            end
        else
            local disposition = bridge.classify_receive_error(err)
            if disposition == 'closed' then
                -- A clean hangup is ordinary, so it reconnects without comment.
                was_connected = false
                close_connection()
            elseif disposition == 'failed' then
                reject_connection(err)
            end
            return
        end
    end
end

end }
