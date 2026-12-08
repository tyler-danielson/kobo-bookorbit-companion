-- SPDX-License-Identifier: AGPL-3.0-or-later
-- BookOrbit v3.11 request API. Blocking methods belong inside the UI's Trapper
-- subprocess so searches remain dismissable. This client never logs credentials.
local json = require("rapidjson")
local Api = {}
Api.__index = Api

local MAX_RESPONSE = 2 * 1024 * 1024
local MAX_PAYLOAD = 128 * 1024
local BLOCK_TIMEOUT = 15
local TOTAL_TIMEOUT = 60
local CA_FILE = "data/ca-bundle.crt"

local function trim(value)
    return type(value) == "string" and value:match("^%s*(.-)%s*$") or nil
end

local function text(value, max)
    if type(value) ~= "string" then return nil end
    value = trim(value):gsub("[%z\1-\8\11\12\14-\31\127]", "")
    if value == "" then return nil end
    if #value > max then
        -- Do not split a UTF-8 codepoint at this conservative byte limit.
        local stop = max
        while stop > 0 and value:byte(stop + 1) >= 128 and value:byte(stop + 1) < 192 do
            stop = stop - 1
        end
        value = value:sub(1, stop)
    end
    return value
end

local function validHost(host)
    if type(host) ~= "string" or #host > 253 or host == "" then return false end
    if host:find("[^a-zA-Z0-9.-]") or host:find("..", 1, true) then return false end
    if host:sub(1, 1) == "." or host:sub(-1) == "." then return false end
    for label in host:gmatch("[^.]+") do
        if #label > 63 or label:sub(1, 1) == "-" or label:sub(-1) == "-" then return false end
    end
    return true
end

-- Keep credentials confined to an HTTPS origin. A copied KOReader API URL is
-- accepted, but userinfo, queries, fragments, proxies and arbitrary paths are not.
function Api.normalizeServerUrl(value)
    value = trim(value)
    if not value or value:find("[%s%c\\?#@]") then return nil end
    local authority, suffix = value:match("^https://([^/]+)(.*)$")
    if not authority then return nil end
    suffix = suffix:gsub("/+$", "")
    if suffix ~= "" and suffix ~= "/api/v1" and suffix ~= "/api/v1/koreader" then return nil end
    local host, port = authority:match("^([^:]+):(%d+)$")
    if not host then host = authority end
    if not validHost(host) then return nil end
    if port and (tonumber(port) < 1 or tonumber(port) > 65535) then return nil end
    return "https://" .. host:lower() .. (port and ":" .. tostring(tonumber(port)) or "")
end

function Api.new(opts)
    opts = opts or {}
    local origin = Api.normalizeServerUrl(opts.server_url)
    local key = trim(opts.api_key)
    if not key or not key:match("^bok_[A-Za-z0-9_-]+$") or #key > 512 then key = nil end
    return setmetatable({ server_url = origin, api_key = key }, Api)
end

function Api:isConfigured()
    return self.server_url ~= nil and self.api_key ~= nil
end

local function scrubNulls(value)
    if value == json.null then return nil end
    if type(value) == "table" then
        for key, item in pairs(value) do value[key] = scrubNulls(item) end
    end
    return value
end

local function decode(raw)
    local ok, value = pcall(json.decode, raw)
    if not ok or type(value) ~= "table" or value == json.null then
        return nil, "BookOrbit returned an invalid response."
    end
    return scrubNulls(value)
end

local function matchesDns(host, name)
    if type(name) ~= "string" or name:find("[%z%s]") then return false end
    host, name = host:lower(), name:lower()
    if not name:find("*", 1, true) then return validHost(name) and host == name end
    -- Only a whole leftmost label may be wildcarded; never multiple levels.
    local suffix = name:match("^%*%.(.+)$")
    if not suffix or not validHost(suffix) or not suffix:find(".", 1, true) then return false end
    local _, hostSuffix = host:match("^([^.]+)%.(.+)$")
    return hostSuffix == suffix
