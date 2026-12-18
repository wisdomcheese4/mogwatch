-- MogWatch addon: Text encoding (Shift-JIS/UTF-8) and the JSON encoder.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
function create_text_encoding_converter()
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

text_encoding = nil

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

function create_json_encoder()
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

end }
