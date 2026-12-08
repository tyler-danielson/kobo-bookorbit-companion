"""Verify the toolbar alongside the lighting panel and native bookmark filters."""
from pathlib import Path
import runpy

base = Path(__file__).resolve().parent
state = runpy.run_path(str(base / 'verify_panel.py'))
lua = state['lua']
lua.execute('''
    width,height,scale,has_warmth=1072,1448,1072/600,true
    shown,events,full_menus,bookmarked={},{},0,false
    local Widget=package.loaded['ui/widget/widget']
    function Widget:getSize() return self.dimen end
    device.hasDPad=function() return false end
    local Size=require('ui/size')
    Size.line={medium=2};Size.span={vertical_default=5};Size.padding.buttontable=10
    local Container=require('ui/widget/container/widgetcontainer')
    local Frame=require('ui/widget/container/framecontainer')
    local Group=require('ui/widget/verticalgroup')
    local Geom=require('ui/geometry')
    local Dialog=Container:extend{}
    function Dialog:init()
        self.buttontable=require('ui/widget/buttontable'):new{buttons=self.buttons,width=self.width,show_parent=self}
        self.frame=Frame:new{padding=0,bordersize=2,Group:new{
            require('ui/widget/textwidget'):new{text=self.title,face={orig_size=20}},self.buttontable}}
        self[1]=Container:new{align='top',dimen=Geom:new{x=0,y=8,w=width,h=height},self.frame}
    end
    function Dialog:onCloseWidget() end
    package.loaded['ui/widget/buttondialog']=Dialog
    for _,name in ipairs({'ui/widget/buttonselector','ui/widget/checkbutton','docsettings','ui/widget/infomessage',
        'ui/widget/inputdialog','ui/widget/menu','ui/widget/spinwidget','ui/widget/textviewer',
        'apps/filemanager/filemanagerutil'}) do package.loaded[name]=Widget end
    local Bookmark=require('apps/reader/modules/readerbookmark')
    annotations={{page=1},{page=2,drawer='lighten',text='Highlight'},
        {page=3,drawer='lighten',text='Quote',note='A note'}}
    ui.bookmark=setmetatable({
        isPageBookmarked=function() return bookmarked end,
        onShowBookmark=function(self)
            filtered={}
            for _,item in ipairs(annotations) do
                local candidate={type=self.getBookmarkType(item)}
                if self:doesBookmarkMatchTable(candidate) then filtered[#filtered+1]=item end
            end
        end,
    },{__index=Bookmark})
    ui.config={options={{icon='appbar.rotation'},{icon='appbar.textsize'},{icon='appbar.contrast'}},last_panel_index=1}
    ui.search={}
    ui.handleEvent=function(_,event)
        events[#events+1]=event.name
        if event.name=='ToggleNightMode' then night=not night end
        if event.name=='ToggleBookmark' then bookmarked=not bookmarked end
    end
    swipe_before_toolbar=ReaderMenu.onSwipeShowMenu
''')
source = (base.parent / 'koreader/patches/2-reading-toolbar.lua').read_text(encoding='utf-8')
lua.execute(source)
lua.execute('''
    assert(ReaderMenu.onSwipeShowMenu==swipe_before_toolbar)
    local gesture={pos={x=536,y=40}}
    local function open()
        reader_menu:onTapShowMenu(gesture)
        return reader_menu._reading_toolbar
    end
    local toolbar=open()
    assert(toolbar.title=='Reading menu' and #toolbar.buttons==3 and #toolbar.buttons[1]==3 and #toolbar.buttons[2]==3)
    assert(toolbar.anchor().y==screen:scaleBySize(8))
    assert(#events==0 and not bookmarked and #annotations==3)
    assert(toolbar.frame:getSize().w<=width and toolbar.frame:getSize().h<height/2)
    local count=#shown;reader_menu:onTapShowMenu(gesture);assert(#shown==count)
    toolbar.buttons[1][1].callback()
    assert(toolbar.closed and reader_menu._reading_toolbar==nil and events[#events]=='BookOrbitOpenDashboard')
    open().buttons[1][2].callback()
    assert(ui.config.last_panel_index==2 and events[#events]=='ShowConfigMenu')
    open().buttons[1][3].callback()
    local goto_menu=reader_menu._reading_toolbar
    assert(goto_menu.title=='Go to')
    goto_menu.buttons[1][1].callback();assert(events[#events]=='ShowToc')
    open().buttons[1][3].callback()
    reader_menu._reading_toolbar.buttons[2][1].callback();assert(events[#events]=='ShowGotoDialog')
    open().buttons[1][3].callback()
    reader_menu._reading_toolbar.buttons[3][1].callback()
    assert(reader_menu._reading_toolbar.title=='Reading menu')
    reader_menu._reading_toolbar.buttons[2][1].callback()
    assert(#filtered==2 and filtered[1].drawer and filtered[2].note and not ui.bookmark.match_table.bookmark)
    open().buttons[2][2].callback()
    assert(#filtered==1 and filtered[1].page==1 and ui.bookmark.match_table.bookmark)
    open().buttons[2][3].callback();assert(events[#events]=='ShowFulltextSearchInput')
    local main=open();assert(main.buttons[3][1].text=='Bookmark this page')
    main.buttons[3][1].callback();assert(bookmarked and events[#events]=='ToggleBookmark')
    main=open();assert(main.buttons[3][1].text=='Remove page bookmark')
    main.buttons[3][1].callback();assert(not bookmarked)
    open().buttons[3][2].callback()
    assert(full_menus==1 and events[#events]=='ShowConfigMenu' and reader_menu._reading_toolbar==nil)
    ui.document=nil;reader_menu:onTapShowMenu(gesture);assert(full_menus==2)
    ui.document={}
    reader_menu:onSwipeShowMenu({direction='south'})
    local lights=reader_menu._reading_controls_panel
    assert(lights.fl_progress and lights.nl_progress and lights.name=='ReadingControls')
    lights:onClose()
    local main=open();require('ui/uimanager'):close(main)
    assert(reader_menu._reading_toolbar==nil and #annotations==3)
    tap_hook=ReaderMenu.onTapShowMenu
''')
lua.execute(source)
lua.execute('assert(ReaderMenu.onTapShowMenu==tap_hook)')
for width,height,scale in [(1072,1448,1072/600*1.2),(1448,1072,1072/600)]:
    g=lua.globals()
    g.width,g.height,g.scale=width,height,scale
    lua.execute('''
        reader_menu:onTapShowMenu({pos={x=width/2,y=40}})
        local toolbar=reader_menu._reading_toolbar
        assert(toolbar.frame:getSize().w<=width and toolbar.frame:getSize().h<height)
        for _,row in ipairs(toolbar.buttontable.buttons_layout) do
            for _,button in ipairs(row) do
                assert(button.frame.dimen.x+button.frame.dimen.w<=toolbar.frame.dimen.x+toolbar.frame.dimen.w)
            end
        end
        require('ui/uimanager'):close(toolbar)
    ''')
print('Toolbar checks passed: all eight actions, chapter/page navigation, native note and bookmark filtering, bookmark toggle, More settings, dismissal, layout and swipe-down lighting coexistence.')
