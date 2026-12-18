import { Outlet } from "react-router";
import { DocsMenu } from "../../components/docs/DocsMenu";
import { SearchDialog } from "../../components/docs/SearchDialog";
import { Sidebar } from "../../components/docs/Sidebar";

export default function DocsLayout() {
  return (
    <div className="mx-auto max-w-[1200px] px-5 pt-4 pb-24 md:px-10 min-[861px]:grid min-[861px]:grid-cols-[220px_minmax(0,1fr)] min-[861px]:gap-12 min-[861px]:pt-10">
      <div>
        <div className="mb-5 flex gap-2">
          <div className="docs-menu min-[861px]:hidden">
            <DocsMenu />
          </div>
          <SearchDialog />
        </div>
        <aside className="docs-sidebar hidden min-[861px]:block">
          {/* Without JavaScript the menu button does nothing, so the sidebar shows instead of it. */}
          <noscript>
            <style>{".docs-menu{display:none!important}.docs-sidebar{display:block!important;margin-bottom:2rem}"}</style>
          </noscript>
          <Sidebar />
        </aside>
      </div>
      <Outlet />
    </div>
  );
}
