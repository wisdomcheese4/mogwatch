-- MogWatch addon: Settings, and the bridge handshake with the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Transport + settings setup
-- ---------------------------------------------------------------------------

json = create_json_encoder()
text_encoding = create_text_encoding_converter()
socket, socket_source = create_socket_transport()

res = (function()
    local ok, lib = pcall(require, 'resources')
    return ok and lib or nil
end)()

config = (function()
    local ok, lib = pcall(require, 'config')
    return ok and lib or nil
end)()

client = nil
command_debug_enabled = false
npc_debug_enabled = false
udp_send_debug_count = 0  -- caps the new UDP send diagnostic to 5 prints
status_client = nil
last_send = 0
send_interval = 0.2
player_valid_since = nil  -- os.clock() timestamp; nil until first seen valid
status_warmup_seconds = 3.0  -- grace period after login before touching
                                     -- entity/party memory (get_mob_by_target,
                                     -- get_party, nearby npc scanning) - these
                                     -- read live game memory directly, and
                                     -- doing so during the character-select-
                                     -- to-world transition (while that memory
                                     -- may still be mid-update) is suspected
                                     -- to be the actual cause of a game
                                     -- freeze/crash on load, not the network
                                     -- code itself
full_status_interval = 1.0
last_full_status = 0
max_udp_payload_size = 60000

default_host = '127.0.0.1'
default_port = 8099

local default_settings = {
    host = default_host,
    port = default_port,
    pair = '',
    -- The chat relay only shows modes listed here -- this is the actual
    -- gate for what appears at all. Defaults to real player-to-player chat
    -- channels (Say/Shout/Yell/Tell/Party/Linkshell/Emote), Unity,
    -- NPC dialogue (150/151) and mode 135 (the one "System" mode explicitly
    -- confirmed as fine) -- everything else stays hidden, including general
    -- "Message" (likely battle/combat text), and any other unidentified
    -- mode, even if it's labeled below for reference.
    -- Toggle with //mogwatch chatmode <N> on|off.
    chat_channel_modes = {
        [1] = true, [2] = true, [3] = true, [4] = true, [5] = true,
        [6] = true, [7] = true, [9] = true, [10] = true, [11] = true,
        [12] = true, [13] = true, [14] = true, [15] = true, [135] = true,
        [150] = true, [151] = true,
        [211] = true, [212] = true, [213] = true, [214] = true,
        [219] = true, [220] = true, [221] = true, [222] = true,
    },
    -- Display labels for chat mode numbers -- used whenever a mode is
    -- shown (per chat_channel_modes above), and also kept for modes that
    -- are deliberately NOT shown by default (System, NPC, Message) in case
    -- you ever want to opt one back in with //mogwatch chatmode <N> on.
    -- Pre-filled with Windower's font-color category table plus modes
    -- confirmed directly against real observed chat. Add more with
    -- //mogwatch chatname <N> <label> as you identify them.
    chat_mode_names = {
        [1] = 'Say',
        [2] = 'Shout',
        [3] = 'Yell',
        [4] = 'Tell',
        [5] = 'Party',
        [6] = 'Linkshell',
        [7] = 'Emote',
        [9] = 'Say',
        [10] = 'Shout',
        [11] = 'Yell',
        [12] = 'Tell',
        [13] = 'Party',
        [14] = 'Linkshell',
        [15] = 'Emote',
        [17] = 'Message',
        [135] = 'System',
        [142] = 'NPC',
        [150] = 'NPC',
        [151] = 'NPC',
        [211] = 'Unity',
        [212] = 'Unity',
        [213] = 'Linkshell2',
        [214] = 'Linkshell2',
        [219] = 'Assist (J)',
        [220] = 'Assist (J)',
        [221] = 'Assist (E)',
        [222] = 'Assist (E)',
    },
}

settings = config and config.load(default_settings) or default_settings

