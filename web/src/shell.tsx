import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Outlet, useLocation, useRouter } from "@tanstack/react-router";
import { Command } from "cmdk";
import { type ReactNode, useEffect, useRef, useState } from "react";
import * as api from "./api";
import { AllServices, Needs, OneService, Recent, WHAT } from "./glimpses";
import { Front } from "./pages/front";
import { IncidentsGlimpse } from "./pages/incidents";
import { SecurityGlimpse } from "./pages/security";
import { REPO, Tour } from "./pages/tour";
import { Glimpse, Go, Icon, type IconName, kindIcon, kindName, Trouble, useExplain } from "./ui";

type Entry = { id: string; icon: IconName; title: string; text: string; to: string; glimpse: ReactNode };
type Menus = Record<string, Entry[]>;

const OUTSIDE: Menus = {
  "What it does": [
    { id: "launch", icon: "up", title: "Launch", text: "A form becomes a running service", to: "/#what", glimpse: WHAT.launch },
    { id: "release", icon: "list", title: "Release", text: "Push to main, the rest is automatic", to: "/#what", glimpse: WHAT.release },
    { id: "undo", icon: "back", title: "Undo", text: "Bad versions go back by themselves", to: "/#what", glimpse: WHAT.undo },
    { id: "remove", icon: "bin", title: "Remove", text: "Nothing disappears by surprise", to: "/#what", glimpse: WHAT.remove },
  ],
};
const TEMPLATES: Entry[] = [
  { id: "api", icon: "api", title: "Python API", text: "Answers requests at its own address", to: "/create?template=python-api", glimpse: WHAT.api },
  { id: "worker", icon: "worker", title: "Background worker", text: "Takes jobs from a queue", to: "/create?template=python-worker", glimpse: WHAT.worker },
];

function useMenus(me: api.Me | undefined): Menus {
  const services = useQuery({ ...api.services, enabled: !!me }).data ?? [];
  const activity = useQuery({ ...api.activity, enabled: !!me }).data ?? [];
  if (!me) return {};
  const recent = (kind: string) => activity.filter((a) => a.action.startsWith(kind));
  return {
    ...(me.role !== "viewer" && { Create: TEMPLATES }),
    Services: [
      { id: "all", icon: "list", title: "All services", text: "Search, filter and open", to: "/services", glimpse: <AllServices services={services} max={me.max_services} /> },
      ...services.map((v): Entry => ({ id: `service-${v.name}`, icon: kindIcon(v), title: v.name, text: kindName(v), to: `/services/${v.name}`, glimpse: <OneService of={v} /> })),
      { id: "map", icon: "map", title: "Service map", text: "Which service needs which", to: "/map", glimpse: <Needs services={services} /> },
      { id: "previews", icon: "out", title: "Previews", text: "A temporary copy of each pull request", to: "/previews", glimpse: <><h2>Try a change before it is live</h2><p>Open a pull request, and a copy with test data starts at its own address.</p><p className="foot">It goes away by itself.</p></> },
      { id: "apps", icon: "search", title: "Other apps", text: "What else runs here, and if it can be protected", to: "/apps", glimpse: <><h2>Not only services from Launchpad</h2><p>The healer can look after any app that is ready for it.</p><p className="foot">The app itself is never changed.</p></> },
      { id: "security", icon: "shield", title: "Security", text: "What is proven, and what is missing", to: "/security", glimpse: <SecurityGlimpse services={services} /> },
    ],
    Activity: [
      { id: "incidents", icon: "warn", title: "Incidents", text: "What broke, and what the healer did", to: "/incidents", glimpse: <IncidentsGlimpse /> },
      { id: "launches", icon: "up", title: "Launches", text: "New services and how they went", to: "/activity?show=create", glimpse: <Recent title="Every service that was started" foot="With the person, the time and the result." entries={recent("create")} /> },
      { id: "releases", icon: "back", title: "Releases", text: "New versions, live or stopped", to: "/activity?show=release", glimpse: <Recent title="Every new version" foot="A push to main starts one. Nobody has to press a button." entries={recent("release")} /> },
      { id: "deletions", icon: "bin", title: "Deletions", text: "What was removed, and by whom", to: "/activity?show=delete", glimpse: <Recent title="Every service that was removed" foot="Also says what was left over, if anything." entries={recent("delete")} /> },
    ],
  };
}

