"""Verify the unified panel with KOReader's native font change handlers."""
from pathlib import Path
import runpy

base = Path(__file__).resolve().parent
state = runpy.run_path(str(base / 'verify_toolbar.py'))
lua = state['lua']
lua.execute('''
    width,height,scale=1072,1448,1072/600
    shown,events,font_changes,notifications={},{},{},{}
    local Widget=package.loaded['ui/widget/widget']
    package.loaded['ui/widget/multiconfirmbox']=Widget
    package.loaded['ui/widget/notification']={notify=function(_,text) notifications[#notifications+1]=text end}
    package.loaded['ui/data/optionsutil']={}
    package.loaded['datastorage']={getSettingsDir=function() return '/unused-test-settings' end}
    package.loaded['fontlist']={fontinfo={serif={{name='Serif'}},sans={{name='Sans'}}}}
    local Event=require('ui/event')
    Event.new=function(_,name,...) return {name=name,args={...}} end
    local Dialog=require('ui/widget/buttondialog')
    function Dialog:getButtonById(id) return self.buttontable:getButtonById(id) end
    local Picker=Widget:extend{}
    function Picker:init() self[1]=require('ui/widget/verticalspan'):new{width=0} end
    package.loaded['ui/widget/menu']=Picker
    local Font=require('apps/reader/modules/readerfont')
    ui.document={
        setFontSize=function(_,size) font_changes[#font_changes+1]={'size',size} end,
        setInterlineSpacePercent=function(_,space) font_changes[#font_changes+1]={'spacing',space} end,
        setFontFace=function(_,face) font_changes[#font_changes+1]={'font',face} end,
    }
    saved_settings={}
    ui.doc_settings={saveSetting=function(_,key,value) saved_settings[key]=value end}
    ui.font=setmetatable({ui=ui,font_face='Serif',font_family_fonts={},
        configurable={font_size=22,line_spacing=100}}, {__index=Font})
    local old_handle=ui.handleEvent
    ui.handleEvent=function(self,event)
        if event.name=='SetFontSize' then return self.font:onSetFontSize(event.args[1]) end
        if event.name=='SetLineSpace' then return self.font:onSetLineSpace(event.args[1]) end
        return old_handle(self,event)
    end
    ui.font.face_table={{text='Advanced font settings',sub_item_table={}}}
    for _,name in ipairs({'Serif','Sans'}) do
        local face=name
        ui.font.face_table[#ui.font.face_table+1]={
            menu_item_id=face,text_func=function() return face end,
            checked_func=function() return face==ui.font.font_face end,
            callback=function() ui.font:onSetFont(face);last_recent=face end,
        }
    end
''')
source = (base.parent / 'koreader/patches/2-reading-text.lua').read_text(encoding='utf-8')
lua.execute(source)
lua.execute('''
    local function openText()
        reader_menu:onTapShowMenu({pos={x=width/2,y=40}})
        reader_menu._reading_toolbar.buttons[1][2].callback()
        return reader_menu._reading_text_panel
    end
    text_panel=openText()
    assert(text_panel.title=='Aa Text' and #text_panel.buttons==5 and #font_changes==0)
    assert(reader_menu._reading_toolbar==nil)
    assert(text_panel.frame:getSize().w<=width and text_panel.frame:getSize().h<height*0.7)
    assert(text_panel:getButtonById('font_choice').text:find('Serif',1,true))
    local count=#shown
    text_panel:getButtonById('size_plus').callback()
    assert(ui.font.configurable.font_size==23 and text_panel:getButtonById('font_size').text=='Size: 23')
    assert(font_changes[#font_changes][2]==screen:scaleBySize(23) and events[#events]=='UpdatePos')
    assert(not text_panel.closed and #shown==count)
    text_panel:getButtonById('size_minus').callback();assert(ui.font.configurable.font_size==22)
    for i,value in ipairs({90,100,120}) do
        text_panel:getButtonById('spacing_'..i).callback()
        assert(ui.font.configurable.line_spacing==value and font_changes[#font_changes][2]==value)
        assert(text_panel:getButtonById('spacing_'..i).text:find('✓',1,true)==1)
        assert(text_panel:getButtonById('line_spacing').text=='Line spacing: '..value..'%')
        assert(not text_panel.closed)
    end
    ui.font.configurable.font_size=12;text_panel:refreshControls()
    assert(text_panel:getButtonById('size_minus').enabled==false)
    text_panel:getButtonById('size_minus').callback();assert(ui.font.configurable.font_size==12)
    ui.font.configurable.font_size=255;text_panel:refreshControls()
    assert(text_panel:getButtonById('size_plus').enabled==false)
    text_panel:getButtonById('size_plus').callback();assert(ui.font.configurable.font_size==255)
    text_panel:getButtonById('font_choice').callback()
    local picker=shown[#shown]
    assert(picker.title=='Choose font' and #picker.item_table==2)
    picker.item_table[2].callback()
    assert(picker.closed and ui.font.font_face=='Sans' and last_recent=='Sans' and not text_panel.closed)
    assert(text_panel:getButtonById('font_choice').text:find('Sans',1,true))
    text_panel:getButtonById('font_choice').callback()
    shown[#shown].item_table[1].callback()
    assert(ui.font.font_face=='Serif' and last_recent=='Serif')
    text_panel:getButtonById('font_choice').callback()
    require('ui/uimanager'):close(shown[#shown])
    assert(ui.font.font_face=='Serif' and not text_panel.closed)
    ui.font:onSaveSettings();assert(saved_settings.font_face=='Serif')
    text_panel.buttons[5][2].callback();assert(text_panel.closed and reader_menu._reading_text_panel==nil)
    text_panel=openText();assert(text_panel:getButtonById('font_size').text=='Size: 255')
    text_panel.buttons[5][1].callback();assert(events[#events]=='ShowConfigMenu' and text_panel.closed)
    local font=ui.font;ui.font=nil
    reader_menu:onTapShowMenu({pos={x=500,y=40}})
    reader_menu._reading_toolbar.buttons[1][2].callback()
    assert(events[#events]=='ShowConfigMenu' and reader_menu._reading_text_panel==nil)
    ui.font=font
    ui.font.configurable.font_size=22
    ui.font.configurable.line_spacing=115
    text_panel=openText()
    assert(text_panel:getButtonById('line_spacing').text=='Line spacing: 115%')
    for i=1,3 do assert(not text_panel:getButtonById('spacing_'..i).text:find('✓',1,true)) end
    local before=#shown;reader_menu:showSimpleTextPanel();assert(#shown==before)
    require('ui/uimanager'):close(text_panel)
    simple_text_method=ReaderMenu.showSimpleTextPanel
''')
lua.execute(source)
lua.execute('assert(ReaderMenu.showSimpleTextPanel==simple_text_method)')
for width,height,scale in [(1072,1448,1072/600*1.2),(1448,1072,1072/600)]:
    g=lua.globals()
    g.width,g.height,g.scale=width,height,scale
    lua.execute('''
        reader_menu:showSimpleTextPanel()
        local p=reader_menu._reading_text_panel
        assert(p.frame:getSize().w<=width and p.frame:getSize().h<height)
        for _,row in ipairs(p.buttontable.buttons_layout) do
            for _,button in ipairs(row) do
                assert(button.frame.dimen.x+button.frame.dimen.w<=p.frame.dimen.x+p.frame.dimen.w)
            end
        end
        require('ui/uimanager'):close(p)
    ''')
print('Text panel checks passed: native font changes/reflow events, size limits, all spacing presets, font picker selection/cancel, per-book font save, live labels, layout, dismissal, and native fallback for fixed-layout documents.')