end

local function certificateMatches(cert, host)
    if not cert then return false end
    local ok, extensions = pcall(function() return cert:extensions() end)
    if not ok or type(extensions) ~= "table" then return false end
    local san = extensions["2.5.29.17"]
    if type(san) ~= "table" then return false end
    if host:match("^%d+%.%d+%.%d+%.%d+$") then
        for _, ip in ipairs(san.iPAddress or {}) do if ip == host then return true end end
    else
        for _, name in ipairs(san.dNSName or {}) do if matchesDns(host, name) then return true end end
    end
    return false
end

-- LuaSec 1.3.2 verifies the chain with verify='peer', but does not check the
-- hostname. Check SAN before LuaSocket is allowed to send any HTTP headers.
local function verifiedSocket(expectedHost, expectedPort)
    local socket = require("socket")
    local ssl = require("ssl")
    return function()
        local tcp, err = socket.tcp()
        if not tcp then return nil, err end
        local conn = { sock = tcp }
        setmetatable(conn, { __index = function(self, key)
            local method = self.sock[key]
            if type(method) == "function" then
                return function(_, ...) return method(self.sock, ...) end
            end
        end })
        function conn:connect(host, port)
            if host ~= expectedHost or tonumber(port) ~= expectedPort then
                self.sock:close()
                return nil, "origin mismatch"
            end
            local connected, connectErr = self.sock:connect(host, port)
            if not connected then return nil, connectErr end
            local tls, wrapErr = ssl.wrap(self.sock, {
                mode = "client", protocol = "any", verify = "peer", cafile = CA_FILE,
                options = { "all", "no_sslv2", "no_sslv3", "no_tlsv1", "no_tlsv1_1" },
            })
            if not tls then self.sock:close(); return nil, wrapErr end
            self.sock = tls
            tls:sni(expectedHost)
            tls:settimeout(BLOCK_TIMEOUT)
            local ready, handshakeErr = tls:dohandshake()
            if not ready then tls:close(); return nil, handshakeErr end
            if not certificateMatches(tls:getpeercertificate(), expectedHost) then
                tls:close()
                return nil, "certificate hostname mismatch"
            end
            return 1
        end
        return conn
    end
end

local ERRORS = {
    [400] = "BookOrbit could not accept this request. Check the book details.",
    [401] = "The request key is invalid or expired. Update it in BookOrbit Requests settings.",
    [403] = "This key needs write access and the Request books permission. Your account also needs Create API keys enabled.",
    [404] = "This BookOrbit server does not support book requests. Check the server address and version.",
    [409] = "The request changed on the server. Refresh My requests before trying again.",
    [413] = "The request is too large. Try fewer search results.",
    [429] = "BookOrbit is busy. Wait a moment and try again.",
}

