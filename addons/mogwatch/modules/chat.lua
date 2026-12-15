-- MogWatch addon: Chat relay.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.10.0', run = function(mw) setfenv(1, mw)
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

end }
