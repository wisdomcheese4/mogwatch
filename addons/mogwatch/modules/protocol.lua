-- MogWatch addon: The MogWatch app protocol: frames and values.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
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

-- One-byte strings made once, instead of a string.char() per byte.
local CHR = {}
for b = 0, 255 do CHR[b] = string.char(b) end

local function protocol_encode_varuint(value)
    value = math.floor(tonumber(value) or 0)
    if value < 0 then
        value = 0
    end
    if value < 128 then
        return CHR[value]
    end

    local bytes = {}
    repeat
        local byte = value % 128
        value = math.floor(value / 128)
        if value > 0 then
            byte = byte + 128
        end
        bytes[#bytes + 1] = CHR[byte]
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

-- Parts of a frame that stay the same for a while (the map dots between
-- refreshes, the bag being sent, Counter's lists) are encoded once and the
-- bytes reused, instead of being re-encoded 5x a second. A frozen table
-- must not be changed afterwards. Weak keys: dropped tables are forgotten.
local frozen = setmetatable({}, { __mode = 'k' })

local protocol_encode_value
protocol_encode_value = function(value)
    local valueType = type(value)
    if valueType == 'nil' then
        return CHR[protocol_value_null]
    end
    if valueType == 'boolean' then
        return CHR[value and protocol_value_true or protocol_value_false]
    end
    if valueType == 'number' then
        if value == math.floor(value) then
            if value < 0 then
                return CHR[protocol_value_negative_int] .. protocol_encode_varuint(-value)
            end
            return CHR[protocol_value_positive_int] .. protocol_encode_varuint(value)
        end
        return CHR[protocol_value_float] .. protocol_encode_string_payload(tostring(value))
    end
    if valueType == 'string' then
        return CHR[protocol_value_string] .. protocol_encode_string_payload(value)
    end
    if valueType == 'table' then
        local done = frozen[value]
        if done then
            return done
        end
        local isArray, length = protocol_is_array(value)
        local parts = {}
        if isArray then
            parts[#parts + 1] = CHR[protocol_value_list]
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
        parts[#parts + 1] = CHR[protocol_value_map]
        parts[#parts + 1] = protocol_encode_varuint(count)
        for key, item in pairs(value) do
            parts[#parts + 1] = protocol_encode_string_payload(tostring(key))
            parts[#parts + 1] = protocol_encode_value(item)
        end
        return table.concat(parts)
    end

    return string.char(protocol_value_null)
end

-- Encode a table now and reuse the bytes whenever it's sent again.
function protocol_freeze(value)
    if type(value) == 'table' then
        frozen[value] = nil
        frozen[value] = protocol_encode_value(value)
    end
    return value
end

function protocol_encode_uint32_be(value)
    value = math.floor(tonumber(value) or 0)
    local b1 = math.floor(value / 16777216) % 256
    local b2 = math.floor(value / 65536) % 256
    local b3 = math.floor(value / 256) % 256
    local b4 = value % 256
    return string.char(b1, b2, b3, b4)
end

function protocol_decode_uint32_be(data, index)
    local b1, b2, b3, b4 = data:byte(index, index + 3)
    if not b4 then
        return nil
    end
    return ((b1 * 256 + b2) * 256 + b3) * 256 + b4
end

function protocol_encode_frame(messageType, payload)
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

function protocol_decode_frame(data)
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

function protocol_buffer_has_magic_prefix(buffer)
    if #buffer == 0 then
        return false
    end
    local length = math.min(#buffer, #protocol_magic)
    return buffer:sub(1, length) == protocol_magic:sub(1, length)
end

end }
