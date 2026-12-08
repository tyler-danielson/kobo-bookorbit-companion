-- SPDX-License-Identifier: AGPL-3.0-or-later
-- A simple top-tap toolbar. Actions use KOReader's existing reader modules,
-- so navigation, annotation storage and BookOrbit sync keep their usual paths.
local ReaderMenu = require("apps/reader/modules/readermenu")
local ButtonDialog = require("ui/widget/buttondialog")
local Device = require("device")
local Event = require("ui/event")
local UIManager = require("ui/uimanager")
local _ = require("gettext")

if ReaderMenu._bookorbit_reading_toolbar then return end
local originalTap = ReaderMenu.onTapShowMenu
if type(originalTap) ~= "function" then return end
local Screen = Device.screen
local ToolbarDialog = ButtonDialog:extend{}

function ToolbarDialog:onCloseWidget()
    if self.owner and self.owner._reading_toolbar == self then
        self.owner._reading_toolbar = nil
    end
    return ButtonDialog.onCloseWidget(self)
end

local function showDialog(owner, title, makeButtons)
    local dialog
    local function action(callback)
        return function()
            UIManager:close(dialog)
            UIManager:tickAfterNext(callback)
        end
    end
    dialog = ToolbarDialog:new{
        owner = owner, title = title, title_align = "center", use_info_style = false,
        width = math.floor(Screen:getWidth() * 0.95),
        buttons = makeButtons(action),
        anchor = function() return { y = Screen:scaleBySize(8) } end,
    }
    owner._reading_toolbar = dialog
    UIManager:show(dialog)
end

local function send(owner, event)
    return function() owner.ui:handleEvent(Event:new(event)) end
end

local function showAnnotations(owner, notes)
    local bookmark = owner.ui.bookmark
    -- These are the same temporary filters used by the native annotation
    -- menu; its normal close callback clears them. No annotations are edited.
    bookmark.match_table = notes and { note = true, highlight = true } or { bookmark = true }
    bookmark.show_edited_only, bookmark.show_drawer_only, bookmark.show_color_only = nil, nil, nil
    bookmark:onShowBookmark()
end

local function showText(owner)
    if owner.showSimpleTextPanel and owner:showSimpleTextPanel() then return end
    local config = owner.ui.config
    -- Open directly on text size, including the equivalent panel for PDFs.
    for i, panel in ipairs(config.options or {}) do
        if panel.icon == "appbar.textsize" then
            config.last_panel_index = i
            break
        end
    end
    owner.ui:handleEvent(Event:new("ShowConfigMenu"))
end

local showToolbar
local function showGoto(owner, gesture)
    showDialog(owner, _("Go to"), function(action)
        return {
            {{ text = _("Chapters / table of contents"), callback = action(send(owner, "ShowToc")) }},
            {{ text = _("Page or percentage"), callback = action(send(owner, "ShowGotoDialog")) }},
            {{ text = _("Back to reading menu"), callback = action(function() showToolbar(owner, gesture) end) }},
        }
    end)
end

showToolbar = function(owner, gesture)
    local bookmark = owner.ui.bookmark
    local bookmarked = bookmark and bookmark:isPageBookmarked()
    showDialog(owner, _("Reading menu"), function(action)
        return {
            {
                { text = _("← Home"), callback = action(send(owner, "BookOrbitOpenDashboard")) },
                { text = _("Aa Text"), enabled = owner.ui.config ~= nil,
                    callback = action(function() showText(owner) end) },
                { text = _("Go to"), callback = action(function() showGoto(owner, gesture) end) },
            },
            {
                { text = _("Notes"), enabled = bookmark ~= nil,
                    callback = action(function() showAnnotations(owner, true) end) },
                { text = _("Bookmarks"), enabled = bookmark ~= nil,
                    callback = action(function() showAnnotations(owner, false) end) },
                { text = _("Search"), enabled = owner.ui.search ~= nil,
                    callback = action(send(owner, "ShowFulltextSearchInput")) },
            },
            {
                { text = bookmarked and _("Remove page bookmark") or _("Bookmark this page"),
                    enabled = bookmark ~= nil, callback = action(send(owner, "ToggleBookmark")) },
                { text = _("More settings"), callback = action(function() originalTap(owner, gesture) end) },
            },
        }
    end)
end

ReaderMenu.onTapShowMenu = function(self, gesture, ...)
    if not self.ui or not self.ui.document then return originalTap(self, gesture, ...) end
    if not self._reading_toolbar then showToolbar(self, gesture) end
    return true
end
ReaderMenu._bookorbit_reading_toolbar = true
return ToolbarDialog
