-- SPDX-License-Identifier: AGPL-3.0-or-later
-- One text panel for reflowable books, using KOReader's existing font
-- handlers so changes retain its normal per-book persistence and reflow.
local ReaderMenu = require("apps/reader/modules/readermenu")
local ButtonDialog = require("ui/widget/buttondialog")
local Device = require("device")
local Event = require("ui/event")
local Menu = require("ui/widget/menu")
local UIManager = require("ui/uimanager")
local _ = require("gettext")

if ReaderMenu._bookorbit_text_panel then return end
local Screen = Device.screen
local TextPanel = ButtonDialog:extend{}
local spacing = {
    { label = _("Tight"), value = 90 },
    { label = _("Normal"), value = 100 },
    { label = _("Wide"), value = 120 },
}

local function number(value) return string.format("%g", tonumber(value) or 0) end

function TextPanel:onCloseWidget()
    self.closed = true
    if self.owner and self.owner._reading_text_panel == self then
        self.owner._reading_text_panel = nil
    end
    return ButtonDialog.onCloseWidget(self)
end

function TextPanel:refreshControls()
    local font = self.owner.ui.font
    local config = font.configurable
    local function label(id, text)
        local button = self:getButtonById(id)
        button:setText(text, button.width)
    end
    label("font_choice", _("Font: ") .. font.font_face .. "  ▾")
    label("font_size", _("Size: ") .. number(config.font_size))
    label("line_spacing", _("Line spacing: ") .. number(config.line_spacing) .. "%")
    local minus, plus = self:getButtonById("size_minus"), self:getButtonById("size_plus")
    if config.font_size <= 12 then minus:disable() else minus:enable() end
    if config.font_size >= 255 then plus:disable() else plus:enable() end
    for i, option in ipairs(spacing) do
        label("spacing_" .. i, (config.line_spacing == option.value and "✓ " or "") .. option.label)
    end
    UIManager:setDirty(self, "ui")
end

function TextPanel:apply(event, value)
    self.owner.ui:handleEvent(Event:new(event, value))
    self:refreshControls()
end

function TextPanel:chooseFont()
    local font = self.owner.ui.font
    if not font.face_table or font.face_table.needs_refresh then font:setupFaceMenuTable() end
    local items, picker = {}
    for _, entry in ipairs(font.face_table) do
        -- The native table also contains advanced settings; this picker
        -- contains only actual fonts and uses their original callbacks.
        if type(entry.menu_item_id) == "string" and type(entry.callback) == "function" then
            local face = entry
            items[#items + 1] = {
                text = (face.checked_func and face.checked_func() and "✓ " or "")
                    .. (face.text_func and face.text_func() or face.menu_item_id),
                callback = function()
                    UIManager:close(picker)
                    face.callback()
                    if not self.closed then self:refreshControls() end
                end,
            }
        end
    end
    picker = Menu:new{
        title = _("Choose font"), item_table = items,
        width = Screen:getWidth(), height = Screen:getHeight(),
        is_borderless = true, is_popout = false, items_max_lines = 2,
    }
    UIManager:show(picker)
end

function ReaderMenu:showSimpleTextPanel()
    if self._reading_text_panel then return true end
    local font = self.ui.font
    if not font or not font.configurable then return false end
    local dialog
    local function resize(delta)
        local value = math.max(12, math.min(255, font.configurable.font_size + delta))
        dialog:apply("SetFontSize", value)
    end
    local spacing_buttons = {}
    for i, option in ipairs(spacing) do
        local value = option.value
        spacing_buttons[#spacing_buttons + 1] = {
            id = "spacing_" .. i, text = option.label,
            callback = function() dialog:apply("SetLineSpace", value) end,
        }
    end
    dialog = TextPanel:new{
        owner = self, title = _("Aa Text"), title_align = "center", use_info_style = false,
        width = math.floor(Screen:getWidth() * 0.95),
        anchor = function() return { y = Screen:scaleBySize(8) } end,
        buttons = {
            {{ id = "font_choice", text = _("Font: ") .. font.font_face .. "  ▾",
                callback = function() dialog:chooseFont() end }},
            {
                { id = "size_minus", text = "A−", callback = function() resize(-1) end },
                { id = "font_size", text = _("Size: ") .. number(font.configurable.font_size), enabled = false },
                { id = "size_plus", text = "A+", callback = function() resize(1) end },
            },
            {{ id = "line_spacing", text = _("Line spacing: ") .. number(font.configurable.line_spacing) .. "%", enabled = false }},
            spacing_buttons,
            {
                { text = _("More text options"), callback = function()
                    UIManager:close(dialog)
                    UIManager:tickAfterNext(function() self.ui:handleEvent(Event:new("ShowConfigMenu")) end)
                end },
                { text = _("Done"), callback = function() UIManager:close(dialog) end },
            },
        },
    }
    self._reading_text_panel = dialog
    dialog:refreshControls()
    UIManager:show(dialog)
    return true
end
ReaderMenu._bookorbit_text_panel = true
return TextPanel
