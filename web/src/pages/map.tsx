import { useQuery } from "@tanstack/react-query";
import { type Edge, Handle, MarkerType, type Node, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/base.css";
import * as api from "../api";
import { Go, HealthBadge, Icon, kindIcon, Status, stores, Title, Trouble } from "../ui";

type Box = Node<{ service?: api.Service; name: string; bad?: string; tall?: boolean }>;
const down = (v: api.Service, store: string) => v.alerts?.some((a) => a.store === store.toLowerCase());
const storesOf = (v: api.Service) => stores(v).split(" and ").filter(Boolean);

function Item({ data: { service, name, bad, tall } }: { data: Box["data"] }) {
  return (
    <div className={`node ${service ? "" : "border-dashed"}`}><Handle type="target" position={tall ? Position.Top : Position.Left} /><Handle type="source" position={tall ? Position.Bottom : Position.Right} />
      <span className="flex items-center gap-2.5 font-medium"><Icon name={service ? kindIcon(service) : "list"} />{service ? <Go to={`/services/${name}`} className="hover:underline">{name}</Go> : name}</span>
      {service ? <HealthBadge of={service} /> : bad && <Status tone="bad">{bad}</Status>}</div>
  );
}
const TYPES = { item: Item };

/** Callers left, what they need right (on a phone: top and bottom). A service comes after everything that calls it; circles are cut where they close. */
export function draw(services: api.Service[], tall = false): { nodes: Box[]; edges: Edge[] } {
  const known = new Map(services.map((v) => [v.name, v])), column = new Map<string, number>(), boxes = new Map<string, Box["data"]>(), edges: Edge[] = [];
  const place = (id: string, at: number, above: string[]) => {
    if (above.includes(id)) return;
    column.set(id, Math.max(at, column.get(id) ?? 0));
    for (const next of edges.filter((e) => e.source === id)) place(next.target, at + 1, [...above, id]);
  };
  const link = (source: string, target: string) => edges.push({ id: `${source} ${target}`, source, target, markerEnd: { type: MarkerType.ArrowClosed, color: "var(--muted)" } });
  for (const v of services) {
    boxes.set(v.name, { service: v, name: v.name });
    for (const name of v.depends_on) { link(v.name, name); if (!known.has(name)) boxes.set(name, { name, bad: "Doesn't exist" }); }
    for (const store of storesOf(v)) { link(v.name, `${v.name}/${store}`); boxes.set(`${v.name}/${store}`, { name: store, bad: down(v, store) ? "Not ready" : undefined }); }
  }
  for (const v of services) if (!edges.some((e) => e.target === v.name)) place(v.name, 0, []);
  for (const v of services) if (!column.has(v.name)) place(v.name, 0, []);
  const rows: number[] = [];
  return { edges, nodes: [...boxes].map(([id, data]) => { const x = column.get(id)!, y = (rows[x] = (rows[x] ?? -1) + 1); return { id, type: "item", data: { ...data, tall }, position: tall ? { x: y * 240, y: x * 120 } : { x: x * 300, y: y * 120 } }; }) };
}

export function MapPage() {
  const query = useQuery(api.services), all = query.data, tall = matchMedia("(max-width: 860px)").matches;
  return (
    <>
      <Title text="An arrow means: needs. Each service says in its settings which others it needs.">Service map</Title>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading the map"><span className="skeleton h-100" /></div>}
      {all?.length === 0 && <p className="text-muted">No services yet. The first one shows up here.</p>}
      {all && all.length > 0 && <>
        <div className="map h-105 overflow-hidden max-[860px]:h-130 rounded-xl border border-line" role="region" aria-label="Map">
          <ReactFlow {...draw(all, tall)} key={all.map((v) => [v.name, v.depends_on]).join()} nodeTypes={TYPES} fitView fitViewOptions={{ padding: "24px", maxZoom: 1 }} minZoom={0.3} nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false} zoomOnScroll={false} preventScrolling={false} />
        </div>
        <h2 className="mt-9 mb-2">In words</h2>
        <ul>{all.map((v) => { const needs = [...v.depends_on, ...storesOf(v).map((s) => `its own ${s}`)]; return (
          <li key={v.name} className="event"><Go to={`/services/${v.name}`} className="font-medium underline underline-offset-4">{v.name}</Go><span>{needs.length ? `Needs ${needs.join(", ")}` : "Needs nothing else"}</span><HealthBadge of={v} /></li>); })}</ul></>}
    </>
  );
}
