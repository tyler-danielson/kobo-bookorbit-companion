-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Minimal, original contract fixture for the adapter's input/output boundary.
-- Not copied from BookOrbit. Set BOOKORBIT_PLUGIN_DIR to test a real controller.
return {
    install = function(Catalog)
        function Catalog:listHeader(kind, context)
            return {
                title = kind == "search" and "Search results" or "Books",
                sub = context.query or (context.params or {}).q or "Library",
                select = self:isBulkSelectionActive(),
            }
        end
        function Catalog:listRun(action)
            if action.kind == "search" then return self:promptSearch() end
            if action.kind == "back" then return self:onReturn() end
            if action.kind == "menu" then return self:show_dashboard_menu() end
            return false
        end
    end,
}
