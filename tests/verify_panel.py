"""Run the reader hook, lighting logic and layout against the shipped Lua code.

Only hardware, font rendering, focus management and display output are stubbed.
"""
from pathlib import Path
import os

base = Path(__file__).resolve().parent
from lupa.luajit21 import LuaRuntime
lua = LuaRuntime(unpack_returned_tuples=True)
koreader = Path(os.environ.get('KOREADER_DIR', base.parent / '.cache/koreader'))
if not (koreader / 'frontend/apps/reader/modules/readermenu.lua').is_file():
    raise SystemExit('Run python scripts/fetch_test_runtime.py or set KOREADER_DIR to a KOReader directory')
lua.globals().frontend = (koreader / 'frontend').resolve().as_posix()
lua.execute('''
    package.path=frontend..'/?.lua;'..package.path
    shown,events,scheduled,full_menus={},{},{},0
    width,height,scale,night,has_warmth=1072,1448,1072/600,false,true
    local Base={}
    function Base:extend(o) o=o or {};setmetatable(o,self);self.__index=self;return o end
    function Base:new(o) o=self:extend(o);if o._init then o:_init() end;if o.init then o:init() end;return o end
    function Base:free() end
    function Base:paintTo() end
    package.loaded['ui/widget/widget']=Base
    package.loaded['ui/widget/eventlistener']=Base
    package.loaded['optmath']={round=function(n) return math.floor(n+0.5) end}
    package.loaded['ui/bidi']={mirroredUILayout=function() return false end}
    package.loaded['gettext']=setmetatable({pgettext=function(_,s) return s end},{__call=function(_,s) return s end})
    package.loaded['ffi/util']={template=function(t) return t end}
    package.loaded['ui/event']={new=function(_,name) return {name=name} end}
    package.loaded['dbg']={guard=function() end}
    package.loaded['util']={arrayReverse=function() end}
    package.loaded['logger']=setmetatable({},{__index=function() return function() end end})
    package.loaded['ui/time']={now=function() return 1 end,s=function(n) return n end}
    package.loaded['ui/gesturerange']={new=function(_,t) return t end}
    package.loaded['ffi/blitbuffer']={COLOR_WHITE=255,COLOR_BLACK=0,COLOR_LIGHT_GRAY=192,COLOR_DARK_GRAY=64,isColor8=function() return true end}
    package.loaded['ui/size']={padding={large=20,default=10,button=5},margin={small=2},radius={window=8,button=8},border={window=2,button=1},item={height_big=50}}
    screen={getWidth=function() return width end,getHeight=function() return height end,
        scaleBySize=function(_,n) return math.floor(n*scale+0.5) end}
    device={screen=screen,isTouchDevice=function() return true end,hasKeys=function() return false end,
        hasFrontlight=function() return true end,hasNaturalLight=function() return has_warmth end,
        hasNaturalLightMixer=function() return true end,hasNaturalLightApi=function() return true end,
        getPowerDevice=function() return powerd end}
    package.loaded['device']=device
    G_reader_settings={isTrue=function(_,k) return k=='night_mode' and night end,nilOrTrue=function() return true end}
    G_defaults={readSetting=function(_,key)
        if key=='DGENERIC_ICON_SIZE' then return 24 end
        return {x=0,y=0,w=1,h=0.125}
    end}
    local Geom=require('ui/geometry')
    local Container=require('ui/widget/container/widgetcontainer')
    local Input=Container:extend{}
    package.loaded['ui/widget/container/inputcontainer']=Input
    package.loaded['ui/widget/focusmanager']=Input:extend{refocusWidget=function() end}
    local Text=Base:extend{}
    function Text:init() self.face=self.face or {orig_size=20};self:measure() end
    function Text:measure()
        self.raw_w=#(self.text or '')*self.face.orig_size*0.55*scale
        self.w=math.min(self.raw_w,self.max_width or self.raw_w)
        self.h=math.ceil(self.face.orig_size*1.362*scale)
    end
    function Text:getSize() return {w=self.w,h=self.h} end
    function Text:setText(t) self.text=t;self:measure() end
    function Text:isTruncated() return self.raw_w>self.w end
    function Text:paintTo(_,x,y) self.dimen=Geom:new{x=x,y=y,w=self.w,h=self.h} end
    function Text:getFontSizeToFitHeight(h) return 8 end
    package.loaded['ui/widget/textwidget']=Text
    package.loaded['ui/widget/textboxwidget']=Text
    package.loaded['ui/font']={getFace=function(_,name,size) return {orig_size=size or 20} end}
    local Title=Base:extend{}
    function Title:getSize() return {w=self.width,h=math.ceil(50*scale)} end
    package.loaded['ui/widget/titlebar']=Title
    for _,name in ipairs({'ui/widget/iconwidget','ui/widget/buttonprogresswidget','ui/widget/naturallightwidget','ui/widget/confirmbox','pluginloader'}) do package.loaded[name]=Base end
    bb=setmetatable({},{__index=function() return function() end end})
    package.loaded['ui/uimanager']={
        show=function(_,w) shown[#shown+1]=w;w[1]:paintTo(bb,0,0) end,
        close=function(_,w) w.closed=true;if w.onCloseWidget then w:onCloseWidget() end end,
        setDirty=function() end,
        tickAfterNext=function(_,fn) fn() end,
        scheduleIn=function(_,delay,fn,obj) scheduled[fn]=obj end,
        unschedule=function(_,fn) scheduled[fn]=nil end,
    }
    local Power=require('device/generic/powerd')
    powerd=Power:new{device=device,fl_min=0,fl_max=100,fl_warmth_min=0,fl_warmth_max=100,
        frontlightIntensityHW=function() return 25 end,frontlightWarmthHW=function() return 20 end,
        stateChanged=function() end}
    ReaderMenu=require('apps/reader/modules/readermenu')
    original_tap,original_ready=ReaderMenu.onTapShowMenu,ReaderMenu.onReaderReady
    ui={document={},handleEvent=function(_,e)
            events[#events+1]=e.name
            if e.name=='ToggleNightMode' then night=not night end
        end,registerTouchZones=function(_,zones) registered_zones=zones end}
    reader_menu=setmetatable({ui=ui,activation_menu='swipe_tap',
        onShowMenu=function() full_menus=full_menus+1 end,
        _getTabIndexFromLocation=function() return 1 end},{__index=ReaderMenu})
''')
patch = (base.parent / 'koreader/patches/2-reading-controls.lua').read_text(encoding='utf-8')
panel_class = lua.execute(patch)
lua.globals().Panel = panel_class
lua.execute('''
    assert(ReaderMenu.onTapShowMenu==original_tap and ReaderMenu.onReaderReady==original_ready)
    reader_menu:initGesListener()
    for _,z in ipairs(registered_zones) do
        if z.id=='readermenu_swipe' then swipe=z.handler end
        if z.id=='readermenu_tap' then tap=z.handler end
    end
    assert(swipe({direction='south'}))
    panel=shown[#shown]
    assert(panel.fl_progress.dimen and panel.nl_progress.dimen and panel.frame.dimen.y<25)
    assert(powerd:frontlightIntensity()==25 and powerd:frontlightWarmth()==20 and #events==1)
    assert(panel.frame:getSize().w<=width and panel.frame:getSize().h<height*0.6)
    assert(panel.fl_progress.dimen.y+panel.fl_progress.dimen.h<panel.nl_progress.dimen.y)
    assert(panel.nl_progress.dimen.y+panel.nl_progress.dimen.h<panel.dark_button.frame.dimen.y)
    swipe({direction='south'});assert(#shown==1)
    local function slide(widget,fraction,kind,dy)
        local d=widget.dimen
        panel:onPanProgress(nil,{ges=kind or 'pan',pos=require('ui/geometry'):new{
            x=d.x+widget.margin_h+fraction*(d.w-2*widget.margin_h),y=d.y+d.h/2+(dy or 0)}})
    end
    slide(panel.fl_progress,0.8);assert(powerd:frontlightIntensity()==80 and panel.fl.cur==80)
    slide(panel.fl_progress,0);slide(panel.fl_progress,0);assert(powerd:frontlightIntensity()==0)
    slide(panel.fl_progress,1);assert(powerd:frontlightIntensity()==100)
    slide(panel.fl_progress,0.5,'tap',-panel.fl_progress.dimen.h/2-4);assert(powerd:frontlightIntensity()==50)
    panel.fl_plus.callback();assert(powerd:frontlightIntensity()==51)
    panel.fl_minus.callback();assert(powerd:frontlightIntensity()==50)
    slide(panel.nl_progress,0.7);assert(powerd:frontlightWarmth()==70 and panel.nl_progress.percentage==0.7)
    panel:setWarmth(-200);assert(powerd:frontlightWarmth()==0)
    panel:setWarmth(200);assert(powerd:frontlightWarmth()==100)
    panel.dark_button.callback();assert(night and panel.dark_button.text=='Dark mode: on' and not panel.closed)
    panel.dark_button.callback();assert(not night and not panel.closed)
    scheduled[panel.refreshBrightnessWidgets]=panel
    panel.library_button.callback()
    assert(panel.closed and reader_menu._reading_controls_panel==nil and events[#events]=='BookOrbitOpenDashboard')
    assert(scheduled[panel.refreshBrightnessWidgets]==nil)
    swipe({direction='south'});panel=shown[#shown]
    panel:onSwipeDismiss(nil,{direction='north'});assert(panel.closed)
    swipe({direction='south'});panel=shown[#shown]
    panel:onTapProgress(nil,{ges='tap',pos=require('ui/geometry'):new{x=10,y=height-10}})
    assert(panel.closed and reader_menu._reading_controls_panel==nil)
    local count=#shown
    assert(swipe({direction='west'})==nil and #shown==count)
    assert(tap({pos={x=500}}) and full_menus==1 and #shown==count)
    ui.document=nil;swipe({direction='south'});assert(full_menus==2 and #shown==count)
    ui.document={}
    first_hook=ReaderMenu.onSwipeShowMenu
''')
lua.execute(patch)
lua.execute('assert(ReaderMenu.onSwipeShowMenu==first_hook)')
for width, height, scale, warmth in [(1072,1448,1072/600,True),(1448,1072,1072/600,True),(1072,1448,1072/600*1.2,True),(1072,1448,1072/600,False)]:
    g=lua.globals()
    g.width,g.height,g.scale,g.has_warmth=width,height,scale,warmth
    lua.execute('''
        panel=Panel:new{reader_ui=ui,owner=reader_menu}
        panel[1]:paintTo(bb,0,0)
        assert(panel.frame:getSize().w<=width and panel.frame:getSize().h+20<height)
        assert(panel.dark_button.frame.dimen.y+panel.dark_button.frame.dimen.h<=panel.frame.dimen.y+panel.frame.dimen.h)
        assert(panel.library_button.frame.dimen.x+panel.library_button.frame.dimen.w<=panel.frame.dimen.x+panel.frame.dimen.w)
    ''')
print('Panel checks passed using the shipped lighting, power, menu and geometry code: direct sliders, repeated zero, limits, live dark-mode toggle, library return, dismissal, layout sizes and original menu taps.')
