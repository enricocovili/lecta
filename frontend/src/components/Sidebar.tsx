import { useCallback, useEffect, useState } from "react";
import { get } from "../lib/api";
import { canCreate, otherOwner, type Role } from "../lib/roles";
import { Icon } from "./icons";
import { COURSE_LABEL, COURSE_TONE } from "./pagekit";
import type { TreeCourse } from "./types";
import { Dot, usePoll } from "./ui";

function NavItem({ href, icon, label, active }: { href: string; icon: string; label: string; active: boolean }) {
  return (
    <a href={href} className={`nav-item ${active ? "active" : ""}`} aria-current={active ? "page" : undefined}>
      <Icon name={icon} />
      <span className="grow">{label}</span>
    </a>
  );
}

export default function Sidebar({ currentPath, role, userId }: { currentPath: string; role?: Role; userId?: number }) {
  const [tree, setTree] = useState<TreeCourse[] | null>(null);

  const loadTree = useCallback(() => {
    get<TreeCourse[]>("/api/tree")
      .then(setTree)
      .catch(() => setTree((t) => t ?? []));
  }, []);

  useEffect(() => {
    loadTree();
    const onTree = () => loadTree();
    window.addEventListener("lecta:tree-changed", onTree);
    return () => window.removeEventListener("lecta:tree-changed", onTree);
  }, [loadTree]);
  usePoll(loadTree, 30000);

  const is = (prefix: string) => currentPath === prefix || currentPath.startsWith(prefix + "/");

  return (
    <nav className="sidebar-nav" aria-label="Navigazione" style={{ display: "flex", flexDirection: "column", flex: 1, minHeight: 0 }}>
      <div className="nav">
        <NavItem href="/admin" icon="folder" label="Materie" active={currentPath === "/admin" || is("/admin/courses")} />
      </div>

      <div className="nav-group-title">
        <span>{canCreate(role) ? "Le tue materie" : "Materie"}</span>
        {canCreate(role) && (
          <a href="/admin?new=1" title="Nuova materia" aria-label="Nuova materia">
            <Icon name="plus" />
          </a>
        )}
      </div>
      <div className="tree">
        {tree === null ? (
          <div className="stack tight" style={{ padding: "0 .75rem" }}>
            <div className="skeleton" style={{ height: 18, width: "80%" }} />
            <div className="skeleton" style={{ height: 18, width: "65%" }} />
          </div>
        ) : tree.length === 0 ? (
          <div className="small muted" style={{ padding: "0 .75rem" }}>
            Nessuna materia.{canCreate(role) && <> <a href="/admin?new=1">Creane una</a>.</>}
          </div>
        ) : (
          tree.map((c) => {
            const owner = otherOwner(c, userId);
            return (
              <div key={c.id} className="tree-course">
                <a href={`/admin/courses/${c.id}`} title={owner ? `${c.name}, di ${owner}` : c.name}>
                  <span className="name">{c.name}</span>
                  {owner && <span className="owner">di {owner}</span>}
                  <Dot tone={COURSE_TONE[c.status ?? "ok"] ?? "ok"} title={COURSE_LABEL[c.status ?? "ok"]} />
                </a>
              </div>
            );
          })
        )}
      </div>
    </nav>
  );
}