host = (type(settings.host) == 'string' and #settings.host > 0)
    and settings.host or default_host
port = tonumber(settings.port) or default_port
if port < 1 or port > 65535 then
    port = default_port
end
-- Port 8080 was found to be specifically intercepted on at least one
-- real setup (something on the system silently dropped UDP traffic to
-- it, even with general loopback UDP and other ports working fine) -
-- 8099 is now the default for new installs, but anyone with an old
-- settings.xml still has 8080 saved explicitly, which would otherwise
-- keep silently overriding the new default forever. Treat that specific
-- stale value as needing an upgrade, the same way as if no port had
-- been saved at all.
if port == 8080 then
    port = default_port
    if config then
        settings.port = port
        pcall(function() settings:save() end)
    end
end

was_connected = false
last_command_connect_attempt = 0
command_connect_interval = 1.0

max_command_length = 512
max_commands_per_frame = 20
max_command_buffer_size = 65536
command_receive_buffer = ''

last_sent_light_payload = nil

-- Chat relay: lines captured since the last status frame, cleared once
-- read by build_status. incoming/outgoing text events already hand us
-- UTF-8 text (Windower converts from Shift-JIS before these fire), so no
-- extra encoding work is needed here.
chat_buffer = {}
chat_buffer_max = 50
chat_debug_enabled = false
buff_debug_enabled = false

if config and settings.pair and settings.pair ~= '' then
    bridge.set_pairing_code(settings.pair)
end
;(function()

bridge.pairing_code = nil
bridge.secret = nil
bridge.session = nil

local bridge_auth_context = 'mogwatch-auth-v1'
local bridge_session_info = 'mogwatch-session-v2'
local bridge_nonce_length = 16
local bridge_counter_length = 8
local bridge_tag_length = 16
local bridge_direction_app_to_addon = 1
local bridge_direction_addon_to_app = 2

function bridge.is_loopback_host(address)
    if type(address) ~= 'string' then
        return false
    end
    return address == 'localhost' or address:sub(1, 4) == '127.'
end

-- Loopback is only reachable from this machine, so it keeps the original
-- plaintext bridge (Winlator, or a USB cable set up with `adb reverse`).
-- Anything else is reachable from the network and must be paired.
function bridge.secure_required(address)
    return not bridge.is_loopback_host(address)
end

function bridge.set_pairing_code(code)
    if code == nil or code == '' then
        bridge.pairing_code = nil
        bridge.secret = nil
        return true
    end

    local normalized = bridge.crypto.normalize_pairing_code(code)
    if not normalized then
        return false, 'a pairing code is 20 letters and digits'
    end

    local secret = bridge.crypto.secret_from_pairing_code(normalized)
    if not secret then
        return false, 'crypto unavailable: ' .. bridge.crypto.unavailable_reason()
    end

    bridge.pairing_code = normalized
    bridge.secret = secret
    return true
end

local function bridge_encode_counter(value)
    local bytes = {}
    for index = bridge_counter_length, 1, -1 do
        bytes[index] = string.char(value % 256)
        value = math.floor(value / 256)
    end
    return table.concat(bytes)
end

local function bridge_decode_counter(data)
    local value = 0
    for index = 1, bridge_counter_length do
        value = value * 256 + data:byte(index)
    end
    return value
end

-- The stream nonce is direction || counter, so the two directions can never
-- reuse a nonce under one session key.
local function bridge_stream_nonce(direction, counterBytes)
    return protocol_encode_uint32_be(direction) .. counterBytes
end

-- What the tag covers: the frame header and the counter. The counter picks the
-- keystream, so leaving it out would let it be altered without invalidating
-- the tag.
local function bridge_associated_data(header, counterBytes)
    return header .. counterBytes
end

local function bridge_proof(role, appNonceHex, addonNonceHex)
    -- Each side signs the peer's nonce first, so the two proofs are distinct
    -- messages and neither can be reflected back as the other.
    local message
    if role == 'app' then
        message = bridge_auth_context .. '|app|' .. addonNonceHex .. '|' .. appNonceHex
    else
        message = bridge_auth_context .. '|addon|' .. appNonceHex .. '|' .. addonNonceHex
    end
    return bridge.crypto.hmac_sha256(bridge.secret, message)
end

function bridge.reset_session()
    bridge.session = nil
    bridge.out_buffer = ''
end

-- Returns the challenge frame to send, or nil plus a reason the bridge cannot
-- come up secured.
function bridge.begin_session()
    bridge.reset_session()

    if not bridge.crypto.is_available() then
        return nil, 'encryption unavailable (' .. bridge.crypto.unavailable_reason() .. ')'
    end
    if not bridge.secret then
        return nil, 'no pairing code set. Use //mogwatch pair <code>'
    end

    local nonce = bridge.crypto.random_bytes(bridge_nonce_length)
    if not nonce then
        return nil, 'could not generate a random nonce'
    end

    bridge.session = {
        addon_nonce = bridge.crypto.to_hex(nonce),
        app_nonce = nil,
        send = nil,
        receive = nil,
        authenticated = false,
        send_counter = 0,
        last_received_counter = -1,
    }

    return protocol_encode_frame(bridge.type_auth_challenge, {
        protocol = 'mogwatch',
        version = protocol_version,
        role = 'addon',
        nonce = bridge.session.addon_nonce,
    })
end

-- Four keys, not two: each direction gets its own encryption and MAC key.
-- Sharing a MAC key between directions would let a frame be reflected back at
-- its sender and still authenticate, since the header and counter it covers
-- are identical either way.
local function bridge_direction_keys(salt, direction)
    local material = bridge.crypto.hkdf_sha256(
        bridge.secret, salt, bridge_session_info .. '|' .. direction, 64)
    return { encryption = material:sub(1, 32), mac = material:sub(33, 64) }
end

local function bridge_derive_session_key()
    local session = bridge.session
    local salt = bridge.crypto.from_hex(session.app_nonce)
        .. bridge.crypto.from_hex(session.addon_nonce)

    local appToAddon = bridge_direction_keys(salt, 'app-to-addon')
    local addonToApp = bridge_direction_keys(salt, 'addon-to-app')
    if not appToAddon or not addonToApp then
        return false
    end

    session.send = addonToApp
    session.receive = appToAddon
    return true
end

local function bridge_handle_challenge(frame)
    local session = bridge.session
    if not session or session.app_nonce then
        return nil, nil, 'unexpected challenge'
    end

    local payload = frame.payload
    if type(payload) ~= 'table' or payload.role ~= 'app' then
        return nil, nil, 'unexpected peer role'
    end

    local nonce = payload.nonce
    if type(nonce) ~= 'string' then
        return nil, nil, 'missing nonce'
    end
    local nonceBytes = bridge.crypto.from_hex(nonce)
    if not nonceBytes or #nonceBytes ~= bridge_nonce_length then
        return nil, nil, 'malformed nonce'
    end

    session.app_nonce = nonce
    if not bridge_derive_session_key() then
        return nil, nil, 'could not derive the session key'
    end

    -- The app proves itself first, and nothing it sent is acted on until this
    -- check passes.
    local expected = bridge_proof('app', session.app_nonce, session.addon_nonce)
    local provided = bridge.crypto.from_hex(payload.proof or '')
    if not provided or not bridge.crypto.constant_time_equals(provided, expected) then
        return nil, nil, 'the app failed to prove the pairing code'
    end

    session.authenticated = true
    local reply = protocol_encode_frame(bridge.type_auth_response, {
        proof = bridge.crypto.to_hex(
            bridge_proof('addon', session.app_nonce, session.addon_nonce)),
    })
    return reply, nil, nil
end

-- Wraps a complete plaintext frame in a sealed frame.
function bridge.seal_frame(innerFrame)
    local session = bridge.session
    if not session or not session.authenticated or not session.send then
        return nil
    end

    local counter = session.send_counter
    session.send_counter = counter + 1
    local counterBytes = bridge_encode_counter(counter)

    local payloadLength = bridge_counter_length + #innerFrame + bridge_tag_length
    local header = bridge.sealed_header(payloadLength)
    local ok, sealed = pcall(bridge.crypto.seal,
        session.send.encryption,
        session.send.mac,
        bridge_stream_nonce(bridge_direction_addon_to_app, counterBytes),
        bridge_associated_data(header, counterBytes),
        innerFrame)
    if not ok or not sealed then
        return nil
    end

    return header .. counterBytes .. sealed
end

local function bridge_open_frame(payload)
    local session = bridge.session
    if not session or not session.authenticated or not session.receive then
        return nil, 'not authenticated'
    end
    if #payload < bridge_counter_length + bridge_tag_length then
        return nil, 'sealed frame is truncated'
    end

    local counterBytes = payload:sub(1, bridge_counter_length)
    local counter = bridge_decode_counter(counterBytes)
    -- Strictly increasing: a captured frame cannot be replayed, and a
    -- reordered one is dropped rather than applied out of order.
    if counter <= session.last_received_counter then
        return nil, 'replayed frame'
    end

    local header = bridge.sealed_header(#payload)
    local plaintext = bridge.crypto.open(
        session.receive.encryption,
        session.receive.mac,
        bridge_stream_nonce(bridge_direction_app_to_addon, counterBytes),
        bridge_associated_data(header, counterBytes),
        payload:sub(bridge_counter_length + 1))
    if not plaintext then
        return nil, 'frame failed authentication'
    end

    session.last_received_counter = counter
    local inner = protocol_decode_frame(plaintext)
    if not inner or inner.messageType == bridge.type_sealed then
        return nil, 'malformed inner frame'
    end
    return inner, nil
end

-- Feeds one received frame to the session.
--
-- Returns (reply, inner, err). A non-nil err means the peer is not who it
-- claims to be and the caller must drop the connection; nothing from a failed
-- frame is ever executed.
function bridge.process_frame(messageType, frameData)
    local ok, reply, inner, err = pcall(bridge.process_frame_unguarded,
        messageType, frameData)
    if not ok then
        return nil, nil, 'frame handling failed: ' .. tostring(reply)
    end
    return reply, inner, err
end

function bridge.process_frame_unguarded(messageType, frameData)
    local session = bridge.session
    if not session then
        return nil, nil, 'no session'
    end

    if not session.authenticated then
        if messageType ~= bridge.type_auth_challenge then
            return nil, nil, 'traffic before the handshake finished'
        end
        local frame = protocol_decode_frame(frameData)
        if not frame then
            return nil, nil, 'malformed challenge'
        end
        return bridge_handle_challenge(frame)
    end

    if messageType ~= bridge.type_sealed then
        return nil, nil, 'unsealed frame on a paired connection'
    end

    local inner, err = bridge_open_frame(frameData:sub(protocol_header_size + 1))
    if not inner then
        return nil, nil, err
    end
    return nil, inner, nil
end

function bridge.is_authenticated()
    return bridge.session ~= nil and bridge.session.authenticated
end

-- Sealed frames have to reach the app whole and in order: a partial write
-- would desynchronize the stream and the app would drop the link. A
-- non-blocking socket can accept less than it is given, so anything unsent is
-- held here and flushed on the next tick.
bridge.out_buffer = ''

-- A full status frame with entity data runs to tens of kilobytes, so the
-- outbound buffer is sized well above one frame while still bounding how far
-- behind a stalled app may put us.
bridge.max_out_buffer = 262144

-- Frame ceiling for the sealed TCP path, comfortably inside max_out_buffer so
-- a single full frame never trips the backpressure check on its own.
bridge.max_tcp_payload = 131072

function bridge.flush_send(sock, limit)
    if bridge.out_buffer == '' then
        return true
    end
    if not sock then
        return false, 'not connected'
    end

    local pending = bridge.out_buffer
    -- A raising socket must not abort the frame callback: Ashita unloads an
    -- addon whose event handler errors, and losing the bridge is a better
    -- outcome than losing the addon mid-fight.
    local called, sent, err, partial = pcall(sock.send, sock, pending)
    if not called then
        return false, 'send failed: ' .. tostring(sent)
    end
    local count = tonumber(sent) or tonumber(partial) or 0
    if count > 0 then
        bridge.out_buffer = pending:sub(count + 1)
    end

    if not sent then
        -- A socket that is merely full is not an error; retry next tick.
        if err == 'timeout' or err == 'wantwrite' then
            if limit and #bridge.out_buffer > limit then
                return false, 'the app stopped reading'
            end
            return true
        end
        return false, err or 'send failed'
    end
    return true
end

function bridge.queue_send(sock, data, limit)
    if limit and (#bridge.out_buffer + #data) > limit then
        return false, 'the app stopped reading'
    end
    bridge.out_buffer = bridge.out_buffer .. data
    return bridge.flush_send(sock, limit)
end

end)()

end }