function Api:_request(method, path, payload, sse)
    if not self:isConfigured() then return nil, "Set the HTTPS server address and request API key first." end
    -- All public methods use these fixed same-origin paths.
    if type(path) ~= "string" or path:sub(1, 8) ~= "/api/v1/" or path:find("[\r\n]") then
        return nil, "Invalid BookOrbit request path."
    end
    local http = require("socket.http")
    local socket = require("socket")
    local socketutil = require("socketutil")
    local ltn12 = require("ltn12")
    local host, port = self.server_url:match("^https://([^:]+):(%d+)$")
    if not host then host = self.server_url:match("^https://(.+)$"); port = 443 end
    local chunks, size, sinkError = {}, 0, nil
    local started = socket.gettime()
    local request = {
        url = self.server_url .. path, method = method, redirect = false,
        create = verifiedSocket(host, tonumber(port)),
        headers = { ["X-Api-Key"] = self.api_key, ["Accept"] = sse and "text/event-stream" or "application/json" },
        sink = function(chunk, err)
            if err then sinkError = "network"; return nil, "network" end
            if socket.gettime() - started > TOTAL_TIMEOUT then sinkError = "timeout"; return nil, "timeout" end
            if chunk then
                size = size + #chunk
                if size > MAX_RESPONSE then sinkError = "size"; return nil, "response too large" end
                chunks[#chunks + 1] = chunk
            end
            return 1
        end,
    }
    if payload then
        local ok, encoded = pcall(json.encode, payload, { empty_table_as_array = true })
        if not ok or type(encoded) ~= "string" or #encoded > MAX_PAYLOAD then
            return nil, "The book details could not be prepared for BookOrbit."
        end
        request.source = ltn12.source.string(encoded)
        request.headers["Content-Type"] = "application/json"
        request.headers["Content-Length"] = #encoded
    end
    -- Do not let a global HTTP proxy reinterpret the HTTPS target. Restore all
    -- shared state even when a socket throws; normally this runs in a child.
    local previousProxy = http.PROXY
    local oldBlock, oldTotal = socketutil.block_timeout, socketutil.total_timeout
    http.PROXY = nil
    socketutil:set_timeout(BLOCK_TIMEOUT, TOTAL_TIMEOUT)
    local ok, success, code, headers = pcall(http.request, request)
    http.PROXY = previousProxy
    socketutil:set_timeout(oldBlock, oldTotal)
    if sinkError == "size" then return nil, "BookOrbit returned too much data. Try a more specific title or author." end
    if not ok or not success or type(code) ~= "number" or sinkError then
        return nil, "Could not securely reach BookOrbit. Check Wi-Fi, the server address, and the reader clock, then try again."
    end
    if code >= 300 and code < 400 then
        return nil, "BookOrbit redirected the request. Enter the final HTTPS server address in settings."
    end
    if code < 200 or code >= 300 then
        return nil, ERRORS[code] or ("BookOrbit returned HTTP " .. tostring(code) .. ". Try again later.")
    end
    local raw = table.concat(chunks)
    if sse then
        local contentType = headers and (headers["content-type"] or headers["Content-Type"])
        if type(contentType) ~= "string" or not contentType:lower():find("text/event-stream", 1, true) then
            return nil, "BookOrbit returned an unexpected search response. Check the server address."
        end
        return raw
    end
    return decode(raw)
end

local function percentEncode(value)
    return (value:gsub("([^%w%-._~])", function(char) return string.format("%%%02X", char:byte()) end))
end

local function candidatePayload(candidate)
    if type(candidate) ~= "table" then return nil end
    local title = text(candidate.displayTitle, 500) or text(candidate.title, 500)
    if not title then return nil end
    local authors = {}
    if type(candidate.authors) == "table" then
        for _, author in ipairs(candidate.authors) do
            local name = text(author, 255)
            if name then authors[#authors + 1] = name end
            if #authors == 50 then break end
        end
    end
    local payload = { title = title, mediaKind = "ebook", authors = authors, preferredFormats = { "epub" } }
    for field, limit in pairs({ subtitle = 500, isbn10 = 20, isbn13 = 20, seriesName = 500 }) do
        payload[field] = text(candidate[field], limit)
    end
    payload.providerKey = text(candidate.provider, 50)
    payload.providerId = text(candidate.providerId, 255)
    local year = tonumber(candidate.publishedYear)
    if year and year >= 0 and year <= 9999 and year == math.floor(year) then payload.publishedYear = year end
    -- Do not silently request the language of one edition. An approver can pick
    -- the destination/language later, as in BookOrbit's ordinary request form.
    return payload
end

local function parseSse(raw)
    if type(raw) ~= "string" or #raw > MAX_RESPONSE then return nil, "BookOrbit returned an invalid search response." end
    raw = raw:gsub("\r\n", "\n"):gsub("\r", "\n")
    local candidates, seen, data, event = {}, {}, {}, nil
    local failedProviders = false
    local function finishEvent()
        if #data == 0 then event = nil; return true end
        local kind = event
        local body = table.concat(data, "\n")
        data, event = {}, nil
        if kind == "provider-status" then
            local status = decode(body)
            if status and (status.outcome == "timeout" or status.outcome == "throttled" or status.outcome == "failed") then
                failedProviders = true
            end
            return true
        end
        if kind and kind ~= "message" then return true end
        local candidate = decode(body)
        if not candidate or not candidatePayload(candidate) or type(candidate.provider) ~= "string" or type(candidate.providerId) ~= "string" then
            return nil
        end
        local key = candidate.provider .. "\0" .. candidate.providerId
        if not seen[key] then seen[key] = true; candidates[#candidates + 1] = candidate end
        return true
    end
    -- Adding a blank line also accepts an event at EOF without a trailing newline.
    for line in (raw .. "\n\n"):gmatch("([^\n]*)\n") do
        if line == "" then
            if not finishEvent() then return nil, "BookOrbit returned an invalid search result. Try again." end
        elseif line:sub(1, 1) ~= ":" then
            local field, value = line:match("^([^:]+):(.*)$")
            if field then
                value = value:gsub("^ ", "")
                if field == "data" then data[#data + 1] = value
                elseif field == "event" then event = value end
            end
        end
    end
    if #candidates == 0 and failedProviders then
        return nil, "The book search providers could not finish. Try again in a moment."
    end
    return candidates
end

function Api:search(opts)
    opts = opts or {}
    local title, author = text(opts.title, 500), text(opts.author, 255)
    if not title and not author then return nil, "Enter a book title or author." end
    local path = "/api/v1/metadata-fetch/stream?mediaKind=ebook"
    if title then path = path .. "&title=" .. percentEncode(title) end
    if author then path = path .. "&author=" .. percentEncode(author) end
    local raw, err = self:_request("GET", path, nil, true)
    if not raw then return nil, err end
    return parseSse(raw)
end

function Api:availability(candidates)
    if type(candidates) ~= "table" or #candidates > 50 then return nil, "Check at most 50 books at a time." end
    if #candidates == 0 then return {} end
    local items = {}
    for _, candidate in ipairs(candidates) do
        local p = candidatePayload(candidate)
        if not p then return nil, "This search result has no book title." end
        items[#items + 1] = { title = p.title, author = p.authors[1], isbn13 = p.isbn13,
            providerKey = p.providerKey, providerId = p.providerId, mediaKind = "ebook" }
    end
    local result, err = self:_request("POST", "/api/v1/book-requests/availability", { items = items })
    if not result then return nil, err end
    if #result ~= #items then return nil, "BookOrbit returned an invalid availability response." end
    for _, item in ipairs(result) do
        if type(item) ~= "table" or type(item.alreadySubscribed) ~= "boolean" then
            return nil, "BookOrbit returned an invalid availability response."
        end
    end
    return result
end

function Api:create(candidate)
    local payload = candidatePayload(candidate)
    if not payload then return nil, "This search result has no book title." end
    local result, err = self:_request("POST", "/api/v1/book-requests", payload)
    if not result then return nil, err end
    if type(result.request) ~= "table" or type(result.request.id) ~= "number" or type(result.subscribed) ~= "boolean" then
        return nil, "The submission response was unclear. Check My requests before requesting this book again."
    end
    return result
end

function Api:list(opts)
    opts = opts or {}
    local page, limit = tonumber(opts.page) or 1, tonumber(opts.limit) or 20
    page = math.max(1, math.min(100000, math.floor(page)))
    limit = math.max(1, math.min(100, math.floor(limit)))
    local path = "/api/v1/book-requests?page=" .. page .. "&limit=" .. limit .. "&mediaKind=ebook&sortBy=createdAt&sortDir=desc"
    local result, err = self:_request("GET", path)
    if not result then return nil, err end
    if type(result.items) ~= "table" or type(result.total) ~= "number" then return nil, "BookOrbit returned an invalid request list." end
    return result
end

function Api:test()
    local result, err = self:list({ page = 1, limit = 1 })
    if not result then return nil, err end
    return true
end

return Api