function Panel({ menus, open, close, children }: { menus: Menus; open: string; close: () => void; children?: ReactNode }) {
  const names = open === "*" ? Object.keys(menus) : [open];
  const entries = names.flatMap((name) => menus[name] ?? []);
  const [on, entry] = useExplain(entries.length);
  const shown = entries[on];
  let i = 0;
  return (
    <div className="panel" data-explain>
      <div>{names.map((name) => (
        <div key={name}>
          {open === "*" && <div className="px-3.5 pt-3 pb-1 text-sm text-muted">{name}</div>}
          {menus[name]?.map((e) => (
            <Go key={e.id} to={e.to} className="item" onClick={close} {...entry(i++)}>
              <span className="item-icon"><Icon name={e.icon} /></span>
              <span><span className="block text-[17px] font-medium leading-snug">{e.title}</span><span className="text-sm text-muted">{e.text}</span></span>
            </Go>
          ))}
        </div>
      ))}</div>
      {shown && <Glimpse id={shown.id}>{shown.glimpse}</Glimpse>}
      {children}
    </div>
  );
}

export function toggleTheme() {
  const root = document.documentElement.dataset;
  root.theme = root.theme === "light" ? "dark" : "light";
  try { localStorage.theme = root.theme; } catch { /* it lasts until the page is closed */ }
}
const signIn = (next: string) => `/api/auth/login?next=${encodeURIComponent(next)}`;

