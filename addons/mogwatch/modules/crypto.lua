-- MogWatch addon: Pairing and encryption for the bridge to the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
bridge = (function()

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

end }
