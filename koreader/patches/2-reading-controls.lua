-- SPDX-License-Identifier: AGPL-3.0-or-later
-- A compact reading panel using KOReader's lighting state and event handlers.
-- The usual top tap and non-reader screens retain their original behavior.
local ReaderMenu = require("apps/reader/modules/readermenu")
local FrontLightWidget = require("ui/widget/frontlightwidget")
local Blitbuffer = require("ffi/blitbuffer")
local Button = require("ui/widget/button")
local CenterContainer = require("ui/widget/container/centercontainer")
local Device = require("device")
local Event = require("ui/event")
local FrameContainer = require("ui/widget/container/framecontainer")
local Geom = require("ui/geometry")
local GestureRange = require("ui/gesturerange")
local HorizontalGroup = require("ui/widget/horizontalgroup")
local HorizontalSpan = require("ui/widget/horizontalspan")
local ProgressWidget = require("ui/widget/progresswidget")
local Size = require("ui/size")
local TextWidget = require("ui/widget/textwidget")
local TitleBar = require("ui/widget/titlebar")
local UIManager = require("ui/uimanager")
local VerticalGroup = require("ui/widget/verticalgroup")
local VerticalSpan = require("ui/widget/verticalspan")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local _ = require("gettext")

if ReaderMenu._bookorbit_reading_controls then return end
local originalSwipe = ReaderMenu.onSwipeShowMenu
if type(originalSwipe) ~= "function" then return end
local Screen = Device.screen
local function px(n) return Screen:scaleBySize(n) end
local function clamp(n, lo, hi) return math.max(lo, math.min(hi, math.floor(n + 0.5))) end
local function darkLabel()
    return G_reader_settings:isTrue("night_mode") and _("Dark mode: on") or _("Dark mode: off")
end

local ReadingControls = FrontLightWidget:extend{ name = "ReadingControls" }

