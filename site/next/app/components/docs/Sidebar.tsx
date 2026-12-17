import { NavLink } from "react-router";
import { docsNav, href } from "../../site-map";

const link = "relative block py-1 pl-4 text-[15px] no-underline";

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Docs" className="flex flex-col gap-6">
      {docsNav().map((group) => (
        <div key={group.section}>
          <p className="m-0 mb-1.5 font-semibold">{group.title}</p>
          <ul className="m-0 list-none border-l border-line p-0">
            {group.pages.map((p) => (
              <li key={p.id}>
                <NavLink
                  to={href(p.id)}
                  end
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    isActive
                      ? `${link} font-semibold text-ink before:absolute before:top-1/2 before:-left-[3.5px] before:size-1.5 before:-translate-y-1/2 before:rounded-full before:bg-blue`
                      : `${link} text-quiet hover:text-ink`
                  }
                >
                  {p.title}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
