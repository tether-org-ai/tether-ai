import { NavLink } from "react-router";
import { useLocale, useMessages } from "../../i18n";
import { docsNav } from "../../site-map";
import { BetaBadge } from "../BetaBadge";

const link = "relative block py-1 ps-4 text-[15px] no-underline";

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const locale = useLocale();
  const m = useMessages().docs;
  return (
    <nav aria-label={m.nav} className="flex flex-col gap-6">
      {docsNav(locale).map((group) => (
        <div key={group.section}>
          <p className="m-0 mb-1.5 font-semibold">{group.title}</p>
          <ul className="m-0 list-none border-s border-line p-0">
            {group.pages.map((p) => (
              <li key={p.id}>
                <NavLink
                  to={p.to}
                  end
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    isActive
                      ? `${link} font-semibold text-ink before:absolute before:top-1/2 before:-start-[3.5px] before:size-1.5 before:-translate-y-1/2 before:rounded-full before:bg-blue`
                      : `${link} text-quiet hover:text-ink`
                  }
                >
                  <span lang={p.lang === locale ? undefined : p.lang}>{p.title}</span>
                  {p.beta && <> <BetaBadge className="ms-1 text-[11px]" /></>}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