function ReadingControls:layout()
    self.layout = {}
    local pad, gap, tap = px(16), px(8), px(44)
    local inner_w = self.width - 2 * pad
    local slider_w = inner_w - 2 * tap - 2 * gap
    local body = VerticalGroup:new{ align = "left" }
    local function space(h) return VerticalSpan:new{ width = h } end
    local function center(w, h, child)
        return CenterContainer:new{ dimen = Geom:new{ w = w, h = h }, child }
    end
    local function addSlider(label, prefix, state, change)
        local level = TextWidget:new{
            text = tostring(state.cur), face = self.medium_font_face, max_width = px(64),
        }
        local caption = TextWidget:new{
            text = label, face = self.medium_font_face, bold = true, max_width = inner_w - px(64),
        }
        body[#body + 1] = HorizontalGroup:new{
            align = "center",
            FrameContainer:new{ padding = 0, bordersize = 0,
                padding_right = math.max(0, inner_w - px(64) - caption:getSize().w), caption },
            center(px(64), math.max(level:getSize().h, caption:getSize().h), level),
        }
        local minus = Button:new{
            text = "−", width = tap, height = tap, show_parent = self,
            padding = 0, bordersize = 0, radius = px(8), background = Blitbuffer.COLOR_LIGHT_GRAY,
            enabled = state.cur > state.min, callback = function() change(state.cur - 1) end,
        }
        local plus = Button:new{
            text = "+", width = tap, height = tap, show_parent = self,
            padding = 0, bordersize = 0, radius = px(8), background = Blitbuffer.COLOR_LIGHT_GRAY,
            enabled = state.cur < state.max, callback = function() change(state.cur + 1) end,
        }
        local slider = ProgressWidget:new{
            width = slider_w, height = px(24), radius = px(12),
            margin_h = px(2), margin_v = px(2), bordersize = math.max(1, px(1)),
            percentage = (state.cur - state.min) / math.max(1, state.max - state.min),
            bgcolor = Blitbuffer.COLOR_LIGHT_GRAY, fillcolor = Blitbuffer.COLOR_BLACK,
        }
        body[#body + 1] = HorizontalGroup:new{
            align = "center", minus, HorizontalSpan:new{ width = gap },
            center(slider_w, tap, slider), HorizontalSpan:new{ width = gap }, plus,
        }
        body[#body + 1] = space(gap)
        self[prefix .. "_minus"], self[prefix .. "_plus"] = minus, plus
        self[prefix .. "_level"], self[prefix .. "_progress"] = level, slider
        self.layout[#self.layout + 1] = { minus, plus }
    end
    addSlider(_("Brightness"), "fl", self.fl, function(n) self:setBrightness(n) end)
    if self.has_nl then
        addSlider(_("Warmth"), "nl", self.nl, function(n) self:setWarmth(n) end)
    end

    local button_w = math.floor((inner_w - gap) / 2)
    self.dark_button = Button:new{
        text = darkLabel(), width = button_w, height = tap, show_parent = self,
        padding = 0, bordersize = 0, radius = px(8), background = Blitbuffer.COLOR_LIGHT_GRAY,
        callback = function()
            self.reader_ui:handleEvent(Event:new("ToggleNightMode"))
            self.dark_button:setText(darkLabel(), button_w)
            self:update()
        end,
    }
    self.library_button = Button:new{
        text = _("Back to library"), width = button_w, height = tap, show_parent = self,
        padding = 0, bordersize = 0, radius = px(8), background = Blitbuffer.COLOR_LIGHT_GRAY,
        callback = function()
            self:onClose()
            UIManager:tickAfterNext(function()
                self.reader_ui:handleEvent(Event:new("BookOrbitOpenDashboard"))
            end)
        end,
    }
    body[#body + 1] = HorizontalGroup:new{
        self.dark_button, HorizontalSpan:new{ width = gap }, self.library_button,
    }
    self.layout[#self.layout + 1] = { self.dark_button, self.library_button }

    self.frame = FrameContainer:new{
        radius = Size.radius.window, bordersize = Size.border.window,
        padding = 0, margin = 0, background = Blitbuffer.COLOR_WHITE,
        VerticalGroup:new{
            align = "left",
            TitleBar:new{
                title = _("Reading controls"), width = self.width, align = "left",
                with_bottom_line = true, bottom_v_padding = 0, show_parent = self,
                close_callback = function() self:onClose() end,
            },
            FrameContainer:new{ padding = pad, bordersize = 0, margin = 0, body },
        },
    }
    self[1] = WidgetContainer:new{
        align = "top",
        dimen = Geom:new{ x = 0, y = 0, w = self.screen_width, h = self.screen_height },
        FrameContainer:new{ padding = 0, padding_top = px(8), bordersize = 0, self.frame },
    }
    self.ges_events.SwipeDismiss = { GestureRange:new{
        ges = "swipe", range = Geom:new{ x = 0, y = 0, w = self.screen_width, h = self.screen_height },
    } }
end

-- The standard lighting dialog uses zero as a toggle. A dragged slider
-- needs an absolute value, so repeated touches at zero always leave it off.
function ReadingControls:setFrontLightIntensity(n)
    self.powerd:setIntensity(clamp(n, self.fl.min, self.fl.max))
    self.powerd:updateResumeFrontlightState()
    self.fl.cur = self.powerd:frontlightIntensity()
end

function ReadingControls:setWarmth(n)
    FrontLightWidget.setWarmth(self, clamp(n, self.nl.min, self.nl.max), false)
    self.nl_progress:setPercentage((self.nl.cur - self.nl.min) / math.max(1, self.nl.max - self.nl.min))
end

-- Give each slider a full 44dp touch target while retaining a compact track.
local function sliderPoint(slider, gesture)
    local d, p = slider and slider.dimen, gesture.pos
    if not d or not p then return end
    local padding = px(10)
    if p.x < d.x or p.x > d.x + d.w or p.y < d.y - padding or p.y > d.y + d.h + padding then return end
    return Geom:new{
        x = math.max(d.x + slider.margin_h, math.min(d.x + d.w - slider.margin_h, p.x)),
        y = d.y + math.floor(d.h / 2), w = 0, h = 0,
    }
end

function ReadingControls:onTapProgress(arg, gesture)
    local point = sliderPoint(self.fl_progress, gesture)
    if point then
        local projected = {}
        for k, v in pairs(gesture) do projected[k] = v end
        projected.pos = point
        return FrontLightWidget.onTapProgress(self, arg, projected)
    end
    point = sliderPoint(self.nl_progress, gesture)
    if point then
        local fraction = self.nl_progress:getPercentageFromPosition(point)
        if fraction then self:setWarmth(self.nl.min + fraction * (self.nl.max - self.nl.min)) end
        return true
    end
    return FrontLightWidget.onTapProgress(self, arg, gesture)
end
ReadingControls.onPanProgress = ReadingControls.onTapProgress

function ReadingControls:onSwipeDismiss(_, gesture)
    if gesture.direction == "north" then self:onClose() end
    return true
end

function ReadingControls:onCloseWidget()
    UIManager:unschedule(self.refreshBrightnessWidgets)
    if self.owner then self.owner._reading_controls_panel = nil end
    return FrontLightWidget.onCloseWidget(self)
end

ReaderMenu.onSwipeShowMenu = function(self, gesture, ...)
    if not gesture or gesture.direction ~= "south" or not self.ui or not self.ui.document then
        return originalSwipe(self, gesture, ...)
    end
    self.ui:handleEvent(Event:new("HandledAsSwipe"))
    if not self._reading_controls_panel then
        self._reading_controls_panel = ReadingControls:new{ reader_ui = self.ui, owner = self }
        UIManager:show(self._reading_controls_panel)
    end
    return true
end
ReaderMenu._bookorbit_reading_controls = true
return ReadingControls
