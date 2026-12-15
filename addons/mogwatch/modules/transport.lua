-- MogWatch addon: Sockets (LuaSocket, or WinSock through LuaJIT FFI).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.10.0', run = function(mw) setfenv(1, mw)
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
function create_socket_transport()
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

end }
