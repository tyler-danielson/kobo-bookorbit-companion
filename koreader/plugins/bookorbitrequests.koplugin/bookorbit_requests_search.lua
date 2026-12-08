-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Add a request entry point to BookOrbit's native search results. The
-- header keeps its original height, so list capacity and paging stay intact.
local UIManager = require("ui/uimanager")
local _ = require("gettext")

local Search = {}
local ACTION = "bookorbit-request-search"
local installed = setmetatable({}, { __mode = "k" })

local function queryText(context)
    context = context or {}
    local value = context.query or (context.params or {}).q or context.q
    return type(value) == "string" and value:match("^%s*(.-)%s*$") or ""
end

function Search.install(plugin)
    local Catalog = package.loaded["bookorbit_catalog"]
    local View = package.loaded["bookorbit_list_view"]
    local UI = package.loaded["bookorbit_board_ui"]
    local Metrics = package.loaded["bookorbit_board_metrics"]
    if not plugin.ui or type(Catalog) ~= "table"
        or type(Catalog.listHeader) ~= "function"
        or type(Catalog.listRun) ~= "function"
        or type(View) ~= "table" or type(View.header) ~= "function"
        or type(View.region) ~= "function"
        or type(UI) ~= "table" or type(Metrics) ~= "table" then
        return false
    end

    local state = installed[Catalog]
    if state then
        state.clients[plugin.ui] = plugin
        return true
    end
    state = { clients = setmetatable({}, { __mode = "kv" }) }
    state.clients[plugin.ui] = plugin
    installed[Catalog] = state
    local function client(catalog)
        return catalog._manager and state.clients[catalog._manager.ui]
    end
    local originalModel, originalHeader, originalRun = Catalog.listHeader, View.header, Catalog.listRun

    Catalog.listHeader = function(catalog, kind, context, ...)
        local header = originalModel(catalog, kind, context, ...)
        local query = queryText(context)
        if client(catalog) and query ~= "" and not header.select then
            local copy = {}
            for k, v in pairs(header) do copy[k] = v end
            copy.bookorbit_request_action = { kind = ACTION, query = query }
            return copy
        end
        return header
    end

    View.header = function(width, options, ...)
        local action = options.bookorbit_request_action
        if not action or options.select then return originalHeader(width, options, ...) end
        local px, ink = Metrics.px, Metrics.INK
        local box, gap = px(44), px(8)
        local button_w = math.min(px(160), width - 3 * box - 2 * gap - px(60))
        if button_w < px(120) then return originalHeader(width, options, ...) end
        local title_w = width - 3 * box - button_w - 2 * gap
        local title = UI.text(options.title or "", { s = 20, b = true, w = title_w, data = true })
        local sub = false
        if options.sub then
            local render = type(options.sub) == "table" and UI.runs or UI.text
            sub = render(options.sub, { s = 13, col = ink.g4, w = title_w, data = true })
        end
        local label = _("Request book")
        local label_w = button_w - px(20)
        local button = View.region(UI.box({
            w = button_w, h = box, radius = px(8), bg = ink.black,
        }, UI.hstack({ w = button_w, h = box }, {
            UI.flex(0),
            UI.text(label, { s = UI.fitSize(label, { s = 15, b = true }, label_w, 12),
                b = true, col = ink.white, w = label_w, align = "center" }),
            UI.flex(0),
        })), action, "header", "bookorbit-request-book")
        local function iconButton(name, kind)
            return View.region(UI.hstack({ w = box, h = box }, {
                UI.flex(0), UI.icon(name, px(23), { sw = 2 }), UI.flex(0),
            }), { kind = kind }, "header", kind)
        end
        return UI.hstack({ w = width, h = px(64) }, {
            iconButton("chevron-left", "back"), UI.vstack({ w = title_w }, { title, sub }),
            UI.space(gap, 1), button, UI.space(gap, 1),
            iconButton("search", "search"), iconButton("menu", "menu"),
        })
    end

    Catalog.listRun = function(catalog, action, region, hold, ...)
        local requests = client(catalog)
        if requests and action and action.kind == ACTION then
            if not hold then
                local query = queryText(action)
                if query ~= "" then
                    -- The results stay open underneath; no request is sent
                    -- until a title is selected and explicitly confirmed.
                    UIManager:tickAfterNext(function() requests:showSearch({ title = query }) end)
                end
            end
            return true
        end
        return originalRun(catalog, action, region, hold, ...)
    end
    return true
end

return Search
