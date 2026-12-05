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
--                 relay, exp tracking, ctrl+arrow subtarget paging.
--   Each of these needs its own Windower packet/memory work (see the
--   comments near build_status() below for exactly where to extend this
--   file).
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
_addon.version = '1.3.0'
_addon.commands = {'mogwatch', 'counter', 'cnt'}

local function create_text_encoding_converter()
    local ffiOk, ffi = pcall(require, 'ffi')
    if not ffiOk then
        return nil
    end

    pcall(ffi.cdef, [[
        int MultiByteToWideChar(unsigned int CodePage, unsigned int dwFlags, const char* lpMultiByteStr, int cbMultiByte, wchar_t* lpWideCharStr, int cchWideChar);
        int WideCharToMultiByte(unsigned int CodePage, unsigned int dwFlags, const wchar_t* lpWideCharStr, int cchWideChar, char* lpMultiByteStr, int cbMultiByte, const char* lpDefaultChar, int* lpUsedDefaultChar);
    ]])

    local code_page = {
        utf8 = 65001,
        shiftjis = 932,
    }

    local function convert_string(input, codepage_from, codepage_to)
        if type(input) ~= 'string' or input == '' then
            return input
        end

        local ok, converted = pcall(function()
            local input_buffer = ffi.new('char[?]', #input + 1)
            ffi.copy(input_buffer, input)

            local wide_length = ffi.C.MultiByteToWideChar(codepage_from, 0, input_buffer, -1, nil, 0)
            if wide_length <= 0 then
                return input
            end

            local wide_buffer = ffi.new('wchar_t[?]', wide_length)
            if ffi.C.MultiByteToWideChar(codepage_from, 0, input_buffer, -1, wide_buffer, wide_length) <= 0 then
                return input
            end

            local output_length = ffi.C.WideCharToMultiByte(codepage_to, 0, wide_buffer, -1, nil, 0, nil, nil)
            if output_length <= 0 then
                return input
            end

            local output_buffer = ffi.new('char[?]', output_length)
            if ffi.C.WideCharToMultiByte(codepage_to, 0, wide_buffer, -1, output_buffer, output_length, nil, nil) <= 0 then
                return input
            end

            return ffi.string(output_buffer)
        end)

        if ok and type(converted) == 'string' then
            return converted
        end

        return input
    end

    return {
        shiftjis_to_utf8 = function(input)
            return convert_string(input, code_page.shiftjis, code_page.utf8)
        end,
        utf8_to_shiftjis = function(input)
            return convert_string(input, code_page.utf8, code_page.shiftjis)
        end,
    }
end

local text_encoding = nil

local function is_valid_utf8(input)
    if type(input) ~= 'string' then
        return false
    end

    local index = 1
    local length = #input
    while index <= length do
        local byte = input:byte(index)
        local extra = 0
        local min_codepoint = 0
        local codepoint = 0

        if byte <= 0x7F then
            index = index + 1
        elseif byte >= 0xC2 and byte <= 0xDF then
            extra = 1
            min_codepoint = 0x80
            codepoint = byte - 0xC0
        elseif byte >= 0xE0 and byte <= 0xEF then
            extra = 2
            min_codepoint = 0x800
            codepoint = byte - 0xE0
        elseif byte >= 0xF0 and byte <= 0xF4 then
            extra = 3
            min_codepoint = 0x10000
            codepoint = byte - 0xF0
        else
            return false
        end

        if extra > 0 then
            if index + extra > length then
                return false
            end

            for offset = 1, extra do
                local continuation = input:byte(index + offset)
                if continuation < 0x80 or continuation > 0xBF then
                    return false
                end
                codepoint = (codepoint * 0x40) + (continuation - 0x80)
            end

            if codepoint < min_codepoint or codepoint > 0x10FFFF or
                (codepoint >= 0xD800 and codepoint <= 0xDFFF) then
                return false
            end
            index = index + extra + 1
        end
    end

    return true
end

local function shiftjis_to_utf8_if_needed(input)
    if type(input) ~= 'string' or input == '' then
        return input
    end
    if is_valid_utf8(input) then
        return input
    end
    if text_encoding then
        return text_encoding.shiftjis_to_utf8(input)
    end
    return input
end

local function create_json_encoder()
    local ok, json = pcall(require, 'json')
    if ok and json and json.encode then
        return json
    end

    ok, json = pcall(require, 'cjson')
    if ok and json and json.encode then
        return json
    end

    local function escape_string(value)
        return '"' .. tostring(value):gsub('[%z\1-\31\\"]', function(c)
            local escapes = {
                ['\\'] = '\\\\',
                ['"'] = '\\"',
                ['\b'] = '\\b',
                ['\f'] = '\\f',
                ['\n'] = '\\n',
                ['\r'] = '\\r',
                ['\t'] = '\\t',
            }
            return escapes[c] or string.format('\\u%04x', c:byte())
        end) .. '"'
    end

    local encode
    encode = function(value)
        local valueType = type(value)
        if valueType == 'nil' then
            return 'null'
        end
        if valueType == 'boolean' then
            return tostring(value)
        end
        if valueType == 'number' then
            return tostring(value)
        end
        if valueType == 'string' then
            return escape_string(value)
        end
        if valueType == 'table' then
            local isArray = true
            local count = 0
            for key, _ in pairs(value) do
                count = count + 1
                if type(key) ~= 'number' then
                    isArray = false
                end
            end

            local parts = {}
            if isArray then
                for index = 1, count do
                    table.insert(parts, encode(value[index]))
                end
                return '[' .. table.concat(parts, ',') .. ']'
            end

            for key, item in pairs(value) do
                table.insert(parts, escape_string(key) .. ':' .. encode(item))
            end
            return '{' .. table.concat(parts, ',') .. '}'
        end

        return 'null'
    end

    return { encode = encode }
end

protocol_magic = 'MOG'
protocol_version = 1
protocol_header_size = 10
protocol_max_payload_size = 1024 * 1024
protocol_type_status = 1
protocol_type_command = 2
protocol_type_hello = 3
ashita_command_mode_typed = (type(CommandMode) == 'table' and CommandMode.Typed) or 1
ashita_command_mode_macro = (type(CommandMode) == 'table' and CommandMode.Macro) or 2
protocol_value_null = 0
protocol_value_false = 1
protocol_value_true = 2
protocol_value_positive_int = 3
protocol_value_negative_int = 4
protocol_value_float = 5
protocol_value_string = 6
protocol_value_list = 7
protocol_value_map = 8

local function protocol_encode_varuint(value)
    value = math.floor(tonumber(value) or 0)
    if value < 0 then
        value = 0
    end

    local bytes = {}
    repeat
        local byte = value % 128
        value = math.floor(value / 128)
        if value > 0 then
            byte = byte + 128
        end
        bytes[#bytes + 1] = string.char(byte)
    until value == 0
    return table.concat(bytes)
end

local function protocol_encode_string_payload(value)
    value = tostring(value or '')
    return protocol_encode_varuint(#value) .. value
end

local function protocol_is_array(value)
    local count = 0
    local maxIndex = 0
    for key, _ in pairs(value) do
        if type(key) ~= 'number' or key < 1 or key ~= math.floor(key) then
            return false, 0
        end
        count = count + 1
        if key > maxIndex then
            maxIndex = key
        end
    end
    return count == maxIndex, maxIndex
end

local protocol_encode_value
protocol_encode_value = function(value)
    local valueType = type(value)
    if valueType == 'nil' then
        return string.char(protocol_value_null)
    end
    if valueType == 'boolean' then
        return string.char(value and protocol_value_true or protocol_value_false)
    end
    if valueType == 'number' then
        if value == math.floor(value) then
            if value < 0 then
                return string.char(protocol_value_negative_int) .. protocol_encode_varuint(-value)
            end
            return string.char(protocol_value_positive_int) .. protocol_encode_varuint(value)
        end
        return string.char(protocol_value_float) .. protocol_encode_string_payload(tostring(value))
    end
    if valueType == 'string' then
        return string.char(protocol_value_string) .. protocol_encode_string_payload(value)
    end
    if valueType == 'table' then
        local isArray, length = protocol_is_array(value)
        local parts = {}
        if isArray then
            parts[#parts + 1] = string.char(protocol_value_list)
            parts[#parts + 1] = protocol_encode_varuint(length)
            for index = 1, length do
                parts[#parts + 1] = protocol_encode_value(value[index])
            end
            return table.concat(parts)
        end

        local count = 0
        for _, _ in pairs(value) do
            count = count + 1
        end
        parts[#parts + 1] = string.char(protocol_value_map)
        parts[#parts + 1] = protocol_encode_varuint(count)
        for key, item in pairs(value) do
            parts[#parts + 1] = protocol_encode_string_payload(tostring(key))
            parts[#parts + 1] = protocol_encode_value(item)
        end
        return table.concat(parts)
    end

    return string.char(protocol_value_null)
end

local function protocol_encode_uint32_be(value)
    value = math.floor(tonumber(value) or 0)
    local b1 = math.floor(value / 16777216) % 256
    local b2 = math.floor(value / 65536) % 256
    local b3 = math.floor(value / 256) % 256
    local b4 = value % 256
    return string.char(b1, b2, b3, b4)
end

local function protocol_decode_uint32_be(data, index)
    local b1, b2, b3, b4 = data:byte(index, index + 3)
    if not b4 then
        return nil
    end
    return ((b1 * 256 + b2) * 256 + b3) * 256 + b4
end

local function protocol_encode_frame(messageType, payload)
    local encodedPayload = protocol_encode_value(payload)
    local payloadLength = #encodedPayload
    if payloadLength > protocol_max_payload_size then
        return nil, 'payload too large'
    end

    return table.concat({
        protocol_magic,
        string.char(protocol_version, messageType, 0),
        protocol_encode_uint32_be(payloadLength),
        encodedPayload,
    })
end

local function protocol_decode_varuint(data, index, limit)
    local value = 0
    local multiplier = 1
    while index <= limit do
        local byte = data:byte(index)
        value = value + (byte % 128) * multiplier
        index = index + 1
        if byte < 128 then
            return value, index
        end
        multiplier = multiplier * 128
        if multiplier > 9007199254740991 then
            return nil, index, 'varuint too large'
        end
    end
    return nil, index, 'truncated varuint'
end

local function protocol_decode_string_payload(data, index, limit)
    local length, nextIndex, err = protocol_decode_varuint(data, index, limit)
    if not length then
        return nil, nextIndex, err
    end
    local endIndex = nextIndex + length - 1
    if endIndex > limit then
        return nil, nextIndex, 'truncated string'
    end
    return data:sub(nextIndex, endIndex), endIndex + 1
end

local protocol_decode_value
protocol_decode_value = function(data, index, limit)
    if index > limit then
        return nil, index, 'truncated value'
    end

    local valueType = data:byte(index)
    index = index + 1
    if valueType == protocol_value_null then
        return nil, index
    end
    if valueType == protocol_value_false then
        return false, index
    end
    if valueType == protocol_value_true then
        return true, index
    end
    if valueType == protocol_value_positive_int then
        return protocol_decode_varuint(data, index, limit)
    end
    if valueType == protocol_value_negative_int then
        local value, nextIndex, err = protocol_decode_varuint(data, index, limit)
        if not value then
            return nil, nextIndex, err
        end
        return -value, nextIndex
    end
    if valueType == protocol_value_float then
        local value, nextIndex, err = protocol_decode_string_payload(data, index, limit)
        if not value then
            return nil, nextIndex, err
        end
        return tonumber(value), nextIndex
    end
    if valueType == protocol_value_string then
        return protocol_decode_string_payload(data, index, limit)
    end
    if valueType == protocol_value_list then
        local length, nextIndex, err = protocol_decode_varuint(data, index, limit)
        if not length then
            return nil, nextIndex, err
        end

        local values = {}
        index = nextIndex
        for itemIndex = 1, length do
            local item
            item, index, err = protocol_decode_value(data, index, limit)
            if err then
                return nil, index, err
            end
            values[itemIndex] = item
        end
        return values, index
    end
    if valueType == protocol_value_map then
        local length, nextIndex, err = protocol_decode_varuint(data, index, limit)
        if not length then
            return nil, nextIndex, err
        end

        local values = {}
        index = nextIndex
        for _ = 1, length do
            local key
            key, index, err = protocol_decode_string_payload(data, index, limit)
            if err then
                return nil, index, err
            end
            local item
            item, index, err = protocol_decode_value(data, index, limit)
            if err then
                return nil, index, err
            end
            values[key] = item
        end
        return values, index
    end

    return nil, index, 'unknown value type'
end

local function protocol_decode_frame(data)
    if #data < protocol_header_size or data:sub(1, #protocol_magic) ~= protocol_magic then
        return nil, 'invalid frame'
    end

    local version = data:byte(4)
    if version ~= protocol_version then
        return nil, 'unsupported version'
    end

    local messageType = data:byte(5)
    local payloadLength = protocol_decode_uint32_be(data, 7)
    if not payloadLength or payloadLength > protocol_max_payload_size then
        return nil, 'invalid payload length'
    end
    if #data ~= protocol_header_size + payloadLength then
        return nil, 'frame length mismatch'
    end

    local payload, nextIndex, err = protocol_decode_value(data, protocol_header_size + 1, #data)
    if err then
        return nil, err
    end
    if nextIndex ~= #data + 1 then
        return nil, 'trailing payload bytes'
    end

    return {
        version = version,
        messageType = messageType,
        payload = payload,
    }
end

local function protocol_buffer_has_magic_prefix(buffer)
    if #buffer == 0 then
        return false
    end
    local length = math.min(#buffer, #protocol_magic)
    return buffer:sub(1, length) == protocol_magic:sub(1, length)
end

local bridge = (function()

local crypto = {}

-- Lua allows at most 200 local variables at the top of a file, and MogWatch
-- is near that, so optional libraries are loaded without a separate _ok local.
local crypto_bit = (function()
    local ok, lib = pcall(require, 'bit')
    if ok then return lib end
    return bit
end)()


if crypto_bit and crypto_bit.band then
    local band, bxor, bor, bnot = crypto_bit.band, crypto_bit.bxor, crypto_bit.bor, crypto_bit.bnot
    local rshift, lshift = crypto_bit.rshift, crypto_bit.lshift
    local ror, tobit = crypto_bit.ror, crypto_bit.tobit

    local sha256_k = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
        0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
        0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
        0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
        0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    }

    local function be32(value)
        return string.char(
            band(rshift(value, 24), 0xFF),
            band(rshift(value, 16), 0xFF),
            band(rshift(value, 8), 0xFF),
            band(value, 0xFF)
        )
    end

    -- The length field is 64 bits and can exceed what the bit ops handle, so
    -- it is built with arithmetic rather than shifts.
    local function be64(value)
        local bytes = {}
        for index = 8, 1, -1 do
            bytes[index] = string.char(value % 256)
            value = math.floor(value / 256)
        end
        return table.concat(bytes)
    end

    function crypto.sha256(message)
        local h0, h1, h2, h3 = 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a
        local h4, h5, h6, h7 = 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19

        local bitLength = #message * 8
        local padded = message .. '\128'
        local remainder = #padded % 64
        local padLength = (remainder <= 56) and (56 - remainder) or (120 - remainder)
        padded = padded .. string.rep('\0', padLength) .. be64(bitLength)

        local w = {}
        for chunk = 1, #padded, 64 do
            for index = 1, 16 do
                local offset = chunk + (index - 1) * 4
                local b1, b2, b3, b4 = padded:byte(offset, offset + 3)
                w[index] = bor(lshift(b1, 24), lshift(b2, 16), lshift(b3, 8), b4)
            end
            for index = 17, 64 do
                local x, y = w[index - 15], w[index - 2]
                local s0 = bxor(ror(x, 7), ror(x, 18), rshift(x, 3))
                local s1 = bxor(ror(y, 17), ror(y, 19), rshift(y, 10))
                w[index] = tobit(w[index - 16] + s0 + w[index - 7] + s1)
            end

            local a, b, c, d, e, f, g, h = h0, h1, h2, h3, h4, h5, h6, h7
            for index = 1, 64 do
                local s1 = bxor(ror(e, 6), ror(e, 11), ror(e, 25))
                local ch = bxor(band(e, f), band(bnot(e), g))
                local temp1 = tobit(h + s1 + ch + sha256_k[index] + w[index])
                local s0 = bxor(ror(a, 2), ror(a, 13), ror(a, 22))
                local maj = bxor(band(a, b), band(a, c), band(b, c))
                local temp2 = tobit(s0 + maj)

                h = g
                g = f
                f = e
                e = tobit(d + temp1)
                d = c
                c = b
                b = a
                a = tobit(temp1 + temp2)
            end

            h0 = tobit(h0 + a)
            h1 = tobit(h1 + b)
            h2 = tobit(h2 + c)
            h3 = tobit(h3 + d)
            h4 = tobit(h4 + e)
            h5 = tobit(h5 + f)
            h6 = tobit(h6 + g)
            h7 = tobit(h7 + h)
        end

        return be32(h0) .. be32(h1) .. be32(h2) .. be32(h3)
            .. be32(h4) .. be32(h5) .. be32(h6) .. be32(h7)
    end

    function crypto.hmac_sha256(key, message)
        if #key > 64 then
            key = crypto.sha256(key)
        end
        key = key .. string.rep('\0', 64 - #key)

        local outer, inner = {}, {}
        for index = 1, 64 do
            local byte = key:byte(index)
            outer[index] = string.char(bxor(byte, 0x5C))
            inner[index] = string.char(bxor(byte, 0x36))
        end

        return crypto.sha256(
            table.concat(outer) .. crypto.sha256(table.concat(inner) .. message))
    end

    function crypto.hkdf_sha256(ikm, salt, info, length)
        if salt == nil or #salt == 0 then
            salt = string.rep('\0', 32)
        end
        info = info or ''

        local prk = crypto.hmac_sha256(salt, ikm)
        local okm, block, counter = '', '', 1
        while #okm < length do
            block = crypto.hmac_sha256(prk, block .. info .. string.char(counter))
            okm = okm .. block
            counter = counter + 1
        end
        return okm:sub(1, length)
    end

    -- Compares without an early return so a rejected proof leaks nothing about
    -- how many leading bytes were right.
    function crypto.constant_time_equals(a, b)
        if type(a) ~= 'string' or type(b) ~= 'string' or #a ~= #b then
            return false
        end
        local difference = 0
        for index = 1, #a do
            difference = bor(difference, bxor(a:byte(index), b:byte(index)))
        end
        return difference == 0
    end
end

function crypto.to_hex(value)
    return (value:gsub('.', function(character)
        return string.format('%02x', character:byte())
    end))
end

function crypto.from_hex(value)
    if type(value) ~= 'string' or #value % 2 ~= 0 or value:find('[^0-9a-fA-F]') then
        return nil
    end
    return (value:gsub('%x%x', function(pair)
        return string.char(tonumber(pair, 16))
    end))
end

-- Crockford base32 without I, L, O and U, matching the app's pairing screen.
pairing_alphabet = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
pairing_code_length = 20

function crypto.normalize_pairing_code(code)
    if type(code) ~= 'string' then
        return nil
    end

    local normalized = {}
    for index = 1, #code do
        local character = code:sub(index, index):upper()
        if character ~= ' ' and character ~= '-' and character ~= '_' then
            if character == 'O' then
                character = '0'
            elseif character == 'I' or character == 'L' then
                character = '1'
            end
            if not pairing_alphabet:find(character, 1, true) then
                return nil
            end
            normalized[#normalized + 1] = character
        end
    end

    if #normalized ~= pairing_code_length then
        return nil
    end
    return table.concat(normalized)
end

function crypto.secret_from_pairing_code(code)
    local normalized = crypto.normalize_pairing_code(code)
    if not normalized or not crypto.hkdf_sha256 then
        return nil
    end
    return crypto.hkdf_sha256(
        normalized, 'mogwatch-pair-v1', 'mogwatch-bridge-secret', 32)
end

-- ChaCha20 (RFC 8439) with the block counter starting at zero, matching the
-- app's stream cipher.
--
-- ChaCha20 rather than AES because neither side has AES hardware it can reach:
-- the app runs pure Dart on the phone, and this runs pure Lua. It also means
-- the bridge no longer depends on any platform crypto library, so it behaves
-- the same under Wine and Proton as it does on Windows.
if crypto.sha256 then
    local band, bxor, bor = crypto_bit.band, crypto_bit.bxor, crypto_bit.bor
    local lshift, rshift, rol = crypto_bit.lshift, crypto_bit.rshift, crypto_bit.rol
    local tobit = crypto_bit.tobit
    local byte, char, concat = string.byte, string.char, table.concat

    local function le32(data, index)
        local b1, b2, b3, b4 = byte(data, index, index + 3)
        return bor(b1, lshift(b2, 8), lshift(b3, 16), lshift(b4, 24))
    end

    local block_words = {}

    local function chacha20_block(key, counter, nonce)
        local x0, x1, x2, x3 = 0x61707865, 0x3320646e, 0x79622d32, 0x6b206574
        local x4, x5, x6, x7 = le32(key, 1), le32(key, 5), le32(key, 9), le32(key, 13)
        local x8, x9, x10, x11 = le32(key, 17), le32(key, 21), le32(key, 25), le32(key, 29)
        local x12 = tobit(counter)
        local x13, x14, x15 = le32(nonce, 1), le32(nonce, 5), le32(nonce, 9)

        local s0, s1, s2, s3 = x0, x1, x2, x3
        local s4, s5, s6, s7 = x4, x5, x6, x7
        local s8, s9, s10, s11 = x8, x9, x10, x11
        local s12, s13, s14, s15 = x12, x13, x14, x15

        for _ = 1, 10 do
            x0 = tobit(x0 + x4); x12 = rol(bxor(x12, x0), 16)
            x8 = tobit(x8 + x12); x4 = rol(bxor(x4, x8), 12)
            x0 = tobit(x0 + x4); x12 = rol(bxor(x12, x0), 8)
            x8 = tobit(x8 + x12); x4 = rol(bxor(x4, x8), 7)

            x1 = tobit(x1 + x5); x13 = rol(bxor(x13, x1), 16)
            x9 = tobit(x9 + x13); x5 = rol(bxor(x5, x9), 12)
            x1 = tobit(x1 + x5); x13 = rol(bxor(x13, x1), 8)
            x9 = tobit(x9 + x13); x5 = rol(bxor(x5, x9), 7)

            x2 = tobit(x2 + x6); x14 = rol(bxor(x14, x2), 16)
            x10 = tobit(x10 + x14); x6 = rol(bxor(x6, x10), 12)
            x2 = tobit(x2 + x6); x14 = rol(bxor(x14, x2), 8)
            x10 = tobit(x10 + x14); x6 = rol(bxor(x6, x10), 7)

            x3 = tobit(x3 + x7); x15 = rol(bxor(x15, x3), 16)
            x11 = tobit(x11 + x15); x7 = rol(bxor(x7, x11), 12)
            x3 = tobit(x3 + x7); x15 = rol(bxor(x15, x3), 8)
            x11 = tobit(x11 + x15); x7 = rol(bxor(x7, x11), 7)

            x0 = tobit(x0 + x5); x15 = rol(bxor(x15, x0), 16)
            x10 = tobit(x10 + x15); x5 = rol(bxor(x5, x10), 12)
            x0 = tobit(x0 + x5); x15 = rol(bxor(x15, x0), 8)
            x10 = tobit(x10 + x15); x5 = rol(bxor(x5, x10), 7)

            x1 = tobit(x1 + x6); x12 = rol(bxor(x12, x1), 16)
            x11 = tobit(x11 + x12); x6 = rol(bxor(x6, x11), 12)
            x1 = tobit(x1 + x6); x12 = rol(bxor(x12, x1), 8)
            x11 = tobit(x11 + x12); x6 = rol(bxor(x6, x11), 7)

            x2 = tobit(x2 + x7); x13 = rol(bxor(x13, x2), 16)
            x8 = tobit(x8 + x13); x7 = rol(bxor(x7, x8), 12)
            x2 = tobit(x2 + x7); x13 = rol(bxor(x13, x2), 8)
            x8 = tobit(x8 + x13); x7 = rol(bxor(x7, x8), 7)

            x3 = tobit(x3 + x4); x14 = rol(bxor(x14, x3), 16)
            x9 = tobit(x9 + x14); x4 = rol(bxor(x4, x9), 12)
            x3 = tobit(x3 + x4); x14 = rol(bxor(x14, x3), 8)
            x9 = tobit(x9 + x14); x4 = rol(bxor(x4, x9), 7)
        end

        block_words[1] = tobit(x0 + s0); block_words[2] = tobit(x1 + s1)
        block_words[3] = tobit(x2 + s2); block_words[4] = tobit(x3 + s3)
        block_words[5] = tobit(x4 + s4); block_words[6] = tobit(x5 + s5)
        block_words[7] = tobit(x6 + s6); block_words[8] = tobit(x7 + s7)
        block_words[9] = tobit(x8 + s8); block_words[10] = tobit(x9 + s9)
        block_words[11] = tobit(x10 + s10); block_words[12] = tobit(x11 + s11)
        block_words[13] = tobit(x12 + s12); block_words[14] = tobit(x13 + s13)
        block_words[15] = tobit(x14 + s14); block_words[16] = tobit(x15 + s15)
        return block_words
    end

    function crypto.chacha20(key, counter, nonce, message)
        local pieces = {}
        local out = {}
        local length = #message
        local offset = 0
        local blockIndex = counter

        while offset < length do
            local words = chacha20_block(key, blockIndex, nonce)
            local remaining = length - offset
            local chunk = remaining < 64 and remaining or 64

            for wordIndex = 1, 16 do
                local base = (wordIndex - 1) * 4
                if base >= chunk then
                    break
                end
                local word = words[wordIndex]
                local last = chunk - base
                if last > 4 then
                    last = 4
                end
                for lane = 1, last do
                    out[base + lane] = char(bxor(
                        byte(message, offset + base + lane),
                        band(rshift(word, (lane - 1) * 8), 0xFF)))
                end
            end

            pieces[#pieces + 1] = concat(out, '', 1, chunk)
            offset = offset + chunk
            blockIndex = blockIndex + 1
        end

        return concat(pieces)
    end

    -- Encrypt-then-MAC, matching the app: ChaCha20 for confidentiality, then
    -- HMAC-SHA256 truncated to 16 bytes over the associated data and the
    -- ciphertext.
    function crypto.seal(encryptionKey, macKey, nonce, aad, plaintext)
        local ciphertext = crypto.chacha20(encryptionKey, 0, nonce, plaintext)
        local tag = crypto.hmac_sha256(macKey, aad .. ciphertext):sub(1, 16)
        return ciphertext .. tag
    end

    -- Verifies before decrypting, and returns nil on any mismatch.
    function crypto.open(encryptionKey, macKey, nonce, aad, ciphertext)
        if #ciphertext < 16 then
            return nil
        end

        local body = ciphertext:sub(1, #ciphertext - 16)
        local tag = ciphertext:sub(#ciphertext - 15)
        local expected = crypto.hmac_sha256(macKey, aad .. body):sub(1, 16)
        if not crypto.constant_time_equals(tag, expected) then
            return nil
        end

        return crypto.chacha20(encryptionKey, 0, nonce, body)
    end
end

-- Random bytes for the handshake nonce.
--
-- Both Windows entry points are tried because neither is guaranteed: this has
-- to work under Wine and Proton as well as native Windows.
--
-- There is deliberately no software fallback. A guessable nonce here would not
-- make the session key guessable -- the key is derived from both nonces and
-- the app's is always cryptographically random -- but it would let a recorded
-- app handshake be replayed back at the addon. A replay that lands on a
-- repeated nonce reproduces the earlier session's keys, and two recordings
-- under one ChaCha20 keystream expose both. Refusing to pair is the safe
-- failure; loopback does not use this path at all.
local random_source = (function()
    local ffiOk, ffi = pcall(require, 'ffi')
    if ffiOk and ffi then
        pcall(ffi.cdef, [[
            long BCryptGenRandom(void* hAlgorithm, unsigned char* pbBuffer, unsigned long cbBuffer, unsigned long dwFlags);
            int SystemFunction036(void* RandomBuffer, unsigned long RandomBufferLength);
        ]])

        -- Each probe checks the call's result, not merely that it returned.
        -- A build that exports the symbol but fails the call -- which is the
        -- shape a partial Wine or Proton implementation takes -- would
        -- otherwise capture the chain here and stop everything below from ever
        -- being tried, leaving no source at all and refusing to pair.
        local bcryptOk, bcrypt = pcall(ffi.load, 'bcrypt')
        if bcryptOk and bcrypt then
            local probe = ffi.new('unsigned char[?]', 8)
            -- 2 = BCRYPT_USE_SYSTEM_PREFERRED_RNG, so no provider handle is
            -- needed. 0 is STATUS_SUCCESS; anything else is a failure.
            local called, status = pcall(function()
                return bcrypt.BCryptGenRandom(nil, probe, 8, 2)
            end)
            if called and status == 0 then
                return function(length)
                    local buffer = ffi.new('unsigned char[?]', length)
                    if bcrypt.BCryptGenRandom(nil, buffer, length, 2) ~= 0 then
                        return nil
                    end
                    return ffi.string(buffer, length)
                end
            end
        end

        local advapiOk, advapi = pcall(ffi.load, 'advapi32')
        if advapiOk and advapi then
            local probe = ffi.new('unsigned char[?]', 8)
            -- RtlGenRandom reports the opposite way round: non-zero is success.
            local called, ok = pcall(function()
                return advapi.SystemFunction036(probe, 8)
            end)
            if called and ok ~= 0 then
                return function(length)
                    local buffer = ffi.new('unsigned char[?]', length)
                    if advapi.SystemFunction036(buffer, length) == 0 then
                        return nil
                    end
                    return ffi.string(buffer, length)
                end
            end
        end
    end

    -- Not present on native Windows, but it is a real kernel source wherever
    -- it does exist: some Wine and Proton layouts expose the host's, and it is
    -- what the addon test harness runs against. Unlike the removed fallback,
    -- this is not a guess at entropy.
    local urandomOk, urandom = pcall(io.open, '/dev/urandom', 'rb')
    if urandomOk and urandom then
        return function(length)
            local bytes = urandom:read(length)
            if bytes and #bytes == length then
                return bytes
            end
            return nil
        end
    end

    return nil
end)()

function crypto.random_bytes(length)
    if not random_source then
        return nil
    end
    local bytes = random_source(length)
    if bytes and #bytes == length then
        return bytes
    end
    return nil
end

function crypto.has_secure_random()
    return random_source ~= nil
end

function crypto.is_available()
    return crypto.chacha20 ~= nil
        and crypto.hkdf_sha256 ~= nil
        and random_source ~= nil
end

function crypto.unavailable_reason()
    if not crypto.hkdf_sha256 or not crypto.chacha20 then
        return 'LuaJIT bit library unavailable'
    end
    if not random_source then
        return 'no system random number generator; bcrypt and advapi32 are '
            .. 'both unreachable, so a paired connection cannot be made '
            .. 'safely. Use a loopback host (Winlator, or USB with '
            .. '`adb reverse`) instead'
    end
    return 'unknown'
end

protocol_type_auth_challenge = 4
protocol_type_auth_response = 5
protocol_type_sealed = 6

-- The 10-byte header. A sealed frame authenticates it alongside the
-- ciphertext, so a tampered length or type fails the tag.
local function sealed_header(payloadLength)
    return table.concat({
        protocol_magic,
        string.char(protocol_version, protocol_type_sealed, 0),
        protocol_encode_uint32_be(payloadLength),
    })
end

return {
    crypto = crypto,
    type_auth_challenge = protocol_type_auth_challenge,
    type_auth_response = protocol_type_auth_response,
    type_sealed = protocol_type_sealed,
    sealed_header = sealed_header,
}

end)()

-- How a receive error should be treated.
--
-- The transports report three different situations through one channel, and
-- telling them apart is what keeps the link alive:
--
--   'retry'  nothing to read yet. The ordinary case on a non-blocking socket,
--            reached once per frame, and it must leave the connection alone.
--   'closed' a clean hangup: the app exited, or the phone slept.
--   'failed' a dead socket -- a reset, or an adapter that went away.
--
-- The last one has to clear `client`. connect_client() returns early while a
-- connection is held, so a dead socket left in place stops status for good
-- with nothing said until the addon is reloaded by hand.
--
-- Hung off `bridge` rather than declared as a local: the chunk is at Lua's
-- 200-local ceiling, and one more fails to load with an error that does not
-- point at the cause.
bridge.classify_receive_error = function(err)
    if err == nil or err == 'timeout' or err == 'wantread' then
        return 'retry'
    end
    if err == 'closed' then
        return 'closed'
    end
    return 'failed'
end
local function create_socket_transport()
    local ok, socket = pcall(require, 'socket')
    if ok and socket and socket.tcp then
        return socket, 'LuaSocket'
    end

    local ffiOk, ffi = pcall(require, 'ffi')
    if not ffiOk then
        return nil, 'LuaJIT FFI unavailable'
    end

    local cdefOk, cdefErr = pcall(ffi.cdef, [[
        typedef unsigned short u_short;
        typedef unsigned long u_long;
        typedef uintptr_t SOCKET;

        typedef struct WSAData {
            unsigned short wVersion;
            unsigned short wHighVersion;
            char szDescription[257];
            char szSystemStatus[129];
            unsigned short iMaxSockets;
            unsigned short iMaxUdpDg;
            char* lpVendorInfo;
        } WSADATA;

        struct in_addr {
            unsigned long s_addr;
        };

        struct sockaddr {
            unsigned short sa_family;
            char sa_data[14];
        };

        struct sockaddr_in {
            short sin_family;
            unsigned short sin_port;
            struct in_addr sin_addr;
            char sin_zero[8];
        };

        int WSAStartup(unsigned short wVersionRequested, WSADATA* lpWSAData);
        int WSACleanup(void);
        SOCKET socket(int af, int type, int protocol);
        int connect(SOCKET s, const struct sockaddr* name, int namelen);
        int ioctlsocket(SOCKET s, long cmd, u_long* argp);
        int recv(SOCKET s, char* buf, int len, int flags);
        int send(SOCKET s, const char* buf, int len, int flags);
        int closesocket(SOCKET s);
        unsigned short htons(unsigned short hostshort);
        unsigned long inet_addr(const char* cp);
        int WSAGetLastError(void);

        struct timeval {
            long tv_sec;
            long tv_usec;
        };

        typedef struct {
            unsigned int fd_count;
            SOCKET fd_array[1];
        } fd_set1;

        int select(int nfds, fd_set1* readfds, fd_set1* writefds, fd_set1* exceptfds,
                   const struct timeval* timeout);
        int getsockopt(SOCKET s, int level, int optname, char* optval, int* optlen);
    ]])
    if not cdefOk and not tostring(cdefErr):find('redefine') then
        return nil, 'WinSock definitions failed: ' .. tostring(cdefErr)
    end

    local loadOk, ws2 = pcall(ffi.load, 'Ws2_32')
    if not loadOk then
        return nil, 'WinSock library load failed: ' .. tostring(ws2)
    end

    local wsaData = ffi.new('WSADATA[1]')
    if ws2.WSAStartup(0x0202, wsaData) ~= 0 then
        return nil, 'WinSock startup failed'
    end

    local transport = {}
    local SOL_SOCKET = 0xffff
    local SO_ERROR = 0x1007

    transport.tcp = function()
        local rawSocket = nil
        local receiveBuffer = ''
        local connectTimeout = 1.0  -- seconds; overwritten by settimeout()
        local wrapper = {}

        wrapper.settimeout = function(_, seconds)
            if type(seconds) == 'number' and seconds > 0 then
                connectTimeout = seconds
            end
        end

        wrapper.connect = function(_, address, targetPort)
            rawSocket = ws2.socket(2, 1, 6)
            if rawSocket == ffi.cast('SOCKET', -1) then
                return nil, 'socket failed: ' .. tostring(ws2.WSAGetLastError())
            end

            -- Set non-blocking BEFORE connecting. Previously this happened
            -- AFTER connect() returned, which meant connect() itself ran
            -- fully blocking with no timeout at all - if nothing was
            -- listening (e.g. the viewer app not running) and the OS
            -- didn't refuse the connection instantly, this could freeze
            -- the entire game thread for many seconds (prerender runs on
            -- the game's own render loop). That's almost certainly what
            -- was presenting as a crash/freeze during character load.
            local nonblocking = ffi.new('u_long[1]', 1)
            ws2.ioctlsocket(rawSocket, 0x8004667E, nonblocking)

            local sockaddr = ffi.new('struct sockaddr_in')
            sockaddr.sin_family = 2
            sockaddr.sin_port = ws2.htons(targetPort)
            sockaddr.sin_addr.s_addr = ws2.inet_addr(address)

            local result = ws2.connect(rawSocket, ffi.cast('const struct sockaddr*', sockaddr), ffi.sizeof(sockaddr))
            if result == 0 then
                -- Connected immediately (can happen for loopback).
                return true
            end

            local err = ws2.WSAGetLastError()
            if err ~= 10035 then  -- not WSAEWOULDBLOCK -> a real, immediate failure
                ws2.closesocket(rawSocket)
                rawSocket = nil
                return nil, 'connect failed: ' .. tostring(err)
            end

            -- Connection in progress (the normal case for a non-blocking
            -- connect). Wait up to connectTimeout for the socket to become
            -- writable, which signals the connect attempt has completed
            -- (successfully or not).
            local writeSet = ffi.new('fd_set1')
            writeSet.fd_count = 1
            writeSet.fd_array[0] = rawSocket

            local tv = ffi.new('struct timeval')
            tv.tv_sec = math.floor(connectTimeout)
            tv.tv_usec = math.floor((connectTimeout - math.floor(connectTimeout)) * 1000000)

            local selectResult = ws2.select(0, nil, writeSet, nil, tv)
            if selectResult == 0 then
                -- Timed out waiting - give up cleanly rather than blocking
                -- further, and rather than leaving a half-open socket
                -- around.
                ws2.closesocket(rawSocket)
                rawSocket = nil
                return nil, 'connect timed out'
            elseif selectResult < 0 then
                local selErr = ws2.WSAGetLastError()
                ws2.closesocket(rawSocket)
                rawSocket = nil
                return nil, 'select failed while connecting: ' .. tostring(selErr)
            end

            -- Socket is writable - check whether that means success or a
            -- delayed connection error (e.g. connection refused).
            local optval = ffi.new('int[1]', 0)
            local optlen = ffi.new('int[1]', ffi.sizeof('int'))
            ws2.getsockopt(rawSocket, SOL_SOCKET, SO_ERROR, ffi.cast('char*', optval), optlen)
            if optval[0] ~= 0 then
                ws2.closesocket(rawSocket)
                rawSocket = nil
                return nil, 'connect failed: ' .. tostring(optval[0])
            end

            return true
        end

        -- Returns LuaSocket's convention: the byte count on success, or
        -- nil plus a reason plus how much did go out. Reporting the partial
        -- count matters on a non-blocking socket: a large status frame will
        -- fill the send buffer part way through, and a caller that assumed
        -- nothing was written would resend those bytes and desynchronize the
        -- stream.
        wrapper.send = function(_, payload)
            if rawSocket == nil then
                return nil, 'not connected', 0
            end

            local total = 0
            local length = #payload
            while total < length do
                local chunk = payload:sub(total + 1)
                local sent = ws2.send(rawSocket, chunk, #chunk, 0)
                if sent < 0 then
                    local code = ws2.WSAGetLastError()
                    -- WSAEWOULDBLOCK: the buffer is full, not a failure. The
                    -- caller retries with what is left on the next tick.
                    if code == 10035 then
                        return nil, 'timeout', total
                    end
                    return nil, 'send failed: ' .. tostring(code), total
                end
                if sent == 0 then
                    return nil, 'send failed: connection closed', total
                end
                total = total + sent
            end

            return total
        end

        wrapper.receive = function(_, pattern)
            if rawSocket == nil then
                return nil, 'not connected'
            end

            if type(pattern) == 'number' then
                if #receiveBuffer > 0 then
                    local chunk = receiveBuffer:sub(1, pattern)
                    receiveBuffer = receiveBuffer:sub(#chunk + 1)
                    return chunk
                end

                local bufferLength = math.min(math.max(pattern, 1), 4096)
                local buffer = ffi.new('char[?]', bufferLength)
                local received = ws2.recv(rawSocket, buffer, bufferLength, 0)
                if received > 0 then
                    return ffi.string(buffer, received)
                end
                if received == 0 then
                    return nil, 'closed'
                end

                local err = ws2.WSAGetLastError()
                if err == 10035 then
                    return nil, 'timeout', ''
                end

                return nil, 'receive failed: ' .. tostring(err)
            end

            local newline = receiveBuffer:find('\n', 1, true)
            if newline then
                local line = receiveBuffer:sub(1, newline - 1):gsub('\r$', '')
                receiveBuffer = receiveBuffer:sub(newline + 1)
                return line
            end

            local buffer = ffi.new('char[4096]')
            local received = ws2.recv(rawSocket, buffer, 4096, 0)
            if received > 0 then
                receiveBuffer = receiveBuffer .. ffi.string(buffer, received)
                newline = receiveBuffer:find('\n', 1, true)
                if newline then
                    local line = receiveBuffer:sub(1, newline - 1):gsub('\r$', '')
                    receiveBuffer = receiveBuffer:sub(newline + 1)
                    return line
                end
                return nil, 'timeout'
            end
            if received == 0 then
                return nil, 'closed'
            end

            local err = ws2.WSAGetLastError()
            if err == 10035 then
                return nil, 'timeout'
            end

            return nil, 'receive failed: ' .. tostring(err)
        end

        wrapper.close = function()
            if rawSocket ~= nil then
                ws2.closesocket(rawSocket)
                rawSocket = nil
            end
        end

        return wrapper
    end

    transport.udp = function()
        local rawSocket = nil
        local wrapper = {}

        wrapper.settimeout = function() end

        wrapper.setpeername = function(_, address, targetPort)
            rawSocket = ws2.socket(2, 2, 17)
            if rawSocket == ffi.cast('SOCKET', -1) then
                return nil, 'socket failed: ' .. tostring(ws2.WSAGetLastError())
            end

            local sockaddr = ffi.new('struct sockaddr_in')
            sockaddr.sin_family = 2
            sockaddr.sin_port = ws2.htons(targetPort)
            sockaddr.sin_addr.s_addr = ws2.inet_addr(address)

            local result = ws2.connect(rawSocket, ffi.cast('const struct sockaddr*', sockaddr), ffi.sizeof(sockaddr))
            if result ~= 0 then
                local err = ws2.WSAGetLastError()
                ws2.closesocket(rawSocket)
                rawSocket = nil
                return nil, 'udp peer failed: ' .. tostring(err)
            end

            return true
        end

        wrapper.send = function(_, payload)
            if rawSocket == nil then
                return nil, 'not connected'
            end

            local sent = ws2.send(rawSocket, payload, #payload, 0)
            if sent < 0 then
                return nil, 'udp send failed: ' .. tostring(ws2.WSAGetLastError())
            end

            return sent
        end

        wrapper.close = function()
            if rawSocket ~= nil then
                ws2.closesocket(rawSocket)
                rawSocket = nil
            end
        end

        return wrapper
    end

    return transport, 'WinSock FFI'
end

-- ---------------------------------------------------------------------------
-- Transport + settings setup
-- ---------------------------------------------------------------------------

local json = create_json_encoder()
text_encoding = create_text_encoding_converter()
local socket, socket_source = create_socket_transport()

local res = (function()
    local ok, lib = pcall(require, 'resources')
    return ok and lib or nil
end)()

local config = (function()
    local ok, lib = pcall(require, 'config')
    return ok and lib or nil
end)()

local client = nil
local command_debug_enabled = false
local npc_debug_enabled = false
local udp_send_debug_count = 0  -- caps the new UDP send diagnostic to 5 prints
local status_client = nil
local last_send = 0
local send_interval = 0.2
local player_valid_since = nil  -- os.clock() timestamp; nil until first seen valid
local status_warmup_seconds = 3.0  -- grace period after login before touching
                                     -- entity/party memory (get_mob_by_target,
                                     -- get_party, nearby npc scanning) - these
                                     -- read live game memory directly, and
                                     -- doing so during the character-select-
                                     -- to-world transition (while that memory
                                     -- may still be mid-update) is suspected
                                     -- to be the actual cause of a game
                                     -- freeze/crash on load, not the network
                                     -- code itself
local full_status_interval = 1.0
local last_full_status = 0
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

local settings = config and config.load(default_settings) or default_settings

local host = (type(settings.host) == 'string' and #settings.host > 0)
    and settings.host or default_host
local port = tonumber(settings.port) or default_port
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

local was_connected = false
local last_command_connect_attempt = 0
local command_connect_interval = 1.0

local max_command_length = 512
local max_commands_per_frame = 20
local max_command_buffer_size = 65536
local command_receive_buffer = ''

local last_sent_light_payload = nil

-- Chat relay: lines captured since the last status frame, cleared once
-- read by build_status. incoming/outgoing text events already hand us
-- UTF-8 text (Windower converts from Shift-JIS before these fire), so no
-- extra encoding work is needed here.
local chat_buffer = {}
local chat_buffer_max = 50
local chat_debug_enabled = false
local buff_debug_enabled = false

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

-- ---------------------------------------------------------------------------
-- Connection management (mirrors the Ashita addon's bridge lifecycle)
-- ---------------------------------------------------------------------------

local function close_connection()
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

local function close_status_client()
    if status_client then
        pcall(function() status_client:close() end)
        status_client = nil
    end
    bridge.reset_sent_state()
end

local function save_bridge_settings()
    if not config then
        return
    end
    settings.host = host
    settings.port = port
    settings.pair = bridge.pairing_code or ''
    pcall(function() settings:save() end)
end

local function apply_bridge_target(new_host, new_port)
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

local function connect_status_client()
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
local hello_sent_for = nil

local function send_protocol_hello()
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

local last_connect_diag = nil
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

local function connect_client()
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

local function reject_connection(reason)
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

local function receive_commands()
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

-- ---------------------------------------------------------------------------
-- Game state -> status payload
--
-- This is the Windower replacement for the Ashita addon's build_status(),
-- build_party_member(), and build_active_buffs(). It intentionally covers a
-- smaller surface than the original (see the notes at the top of this file):
-- player vitals/position/buffs and party member vitals. Extend here.
-- ---------------------------------------------------------------------------

local function get_job_name(id)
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

local function get_zone_name(id)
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

local function read_u16_le(data, offset0)
    local b1, b2 = data:byte(offset0 + 1, offset0 + 2)
    if not b1 or not b2 then
        return nil
    end
    return b1 + b2 * 256
end

local function read_u32_le(data, offset0)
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
local packets = (function()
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
local function build_active_buffs(player)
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
local function build_party_member(party_entry)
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
local function build_target(player_x, player_y)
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

local function build_nearby_npcs(player_x, player_y, player_z)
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

local function round1(v)
    return math.floor(v * 10 + 0.5) / 10
end

local function build_map_dots(player_x, player_y)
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

-- Widescan. Two kinds of server packets:
--   0x0F4  one per entity found by a scan, sent as a burst (bracketed by
--          0x0F6 start/end marks). Positions are a short-int pair
--          documented only as "offset on the map"; server implementations
--          send them relative to the player, but rather than trust that,
--          every scanned entity that's ALSO in live range (where we know
--          its true position) votes on which interpretation fits, and the
--          best fit is used. Shown on the map as static, aging markers.
--   0x0F5  live position of the one entity you're tracking via widescan,
--          at any distance (exact world floats). Status 1 = update,
--          2/3 = tracking reset (zone / new scan).
widescan_max_entries = 250
widescan_max_age = 150  -- seconds after a scan before its results are removed
widescan_erase_range = 45  -- yalms: come this close to a scanned spot and its marker is erased
widescan_erase_delay = 2   -- seconds after a scan before markers start being erased

local widescan = {
    entries = {},      -- list of {i, n, l, k, ox, oy}
    scan_clock = nil,  -- os.clock() of the scan
    scan_x = nil, scan_y = nil,
    votes = {},        -- interpretation -> {err = sum, n = count}
    track = nil,       -- {i, n, x, y, z, clock}
}

-- Candidate readings of the 0x0F4 offset pair.
local WIDESCAN_MODES = {
    rel  = function(ox, oy, px, py) return px + ox, py + oy end,
    relf = function(ox, oy, px, py) return px + ox, py - oy end,
    abs  = function(ox, oy) return ox, oy end,
    absf = function(ox, oy) return ox, -oy end,
}

local function widescan_reset_scan()
    widescan.entries = {}
    widescan.votes = {}
    widescan.scan_clock = os.clock()
    local me = windower.ffxi.get_mob_by_target('me')
    widescan.scan_x = me and me.x or nil
    widescan.scan_y = me and me.y or nil
end

local function widescan_best_mode()
    local best, best_err = 'rel', nil  -- default when nothing to compare
    for mode, v in pairs(widescan.votes) do
        local avg = v.err / v.n
        if best_err == nil or avg < best_err then
            best, best_err = mode, avg
        end
    end
    return best, best_err
end

-- Real name for an entity by its zone index, even far out of live range.
-- The widescan packet's own Name field is only a shortened "slug" (and
-- is meant to be used only for Type 0), so ask the client by full entity
-- id instead -- same approach as the widescantool addon.
local function widescan_name(index, packet_name)
    local info = windower.ffxi.get_info()
    if info and info.zone and windower.ffxi.get_mob_name then
        local ok, name = pcall(windower.ffxi.get_mob_name, 0x01000000 + 4096 * info.zone + index)
        if ok and type(name) == 'string' and name ~= '' then
            return name
        end
    end
    local live = windower.ffxi.get_mob_by_index(index)
    if live and live.name and live.name ~= '' then
        return live.name
    end
    if type(packet_name) == 'string' then
        packet_name = packet_name:gsub('%z.*', ''):gsub('_', ' ')
        if packet_name ~= '' then
            return packet_name
        end
    end
    return nil
end

local function widescan_add(packet)
    if #widescan.entries >= widescan_max_entries then
        return
    end
    local index = packet['Index']
    local ox, oy = packet['X Offset'], packet['Y Offset']
    if not index or not ox or not oy then
        return
    end
    if not widescan.scan_clock then
        widescan_reset_scan()
    end
    local name = widescan_name(index, packet['Name'])
    local live = windower.ffxi.get_mob_by_index(index)
    table.insert(widescan.entries, {
        i = index, n = name or '?', l = packet['Level'], k = packet['Type'],
        ox = ox, oy = oy,
    })
    -- Vote on the offset interpretation using entities we can see live.
    if live and live.valid_target and live.x and live.y and widescan.scan_x then
        for mode, fn in pairs(WIDESCAN_MODES) do
            local x, y = fn(ox, oy, widescan.scan_x, widescan.scan_y)
            local err = math.sqrt((x - live.x) ^ 2 + (y - live.y) ^ 2)
            local v = widescan.votes[mode] or { err = 0, n = 0 }
            v.err, v.n = v.err + err, v.n + 1
            widescan.votes[mode] = v
        end
    end
end

windower.register_event('incoming chunk', function(id, original)
    if not packets or (id ~= 0x0F4 and id ~= 0x0F5 and id ~= 0x0F6) then
        return
    end
    local ok, packet = pcall(packets.parse, 'incoming', original)
    if not ok or not packet then
        return
    end
    if id == 0x0F6 then
        if packet['Type'] == 1 then  -- scan start
            widescan_reset_scan()
        end
    elseif id == 0x0F4 then
        widescan_add(packet)
    elseif id == 0x0F5 then
        if packet['Status'] == 1 and packet['X'] and packet['Y'] then
            local index = packet['Index']
            local name = widescan.track and widescan.track.i == index and widescan.track.n or nil
            if not name then
                name = widescan_name(index, nil)
                if not name then
                    for _, e in ipairs(widescan.entries) do
                        if e.i == index then name = e.n break end
                    end
                end
            end
            -- Windower labels this packet's floats X, Z, Y with Z as
            -- height, same as its mob tables.
            widescan.track = {
                i = index, n = name or '?',
                x = packet['X'], y = packet['Y'], z = packet['Z'],
                clock = os.clock(),
            }
        else
            widescan.track = nil
        end
    end
end)

windower.register_event('zone change', function()
    widescan.entries = {}
    widescan.votes = {}
    widescan.scan_clock = nil
    widescan.track = nil
end)

local function build_widescan()
    if not widescan.scan_clock or #widescan.entries == 0 then
        return nil
    end
    -- Results older than this are dropped entirely (the viewer hides them
    -- at the same age); no point sending stale positions 5x a second.
    if os.clock() - widescan.scan_clock > widescan_max_age then
        widescan.entries = {}
        return nil
    end
    local mode = widescan_best_mode()
    local fn = WIDESCAN_MODES[mode]
    -- Once you've been within live range of a scanned spot, that result is
    -- erased for good (until the next scan): if the mob is still there its
    -- live dot shows it, and if it isn't, the old marker would only mislead.
    -- Waits a moment after the scan so the burst (and the position-mode
    -- vote) is complete before anything is judged.
    local me
    if os.clock() - widescan.scan_clock >= widescan_erase_delay then
        me = windower.ffxi.get_mob_by_target('me')
    end
    local erase_sq = widescan_erase_range * widescan_erase_range
    local list, keep = {}, {}
    for _, e in ipairs(widescan.entries) do
        if widescan.scan_x or mode == 'abs' or mode == 'absf' then
            local x, y = fn(e.ox, e.oy, widescan.scan_x or 0, widescan.scan_y or 0)
            if me and me.x and me.y and (x - me.x) ^ 2 + (y - me.y) ^ 2 <= erase_sq then
                e = nil
            else
                list[#list + 1] = { i = e.i, n = e.n, l = e.l, k = e.k, x = round1(x), y = round1(y) }
            end
        end
        if e then
            keep[#keep + 1] = e
        end
    end
    widescan.entries = keep
    if #list == 0 then
        return nil
    end
    return {
        s = math.floor(os.clock() - widescan.scan_clock),
        m = mode,
        d = list,
    }
end

local function build_widescan_track()
    local t = widescan.track
    -- No update for 10s means the server stopped sending (lost track).
    if not t or os.clock() - t.clock > 10 then
        return nil
    end
    return { i = t.i, n = t.n, x = round1(t.x), y = round1(t.y),
             z = t.z and round1(t.z) or nil }
end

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

local function build_party_markers(player_x, player_y)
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

-- ---------------------------------------------------------------------------
-- Battle: the battle log, damage meter numbers, debuffs on enemies, what
-- enemies are casting or readying, skillchain windows and recast timers.
--
-- Built from Windower's parsed 'action' event (packet 0x028), 'action
-- message' event (0x029) and the experience/limit/capacity packet (0x02D),
-- with battle text made from the message templates in Windower's resource
-- files. Written for MogWatch: the idea of a battle log, damage meter,
-- debuff list and skillchain helper was inspired by the battlemod,
-- scoreboard, Debuffed and skillchains addons (credited in the README),
-- but none of their code is used here.
--
-- Everything lives inside this one function so it doesn't add to the main
-- chunk's limit on local variables; build_status reads it through the
-- table it returns.
-- ---------------------------------------------------------------------------
battle_buffer_max = 400        -- battle lines kept between status frames
battle_debuff_grace = 30       -- seconds a timed debuff may run past its base duration before it's dropped
battle_doing_timeout = 15      -- seconds before "casting"/"readying" is forgotten without a finish
sc_open_delay = 3              -- seconds after a weapon skill before the skillchain window opens
sc_window_by_step = { 10, 9, 8, 7, 6 }  -- seconds until it closes, by chain step (opener = 1)
sc_max_step = 5                -- a chain can't continue past this many steps

local battle = (function()
    local buffer = {}
    local mob_debuffs = {}     -- enemy id -> buff id -> {n, start, dur}
    local mob_doing = {}       -- enemy id -> {k = 'casting'|'readying', n, t}
    local sc_state = {}        -- enemy id -> {props, step, t, by, ws, result}

    local function clock() return os.clock() end

    -- Who is who ------------------------------------------------------------
    local group, group_at = {}, -10
    local function group_of(id)
        if not id then return nil end
        local now = clock()
        if now - group_at > 1 then
            group = {}
            local ok, party = pcall(windower.ffxi.get_party)
            if ok and type(party) == 'table' then
                for key, m in pairs(party) do
                    if type(m) == 'table' and m.mob and m.mob.id then
                        local g = (key == 'p0') and 'you' or (key:sub(1, 1) == 'p' and 'party' or 'alliance')
                        group[m.mob.id] = g
                        if m.mob.pet_index then
                            local pet = windower.ffxi.get_mob_by_index(m.mob.pet_index)
                            if pet and pet.id then group[pet.id] = g end
                        end
                    end
                end
            end
            local ok2, me = pcall(windower.ffxi.get_player)
            if ok2 and me and me.id then group[me.id] = 'you' end
            group_at = now
        end
        return group[id]
    end

    local function name_of(id)
        if not id then return '?' end
        local m = windower.ffxi.get_mob_by_id(id)
        return (m and m.name and m.name ~= '') and m.name or '?'
    end

    local function is_enemy(id)
        local m = id and windower.ffxi.get_mob_by_id(id)
        return m ~= nil and m.spawn_type == 16
    end

    -- Message templates -----------------------------------------------------
    local function template(msg)
        local m = res and res.action_messages and res.action_messages[msg]
        return m and m.en or nil, m and m.color or nil
    end

    local function roe_name(id)
        local o = id and res and res.roe_objectives and res.roe_objectives[id]
        return o and o.en or nil
    end

    local function item_name(id)
        local it = id and res and res.items and res.items[id]
        return it and it.en or ('item #' .. tostring(id))
    end

    local function buff_name(id)
        local b = res and res.buffs and res.buffs[id]
        return b and b.en or ('effect #' .. tostring(id))
    end

    -- Turns a template like "${actor} hits ${target} for ${number} points of
    -- damage." into text. Unknown fields become '?'.
    local function fill(tpl, f)
        local has1, has2 = tpl:find('${number}', 1, true), tpl:find('${number2}', 1, true)
        if tpl:find('chain #', 1, true) and has1 and has2 then
            -- "EXP chain #N" / "Capacity chain #N": the chain number is the
            -- second value and the points the first, whichever token each
            -- template happens to use for them.
            tpl = tpl:gsub('chain #%${number2?}', 'chain #' .. tostring(f.number2))
            tpl = tpl:gsub('%${number2?}', tostring(f.number))
        elseif has2 and not has1 and (f.number2 == nil or f.number2 == 0) then
            f.number2 = f.number    -- one number, under the second token
        end
        local text = tpl:gsub('%${([%w_]+)}', function(k)   -- names like weapon_skill have underscores
            if k == 'lb' then return ' ' end
            local v = f[k]
            if v == nil then return '?' end
            return tostring(v)
        end)
        return (text:gsub('%s+', ' '))
    end

    local function kind_of(tpl, color, category)
        if tpl:find('^Skillchain') then return 'sc' end
        if tpl:find('Magic Burst', 1, true) then return 'mb' end
        if tpl:find('defeats') or tpl:find('falls to the ground') or tpl:find('experience point')
            or tpl:find('limit point') or tpl:find('capacity point') or tpl:find('obtains')
            or tpl:find('awarded') then return 'defeat' end
        if color == 'M' or color == 'R' or tpl:find('misses') or tpl:find('dodges') or tpl:find('evades')
            or tpl:find('parries') or tpl:find('shadow') or tpl:find('resists') or tpl:find('anticipates')
            or tpl:find('no effect') then return 'miss' end
        if color == 'H' or tpl:find('recovers') or tpl:find('regains') or tpl:find('restores') then return 'heal' end
        if tpl:find('${status}', 1, true) or tpl:find('wears off') or tpl:find('is no longer') then return 'buff' end
        if category == 3 or category == 11 or category == 7 then return 'ws' end
        if category == 4 or category == 8 then return 'mag' end
        if category == 1 or category == 2 or category == 12 then return 'phys' end
        return 'other'
    end

    -- Which filter the line belongs under, from whose action it is and who it hit.
    local function source_of(actor_id, target_id)
        local ga = group_of(actor_id)
        if ga then return ga, false end
        local gt = group_of(target_id)
        if gt then return (gt == 'you') and 'enemy' or gt, true end   -- something done TO one of us
        return nil
    end

    local function color_key(kind, src, taken)
        if kind == 'sc' or kind == 'mb' or kind == 'defeat' or kind == 'miss' or kind == 'heal' or kind == 'buff' then
            return kind
        end
        if taken then return 'taken' end
        return src
    end

    local function push(line)
        line.t = os.time()
        buffer[#buffer + 1] = line
        if #buffer > battle_buffer_max then table.remove(buffer, 1) end
    end

    -- Names of the thing being done, by action category ----------------------
    local function action_name(category, param, actor_id)
        if not res or not param then return nil end
        if category == 3 then
            local ws = res.weapon_skills[param]
            if ws then return ws.en end
            local ja = res.job_abilities[param]
            return ja and ja.en or nil
        elseif category == 4 or category == 8 then
            local s = res.spells[param]; return s and s.en or nil
        elseif category == 5 or category == 9 then
            local it = res.items[param]; return it and it.en or nil
        elseif category == 6 or category == 13 or category == 14 or category == 15 then
            local ja = res.job_abilities[param]; return ja and ja.en or nil
        elseif category == 7 then
            if group_of(actor_id) and res.weapon_skills[param] and not is_enemy(actor_id) then
                return res.weapon_skills[param].en
            end
            local ma = res.monster_abilities[param]
            if ma then return ma.en end
            local ws = res.weapon_skills[param]; return ws and ws.en or nil
        elseif category == 11 then
            local ma = res.monster_abilities[param]; return ma and ma.en or nil
        end
        return nil
    end
    do
        -- Trusts' moves often come as a weapon skill or ability whose ID is
        -- really a monster ability (Apururu's Nott is monster ability 3502),
        -- so if the usual list doesn't have it, look in the others.
        local by_category = action_name
        action_name = function(category, param, actor_id)
            local n = by_category(category, param, actor_id)
            if n or not res or not param or category == 4 or category == 8
                or category == 5 or category == 9 then
                return n
            end
            for _, list in ipairs({ res.monster_abilities, res.weapon_skills, res.job_abilities }) do
                local e = list and list[param]
                if e and e.en then return e.en end
            end
            return nil
        end
    end

    local function base_duration(category, param)
        if not res then return nil end
        if category == 4 then local s = res.spells[param]; return s and s.duration or nil end
        if category == 6 then local ja = res.job_abilities[param]; return ja and ja.duration or nil end
        return nil
    end

    -- Skillchains --------------------------------------------------------------
    local SC_LEVEL = { Transfixion = 1, Compression = 1, Liquefaction = 1, Scission = 1, Reverberation = 1,
        Detonation = 1, Induration = 1, Impaction = 1, Gravitation = 2, Fragmentation = 2, Distortion = 2,
        Fusion = 2, Light = 3, Darkness = 3 }
    -- first property -> second property -> resulting skillchain (the game's rules)
    local SC_COMBO = {
        Transfixion = { Compression = 'Compression', Scission = 'Distortion', Reverberation = 'Reverberation' },
        Compression = { Transfixion = 'Transfixion', Detonation = 'Detonation' },
        Liquefaction = { Scission = 'Scission', Impaction = 'Fusion' },
        Scission = { Liquefaction = 'Liquefaction', Reverberation = 'Reverberation', Detonation = 'Detonation' },
        Reverberation = { Induration = 'Induration', Impaction = 'Impaction' },
        Detonation = { Compression = 'Gravitation', Scission = 'Scission' },
        Induration = { Compression = 'Compression', Reverberation = 'Fragmentation', Impaction = 'Impaction' },
        Impaction = { Liquefaction = 'Liquefaction', Detonation = 'Detonation' },
        Gravitation = { Distortion = 'Darkness', Fragmentation = 'Fragmentation' },
        Fragmentation = { Fusion = 'Light', Distortion = 'Distortion' },
        Fusion = { Gravitation = 'Gravitation', Fragmentation = 'Light' },
        Distortion = { Fusion = 'Fusion', Gravitation = 'Darkness' },
        Light = { Light = 'Light' },
        Darkness = { Darkness = 'Darkness' },
    }
    local function norm_prop(p)
        if p == 'Radiance' then return 'Light' end
        if p == 'Umbra' then return 'Darkness' end
        return p
    end
    local function ws_props(ws_id)
        local ws = res and res.weapon_skills and res.weapon_skills[ws_id]
        if not ws then return {} end
        local out = {}
        for _, key in ipairs({ 'skillchain_a', 'skillchain_b', 'skillchain_c' }) do
            local p = ws[key]
            if p and p ~= '' then out[#out + 1] = norm_prop(p) end
        end
        return out
    end
    -- Best skillchain the closer's properties make with the open ones:
    -- returns result, level (or nil).
    local function combine(open_props, closer_props)
        local best, best_lvl
        for _, a in ipairs(open_props) do
            for _, b in ipairs(closer_props) do
                local r = SC_COMBO[a] and SC_COMBO[a][b]
                if r then
                    local lvl = SC_LEVEL[r] or 1
                    if (r == 'Light' and a == 'Light') or (r == 'Darkness' and a == 'Darkness') then lvl = 4 end
                    if not best_lvl or lvl > best_lvl then best, best_lvl = r, lvl end
                end
            end
        end
        return best, best_lvl
    end
    local function sc_close_after(step)
        return sc_window_by_step[math.min(step, #sc_window_by_step)]
    end

    -- Trusts' and pets' skillchain properties aren't in the game data
    -- Windower provides, so MogWatch carries them here: skill ID ->
    -- {properties..., d = seconds before the chain window opens}.
    -- Data source: the skill table of the SkillChains addon by Ivaar,
    -- used under its BSD licence, whose notice follows. Only the data
    -- (IDs, properties, delays) is taken; nothing needs that addon
    -- installed.
    --   Copyright (c) 2017, Ivaar. All rights reserved.
    --   Redistribution and use in source and binary forms, with or without
    --   modification, are permitted provided that the following conditions
    --   are met: redistributions of source code must retain the above
    --   copyright notice, this list of conditions and the following
    --   disclaimer; redistributions in binary form must reproduce the above
    --   copyright notice, this list of conditions and the following
    --   disclaimer in the documentation and/or other materials provided
    --   with the distribution; neither the name of SkillChains nor the
    --   names of its contributors may be used to endorse or promote
    --   products derived from this software without specific prior
    --   written permission. THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT
    --   HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED
    --   WARRANTIES ARE DISCLAIMED. IN NO EVENT SHALL IVAAR BE LIABLE FOR
    --   ANY DAMAGES ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE.
    local skill_table = {
    monster_abilities = {
        [829]={"Fragmentation","Scission"}, [830]={"Light","Fusion"}, [838]={"Darkness","Distortion"},
        [839]={"Darkness","Distortion"}, [938]={"Reverberation","Impaction"}, [939]={"Gravitation"},
        [940]={"Scission"}, [941]={"Scission","Impaction"}, [943]={"Scission","Impaction"},
        [944]={"Reverberation","Scission"}, [945]={"Induration"}, [946]={"Induration","Detonation"},
        [947]={"Distortion","Reverberation"}, [948]={"Fusion","Compression"}, [951]={"Scission","Detonation"},
        [953]={"Light","Fusion"}, [956]={"Scission","Detonation"}, [968]={"Liquefaction","Detonation"},
        [969]={"Impaction"}, [970]={"Fragmentation","Scission"}, [973]={"Liquefaction","Detonation"},
        [975]={"Scission","Impaction"}, [979]={"Transfixion"}, [980]={"Induration","Detonation"},
        [981]={"Fragmentation","Distortion"}, [985]={"Darkness","Gravitation"},
        [986]={"Distortion","Reverberation"}, [987]={"Reverberation"}, [1027]={"Impaction"}, [1029]={"Compression"},
        [1030]={"Detonation"}, [1031]={"Liquefaction","Impaction"}, [1032]={"Transfixion","Impaction"},
        [1033]={"Fragmentation"}, [1034]={"Gravitation","Liquefaction"}, [1039]={"Scission","Detonation"},
        [1041]={"Light","Fusion"}, [1088]={"Fusion","Impaction"}, [1089]={"Liquefaction"}, [1090]={"Liquefaction"},
        [1188]={"Light","Fusion"}, [1189]={"Darkness","Gravitation"}, [1190]={"Light","Fusion"},
        [1191]={"Light","Fusion"}, [1192]={"Darkness","Gravitation"}, [1193]={"Light","Fusion"},
        [1194]={"Darkness","Gravitation"}, [1195]={"Light","Distortion"}, [1196]={"Darkness","Fragmentation"},
        [1197]={"Light","Fragmentation"}, [1198]={"Light","Fragmentation"}, [1199]={"Darkness","Distortion"},
        [1201]={"Darkness","Fragmentation"}, [1390]={"Transfixion","Scission"}, [1391]={"Scission","Detonation"},
        [1392]={"Induration","Detonation"}, [1393]={"Distortion","Reverberation"}, [1394]={"Fusion","Compression"},
        [1395]={"Darkness","Fragmentation"}, [1397]={"Light","Distortion"}, [1444]={"Scission","Impaction"},
        [1476]={"Liquefaction","Detonation"}, [1477]={"Impaction"}, [1478]={"Fragmentation","Scission"},
        [1481]={"Liquefaction","Detonation"}, [1483]={"Scission","Impaction"},
        [1489]={"Induration","Detonation","Impaction"}, [1490]={"Light","Fragmentation"},
        [1508]={"Light","Fusion",d=7}, [1510]={"Fusion","Transfixion",d=6}, [1517]={"Fusion","Impaction"},
        [1520]={"Darkness","Distortion"}, [1586]={"Transfixion"}, [1618]={"Liquefaction"},
        [1737]={"Scission","Impaction"}, [1854]={"Darkness","Gravitation"}, [1914]={"Fragmentation","Scission"},
        [1936]={"Darkness","Gravitation"}, [1940]={"Induration","Detonation"}, [1941]={"Scission","Impaction"},
        [1942]={"Liquefaction","Transfixion"}, [1943]={"Reverberation","Impaction"},
        [1982]={"Induration","Detonation","Impaction"}, [1983]={"Light","Fragmentation"}, [1998]={"Transfixion"},
        [2001]={"Reverberation","Impaction"}, [2065]={"Compression","Reverberation"}, [2066]={"Transfixion"},
        [2067]={"Scission","Detonation"}, [2088]={"Light","Distortion"}, [2089]={"Light","Fusion"},
        [2090]={"Light","Fragmentation"}, [2091]={"Darkness","Fragmentation"}, [2092]={"Darkness","Distortion"},
        [2134]={"Light","Distortion"}, [2135]={"Light","Fusion"}, [2136]={"Light","Fragmentation"},
        [2137]={"Darkness","Fragmentation"}, [2138]={"Darkness","Distortion"},
        [2140]={"Distortion","Reverberation"}, [2272]={"Reverberation","Impaction"},
        [2273]={"Light","Fragmentation"}, [2274]={"Distortion","Detonation"}, [2278]={"Light","Fusion"},
        [2280]={"Light","Fragmentation",d=7}, [2299]={"Fragmentation"}, [2300]={"Gravitation"}, [2301]={"Fusion"},
        [2386]={"Fragmentation","Distortion"}, [2444]={"Fragmentation","Scission"},
        [2445]={"Distortion","Reverberation"}, [2468]={"Fragmentation","Distortion"}, [2469]={"Scission"},
        [2470]={"Scission","Detonation"}, [2472]={"Reverberation","Impaction"}, [2476]={"Fragmentation"},
        [2477]={"Gravitation","Induration"}, [2478]={"Light","Distortion"}, [2479]={"Reverberation","Impaction"},
        [2486]={"Darkness"}, [2487]={"Darkness"}, [2588]={"Scission","Detonation"},
        [2589]={"Light","Fragmentation"}, [2590]={"Gravitation","Reverberation"}, [2594]={"Darkness","Gravitation"},
        [2743]={"Distortion","Scission"}, [2744]={"Fusion","Impaction"}, [2891]={"Reverberation","Transfixion"},
        [2892]={"Fusion","Impaction"}, [2893]={"Fusion","Compression"}, [2894]={"Light","Distortion"},
        [2895]={"Fusion","Compression"}, [2896]={"Fragmentation","Distortion"}, [2897]={"Darkness","Gravitation"},
        [2898]={"Light","Fusion"}, [2899]={"Liquefaction","Transfixion"},
        [2900]={"Liquefaction","Scission","Impaction"}, [2901]={"Fusion","Transfixion"},
        [2902]={"Gravitation","Reverberation",d=7}, [3161]={"Detonation","Impaction"},
        [3162]={"Fusion","Impaction"}, [3163]={"Fragmentation","Compression"}, [3164]={"Light","Distortion"},
        [3168]={"Liquefaction","Transfixion"}, [3169]={"Fragmentation","Compression",d=6},
        [3170]={"Fusion","Transfixion"}, [3171]={"Gravitation","Reverberation"}, [3172]={"Light","Fragmentation"},
        [3176]={"Light","Distortion"}, [3179]={"Light","Distortion"}, [3185]={"Darkness","Fragmentation"},
        [3188]={"Light","Distortion"}, [3189]={"Fragmentation","Distortion"}, [3190]={"Liquefaction","Detonation"},
        [3192]={"Scission","Impaction"}, [3197]={"Fragmentation","Distortion"},
        [3198]={"Reverberation","Transfixion"}, [3199]={"Fusion","Impaction"}, [3200]={"Fusion","Compression"},
        [3201]={"Light","Distortion"}, [3202]={"Light","Fragmentation"}, [3203]={"Darkness","Distortion"},
        [3204]={"Darkness","Fragmentation"}, [3213]={"Distortion","Reverberation"}, [3214]={"Light","Fusion"},
        [3215]={"Distortion","Reverberation"}, [3216]={"Liquefaction","Detonation"},
        [3217]={"Fragmentation","Scission"}, [3231]={"Scission","Detonation"}, [3232]={"Light","Fragmentation"},
        [3233]={"Gravitation","Reverberation"}, [3234]={"Induration","Detonation","Impaction"},
        [3235]={"Light","Fragmentation"}, [3236]={"Fusion","Compression"}, [3237]={"Light","Distortion"},
        [3238]={"Light","Fusion"}, [3239]={"Light","Fragmentation"}, [3240]={"Darkness","Fragmentation"},
        [3243]={"Fragmentation","Distortion"}, [3244]={"Darkness","Gravitation"}, [3245]={"Light","Fusion"},
        [3252]={"Scission","Detonation"}, [3253]={"Gravitation","Transfixion"}, [3254]={"Compression",d=5},
        [3255]={"Darkness","Distortion"}, [3256]={"Transfixion"}, [3257]={"Darkness","Gravitation"},
        [3259]={"Reverberation","Impaction"}, [3261]={"Liquefaction"}, [3262]={"Fusion","Impaction"},
        [3263]={"Reverberation","Impaction"}, [3264]={"Darkness"}, [3283]={"Gravitation","Transfixion"},
        [3284]={"Detonation","Impaction"}, [3285]={"Darkness","Distortion"}, [3286]={"Fusion","Reverberation"},
        [3292]={"Fragmentation"}, [3293]={"Gravitation","Induration"}, [3294]={"Light","Distortion"},
        [3295]={"Reverberation","Impaction"}, [3296]={"Reverberation","Impaction"},
        [3297]={"Fragmentation","Distortion"}, [3303]={"Gravitation","Transfixion"},
        [3305]={"Fusion","Compression",d=7}, [3306]={"Gravitation","Induration"}, [3307]={"Darkness","Gravitation"},
        [3310]={"Fragmentation","Scission"}, [3311]={"Distortion","Reverberation"},
        [3314]={"Detonation","Impaction"}, [3315]={"Fusion"}, [3322]={"Fusion","Impaction"},
        [3323]={"Light","Fusion"}, [3336]={"Darkness","Distortion"}, [3337]={"Gravitation","Transfixion"},
        [3351]={"Transfixion"}, [3356]={"Liquefaction"}, [3381]={"Fragmentation","Transfixion"},
        [3382]={"Gravitation","Scission"}, [3383]={"Fusion","Compression"}, [3385]={"Darkness","Distortion"},
        [3411]={"Transfixion"}, [3412]={"Induration","Detonation"}, [3413]={"Impaction"}, [3414]={"Compression"},
        [3415]={"Transfixion","Impaction"}, [3416]={"Fragmentation"}, [3417]={"Gravitation","Liquefaction"},
        [3418]={"Transfixion","Scission"}, [3419]={"Scission","Detonation"}, [3420]={"Induration","Detonation"},
        [3421]={"Distortion","Reverberation"}, [3422]={"Fusion","Compression"}, [3423]={"Scission"},
        [3424]={"Scission","Detonation"}, [3425]={"Impaction"}, [3431]={"Scission"},
        [3432]={"Fragmentation","Scission"}, [3434]={"Gravitation","Scission"},
        [3435]={"Light","Fragmentation",d=7}, [3436]={"Transfixion","Impaction"}, [3437]={"Fusion","Compression"},
        [3438]={"Light","Fusion"}, [3439]={"Scission","Detonation"}, [3445]={"Detonation","Impaction"},
        [3448]={"Liquefaction"}, [3454]={"Light","Fusion",d=7}, [3466]={"Induration",d=6},
        [3467]={"Liquefaction","Detonation",d=6}, [3468]={"Gravitation","Induration",d=6},
        [3469]={"Light","Fusion",d=8}, [3470]={"Fragmentation","Scission"}, [3471]={"Light","Fusion"},
        [3472]={"Distortion","Reverberation"}, [3473]={"Darkness","Gravitation"},
        [3487]={"Reverberation","Transfixion","Detonation"}, [3488]={"Fusion"}, [3489]={"Darkness","Gravitation"},
        [3490]={"Fragmentation","Distortion"}, [3491]={"Reverberation","Transfixion"},
        [3492]={"Fusion","Impaction"}, [3493]={"Fusion","Compression"}, [3494]={"Light","Distortion"},
        [3495]={"Fragmentation","Distortion"}, [3496]={"Light","Fragmentation"}, [3497]={"Darkness","Distortion"},
        [3498]={"Darkness","Distortion"}, [3499]={"Light","Fragmentation"}, [3500]={"Light","Fragmentation"},
        [3501]={"Light","Distortion"}, [3503]={"Darkness","Gravitation",d=5}, [3536]={"Distortion","Detonation"},
        [3537]={"Darkness","Gravitation"}, [3538]={"Fusion","Compression"}, [3542]={"Light","Distortion"},
        [3543]={"Fusion","Compression"}, [3544]={"Distortion","Reverberation"},
        [3551]={"Gravitation","Transfixion"}, [3556]={"Impaction",d=6}, [3557]={"Induration",d=7},
        [3558]={"Reverberation","Impaction"}, [3559]={"Liquefaction"}, [3560]={"Light","Fragmentation",d=7},
        [3561]={"Fusion",d=6}, [3579]={"Distortion","Scission"}, [3580]={"Fusion","Reverberation"},
        [3581]={"Fragmentation","Compression"}, [3582]={"Gravitation","Liquefaction"},
        [3585]={"Light","Fusion",d=7}, [3591]={"Compression","Scission"}, [3592]={"Fusion","Transfixion"},
        [3593]={"Distortion","Detonation"}, [3594]={"Gravitation","Scission"},
        [3595]={"Fragmentation","Scission",d=6}, [3596]={"Light","Distortion",d=7}, [3611]={"Light","Fusion"},
        [3617]={"Gravitation","Transfixion"}, [3618]={"Fusion","Compression",d=7},
        [3619]={"Gravitation","Induration"}, [3620]={"Darkness","Gravitation"}, [3621]={"Light","Fusion",d=7},
        [3623]={"Fusion","Transfixion",d=6}, [3632]={"Fragmentation","Transfixion"},
        [3633]={"Gravitation","Scission"}, [3634]={"Fusion","Compression"}, [3636]={"Darkness","Distortion"},
        [3637]={"Liquefaction","Transfixion"}, [3638]={"Liquefaction","Scission","Impaction"},
        [3639]={"Fusion","Transfixion"}, [3640]={"Gravitation","Reverberation",d=7}, [3645]={"Light","Fusion"},
        [3647]={"Detonation","Impaction"}, [3653]={"Compression","Scission"}, [3654]={"Fusion","Transfixion"},
        [3655]={"Distortion","Detonation"}, [3656]={"Gravitation","Scission"},
        [3657]={"Fragmentation","Scission",d=6}, [3658]={"Light","Distortion",d=7},
        [3677]={"Detonation","Impaction"}, [3678]={"Fusion","Impaction"}, [3679]={"Fragmentation","Compression"},
        [3680]={"Light","Distortion"}, [3684]={"Liquefaction","Transfixion"},
        [3685]={"Fragmentation","Compression",d=6}, [3686]={"Fusion","Transfixion"},
        [3687]={"Gravitation","Reverberation"}, [3688]={"Light","Fragmentation"}, [3691]={"Fusion"},
        [3699]={"Distortion","Scission"}, [3700]={"Fusion","Reverberation"}, [3701]={"Fragmentation","Compression"},
        [3702]={"Gravitation","Liquefaction"}, [3705]={"Light","Fusion",d=7}, [3707]={"Reverberation","Impaction"},
        [3708]={"Gravitation"}, [3709]={"Light","Distortion"}, [3711]={"Scission","Impaction"},
        [3713]={"Light","Distortion"}, [3715]={"Scission"}, [3716]={"Scission","Impaction"},
        [3718]={"Darkness","Fragmentation"}, [3719]={"Reverberation","Scission"}, [3721]={"Induration"},
        [3722]={"Induration","Detonation"}, [3723]={"Distortion","Reverberation"}, [3725]={"Fusion","Compression"},
        [3726]={"Light","Distortion"}, [3732]={"Impaction",d=6}, [3733]={"Induration",d=7},
        [3734]={"Reverberation","Impaction"}, [3735]={"Liquefaction"}, [3736]={"Light","Fragmentation",d=7},
        [3737]={"Fusion",d=6}, [3740]={"Light","Fusion"}, [3741]={"Darkness","Gravitation"},
        [3742]={"Fragmentation","Transfixion"}, [3743]={"Distortion","Scission"}, [3840]={"Reverberation"},
        [3842]={"Impaction"}, [3843]={"Detonation"}, [3845]={"Transfixion"}, [3846]={"Scission"},
        [3849]={"Impaction"}, [3850]={"Scission"}, [3851]={"Impaction"}, [3853]={"Reverberation"},
        [3854]={"Liquefaction"}, [3857]={"Impaction"}, [3859]={"Reverberation"}, [3863]={"Scission"},
        [3866]={"Transfixion"}, [3867]={"Darkness","Fragmentation"}, [3868]={"Compression"},
        [3875]={"Reverberation"}, [3877]={"Detonation"}, [3885]={"Detonation"}, [3891]={"Impaction"},
        [3892]={"Impaction"}, [3894]={"Liquefaction"}, [3895]={"Reverberation"}, [3897]={"Impaction"},
        [3900]={"Compression"}, [3904]={"Impaction"}, [3905]={"Scission"}, [3909]={"Liquefaction"},
        [3910]={"Induration"}, [3911]={"Darkness","Gravitation"}, [3915]={"Reverberation"}, [3919]={"Liquefaction"},
        [3922]={"Gravitation","Liquefaction"}, [3923]={"Scission"}, [3925]={"Transfixion"}, [3927]={"Scission"},
        [3928]={"Distortion","Detonation"}, [3930]={"Fusion","Reverberation"}, [3931]={"Induration"},
        [3933]={"Light","Distortion"}, [3934]={"Impaction"}, [3938]={"Compression"}, [3941]={"Transfixion"},
        [3942]={"Transfixion"}, [3953]={"Gravitation","Scission"}, [4050]={"Transfixion"}, [4124]={"Liquefaction"},
        [4158]={"Darkness","Fragmentation"}, [4211]={"Gravitation","Transfixion"},
        [4212]={"Detonation","Impaction"}, [4213]={"Darkness","Distortion"}, [4214]={"Fusion","Reverberation"},
    },
    job_abilities = {
        [513]={"Transfixion"}, [521]={"Scission"}, [528]={"Compression"}, [529]={"Transfixion"},
        [534]={"Gravitation","Scission"}, [544]={"Liquefaction"}, [546]={"Impaction"}, [547]={"Compression"},
        [550]={"Fusion","Reverberation"}, [560]={"Scission"}, [562]={"Reverberation"}, [563]={"Induration"},
        [566]={"Gravitation","Induration"}, [570]={"Gravitation","Scission"}, [576]={"Reverberation"},
        [578]={"Detonation"}, [582]={"Distortion","Detonation"}, [592]={"Detonation"},
        [598]={"Fragmentation","Scission"}, [608]={"Induration"}, [612]={"Scission"},
        [614]={"Distortion","Scission"}, [624]={"Impaction"}, [630]={"Fragmentation","Transfixion"},
        [634]={"Fragmentation","Scission"}, [656]={"Compression"}, [667]={"Gravitation","Transfixion"},
        [672]={"Reverberation"}, [674]={"Impaction"}, [675]={"Detonation"}, [677]={"Transfixion"},
        [678]={"Scission"}, [681]={"Impaction"}, [682]={"Scission"}, [683]={"Impaction"}, [685]={"Reverberation"},
        [686]={"Liquefaction"}, [689]={"Impaction"}, [691]={"Reverberation"}, [695]={"Scission"},
        [698]={"Transfixion"}, [699]={"Darkness","Fragmentation"}, [700]={"Compression"}, [707]={"Reverberation"},
        [709]={"Detonation"}, [717]={"Detonation"}, [723]={"Impaction"}, [724]={"Impaction"},
        [726]={"Liquefaction"}, [727]={"Reverberation"}, [728]={"Impaction"}, [732]={"Compression"},
        [736]={"Impaction"}, [737]={"Scission"}, [743]={"Liquefaction"}, [744]={"Induration"},
        [745]={"Darkness","Gravitation"}, [749]={"Reverberation"}, [753]={"Liquefaction"},
        [756]={"Gravitation","Liquefaction"}, [757]={"Scission"}, [759]={"Transfixion"}, [761]={"Scission"},
        [762]={"Distortion","Detonation"}, [764]={"Fusion","Reverberation"}, [765]={"Induration"},
        [767]={"Light","Distortion"}, [768]={"Impaction"}, [772]={"Compression"}, [776]={"Transfixion"},
        [777]={"Transfixion"}, [780]={"Distortion","Detonation"}, [961]={"Scission"}, [964]={"Detonation"},
        [970]={"Fragmentation","Transfixion"},
    },
    }

    -- Skillchain properties and window delay for a skill, by the kind of
    -- action it is ('weapon_skills', 'monster_abilities' for trusts and
    -- monsters, 'job_abilities' for pet abilities) and its ID.
    local function skill_info(kind, id)
        local entry = type(skill_table[kind]) == 'table' and skill_table[kind][id]
        local delay = type(entry) == 'table' and tonumber(entry.d) or nil
        if kind == 'weapon_skills' then
            return ws_props(id), delay
        end
        local props = {}
        if type(entry) == 'table' then
            for _, p in ipairs(entry) do
                if type(p) == 'string' and p ~= '' then props[#props + 1] = norm_prop(p) end
            end
        end
        return props, delay
    end

    -- When a chain's window closes, measured from the skill that made it.
    local function sc_closes_at(st)
        return (st.delay or sc_open_delay) + sc_close_after(st.step) - sc_open_delay
    end

    local function note_ws(actor_id, target_id, ws_id, action, kind)
        if not is_enemy(target_id) then return end
        local now = clock()
        local msg = action.add_effect_message
        local add_tpl = action.has_add_effect and msg and msg > 0 and template(msg) or nil
        local formed = add_tpl and add_tpl:match('^Skillchain: (%a+)')
        local prev = sc_state[target_id]
        if prev and now - prev.t > sc_closes_at(prev) then prev = nil end
        local is_player_ws = kind == 'weapon_skills'
        local ws_name = is_player_ws and action_name(3, ws_id)
            or (kind == 'job_abilities' and action_name(13, ws_id)) or action_name(11, ws_id)
        local props, delay = skill_info(kind, ws_id)
        if formed then
            local step = (prev and prev.step or 1) + 1
            local level = SC_LEVEL[norm_prop(formed)] or 1
            if formed == 'Radiance' or formed == 'Umbra' then level = 4 end
            if prev and (formed == 'Light' or formed == 'Darkness') then
                for _, p in ipairs(prev.props) do
                    if p == formed then level = 4 end   -- Light + Light, Darkness + Darkness
                end
            end
            sc_state[target_id] = { props = { norm_prop(formed) }, step = step, t = now, by = name_of(actor_id),
                                    ws = ws_name, result = formed, level = level, delay = delay,
                                    -- nothing can continue a level-4 chain or one at the last step
                                    closed = level >= 4 or step > sc_max_step }
        elseif #props == 0 then
            return   -- no known skillchain properties: it can't open a chain we can show
        else
            sc_state[target_id] = { props = props, step = 1, t = now, by = name_of(actor_id),
                                    ws = ws_name, delay = delay }
        end
    end

    -- Debuffs on enemies and what they're doing ----------------------------------
    local function note_status(target_id, buff_id, dur, removed)
        if not target_id or not buff_id then return end
        if removed then
            if mob_debuffs[target_id] then mob_debuffs[target_id][buff_id] = nil end
            return
        end
        if not is_enemy(target_id) then return end
        mob_debuffs[target_id] = mob_debuffs[target_id] or {}
        local n = buff_name(buff_id)
        n = n:sub(1, 1):upper() .. n:sub(2)   -- "slow" (as in "is slow") -> "Slow"
        mob_debuffs[target_id][buff_id] = { n = n, start = clock(), dur = dur }
    end

    local function forget_mob(id)
        mob_debuffs[id], mob_doing[id], sc_state[id] = nil, nil, nil
    end

    -- Handlers -----------------------------------------------------------------
    local function on_action(act)
        if type(act) ~= 'table' or not act.targets then return end
        local cat, actor_id = act.category, act.actor_id
        -- Enemy starting or stopping a spell / TP move (for target info).
        if (cat == 7 or cat == 8) and is_enemy(actor_id) then
            local first = act.targets[1] and act.targets[1].actions and act.targets[1].actions[1]
            if act.param == 28787 then
                mob_doing[actor_id] = nil
            elseif first then
                local name = action_name(cat, first.param, actor_id)
                if name then
                    mob_doing[actor_id] = { k = (cat == 8) and 'casting' or 'readying', n = name, t = clock() }
                end
            end
        elseif (cat == 3 or cat == 4 or cat == 11 or cat == 6) and mob_doing[actor_id] then
            mob_doing[actor_id] = nil
        end

        local actor_name = name_of(actor_id)
        local what = action_name(cat, (cat == 7 or cat == 8 or cat == 9 or cat == 12)
            and (act.targets[1] and act.targets[1].actions and act.targets[1].actions[1]
                 and act.targets[1].actions[1].param) or act.param, actor_id)
        if (cat == 7 or cat == 8) and act.param == 28787 then return end   -- interrupted: nothing to log

        for _, target in ipairs(act.targets) do
            local src, taken = source_of(actor_id, target.id)
            local target_name = name_of(target.id)
            for _, a in ipairs(target.actions or {}) do
                local tpl, color = template(a.message)
                if tpl then
                    local f = { actor = actor_name, target = target_name, number = a.param,
                                spell = what, ability = what, weapon_skill = what, item = what }
                    if tpl:find('${status}', 1, true) then f.status = buff_name(a.param) end
                    -- "uses a Old Case. X obtains a ${item2}": the item found is the value.
                    if tpl:find('${item2}', 1, true) and not tpl:find('${number}', 1, true) then
                        f.item2 = item_name(a.param)
                    end
                    -- Debuffs landing on (or wearing off) enemies.
                    if f.status and not tpl:find('no longer') and not tpl:find('wears off') then
                        note_status(target.id, a.param, base_duration(cat, act.param))
                    elseif f.status then
                        note_status(target.id, a.param, nil, true)
                    end
                    if src then
                        local kind = kind_of(tpl, color, cat)
                        local line = { text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, taken) }
                        if cat == 7 or cat == 8 then line.col = 'cast' end   -- "readies" / "starts casting"
                        -- Damage meter data, for damage dealt by one of us to an enemy.
                        if not taken and is_enemy(target.id) then
                            line.a = actor_name
                            local dmg = (color == 'D' and tpl:find('points of damage')) and tonumber(a.param) or nil
                            local hit_cat = (cat == 1) and 'melee' or (cat == 2) and 'ranged' or (cat == 3) and 'ws'
                                or (cat == 4) and 'spell' or (cat == 6 or cat == 14 or cat == 15) and 'ja'
                                or (cat == 13) and 'pet' or (cat == 11) and 'ws' or 'other'
                            line.m = hit_cat
                            if dmg then line.d = dmg end
                            if hit_cat == 'melee' or hit_cat == 'ranged' or hit_cat == 'ws' then
                                line.h = (kind == 'miss') and 0 or 1
                            end
                            if a.message == 67 or a.message == 353 then line.cr = 1 end
                            if hit_cat == 'ws' then line.w = what end
                        end
                        push(line)
                    end
                    -- Weapon skills (3), trust/monster moves (11) and pet abilities (13) by one of us.
                    if (cat == 3 or cat == 11 or cat == 13) and group_of(actor_id) and color ~= 'M' then
                        note_ws(actor_id, target.id, act.param, a,
                                (cat == 3) and 'weapon_skills' or (cat == 13) and 'job_abilities' or 'monster_abilities')
                    end
                end
                -- Additional effects (skillchains, enspells, ...) and spikes.
                for _, extra in ipairs({ { a.has_add_effect, a.add_effect_message, a.add_effect_param },
                                         { a.has_spike_effect, a.spike_effect_message, a.spike_effect_param } }) do
                    local has, msg, param = extra[1], extra[2], extra[3]
                    local etpl, ecolor = template(msg)
                    if has and msg and msg > 0 and etpl and src then
                        local f = { actor = actor_name, target = target_name, number = param, status = buff_name(param) }
                        local kind = kind_of(etpl, ecolor, cat)
                        local line = { text = fill(etpl, f), k = kind, s = src, col = color_key(kind, src, taken) }
                        if not taken and is_enemy(target.id) and ecolor == 'D' and etpl:find('points of damage') then
                            line.a, line.d = actor_name, tonumber(param)
                            line.m = (kind == 'sc') and 'sc' or 'add'
                        end
                        push(line)
                    end
                end
            end
        end
    end

    local function on_action_message(actor_id, target_id, _ai, _ti, message_id, p1, p2)
        local tpl, color = template(message_id)
        if not tpl then return end
        if tpl:find('${status}', 1, true) and (tpl:find('no longer') or tpl:find('wears off')) then
            note_status(target_id, p1, nil, true)
        end
        if tpl:find('defeats') or tpl:find('falls to the ground') then
            forget_mob(target_id)
        end
        local src, taken = source_of(actor_id, target_id)
        if not src then return end
        local f = { actor = name_of(actor_id), target = name_of(target_id), number = p1, number2 = p2,
                    status = buff_name(p1) }
        if tpl:find('${regime}', 1, true) then
            f.regime = roe_name(p1) or roe_name(p2) or ('objective #' .. tostring(p1))
        end
        if tpl:find('${item}', 1, true) then f.item = item_name(p1) end
        if tpl:find('${item2}', 1, true) then
            f.item2 = item_name(tpl:find('${item}', 1, true) and p2 or p1)
        end
        local kind = kind_of(tpl, color, 0)
        push({ text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, taken) })
    end

    local function on_reward_packet(packet)
        local msg = packet['Message']
        local tpl, color = template(msg)
        if not tpl then return end
        local src = group_of(packet['Player'])
        if not src then return end
        local p1, p2 = packet['Param 1'], packet['Param 2']
        local f = { actor = name_of(packet['Player']), target = name_of(packet['Target']),
                    number = p1, number2 = p2 }
        -- Records of Eminence lines name the objective (${regime}): its ID
        -- is the first value (the "Progress: x/y" line that follows uses
        -- both values for the count). Looked up in Windower's own list of
        -- objectives.
        if tpl:find('${regime}', 1, true) then
            f.regime = roe_name(p1) or roe_name(p2) or ('objective #' .. tostring(p1))
        end
        -- Reward lines name an item (${item}) by its ID, with the count second.
        if tpl:find('${item}', 1, true) then
            f.item = item_name(p1)
        end
        local kind = kind_of(tpl, color, 0)
        push({ text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, false) })
    end

    -- What build_status sends -------------------------------------------------------
    local function take_lines()
        if #buffer == 0 then return nil end
        local out = buffer
        buffer = {}
        return out
    end

    local function target_info(target_id)
        if not target_id then return nil end
        local now = clock()
        local list = {}
        for buff_id, d in pairs(mob_debuffs[target_id] or {}) do
            local left = d.dur and (d.dur - (now - d.start)) or nil
            if left and left < -battle_debuff_grace then
                mob_debuffs[target_id][buff_id] = nil
            else
                list[#list + 1] = { n = d.n, left = left and math.floor(left + 0.5) or nil,
                                    ago = math.floor(now - d.start) }
            end
        end
        table.sort(list, function(a, b) return a.n < b.n end)
        local doing = mob_doing[target_id]
        if doing and now - doing.t > battle_doing_timeout then
            mob_doing[target_id], doing = nil, nil
        end
        if #list == 0 and not doing then return nil end
        return { debuffs = list, doing = doing and { k = doing.k, n = doing.n, s = round1(now - doing.t) } or nil }
    end

    local function sc_window(target_id)
        local st = target_id and sc_state[target_id]
        if not st then return nil end
        local age = clock() - st.t
        local closes = sc_closes_at(st)
        if age > closes then sc_state[target_id] = nil; return nil end
        local closers = {}
        local ok, abilities = pcall(windower.ffxi.get_abilities)
        for _, ws_id in ipairs((not st.closed) and ok and abilities and abilities.weapon_skills or {}) do
            local r, lvl = combine(st.props, ws_props(ws_id))
            if r then closers[#closers + 1] = { n = action_name(3, ws_id) or ('#' .. ws_id), r = r, l = lvl } end
        end
        table.sort(closers, function(a, b) if a.l ~= b.l then return a.l > b.l end return a.n < b.n end)
        return { props = st.props, step = st.step, age = round1(age), opens = st.delay or sc_open_delay, closes = closes,
                 by = st.by, ws = st.ws, result = st.result, level = st.level, closed = st.closed or nil,
                 closers = closers }
    end

    local function recasts()
        local out = {}
        local ok, ja = pcall(windower.ffxi.get_ability_recasts)
        if ok and type(ja) == 'table' then
            for id, secs in pairs(ja) do
                if type(secs) == 'number' and secs > 0 then
                    local r = res and res.ability_recasts and res.ability_recasts[id]
                    local line = { n = r and r.en or ('Ability recast #' .. id), s = round1(secs), k = 'ja' }
                    if line.n == 'Stratagems' then
                        -- The game gives one timer: until every charge is back.
                        -- Show charges ready and the time to the next one.
                        local okp, me = pcall(windower.ffxi.get_player)
                        local lvl, main = 0, false
                        if okp and me then
                            if me.main_job == 'SCH' then lvl, main = me.main_job_level or 0, true
                            elseif me.sub_job == 'SCH' then lvl = me.sub_job_level or 0 end
                        end
                        local max = (lvl >= 90 and 5) or (lvl >= 70 and 4) or (lvl >= 50 and 3) or (lvl >= 30 and 2) or 1
                        local per = 240 / max
                        local jp = main and me.job_points and me.job_points.sch
                        if jp and (jp.jp_spent or 0) >= 550 then per = 33 end   -- job point gift
                        if secs > max * per then per = secs / max end           -- never less than the game says
                        local used = math.ceil(secs / per - 1e-6)
                        line.s = round1(secs - (used - 1) * per)
                        line.c, line.m, line.p = max - used, max, round1(per)
                    end
                    out[#out + 1] = line
                end
            end
        end
        local ok2, ma = pcall(windower.ffxi.get_spell_recasts)
        if ok2 and type(ma) == 'table' then
            for id, ticks in pairs(ma) do
                if type(ticks) == 'number' and ticks > 0 then
                    local s = res and res.spells and res.spells[id]
                    if s then out[#out + 1] = { n = s.en, s = round1(ticks / 60), k = 'ma' } end
                end
            end
        end
        table.sort(out, function(a, b) return a.s < b.s end)
        return out
    end

    windower.register_event('action', function(act)
        local ok, err = pcall(on_action, act)
        if not ok and battle_debug then print('MogWatch battle error: ' .. tostring(err)) end
    end)
    windower.register_event('action message', function(...)
        local ok, err = pcall(on_action_message, ...)
        if not ok and battle_debug then print('MogWatch battle error: ' .. tostring(err)) end
    end)
    windower.register_event('incoming chunk', function(id, original)
        if id ~= 0x02D or not packets then return end
        local ok, packet = pcall(packets.parse, 'incoming', original)
        if ok and packet then pcall(on_reward_packet, packet) end
    end)
    windower.register_event('zone change', function()
        mob_debuffs, mob_doing, sc_state = {}, {}, {}
    end)

    return { take_lines = take_lines, target_info = target_info, sc_window = sc_window, recasts = recasts,
             -- for tests
             _on_action = on_action, _on_action_message = on_action_message, _on_reward = on_reward_packet,
             _combine = combine, _ws_props = ws_props }
end)()

-- Forward declaration: build_counter_status (Counter integration) is
-- defined much further down, alongside the rest of Counter's ported
-- state/functions, but build_status() below needs to call it on every
-- status frame.
local build_counter_status

-- ---------------------------------------------------------------------------
-- Treasure pool
-- ---------------------------------------------------------------------------
-- What's in the pool, who has lotted or passed on each item, and how long
-- until it drops. Built from two server packets:
--   0x0D2  an item came into the pool (slot, item, count, when it dropped)
--   0x0D3  someone lotted or passed on a slot, or the item left the pool
--          (given to the highest lotter, or lost to the floor)
-- Items stay in the pool for 5 minutes (sooner when it fills up).
local treasure = (function()
    local POOL_SECONDS = 300
    local pool = {}       -- slot -> {item, name, count, ts, lots = {name -> lot (-1 = pass)}, order = {names}, hi, hilot}
    local recent = {}     -- {name, count, winner, lot, at} items that just left the pool

    local res_items
    local function item_name(id)
        if not res_items then
            local ok, r = pcall(require, 'resources')
            res_items = ok and r and r.items or {}
        end
        local it = res_items[id]
        return it and (it.english or it.name) or ('Item #' .. tostring(id))
    end

    local function clean(name)
        if type(name) ~= 'string' then return nil end
        name = name:gsub('%z.*$', '')
        return name ~= '' and name or nil
    end

    local function on_found(p)
        local slot, item = p['Index'], p['Item']
        if not slot or not item or item == 0 then return end
        local ts = tonumber(p['Timestamp']) or 0
        local now = os.time()
        -- The drop time comes from the server's clock; if it's far off from
        -- this PC's, count from when the item showed up instead.
        if ts <= 0 or ts > now + 60 or ts < now - POOL_SECONDS - 60 then ts = now end
        local old = pool[slot]
        if old and old.item == item and math.abs(old.ts - ts) < 5 then return end
        pool[slot] = { item = item, name = item_name(item), count = math.max(1, tonumber(p['Count']) or 1),
                       ts = ts, lots = {}, order = {} }
    end

    local function on_lot(p)
        local slot = p['Index']
        local e = slot and pool[slot]
        local who = clean(p['Current Lotter Name'])
        local lot = tonumber(p['Current Lot'])
        if e and who and lot then
            if not e.lots[who] then e.order[#e.order + 1] = who end
            e.lots[who] = (lot == 0xFFFF) and -1 or lot
        end
        local hi, hilot = clean(p['Highest Lotter Name']), tonumber(p['Highest Lot'])
        if e and hi and hilot and hilot > 0 and hilot ~= 0xFFFF then
            e.hi, e.hilot = hi, hilot
            if not e.lots[hi] then e.order[#e.order + 1] = hi; e.lots[hi] = hilot end
        end
        local drop = tonumber(p['Drop']) or 0
        if drop ~= 0 and e then
            local winner = (drop == 1) and (hi or e.hi or who) or nil
            table.insert(recent, 1, { name = e.name, count = e.count, winner = winner,
                                      lot = winner and (hilot ~= 0xFFFF and hilot or e.hilot) or nil, at = os.time() })
            while #recent > 8 do table.remove(recent) end
            pool[slot] = nil
        end
    end

    local function status()
        local now = os.time()
        local items = {}
        for slot, e in pairs(pool) do
            local left = e.ts + POOL_SECONDS - now
            if left < -30 then
                pool[slot] = nil      -- missed its drop message
            else
                local lots = {}
                for _, who in ipairs(e.order) do
                    local lot = e.lots[who]
                    lots[#lots + 1] = (lot == -1) and { n = who, pass = true } or { n = who, lot = lot }
                end
                items[#items + 1] = { slot = slot, item = e.item, name = e.name, count = e.count,
                                      left = math.max(0, left), lots = lots,
                                      hi = e.hi, hilot = e.hilot }
            end
        end
        table.sort(items, function(a, b) return a.left < b.left end)
        local done = {}
        for _, r in ipairs(recent) do
            if now - r.at <= 60 then
                done[#done + 1] = { name = r.name, count = r.count, winner = r.winner, lot = r.lot, ago = now - r.at }
            end
        end
        return { pool = items, recent = done }
    end

    windower.register_event('incoming chunk', function(id, original)
        if (id ~= 0x0D2 and id ~= 0x0D3) or not packets then return end
        local ok, packet = pcall(packets.parse, 'incoming', original)
        if not ok or not packet then return end
        if id == 0x0D2 then pcall(on_found, packet) else pcall(on_lot, packet) end
    end)
    windower.register_event('zone change', function()
        pool = {}       -- the game sends the pool again after zoning
    end)

    return { status = status, _found = on_found, _lot = on_lot,
             _reset = function() pool, recent = {}, {} end }
end)()

-- ---------------------------------------------------------------------------
-- Inventory
-- ---------------------------------------------------------------------------
-- Every bag the game client knows about (inventory, Mog Safe, Storage,
-- Mog Locker, Satchel, Sack, Case, Wardrobes) with its items and free
-- slots. A whole inventory is too big for one status frame, so each frame
-- carries ONE bag: a bag that just changed goes first, otherwise the next
-- bag in turn, once a second. The app puts the bags back together.
local inventory = (function()
    local BAGS = {
        { 'inventory', 'Inventory' }, { 'safe', 'Mog Safe' }, { 'safe2', 'Mog Safe 2' },
        { 'storage', 'Storage' }, { 'locker', 'Mog Locker' }, { 'satchel', 'Mog Satchel' },
        { 'sack', 'Mog Sack' }, { 'case', 'Mog Case' }, { 'wardrobe', 'Mog Wardrobe' },
        { 'wardrobe2', 'Mog Wardrobe 2' }, { 'wardrobe3', 'Mog Wardrobe 3' }, { 'wardrobe4', 'Mog Wardrobe 4' },
        { 'wardrobe5', 'Mog Wardrobe 5' }, { 'wardrobe6', 'Mog Wardrobe 6' }, { 'wardrobe7', 'Mog Wardrobe 7' },
        { 'wardrobe8', 'Mog Wardrobe 8' },
    }
    local built = {}         -- bag key -> encoded bag (sent as is, so unchanged frames stay identical)
    local sigs = {}          -- bag key -> signature, to notice changes
    local queue = {}         -- bag keys waiting to go out first (they changed)
    local turn = 0
    local current = nil      -- the bag riding the frames right now
    local last_scan, last_turn = -10, -10
    local gil, order = 0, {}

    local res_items
    local function item_name(id)
        if not res_items then
            local ok, r = pcall(require, 'resources')
            res_items = ok and r and r.items or {}
        end
        local it = res_items[id]
        return it and (it.english or it.name) or ('Item #' .. tostring(id))
    end

    local function scan()
        local ok, items = pcall(windower.ffxi.get_items)
        if not ok or type(items) ~= 'table' then return end
        local ok_info, info = pcall(windower.ffxi.get_bag_info)
        if not ok_info then info = nil end
        gil = tonumber(items.gil) or gil
        order = {}
        for _, b in ipairs(BAGS) do
            local key, label = b[1], b[2]
            local bag = items[key]
            local binfo = info and info[key] or nil
            local enabled = type(bag) == 'table' and bag.enabled ~= false
            if binfo and binfo.enabled == false then enabled = false end
            if enabled then
                local max = tonumber(type(bag) == 'table' and bag.max) or (binfo and tonumber(binfo.max)) or 80
                local list, sig, used = {}, max, 0
                for i = 1, math.min(max, 80) do
                    local it = bag[i]
                    if type(it) == 'table' and it.id and it.id ~= 0 and it.id ~= 65535 then
                        used = used + 1
                        local n = tonumber(it.count) or 1
                        list[#list + 1] = { item_name(it.id), n }
                        sig = (sig * 31 + it.id * 7 + n + i) % 2147483647
                    end
                end
                order[#order + 1] = key
                if sigs[key] ~= sig then
                    sigs[key] = sig
                    built[key] = { b = key, n = label, max = max, used = used, it = list }
                    queue[#queue + 1] = key
                end
            else
                built[key], sigs[key] = nil, nil
            end
        end
    end

    -- The bag for this frame.
    local function frame()
        local now = os.clock()
        if now - last_scan >= 1.0 then
            last_scan = now
            pcall(scan)
        end
        if (now - last_turn >= 1.0 or not current) and #order > 0 then
            last_turn = now
            local key = table.remove(queue, 1)
            while key and not built[key] do key = table.remove(queue, 1) end
            if not key then
                turn = turn % #order + 1
                key = order[turn]
            end
            current = built[key]
        end
        if not current then return nil end
        return { bag = current, bags = order, gil = gil }
    end

    windower.register_event('zone change', function() last_scan = -10 end)
    return { frame = frame, _scan = scan }
end)()

-- --- Player stats (the Player panel's Stats section) ----------------------
--
-- Exact totals come from the game itself: STR-CHR from packet 0x061, and
-- Accuracy, Attack, Evasion and Defense from the game's own /checkparam
-- reply (gear, traits, merits, food and buffs all counted). MogWatch asks
-- for it quietly whenever your gear, job or buffs change, and keeps the
-- reply out of your chat log. Stats the game never totals (Double Attack,
-- Haste, Store TP...) are added up from the descriptions and augments of
-- the gear you have on. The idea of reading gear text came from the
-- Checkparam addon (from20020516 and Kigen); the code below is MogWatch's own.
local gearstats = (function()
    local M = {}
    local ext_ok, extdata = pcall(require, 'extdata')
    local STAT_NAMES = {'STR', 'DEX', 'VIT', 'AGI', 'INT', 'MND', 'CHR'}
    local SLOTS = {'main', 'sub', 'range', 'ammo', 'head', 'neck', 'left_ear', 'right_ear', 'body', 'hands',
                   'left_ring', 'right_ring', 'back', 'waist', 'legs', 'feet'}
    -- /checkparam reply lines: message id -> the two numbers it carries.
    local CHECK_MSG = {
        [712] = {'acc', 'att'}, [713] = {'acc2', 'att2'}, [714] = {'racc', 'ratt'},
        [715] = {'eva', 'def'}, [731] = {'ilvl'},
    }
    local CHECK_TEXT = {
        {'Primary Accuracy:%s*(%d+)%s*/%s*Primary Attack:%s*(%d+)', 'acc', 'att'},
        {'Auxiliary Accuracy:%s*(%d+)%s*/%s*Auxiliary Attack:%s*(%d+)', 'acc2', 'att2'},
        {'Ranged Accuracy:%s*(%d+)%s*/%s*Ranged Attack:%s*(%d+)', 'racc', 'ratt'},
        {'Evasion:%s*(%d+)%s*/%s*Defense:%s*(%d+)', 'eva', 'def'},
        {'Average item level:%s*(%d+)', 'ilvl'},
    }
    -- Gear wording -> stat. Keys are lower case with spaces and quotes
    -- removed. false means "a different stat that only looks similar", so
    -- e.g. Rng. Acc. is never counted as Accuracy.
    local GEAR_KEYS = {
        ['accuracy'] = 'acc', ['acc.'] = 'acc',
        ['rng.acc.'] = false, ['rangedaccuracy'] = false, ['rng.accuracy'] = false,
        ['weaponskillaccuracy'] = false, ['weaponskillacc.'] = false, ['magicaccuracyskill'] = false,
        ['attack'] = false, ['atk.'] = false,
        ['magicaccuracy'] = 'macc', ['mag.acc.'] = 'macc', ['magicacc.'] = 'macc', ['m.acc.'] = 'macc',
        ['evasion'] = 'eva', ['eva.'] = 'eva',
        ['magicevasion'] = 'meva', ['mag.evasion'] = 'meva', ['mag.eva.'] = 'meva', ['magiceva.'] = 'meva',
        ['m.eva.'] = 'meva',
        ['magicattackbonus'] = 'mab', ['magicatk.bonus'] = 'mab', ['mag.atk.bns.'] = 'mab',
        ['magicatk.bns.'] = 'mab', ['m.atk.b.'] = 'mab', ['m.atk.bonus'] = 'mab', ['mag.atk.bonus'] = 'mab',
        ['m.accuracy'] = 'macc', ['r.accuracy'] = false, ['m.evasion'] = 'meva',
        ['haste'] = 'haste',
        ['doubleattack'] = 'da', ['dbl.atk.'] = 'da', ['doubleatk.'] = 'da',
        ['tripleattack'] = 'ta', ['tripleatk.'] = 'ta',
        ['quadrupleattack'] = 'qa', ['quad.atk.'] = 'qa', ['quadrupleatk.'] = 'qa', ['quadattack'] = 'qa',
        ['storetp'] = 'stp',
        ['dualwield'] = 'dw',
        ['criticalhitrate'] = 'crit', ['crit.hitrate'] = 'crit', ['crit.rate'] = 'crit',
        ['criticalhitdamage'] = 'critdmg', ['crit.hitdamage'] = 'critdmg', ['crit.hitdmg.'] = 'critdmg',
        ['criticalhitdmg.'] = 'critdmg', ['crit.dmg.'] = 'critdmg',
        ['weaponskilldamage'] = 'wsd', ['weaponskilldmg.'] = 'wsd',
        ['damagetaken'] = 'dt', ['dmg.taken'] = 'dt',
        ['physicaldamagetaken'] = 'pdt', ['phys.dmg.taken'] = 'pdt', ['physicaldmg.taken'] = 'pdt',
        ['phys.damagetaken'] = 'pdt',
        ['magicdamagetaken'] = 'mdt', ['magicdmg.taken'] = 'mdt', ['mag.dmg.taken'] = 'mdt',
        ['breathdamagetaken'] = false, ['breathdmg.taken'] = false,
        -- The II versions are separate stats with their own caps.
        ['damagetakenii'] = 'dt2', ['dmg.takenii'] = 'dt2',
        ['physicaldamagetakenii'] = 'pdt2', ['phys.dmg.takenii'] = 'pdt2', ['physicaldmg.takenii'] = 'pdt2',
        ['phys.damagetakenii'] = 'pdt2',
        ['magicdamagetakenii'] = 'mdt2', ['magicdmg.takenii'] = 'mdt2', ['mag.dmg.takenii'] = 'mdt2',
        ['breathdamagetakenii'] = false,
        ['fastcast'] = 'fc',
        ['curepotency'] = 'cure', ['curepotencyii'] = 'cure2',
        ['potencyofcureeffectreceived'] = 'curercv', ['potencyofcureeffectsreceived'] = 'curercv',
        ['curepotencyreceived'] = 'curercv',
        ['subtleblow'] = 'sb', ['subtleblowii'] = 'sb2',
        ['tpbonus'] = 'tpb',
        ['skillchainbonus'] = 'scb', ['skillchaindamage'] = 'scb', ['skillchaindmg.'] = 'scb',
        ['regain'] = 'regain',
        ['counter'] = 'counter', ['counterrate'] = false, ['counterdamage'] = false,
        ['counterattack'] = false,
        ['kickattacks'] = 'kick', ['kickattacksattack'] = false, ['kicksattack'] = false,
        ['martialarts'] = 'ma',
        ['magicburstdamage'] = 'mbd', ['magicburstdmg.'] = 'mbd',
        ['magicburstdamageii'] = 'mbd2', ['magicburstdmg.ii'] = 'mbd2',
        ['magicburstaccuracy'] = false,
        ['magicdamage'] = 'mdmg', ['magicdmg.'] = 'mdmg', ['mag.dmg.'] = 'mdmg',
        ['magicdef.bonus'] = 'mdb', ['magicdefbonus'] = 'mdb', ['magic.def.bonus'] = 'mdb',
        ['magicdefensebonus'] = 'mdb', ['magicdefense'] = 'mdb', ['mag.def.bns.'] = 'mdb',
        ['magicdef.bns.'] = 'mdb', ['mag.def.bonus'] = 'mdb', ['mag.def.bon.'] = 'mdb',
        ['m.def.bonus'] = 'mdb', ['m.def.b.'] = 'mdb',
        ['shielddef.bonus'] = false,
        ['conservemp'] = 'cmp',
        ['snapshot'] = 'snap',
        ['rapidshot'] = 'rapid',
        ['physicaldamagelimit'] = 'pdl', ['phys.dmg.limit'] = 'pdl', ['physicaldmg.limit'] = 'pdl',
        ['phys.damagelimit'] = 'pdl',
        ['enmity'] = 'enmity',
        ['refresh'] = 'refresh',
        ['regen'] = 'regen',
        ['treasurehunter'] = 'th',
    }
    -- When the stat words come after other words, these words right before
    -- them make it a different stat ("Magic critical hit rate", "Enemy
    -- critical hit rate", "Synergy damage taken", "Annuls damage taken"...),
    -- so it isn't counted. Other words there are just the end of the text
    -- before ("...effect", a full stop, a name in quotes) and are skipped.
    local NOT_SAME_STAT = {}
    for _, w in ipairs({'magic', 'mag.', 'm.', 'r.', 'enemy', 'synergy', 'critical', 'crit.', 'counter',
                        'absorbs', 'annuls', 'elemental', 'elem.', 'step', 'flourish', 'barrage', 'burst',
                        'attack', 'attacks', 'blood', 'pact', 'ranged', 'rng.', 'pet', 'breath', 'shield'}) do
        NOT_SAME_STAT[w] = true
    end
    -- Anything after one of these only applies sometimes (set bonuses,
    -- latents, pets, day/weather, certain areas...), so it isn't counted.
    local CUT = {'set:', 'latent effect', 'unity ranking', 'pet:', 'avatar:', 'automaton:', 'wyvern:',
                 'luopan:', 'enchantment:', 'aftermath', 'additional effect', 'occasionally', 'daytime',
                 'nighttime', 'weather', 'dynamis', 'reives', 'campaign', 'assault', 'salvage', 'besieged',
                 'odyssey', 'dispense', 'vs.', ' day:', 'when ', 'while ', 'during', 'outside', 'depending',
                 'trust:', 'in areas', 'if ', 'against '}

    local base, added, game_att, game_def = nil, nil, nil, nil
    local check = {}
    local check_subject = nil
    local gear, gear_sig = {}, nil
    local seen_sig = nil            -- gear at the last look (GearSwap can change it many times a second)
    local next_scan = 0
    local want_check_at, last_check_sent, quiet_until = nil, -100, 0
    local watch_sig = nil
    -- Item descriptions: only the English text, as plain strings (Windower's
    -- full item_descriptions table is large and slows Lua's garbage
    -- collector for as long as it's loaded). Read a slice at a time over a
    -- few seconds, so loading it never stalls the game.
    local descs, desc_loader = nil, nil
    local DESC_LINES_PER_TICK = 400

    local function unescape(s)
        return (s:gsub('\\(.)', function(c)
            if c == 'n' then return '\n' end
            return c
        end))
    end

    function M.load_descriptions(path, step)
        local out = {}
        local f = io.open(path, 'r')
        if not f then return out end
        local n = 0
        for line in f:lines() do
            local id, en = line:match('^%s*%[(%d+)%] = {id=%d+,en="(.-)",ja="')
            if id then out[tonumber(id)] = unescape(en) end
            n = n + 1
            if step and n % step == 0 then coroutine.yield() end
        end
        f:close()
        return out
    end

    local function descriptions_ready()
        if descs then return true end
        if not desc_loader then
            local path = (windower.windower_path or '') .. 'res/item_descriptions.lua'
            desc_loader = coroutine.create(function() return M.load_descriptions(path, DESC_LINES_PER_TICK) end)
        end
        local ok, result = coroutine.resume(desc_loader)
        if not ok then
            descs = {}            -- couldn't read it: gear stats stay empty, nothing else breaks
        elseif coroutine.status(desc_loader) == 'dead' then
            descs = result or {}
        end
        if descs then desc_loader = nil end
        return descs ~= nil
    end

    local function s16(data, off)
        local v = read_u16_le(data, off)
        if v and v >= 32768 then v = v - 65536 end
        return v
    end

    function M.add_text(t, text)
        if type(text) ~= 'string' then return end
        local low = text:lower():gsub('[\r\n]', ' ')
        local cut = #low + 1
        for _, m in ipairs(CUT) do
            local p = low:find(m, 1, true)
            if p and p < cut then cut = p end
        end
        low = low:sub(1, cut - 1):gsub('"', '')
        for name, sign, num in low:gmatch("([%a][%a%.%s']-)%s*([%+%-])%s*(%d+)") do
            local words = {}
            for w in name:gmatch('%S+') do words[#words + 1] = w end
            -- Longest match first: "magic damage taken" before "damage taken".
            for i = 1, #words do
                local stat = GEAR_KEYS[table.concat(words, '', i)]
                if stat ~= nil then
                    if stat and i > 1 and NOT_SAME_STAT[words[i - 1]] then stat = false end
                    if stat then
                        t[stat] = (t[stat] or 0) + (sign == '-' and -1 or 1) * tonumber(num)
                    end
                    break
                end
            end
        end
    end

    local function add_item(t, it)
        M.add_text(t, descs and descs[it.id])
        if ext_ok and type(it.extdata) == 'string' and #it.extdata == 24 then
            local ok, dec = pcall(extdata.decode, it)
            if ok and type(dec) == 'table' and type(dec.augments) == 'table' then
                for _, a in ipairs(dec.augments) do M.add_text(t, a) end
            end
        end
    end

    local function scan_gear()
        local ok, eq = pcall(windower.ffxi.get_items, 'equipment')
        if not ok or type(eq) ~= 'table' then return end
        local parts, items = {}, {}
        for _, slot in ipairs(SLOTS) do
            local idx, bag = eq[slot] or 0, eq[slot .. '_bag'] or 0
            if idx > 0 then
                local okI, it = pcall(windower.ffxi.get_items, bag, idx)
                if okI and type(it) == 'table' and (it.id or 0) > 0 then
                    parts[#parts + 1] = slot .. ':' .. it.id .. ':' .. (it.extdata or '')
                    items[#items + 1] = it
                end
            end
        end
        local sig = table.concat(parts, ';')
        -- Only add it up once the gear has stayed the same for a whole look
        -- (GearSwap swaps sets for every action; no need to follow each one).
        local settled = sig == seen_sig
        seen_sig = sig
        if sig == gear_sig or not settled then return end
        gear_sig = sig
        local t = {}
        for _, it in ipairs(items) do add_item(t, it) end
        for k, v in pairs(t) do if v == 0 then t[k] = nil end end
        gear = t
    end

    -- Ask the game for fresh totals once things have been still for 2 s
    -- (each new change pushes it back, so a burst of swaps asks only once).
    function M.ask()
        want_check_at = os.clock() + 2
    end

    function M.tick(player)
        local now = os.clock()
        if not descs then
            descriptions_ready()
        end
        if now >= next_scan and descs then
            next_scan = now + 1
            pcall(scan_gear)
            local buffs = type(player.buffs) == 'table' and table.concat(player.buffs, ',') or ''
            local s = table.concat({player.main_job_id or 0, player.sub_job_id or 0, player.main_job_level or 0,
                                    player.sub_job_level or 0, buffs, gear_sig or ''}, '|')
            if s ~= watch_sig then
                watch_sig = s
                M.ask()
            end
        end
        if want_check_at and now >= want_check_at and now - last_check_sent >= 10 then
            local st = player.status
            -- Only while idle, fighting, resting or riding (not in a cutscene or menu event).
            if st == 0 or st == 1 or st == 5 or st == 33 or st == 85 then
                want_check_at = nil
                last_check_sent = now
                quiet_until = now + 4
                check_subject = nil
                windower.send_command('input /checkparam <me>')
            end
        end
    end

    function M.frame()
        local out = {gear = gear}
        if base then
            out.base, out.added = base, added
        end
        out.attack, out.defense = game_att, game_def
        if next(check) then out.check = check end
        return out
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x061 and #data >= 0x34 then
            local b, a = {}, {}
            for i, n in ipairs(STAT_NAMES) do
                b[n] = read_u16_le(data, 0x14 + (i - 1) * 2)
                a[n] = s16(data, 0x22 + (i - 1) * 2)
            end
            base, added = b, a
            game_att = read_u16_le(data, 0x30)
            game_def = read_u16_le(data, 0x32)
        elseif id == 0x029 and #data >= 0x1A then
            local msg = read_u16_le(data, 0x18)
            if msg ~= 733 and not CHECK_MSG[msg] then return end
            local me = windower.ffxi.get_player()
            local my_id = me and me.id
            local target = read_u32_le(data, 0x08)
            if msg == 733 then
                check_subject = target
            else
                local who = (target and target ~= 0) and target or check_subject
                if who == my_id then
                    local keys = CHECK_MSG[msg]
                    check[keys[1]] = read_u32_le(data, 0x0C)
                    if keys[2] then check[keys[2]] = read_u32_le(data, 0x10) end
                    check.at = os.time()
                end
            end
            if os.clock() < quiet_until then return true end
        end
    end)

    -- In case the reply arrives as plain text instead.
    windower.register_event('incoming text', function(original)
        if os.clock() >= quiet_until or type(original) ~= 'string' then return end
        local text = original:gsub('[%z\1-\31\127]', '')
        for _, p in ipairs(CHECK_TEXT) do
            local x, y = text:match(p[1])
            if x then
                check[p[2]] = tonumber(x)
                if p[3] then check[p[3]] = tonumber(y) end
                check.at = os.time()
                return true
            end
        end
        local me = windower.ffxi.get_player()
        if me and me.name and text:match('^%s*' .. me.name .. ':%s*$') then return true end
    end)

    return M
end)()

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
        activeBuffs = build_active_buffs(player)
        pcall(gearstats.tick, player)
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

    local counter_ok, counter_data = pcall(build_counter_status)
    if not counter_ok then
        counter_data = nil
    end

    local status = {
        -- Whose frame this is, so one MogWatch can follow several
        -- characters (multi-boxing) and keep their data apart.
        charId = player.id,
        charName = player.name,
        player = playerData,
        stats = warmed_up and gearstats.frame() or nil,
        partyMembers = { playerData },
        target = warmed_up and build_target(playerX, playerY) or nil,
        npcs = warmed_up and build_nearby_npcs(playerX, playerY, elevation) or nil,
        mapDots = warmed_up and build_map_dots(playerX, playerY) or nil,
        widescan = warmed_up and build_widescan() or nil,
        wsTrack = warmed_up and build_widescan_track() or nil,
        partyMarks = warmed_up and build_party_markers(playerX, playerY) or nil,
        -- Lets the viewer's updater find this addon's folder, wherever
        -- Windower is installed, and know which version is loaded.
        -- Battle log lines since the last frame, recast timers, and for the
        -- current target: debuffs, what it's casting/readying, skillchain window.
        battle = battle.take_lines(),
        recasts = warmed_up and battle.recasts() or nil,
        treasure = treasure.status(),
        inv = warmed_up and inventory.frame() or nil,
        addonPath = windower.addon_path,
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
        local party = windower.ffxi.get_party()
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

local function send_status()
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

    local payload = build_status()
    if not payload then
        return
    end
    if client and not secure and payload.charId and hello_sent_for ~= payload.charId then
        send_protocol_hello()
    end

    local encoded = protocol_encode_frame(protocol_type_status, payload)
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
local session_baselines = { drop = {}, personal = {}, run = {}, visit = 0, run_visit = -1 }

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
    return item_name:gsub("(%a)([%w_']*)", function(first, rest)
        return first:upper() .. rest
    end)
end

-- Convert short name to full name if mapping exists
local function get_full_name(item_name)
    -- First check if we have a direct mapping
    local full_name = short_to_full_map[item_name]
    if full_name then
        return full_name
    end
    
    -- Check normalized version
    local normalized = normalize_item_name(item_name)
    full_name = short_to_full_map[normalized]
    if full_name then
        return full_name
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

-- Check equipped ammo and update tracking
local function check_equipped_ammo()
    local equipment = windower.ffxi.get_items().equipment
    if equipment and equipment.ammo and equipment.ammo > 0 then
        local item = windower.ffxi.get_items(equipment.ammo_bag, equipment.ammo)
        if item and item.id > 0 then
            local item_resource = res.items[item.id]
            if item_resource then
                -- Check if it's stackable ammo
                if item_resource.stack and item_resource.stack > 1 then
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
local function get_inventory_count(item_name)
    -- Return cached value if recent
    local current_time = os.time()
    if current_time - last_inventory_check < INVENTORY_CHECK_INTERVAL then
        return inventory_cache[item_name] or 0
    end
    
    -- Save previous counts before updating
    previous_inventory_counts = {}
    for k, v in pairs(inventory_cache) do
        previous_inventory_counts[k] = v
    end
    
    -- Update cache and mappings
    last_inventory_check = current_time
    inventory_cache = {}
    build_name_mappings()
    
    -- Check equipped ammo while we're updating inventory
    check_equipped_ammo()
    
    -- All bag IDs to check
    local bags = {
        0,  -- Inventory
        1,  -- Safe
        2,  -- Storage
        3,  -- Temporary
        4,  -- Locker
        5,  -- Satchel
        6,  -- Sack
        7,  -- Case
        8,  -- Wardrobe
        9,  -- Safe 2
        10, -- Wardrobe 2
        11, -- Wardrobe 3
        12, -- Wardrobe 4
        13, -- Wardrobe 5
        14, -- Wardrobe 6
        15, -- Wardrobe 7
        16, -- Wardrobe 8
    }
    
    -- Count all items across all bags
    for _, bag_id in ipairs(bags) do
        local bag = windower.ffxi.get_items(bag_id)
        if bag and bag.enabled then
            for i = 1, bag.max do
                local item = bag[i]
                if item and item.id and item.id > 0 and item.count > 0 then
                    local item_resource = res.items[item.id]
                    if item_resource then
                        local short_name = item_resource.name
                        local full_name = item_resource.name_log or short_name
                        
                        -- Add to count
                        inventory_cache[full_name] = (inventory_cache[full_name] or 0) + item.count
                        
                        -- Also store under normalized full name
                        local full_normalized = normalize_item_name(full_name)
                        if full_normalized ~= full_name then
                            inventory_cache[full_normalized] = inventory_cache[full_name]
                        end
                    end
                end
            end
        end
    end
    
    -- Check for decreases and track them
    for item_name, current_count in pairs(inventory_cache) do
        local prev_count = previous_inventory_counts[item_name] or 0
        if current_count < prev_count then
            local decrease = prev_count - current_count
            recent_increments[item_name] = {amount = -decrease, time = os.time()}
        end
    end
    
    -- Check for items that were in inventory but are now gone
    for item_name, prev_count in pairs(previous_inventory_counts) do
        if not inventory_cache[item_name] and prev_count > 0 then
            recent_increments[item_name] = {amount = -prev_count, time = os.time()}
        end
    end
    
    return inventory_cache[item_name] or 0
end

-- Save settings to file
function save_settings()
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
    data = data .. '    focus_item_category = ' .. (focus_item_category and ('"' .. focus_item_category .. '"') or 'nil') .. '\n'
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

                -- Convert any short names to full names in tracked items
                build_name_mappings()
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

function build_counter_status()
    -- First number: what you got this run (see session_baselines above).
    local function gain(_, item_name)
        return session_baselines.run[item_name] or 0
    end

    local drop_list = {}
    for _, item_name in ipairs(set_to_sorted_array(tracked_items)) do
        local inv_count = get_inventory_count(item_name)
        table.insert(drop_list, {
            name = item_name,
            displayName = get_display_name(item_name),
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
            count = inv_count,
            sessionCount = gain(nil, item_name),
        })
    end

    local usable_list = {}
    for _, item_name in ipairs(set_to_sorted_array(usable_items)) do
        table.insert(usable_list, {
            name = item_name,
            displayName = get_display_name(item_name),
            inventoryCount = get_inventory_count(item_name),
        })
    end

    local ammo_list = {}
    for _, item_name in ipairs(set_to_sorted_array(ammo_items)) do
        table.insert(ammo_list, {
            name = item_name,
            displayName = get_display_name(item_name),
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
        autoAddDrop = auto_add_drop,
        autoAddPersonal = auto_add_personal,
        autoAddUsable = auto_add_usable,
        autoAddGil = auto_add_gil,
        focusItemName = focus_item_name or '',
    }
end

-- Track recent increment
local function track_increment(item_name, amount)
    if amount > 0 and item_name ~= 'Gil' then
        local sb = session_baselines
        if sb.run_visit ~= sb.visit then
            sb.run, sb.run_visit = {}, sb.visit
        end
        sb.run[item_name] = (sb.run[item_name] or 0) + amount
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
    -- Normalize the item name
    item_name = normalize_item_name(item_name)
    
    -- Convert to full name if it's a short name
    local full_name = get_full_name(item_name)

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
    
    -- Build mappings if needed
    build_name_mappings()
    
    -- Normalize the item name
    item_name = normalize_item_name(item_name)
    
    -- Convert to full name if it's a short name
    local full_name = get_full_name(item_name)
    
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
                    
                    personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                    personal_drop_times[item_name] = os.time()
                    track_increment(item_name, 1)
                    announce('Counter: Steal - ' .. get_display_name(item_name) .. '! Total: ' .. personal_counts[item_name])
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
                
                personal_counts[item_name] = (personal_counts[item_name] or 0) + count
                personal_drop_times[item_name] = os.time()
                track_increment(item_name, count)
                announce('Counter: Obtained ' .. count .. ' ' .. get_display_name(item_name) .. '! Total: ' .. personal_counts[item_name])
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
                
                personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                personal_drop_times[item_name] = os.time()
                track_increment(item_name, 1)
                announce('Counter: Personal drop - ' .. get_display_name(item_name) .. '! Total: ' .. personal_counts[item_name])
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
                personal_counts[item_name] = (personal_counts[item_name] or 0) + 1
                personal_drop_times[item_name] = os.time()
                track_increment(item_name, 1)
                announce('Counter: Personal drop - ' .. get_display_name(item_name) .. '! Total: ' .. personal_counts[item_name])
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
                
                -- Check if we're tracking this item
                if tracked_items[normalized_item] then
                    item_counts[normalized_item] = (item_counts[normalized_item] or 0) + 1
                    item_drop_times[normalized_item] = os.time()  -- Record drop time for color
                    track_increment(normalized_item, 1)
                    announce('Counter: ' .. get_display_name(normalized_item) .. ' dropped! Total: ' .. item_counts[normalized_item])
                    save_settings()
                    update_display()
                elseif usable_items[normalized_item] then
                    usable_drop_times[normalized_item] = os.time()
                    track_increment(normalized_item, 1)
                    announce('Counter: Usable item ' .. get_display_name(normalized_item) .. ' dropped!')
                    save_settings()
                    update_display()
                elseif ammo_items[normalized_item] then
                    ammo_drop_times[normalized_item] = os.time()
                    track_increment(normalized_item, 1)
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
                -- No item specified, reset all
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
                track_increment(item_name, 1)
                counter_chat('Counter: TEST - Added personal drop ' .. item_name .. '. Total: ' .. personal_counts[item_name])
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
        print(('MogWatch addon: nearby NPC debug %s.'):format(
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

-- FFXI system messages wrap highlighted words (item/buff/player names) in
-- an inline color-markup sequence: an introducer byte, then one parameter
-- byte (which color), repeated to end the highlight. Confirmed directly
-- from real captured messages (not guessed): 0x1E for the buff wear-off
-- case ("[\30\247Kaelynn\30\1]" -> "[Kaelynn]"), and separately 0x7F for
-- a player-name tag case ("[1]\60\127\252Claiomh\127\251\62" ->
-- "[1]<Claiomh>"). Both strip cleanly as introducer + 1 parameter byte.
local function strip_color_markup(text)
    return (text:gsub('[\30\127].', ''))
end

-- Windower normally converts all chat text from Shift-JIS to UTF-8 before
-- these events fire, but that confirmed 0x7F case also showed a run of
-- completely unconverted Shift-JIS slipping through raw (each "0x82 xx"
-- pair is one Japanese character in the Shift-JIS encoding). A naive
-- "does this look like valid UTF-8" check isn't good enough here: it can
-- get fooled when two unrelated Shift-JIS bytes happen to land in a
-- pattern that coincidentally passes as a valid UTF-8 sequence (verified
-- this actually happened -- 0x82 0xC9 0x82 decoded as "invalid, invalid,
-- looks-valid" and kept two garbage bytes). Instead, this actively
-- recognizes real Shift-JIS lead/trail byte pairs and converts them
-- properly with Windower's own windower.from_shift_jis(), rather than
-- just pattern-matching and hoping.
local function is_sjis_lead(b)
    return (b >= 0x81 and b <= 0x9F) or (b >= 0xE0 and b <= 0xFC)
end

local function is_sjis_trail(b)
    return (b >= 0x40 and b <= 0x7E) or (b >= 0x80 and b <= 0xFC)
end

local function sanitize_ffxi_text(text)
    local out = {}
    local i = 1
    local n = #text
    while i <= n do
        local b1 = text:byte(i)

        if b1 < 0x80 then
            table.insert(out, text:sub(i, i))
            i = i + 1
        else
            -- Try a real UTF-8 multi-byte sequence first (text Windower
            -- already converted correctly shouldn't be re-interpreted).
            local seq_len = nil
            if b1 >= 0xC2 and b1 <= 0xDF then
                seq_len = 2
            elseif b1 >= 0xE0 and b1 <= 0xEF then
                seq_len = 3
            elseif b1 >= 0xF0 and b1 <= 0xF4 then
                seq_len = 4
            end
            local utf8_valid = false
            if seq_len and (i + seq_len - 1) <= n then
                utf8_valid = true
                for j = 1, seq_len - 1 do
                    local cb = text:byte(i + j)
                    if not cb or cb < 0x80 or cb > 0xBF then
                        utf8_valid = false
                        break
                    end
                end
            end

            if utf8_valid then
                table.insert(out, text:sub(i, i + seq_len - 1))
                i = i + seq_len
            elseif is_sjis_lead(b1) and i + 1 <= n and is_sjis_trail(text:byte(i + 1)) then
                -- A real Shift-JIS character pair -- decode it properly
                -- instead of guessing.
                local ok, converted = pcall(windower.from_shift_jis, text:sub(i, i + 1))
                if ok and converted and #converted > 0 then
                    table.insert(out, converted)
                end
                i = i + 2
            else
                -- Neither valid UTF-8 nor a recognizable Shift-JIS pair --
                -- there's no correct text to recover, so drop just this
                -- one byte rather than leave it in as noise.
                i = i + 1
            end
        end
    end
    return table.concat(out)
end

-- Which kind of chat each mode is (fixed by the game, unlike the display
-- labels above, which you can rename). The viewer colors and filters by it.
local chat_type_of_mode = {
    [1] = 'say', [9] = 'say', [2] = 'shout', [10] = 'shout', [3] = 'yell', [11] = 'yell',
    [4] = 'tell', [12] = 'tell', [5] = 'party', [13] = 'party', [6] = 'linkshell', [14] = 'linkshell',
    [213] = 'linkshell2', [214] = 'linkshell2', [7] = 'emote', [15] = 'emote',
    [211] = 'unity', [212] = 'unity', [219] = 'assist', [220] = 'assist', [221] = 'assist',
    [222] = 'assist', [135] = 'system', [200] = 'system', [150] = 'npc', [151] = 'npc',
}

-- NPC dialogue carries the game's text-box codes: 0x7F plus one byte
-- (wait for a key press, and so on) and 0x07 for a line break.
local function clean_npc_text(text)
    return (text:gsub('\127.', ''):gsub('[\7\r\n]+', ' '):gsub('[%z\1-\31]', ''):gsub('%s+$', ''))
end

local function push_chat_line(mode, text, outgoing)
    if not text or text == '' then
        return
    end
    local label = not outgoing and settings.chat_mode_names and settings.chat_mode_names[mode] or nil
    if not outgoing and mode then
        -- Allow-list: only modes explicitly marked true in
        -- chat_channel_modes show up. A label alone (chat_mode_names)
        -- isn't enough -- that's just display text for modes that ARE
        -- shown, kept around for modes that aren't (System, NPC, Message)
        -- in case you want to opt one back in later.
        local allowed = settings.chat_channel_modes and settings.chat_channel_modes[mode]
        if not allowed then
            if chat_debug_enabled then
                print(('MogWatch CHATDEBUG: filtered out mode %d (%s)'):format(
                    mode, label and 'labeled but not in chat_channel_modes' or 'not identified'))
            end
            return
        end
    end
    if chat_debug_enabled then
        local hex_before = text:gsub('.', function(c) return ('%02X '):format(c:byte()) end)
        print('MogWatch CHATDEBUG raw bytes (before conversion): ' .. hex_before)
    end
    -- Auto-translate phrases (the ones players insert via Tab in the chat
    -- box) are encoded as special formatting that has no meaning to any
    -- normal font -- this converts them to plain readable text instead of
    -- showing up as garbage symbols downstream.
    local ok, converted = pcall(windower.convert_auto_trans, text)
    if ok and converted then
        text = converted
    end
    text = strip_color_markup(text)
    if chat_type_of_mode[mode] == 'npc' then
        text = clean_npc_text(text)
        if text == '' then return end
    end
    text = sanitize_ffxi_text(text)
    if chat_debug_enabled then
        local hex_after = text:gsub('.', function(c) return ('%02X '):format(c:byte()) end)
        print('MogWatch CHATDEBUG raw bytes (after conversion):  ' .. hex_after)
        print('MogWatch CHATDEBUG text: ' .. text)
    end
    -- Every line carries the time it arrived (seconds since 1970, this PC's
    -- clock), so the viewer can show or hide timestamps at any time.
    table.insert(chat_buffer, { mode = mode, text = text, outgoing = outgoing or false, label = label,
                                ty = chat_type_of_mode[mode] or 'other', t = os.time() })
    while #chat_buffer > chat_buffer_max do
        table.remove(chat_buffer, 1)
    end
end

-- Windower already converts chat text from Shift-JIS to UTF-8 before these
-- fire, so no extra encoding handling is needed here.
windower.register_event('incoming text', function(original, modified, original_mode, modified_mode, block)
    if block then
        return
    end
    push_chat_line(modified_mode or original_mode, modified or original, false)
end)

-- Outgoing text isn't captured: the server echoes your own message back
-- through the normal incoming channel anyway (e.g. typing /s hey shows up
-- as "Say: Kaelynn : hey"), so relaying it a second time on the way out
-- was just showing the same thing twice as a redundant "You: ..." line.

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

counter_chat('Counter v1.1.1 loaded successfully! Use //counter help for commands.')windower.register_event('load', function()
    if not socket then
        print(('MogWatch addon: socket transport unavailable (%s).'):format(socket_source or 'unknown error'))
        return
    end
    if not socket.udp then
        print(('MogWatch addon: UDP status transport unavailable (%s).'):format(socket_source or 'unknown error'))
    else
        print(('MogWatch addon: sending binary UDP status to %s:%d using %s.'):format(host, port, socket_source or 'socket'))
    end
    if not res then
        print('MogWatch addon: the Windower "resources" library did not load; '
            .. 'job/buff/zone names will be blank.')
    end
    last_send = os.clock()
end)

windower.register_event('unload', function()
    was_connected = false
    close_connection()
    close_status_client()
end)

-- Diagnostic flag from earlier isolation tests, confirmed the freeze is
-- fixed by status_warmup_seconds above (no freeze even without this flag).
-- Left here in case it's ever useful again, but should stay false.
local DISABLE_NETWORKING_FOR_TESTING = false

windower.register_event('prerender', function()
    if DISABLE_NETWORKING_FOR_TESTING then
        return
    end
    local now = os.clock()

    local rt0 = os.clock()
    bridge.guard_tick('receive', receive_commands)
    local rt1 = os.clock()
    if (rt1 - rt0) > 0.05 then
        print(('MogWatch FRAMETIMING: receive_commands took %.3fs'):format(rt1 - rt0))
    end

    if (now - last_send) >= send_interval then
        local st0 = os.clock()
        bridge.guard_tick('send', send_status)
        local st1 = os.clock()
        if (st1 - st0) > 0.05 then
            print(('MogWatch FRAMETIMING: send_status took %.3fs'):format(st1 - st0))
        end
        last_send = now
    end
end)