function Header({ me, stranger, menus, search }: { me?: api.Me; stranger: boolean; menus: Menus; search: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const byHover = useRef(false), closing = useRef(0), bar = useRef<HTMLElement>(null);
  const { href } = useLocation(), client = useQueryClient();
  const signOut = useMutation({ mutationFn: () => api.call("/auth/logout", "POST"), onSettled: () => client.resetQueries() });
  const close = () => setOpen(null), real = !api.DEMO && !me?.notice;   // nobody signed in to the demo or to `make try`
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => bar.current?.contains(e.target as Node) || close();
    const escape = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      bar.current?.querySelector<HTMLElement>("[aria-expanded=true]")?.focus();
      close();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);
  const button = (name: string) => ({
    "aria-expanded": open === name, "aria-controls": "menu",
    onClick: () => { setOpen(open === name && !byHover.current ? null : name); byHover.current = false; },
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key !== "ArrowDown") return;
      e.preventDefault();
      byHover.current = false;
      setOpen(name);
      requestAnimationFrame(() => bar.current?.querySelector<HTMLElement>("#menu .item")?.focus());
    },
  });
  return (<>
    {api.DEMO && <p role="note" className="bg-accent px-4 py-2 text-center text-sm font-medium text-on-accent">Demo: real data, recorded on 24 December 2026. Nothing here is live. <a className="font-semibold whitespace-nowrap underline underline-offset-4" href={REPO}>View on GitHub</a></p>}
    {me?.notice && <p role="note" className="bg-accent px-4 py-2 text-center text-sm font-medium text-on-accent">{me.notice}</p>}
    <header ref={bar} className="sticky top-0 z-10 border-b border-line bg-bg" onPointerEnter={() => clearTimeout(closing.current)}
      onPointerLeave={(e) => { if (e.pointerType === "mouse") closing.current = window.setTimeout(close, 180); }}>
      <div className="wrap flex h-16 items-center gap-3 md:h-18 md:gap-8">
        <Go to={me && !api.DEMO ? "/services" : "/"} className="flex items-center gap-2.5 text-[19px] font-semibold tracking-tight">
          <svg className="size-7" viewBox="0 0 28 28" aria-hidden><path d="M3 24C15 24 23 17 24 4" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /><circle cx="24" cy="5" r="4" fill="#F7DC4F" stroke="#212A31" /></svg>
          Launchpad
        </Go>
        <nav aria-label="Main" className="flex gap-1 max-[860px]:hidden">
          {Object.keys(menus).map((name) => (
            <button key={name} className="menu-button" {...button(name)}
              onPointerEnter={(e) => { if (e.pointerType === "mouse" && open !== name) { byHover.current = true; setOpen(name); } }}>
              {name}<Icon name="down" />
            </button>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2 md:gap-3">
          {me && <button className="btn text-sm text-muted max-[860px]:hidden" onClick={search}><Icon name="search" />Search <kbd className="mono">Ctrl K</kbd></button>}
          <button className="grid size-11 place-items-center rounded-full hover:bg-soft" onClick={toggleTheme} aria-label="Switch between dark and light"><Icon name="theme" /></button>
          {me ? <>
            <div className="text-sm leading-tight max-[860px]:hidden">{me.login}<br /><span className="text-muted capitalize">{me.role}</span></div>
            {real && <button className="btn text-sm max-[480px]:hidden" onClick={() => signOut.mutate()}>Sign out</button>}
          </> : stranger && <a className="btn btn-main max-[860px]:hidden" href={signIn(href)}>Sign in with GitHub</a>}
          <button className="btn min-[861px]:hidden" {...button("*")}>Menu</button>
        </div>
      </div>
      <div id="menu" hidden={!open} className="absolute inset-x-0 top-full mx-auto max-w-[1180px] px-3 pt-2 md:px-8">
        {open && <Panel key={open} menus={menus} open={open} close={close}>
          {open === "*" && (me ? <div className="flex items-center justify-between gap-3 border-t border-line p-3.5 text-sm"><span>{me.login} <span className="text-muted capitalize">{me.role}</span></span>{real && <button className="btn" onClick={() => { close(); signOut.mutate(); }}>Sign out</button>}</div>
            : stranger && <a className="btn btn-main" href={signIn(href)}>Sign in with GitHub</a>)}
        </Panel>}
      </div>
    </header></>
  );
}

function Palette({ open, setOpen, menus }: { open: boolean; setOpen: (open: boolean) => void; menus: Menus }) {
  const { history } = useRouter();
  const run = (act: () => void) => () => { setOpen(false); act(); };
  return (
    <Command.Dialog open={open} onOpenChange={setOpen} label="Search">
      <Command.Input placeholder="Go to a service or an action" />
      <Command.List>
        <Command.Empty>Nothing found. Try a service's name.</Command.Empty>
        {Object.entries(menus).map(([name, entries]) => (
          <Command.Group key={name} heading={name}>
            {entries.map((e) => <Command.Item key={e.id} value={`${name} ${e.title}`} onSelect={run(() => history.push(e.to))}><Icon name={e.icon} />{e.title}<span className="ml-auto text-sm text-muted">{e.text}</span></Command.Item>)}
          </Command.Group>
        ))}
        <Command.Group heading="Look"><Command.Item onSelect={run(toggleTheme)}><Icon name="theme" />Switch between dark and light</Command.Item></Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}

export function Shell() {
  const me = useQuery(api.me), menus = useMenus(me.data), { pathname, href } = useLocation();
  const [palette, setPalette] = useState(false), main = useRef<HTMLElement>(null), first = useRef(true);
  const signedOut = me.error instanceof api.ApiError && me.error.status === 401;
  useEffect(() => {
    const keys = (e: globalThis.KeyboardEvent) => { if (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); setPalette((on) => !on); } };
    document.addEventListener("keydown", keys);
    return () => document.removeEventListener("keydown", keys);
  }, []);
  useEffect(() => { // a screen reader should notice the new page
    if (first.current) first.current = false; else main.current?.focus({ preventScroll: true });
  }, [pathname]);
  return (
    <>
      <a href="#main" className="btn btn-main absolute top-3 left-3 z-20 not-focus:sr-only">Skip to the content</a>
      <Header me={signedOut ? undefined : me.data} stranger={signedOut} menus={signedOut ? OUTSIDE : menus} search={() => setPalette(true)} />
      <main id="main" ref={main} tabIndex={-1} className="wrap pt-9 pb-24 md:pt-14">
        {signedOut ? <Front actions={<a className="btn btn-main" href={signIn(href)}>Sign in with GitHub</a>} /> : me.data ? <Outlet /> : <Trouble query={me} />}
      </main>
      {api.DEMO && <Tour />}
      {me.data && !signedOut && <Palette open={palette} setOpen={setPalette} menus={menus} />}
    </>
  );
}
