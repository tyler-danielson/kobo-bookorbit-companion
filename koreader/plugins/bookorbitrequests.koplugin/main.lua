-- SPDX-License-Identifier: AGPL-3.0-or-later
local ConfirmBox = require("ui/widget/confirmbox")
local Device = require("device")
local Dispatcher = require("dispatcher")
local InfoMessage = require("ui/widget/infomessage")
local Menu = require("ui/widget/menu")
local MultiInputDialog = require("ui/widget/multiinputdialog")
local NetworkMgr = require("ui/network/manager")
local Trapper = require("ui/trapper")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local rapidjson = require("rapidjson")
local Api = require("bookorbit_requests_api")
local Search = require("bookorbit_requests_search")
local _ = require("gettext")

local SETTINGS_KEY = "bookorbit_requests"
local PROVISION_FILE = "bookorbit_requests_provision.lua"
local PAGE_SIZE = 20

local BookOrbitRequests = WidgetContainer:extend{
    name = "bookorbitrequests",
    is_doc_only = false,
}

local function text(value, fallback)
    if type(value) == "string" then return value end
    if type(value) == "number" then return tostring(value) end
    return fallback or ""
end

local function trim(value)
    return text(value):match("^%s*(.-)%s*$")
end

local function authors(item)
    local result = {}
    for _, author in ipairs(type(item.authors) == "table" and item.authors or {}) do
        local name = type(author) == "table" and text(author.name) or text(author)
        if name ~= "" then result[#result + 1] = name end
    end
    if #result == 0 and type(item.author) == "string" then result[1] = item.author end
    return table.concat(result, ", ")
end

local function title(item)
    local value = text(item.displayTitle)
    if value == "" then value = text(item.title, _("Untitled")) end
    return value
end

local STATUS_LABELS = {
    pending = _("Pending approval"),
    approved = _("Approved"),
    available = _("Available in library"),
    grabbed = _("Queued for download"),
    needs_review = _("Needs review"),
    searching = _("Searching"),
    downloading = _("Downloading"),
    importing = _("Importing"),
    fulfilled = _("Available in library"),
    completed = _("Available in library"),
    rejected = _("Declined"),
    declined = _("Declined"),
    failed = _("Failed"),
    cancelled = _("Cancelled"),
    canceled = _("Cancelled"),
}

local function status(value)
    return STATUS_LABELS[value] or text(value, _("Unknown status")):gsub("_", " ")
end

local function hasId(value)
    return (type(value) == "number" and value > 0)
        or (type(value) == "string" and value ~= "")
end

-- Provision files and KOReader's dumped settings are plain Lua tables. Their
-- contents are never logged, and no global functions are available to them.
local function loadTable(path)
    if type(path) ~= "string" then return nil end
    local chunk = loadfile(path)
    if not chunk then return nil end
    if setfenv then setfenv(chunk, {}) end
    local ok, value = pcall(chunk)
    if ok and type(value) == "table" then return value end
end

function BookOrbitRequests:info(message)
    UIManager:show(InfoMessage:new{ text = message })
end

function BookOrbitRequests:init()
    local stored = G_reader_settings:readSetting(SETTINGS_KEY)
    self.settings = type(stored) == "table" and {
        server_url = stored.server_url,
        api_key = stored.api_key,
    } or {}
    if not self.settings.server_url then
        local reading_settings = G_reader_settings:readSetting("bookorbit")
        if type(reading_settings) == "table" then
            self.settings.server_url = reading_settings.server_url
        end
    end
    self:importProvision()
    self:onDispatcherRegisterActions()
    self.ui.menu:registerToMainMenu(self)
    Search.install(self)
end

function BookOrbitRequests:onFileManagerReady()
    Search.install(self)
end

function BookOrbitRequests:onReaderReady()
    Search.install(self)
end

function BookOrbitRequests:onDispatcherRegisterActions()
    Dispatcher:registerAction("bookorbit_request_book", {
        category = "none", event = "BookOrbitRequestBook",
        title = _("BookOrbit: request a book"), general = true,
    })
end

function BookOrbitRequests:addToMainMenu(menu_items)
    local function later(fn)
        return function() UIManager:tickAfterNext(fn) end
    end
    menu_items.bookorbit_requests = {
        text = _("BookOrbit requests"),
        sorting_hint = "tools",
        sub_item_table = {
            { text = _("Search for a book"), callback = later(function() self:showSearch() end) },
            { text = _("My requests"), callback = later(function() self:showRequests(1) end) },
            { text = _("Settings"), callback = later(function() self:showSettings() end) },
            { text = _("Test connection"), callback = later(function() self:testConnection() end) },
        },
    }
end

function BookOrbitRequests:onBookOrbitRequestBook()
    self:showSearch()
    return true
end

function BookOrbitRequests:saveSettings(settings)
    G_reader_settings:saveSetting(SETTINGS_KEY, settings)
    local ok = pcall(G_reader_settings.flush, G_reader_settings)
    -- LuaSettings:flush does not propagate all write errors. Verify the actual
    -- file before treating the key as saved or removing its provision file.
    local persisted = ok and loadTable(G_reader_settings.file)
    persisted = persisted and persisted[SETTINGS_KEY]
    if type(persisted) ~= "table" or persisted.server_url ~= settings.server_url
            or persisted.api_key ~= settings.api_key then
        G_reader_settings:saveSetting(SETTINGS_KEY, self.settings)
        return false
    end
    self.settings = settings
    return true
end

function BookOrbitRequests:importProvision()
    if type(self.path) ~= "string" then return end
    local path = self.path .. "/" .. PROVISION_FILE
    local provision = loadTable(path)
    if not provision then return end
    local server = Api.normalizeServerUrl(provision.server_url)
    local key = trim(provision.api_key)
    if not server or not key:match("^bok_[%w_-]+$") then return end
    if self:saveSettings{ server_url = server, api_key = key } then
        os.remove(path)
    end
end

function BookOrbitRequests:configured()
    return Api.new{ server_url = self.settings.server_url, api_key = self.settings.api_key }:isConfigured()
end

function BookOrbitRequests:ensureConfigured(continue)
    if self:configured() then return true end
    self:showSettings(continue)
    return false
end

function BookOrbitRequests:showSettings(on_saved)
    local dialog
    dialog = MultiInputDialog:new{
        title = _("BookOrbit requests settings"),
        fields = {
            { description = _("Server URL"), text = text(self.settings.server_url),
                hint = "https://books.example.com" },
            { description = _("BookOrbit API key"), text = "", text_type = "password",
                hint = self.settings.api_key and _("Leave blank to keep the saved key") or "bok_..." },
        },
        buttons = {{
            { text = _("Cancel"), id = "close", callback = function() UIManager:close(dialog) end },
            { text = _("Save"), is_enter_default = true, callback = function()
                local fields = dialog:getFields()
                local server, err = Api.normalizeServerUrl(fields[1])
                if not server then
                    self:info(err or _("Enter the HTTPS address of your BookOrbit server."))
                    return
                end
                local key = trim(fields[2])
                if key == "" then
                    if server ~= Api.normalizeServerUrl(self.settings.server_url) then
                        self:info(_("Enter an API key for the new server."))
                        return
                    end
                    key = trim(self.settings.api_key)
                end
                if not key:match("^bok_[%w_-]+$") or #key > 512 then
                    self:info(_("Enter a BookOrbit API key beginning with bok_."))
                    return
                end
                if not self:saveSettings{ server_url = server, api_key = key } then
                    self:info(_("The settings could not be saved. Check the device's free space and try again."))
                    return
                end
                UIManager:close(dialog)
                if on_saved then UIManager:tickAfterNext(on_saved)
                else self:info(_("Settings saved.")) end
            end },
        }},
    }
    UIManager:show(dialog)
    dialog:onShowKeyboard()
end

-- HTTP work runs in a KOReader subprocess. Dismissing a search stops waiting
-- without freezing the reader; an interrupted submission is never retried.
function BookOrbitRequests:run(label, operation, on_done, is_submission)
    if not self:ensureConfigured(function() self:run(label, operation, on_done, is_submission) end) then return end
    if self.busy then
        self:info(_("A BookOrbit request is already running."))
        return
    end
    NetworkMgr:runWhenConnected(function()
        if self.busy then return end
        self.busy = true
        Trapper:wrap(function()
            local client = Api.new{ server_url = self.settings.server_url, api_key = self.settings.api_key }
            local ok, completed, encoded = pcall(function()
                return Trapper:dismissableRunInSubprocess(function()
                    local succeeded, body, err = pcall(operation, client)
                    if not succeeded then
                        return rapidjson.encode{ error = _("BookOrbit could not complete this operation.") }
                    end
                    return rapidjson.encode{ body = body, error = err }
                end, label .. "\n\n" .. _("Tap to cancel."), true)
            end)
            self.busy = false
            if not ok then
                self:info(_("BookOrbit could not complete this operation.")
                    .. (is_submission and ("\n\n" .. _("Check My requests before trying again.")) or ""))
                return
            end
            if not completed then
                if is_submission then
                    self:info(_("The request may have reached BookOrbit. Check My requests before trying again."))
                end
                return
            end
            local decoded, result = pcall(rapidjson.decode, encoded or "")
            if not decoded or type(result) ~= "table" then
                self:info(_("BookOrbit returned an unreadable response.")
                    .. (is_submission and ("\n\n" .. _("Check My requests before trying again.")) or ""))
                return
            end
            if type(result.error) == "string" and result.error ~= "" then
                self:info(result.error
                    .. (is_submission and ("\n\n" .. _("Check My requests before trying again.")) or ""))
                return
            end
            if result.body == nil or result.body == rapidjson.null then
                self:info(_("BookOrbit returned no result."))
                return
            end
            on_done(result.body)
        end)
    end)
end

function BookOrbitRequests:testConnection()
    self:run(_("Testing BookOrbit connection…"), function(api) return api:test() end,
        function() self:info(_("Connection works. Your requests are accessible.")) end)
end

function BookOrbitRequests:showSearch(previous, replace_menu)
    if not self:ensureConfigured(function() self:showSearch(previous, replace_menu) end) then return end
    previous = previous or {}
    local dialog
    dialog = MultiInputDialog:new{
        title = _("Search for an ebook"),
        fields = {
            { description = _("Title"), text = text(previous.title), hint = _("Book title") },
            { description = _("Author (optional)"), text = text(previous.author), hint = _("Author") },
        },
        buttons = {{
            { text = _("Cancel"), id = "close", callback = function() UIManager:close(dialog) end },
            { text = _("Search"), is_enter_default = true, callback = function()
                local fields = dialog:getFields()
                local query = { title = trim(fields[1]), author = trim(fields[2]) }
                if query.title == "" then self:info(_("Enter a book title.")); return end
                UIManager:close(dialog)
                self:run(_("Searching for ebooks…"), function(api) return api:search(query) end,
                    function(candidates) self:showCandidates(candidates, query, replace_menu) end)
            end },
        }},
    }
    UIManager:show(dialog)
    dialog:onShowKeyboard()
end

function BookOrbitRequests:showCandidates(candidates, query, replace_menu)
    if type(candidates) ~= "table" then self:info(_("BookOrbit returned an unreadable search result.")); return end
    if #candidates == 0 then
        self:info(_("No ebooks found. Try fewer words or add the author's name."))
        return
    end
    local menu
    local items = {{ text = _("Search again"), callback = function() self:showSearch(query, menu) end }}
    for _, candidate in ipairs(candidates) do
        local book = candidate
        local detail = authors(book)
        local year = text(book.publishedYear)
        if year ~= "" then detail = detail .. (detail ~= "" and " · " or "") .. year end
        items[#items + 1] = {
            text = title(book) .. (detail ~= "" and (" — " .. detail) or ""),
            callback = function() self:checkCandidate(book) end,
        }
    end
    menu = Menu:new{
        title = _("Ebook search results"), subtitle = query.title,
        item_table = items, is_borderless = true, is_popout = false,
        width = Device.screen:getWidth(), height = Device.screen:getHeight(),
        items_max_lines = 3,
    }
    if replace_menu then UIManager:close(replace_menu) end
    UIManager:show(menu)
end

function BookOrbitRequests:checkCandidate(candidate)
    self:run(_("Checking library and existing requests…"), function(api)
        local matches, err = api:availability{ candidate }
        if not matches then return nil, err end
        if type(matches[1]) ~= "table" then return nil, _("BookOrbit could not check this title's availability.") end
        return matches[1]
    end, function(match)
        if hasId(match.ownedBookId) then
            self:info(title(candidate) .. "\n\n" .. _("Already available in your BookOrbit library. Open BookOrbit to download it."))
            return
        end
        local existing = hasId(match.existingRequestId)
        if existing and match.alreadySubscribed == true then
            self:info(title(candidate) .. "\n\n" .. _("You already follow this request.")
                .. "\n" .. status(match.existingRequestStatus))
            return
        end
        local detail = title(candidate)
        local by = authors(candidate)
        if by ~= "" then detail = detail .. "\n" .. by end
        local year = text(candidate.publishedYear)
        if year ~= "" then detail = detail .. "\n" .. year end
        local isbn = text(candidate.isbn13, text(candidate.isbn10))
        if isbn ~= "" then detail = detail .. "\nISBN: " .. isbn end
        detail = detail .. "\n\n" .. (existing
            and (_("This book has already been requested.") .. "\n" .. status(match.existingRequestStatus)
                .. "\n\n" .. _("Follow this request?"))
            or _("Request this ebook? It will appear in My requests for approval and processing."))
        UIManager:show(ConfirmBox:new{
            text = detail,
            ok_text = existing and _("Follow request") or _("Request book"),
            ok_callback = function() self:submitCandidate(candidate) end,
        })
    end)
end

function BookOrbitRequests:submitCandidate(candidate)
    self:run(_("Sending book request…"), function(api)
        -- Recheck after confirmation. The server also deduplicates creation,
        -- covering another reader requesting the same work in the meantime.
        local matches, err = api:availability{ candidate }
        if not matches then return nil, err end
        local match = matches[1]
        if type(match) ~= "table" then return nil, _("BookOrbit could not check this title's availability.") end
        if hasId(match.ownedBookId) then return { already_owned = true } end
        if hasId(match.existingRequestId) and match.alreadySubscribed == true then
            return { already_following = true, status = match.existingRequestStatus }
        end
        return api:create(candidate)
    end, function(result)
        if result.already_owned then
            self:info(_("This ebook is now available in your BookOrbit library. Open BookOrbit to download it."))
        elseif result.already_following then
            self:info(_("You already follow this request.") .. "\n" .. status(result.status))
        elseif type(result.request) == "table" then
            self:info((result.subscribed and _("You are now following this request.") or _("Book requested."))
                .. "\n\n" .. title(candidate) .. "\n" .. status(result.request.status)
                .. "\n\n" .. _("Check My requests for updates."))
        else
            self:info(_("Check My requests to confirm whether BookOrbit received the request."))
        end
    end, true)
end

function BookOrbitRequests:showRequestDetails(request)
    local lines = { title(request) }
    local by = authors(request)
    if by ~= "" then lines[#lines + 1] = by end
    lines[#lines + 1] = ""
    lines[#lines + 1] = status(request.status)
    for _, key in ipairs{ "statusReason", "decisionNote" } do
        local note = text(request[key])
        if note ~= "" then lines[#lines + 1] = note end
    end
    if hasId(request.matchedBookId) then
        lines[#lines + 1] = ""
        lines[#lines + 1] = _("Open BookOrbit to find and download this ebook from your library.")
    end
    self:info(table.concat(lines, "\n"))
end

function BookOrbitRequests:showRequests(page, replace_menu)
    page = page or 1
    self:run(_("Loading your book requests…"), function(api)
        return api:list{ page = page, limit = PAGE_SIZE }
    end, function(result)
        if type(result) ~= "table" or type(result.items) ~= "table" then
            self:info(_("BookOrbit returned an unreadable requests list."))
            return
        end
        local menu
        local items = {{ text = _("Refresh"), callback = function() self:showRequests(page, menu) end }}
        for _, request in ipairs(result.items) do
            local item = request
            items[#items + 1] = {
                text = title(item) .. " — " .. status(item.status),
                callback = function() self:showRequestDetails(item) end,
            }
        end
        if #result.items == 0 then
            items[#items + 1] = { text = _("No requests yet."), select_enabled = false }
        end
        if page > 1 then
            items[#items + 1] = { text = _("Previous page"), callback = function() self:showRequests(page - 1, menu) end }
        end
        local total = tonumber(result.total) or #result.items
        if page * PAGE_SIZE < total then
            items[#items + 1] = { text = _("Next page"), callback = function() self:showRequests(page + 1, menu) end }
        end
        menu = Menu:new{
            title = _("My requests"), subtitle = tostring(total) .. _(" requests") .. " · " .. _("Page ") .. tostring(page),
            item_table = items, is_borderless = true, is_popout = false,
            width = Device.screen:getWidth(), height = Device.screen:getHeight(),
            items_max_lines = 3,
        }
        if replace_menu then UIManager:close(replace_menu) end
        UIManager:show(menu)
    end)
end

return BookOrbitRequests
