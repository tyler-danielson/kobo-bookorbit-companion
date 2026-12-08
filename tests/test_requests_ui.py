"""Exercise native request interactions with KOReader widgets stubbed at their boundary."""
from pathlib import Path
import os
import tempfile
import unittest

from test_requests_api import ClientHarness, ROOT, PLUGIN


class UiTests(unittest.TestCase):
    def setUp(self):
        self.h = ClientHarness()
        self.lua = self.h.lua
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lua.globals().settings_file = str(Path(self.temp.name) / 'settings.reader.lua')
        self.lua.globals().normalize_url = self.h.api.normalizeServerUrl
        self.lua.globals().request_plugin_path = str(PLUGIN).replace('\\', '/')
        self.lua.execute('''
            package.path = request_plugin_path .. '/?.lua;' .. package.path
            shown, actions, api_calls = {}, {}, {}
            availability = { alreadySubscribed=false }
            create_result = { request={id=123,status="pending"}, subscribed=false }
            list_result = {items={},total=0}
            local function widget(kind)
                return {new=function(self, props)
                    props.kind=kind
                    props.onShowKeyboard=function() end
                    props.getFields=function(self)
                        local out={}; for i,f in ipairs(self.fields) do out[i]=f.text end; return out
                    end
                    return props
                end}
            end
            for name, kind in pairs({
                ["ui/widget/confirmbox"]="confirm", ["ui/widget/infomessage"]="info",
                ["ui/widget/menu"]="menu", ["ui/widget/multiinputdialog"]="input"
            }) do
                local klass=widget(kind)
                package.preload[name]=function() return klass end
            end
            package.preload["ui/widget/container/widgetcontainer"]=function()
                return {extend=function(_,t) return t end}
            end
            package.preload["gettext"]=function() return function(t) return t end end
            package.preload["device"]=function() return {screen={getWidth=function() return 1264 end,getHeight=function() return 1680 end}} end
            package.preload["dispatcher"]=function() return {registerAction=function(_,name,props) actions[name]=props end} end
            package.preload["ui/uimanager"]=function() return {
                show=function(_,w) shown[#shown+1]=w end,
                close=function(_,w) w.closed=true end,
                tickAfterNext=function(_,fn) fn() end,
            } end
            package.preload["ui/network/manager"]=function() return {runWhenConnected=function(_,fn) fn() end} end
            package.preload["ui/trapper"]=function() return {
                wrap=function(_,fn) fn() end,
                dismissableRunInSubprocess=function(_,fn)
                    if cancel_task then return false end
                    return true,fn()
                end,
            } end
            fake_client={
                isConfigured=function() return true end,
                availability=function(_,items) api_calls[#api_calls+1]="availability";return {availability} end,
                create=function(_,item) api_calls[#api_calls+1]="create";return create_result,create_error end,
                search=function(_,query) api_calls[#api_calls+1]="search";return search_result or {} end,
                list=function(_,opts) api_calls[#api_calls+1]="list";last_list=opts;return list_result end,
                test=function() api_calls[#api_calls+1]="test";return true end,
            }
            package.preload["bookorbit_requests_api"]=function() return {normalizeServerUrl=normalize_url,new=function() return fake_client end} end
            settings_data={bookorbit={server_url="https://books.example.com/api/v1",userkey="SYNC_ONLY"}}
            G_reader_settings={
                file=settings_file,
                readSetting=function(_,key) return settings_data[key] end,
                saveSetting=function(_,key,value) settings_data[key]=value end,
                flush=function()
                    if fail_flush then return end
                    local f=assert(io.open(settings_file,"w"))
                    local s=settings_data.bookorbit_requests
                    f:write(string.format('return {bookorbit_requests={server_url=%q,api_key=%q}}',s.server_url,s.api_key))
                    f:close()
                end,
            }
            ui={menu={registerToMainMenu=function(_,plugin) registered=plugin end}}
        ''')
        self.plugin = self.lua.execute((PLUGIN / 'main.lua').read_text(encoding='utf-8'))
        self.plugin.ui = self.lua.globals().ui
        self.plugin.init(self.plugin)
        self.plugin.settings.api_key = 'bok_TEST_ONLY'
        self.candidate = self.h.to_lua({'title':'Example book','authors':['Example author'],'provider':'test','providerId':'42'})

    def shown(self):
        return self.lua.globals().shown

    def last(self):
        return self.shown()[len(self.shown())]

    def calls(self):
        return list(self.lua.globals().api_calls.values())

    def test_native_menu_and_gesture_registered_without_importing_sync_key(self):
        self.assertEqual(self.plugin.settings.server_url,'https://books.example.com/api/v1')
        self.assertNotEqual(self.plugin.settings.api_key,'SYNC_ONLY')
        menu=self.lua.table()
        self.plugin.addToMainMenu(self.plugin,menu)
        self.assertEqual(menu.bookorbit_requests.text,'BookOrbit requests')
        self.assertEqual(len(menu.bookorbit_requests.sub_item_table),4)
        self.assertEqual(self.lua.globals().actions.bookorbit_request_book.event,'BookOrbitRequestBook')

    def test_selecting_candidate_does_not_submit_until_confirmed(self):
        self.plugin.checkCandidate(self.plugin,self.candidate)
        self.assertEqual(self.calls(),['availability'])
        self.assertEqual(self.last().kind,'confirm')
        self.assertEqual(self.last().ok_text,'Request book')
        self.last().ok_callback()
        self.assertEqual(self.calls(),['availability','availability','create'])
        self.assertIn('Book requested.',self.last().text)
        self.assertIn('Pending approval',self.last().text)

    def test_owned_and_already_followed_books_cannot_be_requested(self):
        self.lua.globals().availability.ownedBookId=9
        self.plugin.checkCandidate(self.plugin,self.candidate)
        self.assertEqual(self.last().kind,'info')
        self.assertIn('Already available',self.last().text)
        self.lua.globals().availability.ownedBookId=None
        self.lua.globals().availability.existingRequestId=8
        self.lua.globals().availability.alreadySubscribed=True
        self.plugin.checkCandidate(self.plugin,self.candidate)
        self.assertIn('already follow',self.last().text)
        self.assertNotIn('create',self.calls())

    def test_existing_request_offers_follow(self):
        self.lua.globals().availability.existingRequestId=8
        self.plugin.checkCandidate(self.plugin,self.candidate)
        self.assertEqual(self.last().ok_text,'Follow request')
        self.assertNotIn('create',self.calls())

    def test_owned_after_confirmation_race_does_not_submit(self):
        self.plugin.checkCandidate(self.plugin,self.candidate)
        confirm=self.last()
        self.lua.globals().availability.ownedBookId=9
        confirm.ok_callback()
        self.assertNotIn('create',self.calls())
        self.assertIn('now available',self.last().text)

    def test_uncertain_submission_errors_require_status_check_without_retry(self):
        self.lua.globals().create_result=None
        self.lua.globals().create_error='Network connection lost.'
        self.plugin.submitCandidate(self.plugin,self.candidate)
        self.assertEqual(self.calls().count('create'),1)
        self.assertIn('Check My requests before trying again',self.last().text)
        self.assertFalse(self.plugin.busy)

    def test_cancelled_submission_reports_ambiguity(self):
        self.lua.globals().cancel_task=True
        self.plugin.submitCandidate(self.plugin,self.candidate)
        self.assertEqual(self.calls(),[])
        self.assertIn('may have reached BookOrbit',self.last().text)
        self.assertFalse(self.plugin.busy)

    def test_request_status_pagination(self):
        self.lua.globals().list_result=self.h.to_lua({'items':[{'title':'One','status':'fulfilled','matchedBookId':12}],'total':21})
        self.plugin.showRequests(self.plugin,1)
        menu=self.last()
        self.assertIn('Available in library',menu.item_table[2].text)
        self.assertEqual(menu.item_table[3].text,'Next page')
        menu.item_table[3].callback()
        self.assertEqual(self.lua.globals().last_list.page,2)
        self.assertTrue(menu.closed)

    def test_changed_server_cannot_reuse_saved_key(self):
        self.plugin.showSettings(self.plugin)
        dialog=self.last()
        dialog.fields[1].text='https://other.example.com'
        dialog.buttons[1][2].callback()
        self.assertIn('key for the new server',self.last().text)
        self.assertFalse(bool(dialog.closed))

    def test_save_verified_and_failure_preserves_current_settings(self):
        saved=self.h.to_lua({'server_url':'https://books.example.com','api_key':'bok_SAVED'})
        self.assertTrue(self.plugin.saveSettings(self.plugin,saved))
        self.lua.globals().fail_flush=True
        changed=self.h.to_lua({'server_url':'https://other.example.com','api_key':'bok_CHANGED'})
        self.assertFalse(self.plugin.saveSettings(self.plugin,changed))
        self.assertEqual(self.plugin.settings.api_key,'bok_SAVED')
        self.assertEqual(self.lua.globals().settings_data.bookorbit_requests.api_key,'bok_SAVED')

    def install_rendering_fixture(self):
        # Stub BookOrbit's rendering boundary; execute the shipped adapter unchanged.
        self.lua.globals().requests_plugin = self.plugin
        self.lua.execute('''
            header_hits, header_labels, original_actions = {}, {}, {}
            local function widget(w, h)
                return {getSize=function() return {w=w or 0,h=h or 0} end}
            end
            local BoardUI = {
                statusCluster=function() return widget(120,22) end,
                space=function(w,h) return widget(w,h) end,
                flex=function() return widget(0,0) end,
                fitSize=function(_,o) return o.s end,
                text=function(label,o)
                    header_labels[#header_labels+1]=label
                    return widget(o.w or #label*8,22)
                end,
                hstack=function(o) return widget(o.w,o.h) end,
                box=function(o) return widget(o.w,o.h) end,
                icon=function(_,size) return widget(size,size) end,
                hit=function(child,action)
                    header_hits[#header_hits+1]={child=child,action=action}
                    return child
                end,
            }
            package.loaded.bookorbit_board_ui = BoardUI
            package.loaded.bookorbit_board_metrics = {
                px=function(n) return n end, INK={black=0,white=255}
            }
            Catalog = {
                boardHeader=function() return widget(600,64) end,
                boardRun=function(_,action) original_actions[#original_actions+1]=action.kind;return 'original' end,
            }
            package.loaded.bookorbit_catalog = Catalog
            dashboard=setmetatable({_manager={ui=ui}}, {__index=Catalog})
        ''')

    def install_search_fixture(self):
        # Default to a small contract fixture. BOOKORBIT_PLUGIN_DIR optionally
        # exercises the same tests against a locally installed official plugin.
        self.install_rendering_fixture()
        self.lua.execute('''
            search_regions, original_headers = {}, 0
            ui_scale=1
            local function widget(w,h)
                assert(w>=0 and h>=0, 'negative widget size')
                return {getSize=function() return {w=w,h=h} end}
            end
            local UI=package.loaded.bookorbit_board_ui
            UI.text=function(label,o)
                return widget(o.w or #label*(o.s or 15)*0.55*ui_scale,(o.s or 15)*1.362*ui_scale)
            end
            UI.runs=function(_,o) return widget(o.w,18*ui_scale) end
            UI.hstack=function(o,items)
                local w,h=0,0
                for _,item in ipairs(items) do
                    if item then local s=item:getSize();w=w+s.w;h=math.max(h,s.h) end
                end
                assert(not o.w or w<=o.w+0.01,'header controls overlap')
                assert(not o.h or h<=o.h+0.01,'header controls exceed height')
                return widget(o.w or w,o.h or h)
            end
            UI.vstack=function(o,items)
                local w,h=0,0
                for _,item in ipairs(items) do
                    if item then local s=item:getSize();w=math.max(w,s.w);h=h+s.h end
                end
                assert(not o.w or w<=o.w+0.01,'title exceeds column')
                return widget(o.w or w,o.h or h)
            end
            package.loaded.bookorbit_board_metrics.px=function(n) return math.floor(n*ui_scale+0.5) end
            package.loaded.bookorbit_list_view={
                header=function(w,o) original_headers=original_headers+1;return widget(w,64*ui_scale) end,
                region=function(child,action,row,key)
                    search_regions[key]={child=child,action=action,row=row}
                    return child
                end,
            }
            package.loaded.datetime={secondsToHour=function() return '12:00' end}
            package.loaded.bookorbit_gettext=setmetatable({
                ngettext=function(one,many,n) return n==1 and one or many end,
                pgettext=function(_,text) return text end,
            },{__call=function(_,text) return text end})
            package.loaded['ffi/util']={template=function(text,...)
                local args={...}
                return (text:gsub('%%(%d)',function(n) return tostring(args[tonumber(n)]) end))
            end}
            for _,name in ipairs({'logger','bookorbit_board_data','bookorbit_capabilities',
                'bookorbit_catalog_util','bookorbit_list_cache','bookorbit_list_pages',
                'bookorbit_on_device_offline'}) do package.loaded[name]={} end
            package.loaded.bookorbit_list_data={bookCount=function(n) return n..' books' end}
            package.loaded.bookorbit_catalog_util.NATURAL_ORDER={title='asc'}
            package.loaded.bookorbit_catalog_util.SORT_KIND={title='alpha'}
            G_reader_settings.isTrue=function() return false end
        ''')
        source_dir = Path(os.environ.get('BOOKORBIT_PLUGIN_DIR', ROOT / 'tests/fixtures'))
        official = source_dir / 'bookorbit_catalog_lists.lua'
        controller = self.lua.execute(official.read_text(encoding='utf-8'))
        controller.install(self.lua.globals().Catalog)
        self.lua.execute('''
            Catalog.isBulkSelectionActive=function(self) return self.selecting==true end
            Catalog.bulkSelectedCount=function() return 1 end
            Catalog.listView=function() return 'list' end
            Catalog.promptSearch=function() original_actions[#original_actions+1]='search' end
            Catalog.onReturn=function() original_actions[#original_actions+1]='back' end
            dashboard.show_dashboard_menu=function() original_actions[#original_actions+1]='menu' end
            assert(require('bookorbit_requests_search').install(requests_plugin))
            render_search=function(kind,context,width)
                dashboard.current_context=context
                search_regions={}
                return package.loaded.bookorbit_list_view.header(width or 560,dashboard:listHeader(kind,context))
            end
        ''')

    def test_request_button_on_empty_and_nonempty_native_search_preserves_query(self):
        self.install_search_fixture()
        for count in [0, 12]:
            with self.subTest(results=count):
                context = self.h.to_lua({'kind':'search','query':'  El sueño & "Moon"  ',
                    'results':{'authors':[],'series':[],'books':[],'books_total':count}})
                self.lua.globals().render_search('search',context,560)
                action=self.lua.globals().search_regions['bookorbit-request-book'].action
                dashboard=self.lua.globals().dashboard
                dashboard.listRun(dashboard,action)
                dialog=self.last()
                self.assertEqual(dialog.fields[1].text,'El sueño & "Moon"')
                self.assertEqual(dialog.fields[2].text,'')
                self.assertEqual(self.calls(),[])
                dialog.buttons[1][1].callback()
                self.assertTrue(dialog.closed)
                self.assertIsNone(dashboard.closed)
                self.assertEqual(dashboard.current_context.query,context.query)

    def test_request_button_carries_scoped_book_query_and_searches_only_when_tapped(self):
        self.install_search_fixture()
        context=self.h.to_lua({'kind':'books','params':{'q':'A missing book','libraryId':1},'total':8})
        self.lua.globals().render_search('books',context,560)
        action=self.lua.globals().search_regions['bookorbit-request-book'].action
        self.lua.execute("fake_client.search=function(_,query) api_calls[#api_calls+1]='search';searched=query;return {} end")
        dashboard=self.lua.globals().dashboard
        dashboard.listRun(dashboard,action)
        self.last().buttons[1][2].callback()
        self.assertEqual(self.calls(),['search'])
        self.assertEqual(self.lua.globals().searched.title,'A missing book')
        self.assertIsNone(dashboard.closed)

    def test_search_navigation_and_regular_library_headers_are_preserved(self):
        self.install_search_fixture()
        self.lua.execute('''
            local context={kind='search',query='Example',results={authors={},series={},books={}}}
            render_search('search',context)
            for _,key in ipairs({'back','search','menu'}) do dashboard:listRun(search_regions[key].action) end
            render_search('books',{kind='books',params={readStatus='unread'},total=2})
            assert(search_regions['bookorbit-request-book']==nil)
            dashboard.selecting=true
            render_search('search',context)
            assert(search_regions['bookorbit-request-book']==nil)
            dashboard.selecting=false
            render_search('search',{kind='search',query='   ',results={authors={},series={},books={}}})
            assert(search_regions['bookorbit-request-book']==nil)
        ''')
        self.assertEqual(list(self.lua.globals().original_actions.values()),['back','search','menu'])
        self.assertEqual(self.lua.globals().original_headers,3)
        self.assertEqual(self.calls(),[])

    def test_search_header_fits_clara_portrait_landscape_and_larger_interface(self):
        self.install_search_fixture()
        for width,scale in [(997,1072/600*1.05),(992,1072/600*1.2),(1373,1072/600*1.2)]:
            with self.subTest(width=width,scale=scale):
                self.lua.globals().ui_scale=scale
                context=self.h.to_lua({'kind':'search','query':'A very long title '*12,
                    'results':{'authors':[],'series':[],'books':[]}})
                header=self.lua.globals().render_search('search',context,width)
                self.assertEqual(header.getSize().w,width)
                self.assertEqual(header.getSize().h,int(64*scale+0.5))
                self.assertIsNotNone(self.lua.globals().search_regions['bookorbit-request-book'])

    def test_search_reinstallation_routes_to_current_reader_and_keeps_query_snapshot(self):
        self.install_search_fixture()
        self.lua.execute('''
            local Search=require('bookorbit_requests_search')
            local first_header=Catalog.listHeader
            assert(Search.install(requests_plugin))
            assert(Catalog.listHeader==first_header)
            reader_ui={}
            reader_requests={ui=reader_ui,showSearch=function(_,q) reader_query=q end}
            assert(Search.install(reader_requests))
            reader_catalog=setmetatable({_manager={ui=reader_ui}},{__index=Catalog})
            local context={kind='search',query='Original query',results={authors={},series={},books={}}}
            local header=reader_catalog:listHeader('search',context)
            context.query='Changed query'
            reader_catalog:listRun(header.bookorbit_request_action)
            unrelated=setmetatable({_manager={ui={}}},{__index=Catalog})
            assert(unrelated:listHeader('search',context).bookorbit_request_action==nil)
        ''')
        self.assertEqual(self.lua.globals().reader_query.title,'Original query')
        self.assertEqual(len(self.shown()),0)

    def test_missing_bookorbit_search_api_is_safe(self):
        self.assertFalse(self.lua.eval("require('bookorbit_requests_search').install")(self.plugin))


if __name__ == '__main__':
    unittest.main(verbosity=2)
