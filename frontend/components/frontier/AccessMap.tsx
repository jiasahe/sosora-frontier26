"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import type { GeoJSONSource, Map as MlMap, Marker, StyleSpecification } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { STREET_STYLE } from "@/components/map/mapStyle";
import { api, fetchRoads } from "@/lib/api";
import { ACCESS, type Access, type ExerciseState, type Preview, type Road } from "@/lib/exercise";

type Line = { type: "Feature"; properties: Record<string, unknown>; geometry: { type: "LineString"; coordinates: number[][] } };
const line = (coordinates: number[][], properties = {}): Line => ({ type: "Feature", properties, geometry: { type: "LineString", coordinates } });
const collection = (features: Line[]) => ({ type: "FeatureCollection" as const, features });
const LOCAL: StyleSpecification = { version: 8, sources: {}, layers: [{ id: "background", type: "background", paint: { "background-color": "#0c1216" } }] };
const COLOR = { bg: "#0c1216", water: "#12303f", land: "#0e161b", minor: "#1b2830", major: "#30434e", label: "#8ea2ac" };

/** Quiet the public basemap so the exercise is the loudest thing on screen. Falls back to local roads only. */
async function basemap(): Promise<StyleSpecification> {
  try {
    const response = await fetch(STREET_STYLE, { signal: AbortSignal.timeout(5000) });
    if (!response.ok) return LOCAL;
    const style = (await response.json()) as StyleSpecification;
    style.layers = style.layers.filter((l) => !/poi|building|shield|airport|one_way|aeroway|hatching|casing|pattern|boundary|transit|rail/.test(l.id) && l.type !== "fill-extrusion" && l.type !== "raster");
    for (const layer of style.layers) {
      const wet = /water|river|ocean/.test(layer.id);
      if (layer.type === "background") layer.paint = { "background-color": COLOR.bg };
      if (layer.type === "fill") layer.paint = { "fill-color": wet ? COLOR.water : COLOR.land, "fill-opacity": wet ? 1 : 0.5 };
      if (layer.type === "line") layer.paint = { ...layer.paint, "line-color": wet ? COLOR.water : /motorway|trunk|primary|secondary|tertiary/.test(layer.id) ? COLOR.major : COLOR.minor };
      if (layer.type === "symbol") layer.paint = { "text-color": COLOR.label, "text-halo-color": COLOR.bg, "text-halo-width": 1.4, "icon-opacity": 0 };
    }
    return style;
  } catch {
    return LOCAL;
  }
}

export function AccessMap({ state, statuses, selected, preview, focus, onRoad, onHousehold }: {
  state: ExerciseState; statuses: Record<string, Access>; selected: Road | null; preview: Preview; focus: string | null;
  onRoad: (id: string) => void; onHousehold: (id: string | null) => void;
}) {
  const node = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const lib = useRef<typeof import("maplibre-gl") | null>(null);
  const markers = useRef(new Map<string, Marker>());
  const handlers = useRef({ onRoad, onHousehold });
  handlers.current = { onRoad, onHousehold };
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [offlineMap, setOfflineMap] = useState(false);

  const bounds = useMemo(() => {
    const points = [...state.households, ...state.roads.filter((r) => r.rank !== undefined || r.status !== "unresolved")];
    return [[Math.min(...points.map((p) => p.lon)) - 0.004, Math.min(...points.map((p) => p.lat)) - 0.004],
      [Math.max(...points.map((p) => p.lon)) + 0.004, Math.max(...points.map((p) => p.lat)) + 0.004]] as [[number, number], [number, number]];
  }, [state.households, state.roads]);
  const first = useRef(bounds);
  const touched = useRef(false);                              // the viewer moved the map; stop reframing it for them
  const frame = useRef<(duration: number) => void>(() => {});

  useEffect(() => {
    let stop = false, instance: MlMap | null = null;
    const held = markers.current;
    (async () => {
      const [ml, style] = await Promise.all([import("maplibre-gl"), basemap()]);
      if (stop || !node.current) return;
      lib.current = ml;
      if (style === LOCAL) setOfflineMap(true);
      try {
        instance = new ml.Map({ container: node.current, style, bounds: first.current, fitBoundsOptions: { padding: fit(node.current) }, attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false });
      } catch {
        setProblem("This browser could not start the map. Every status is also in the lists.");
        return;
      }
      map.current = instance;
      instance.on("movestart", (event) => { if (event.originalEvent) touched.current = true; });
      instance.addControl(new ml.NavigationControl({ showCompass: false }), "bottom-right");
      // "style.load", not "load": statuses must not wait for outside street tiles.
      instance.once("style.load", () => {
        if (stop || !instance) return;
        for (const id of ["network", "routes", "crossings"]) instance.addSource(id, { type: "geojson", data: collection([]) });
        instance.addLayer({ id: "network", type: "line", source: "network", layout: { "line-cap": "round" }, paint: { "line-color": "#3a505c", "line-width": ["interpolate", ["linear"], ["zoom"], 11, 0.8, 15, 2.5], "line-opacity": style === LOCAL ? 1 : 0.5 } });
        instance.addLayer({ id: "routes", type: "line", source: "routes", layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#cfe9e6", "line-width": 2.5, "line-opacity": 0.75 } });
        instance.addLayer({ id: "crossings", type: "line", source: "crossings", layout: { "line-cap": "round" }, paint: { "line-color": ["get", "color"], "line-width": 7 } });
        setReady(true);
        fetchRoads().then((roads) => { if (!stop) (instance?.getSource("network") as GeoJSONSource | undefined)?.setData(roads as never); }).catch(() => {});
        const box = instance.getContainer();
        box.dataset.ready = "true";
      });
    })();
    const resize = new ResizeObserver(() => { map.current?.resize(); if (!touched.current) frame.current(0); });
    if (node.current) resize.observe(node.current);
    return () => { stop = true; resize.disconnect(); held.clear(); instance?.remove(); map.current = null; };
  }, []);

  // Markers are real buttons, so the map works with a keyboard and a screen reader.
  useEffect(() => {
    if (!ready || !map.current || !lib.current) return;
    const wanted = new Set<string>();
    const place = (key: string, lon: number, lat: number, className: string, label: string, text: string, click: () => void) => {
      wanted.add(key);
      let marker = markers.current.get(key);
      if (!marker) {
        const element = document.createElement("button");
        element.type = "button";
        marker = new lib.current!.Marker({ element }).setLngLat([lon, lat]).addTo(map.current!);
        markers.current.set(key, marker);
      }
      const element = marker.getElement();
      const base = [...element.classList].filter((c) => c.startsWith("maplibregl")).join(" ");
      element.className = `${base} ${className}`;
      element.setAttribute("aria-label", label);
      element.title = label;
      element.textContent = text;
      element.onclick = (event) => { event.stopPropagation(); click(); };
    };
    place("base", state.base.lon, state.base.lat, "mk mk-base", "Exercise base", "Base", () => handlers.current.onHousehold(null));
    const pivotal = new Set(selected?.pivotal ?? []);
    for (const h of state.households) {
      const s = statuses[h.id];
      place(h.id, h.lon, h.lat, `mk mk-home is-${s} ${selected && !pivotal.has(h.id) ? "is-dim" : ""} ${focus === h.id ? "is-focus" : ""} ${h.native ? "is-native" : ""}`,
        `${h.native ? "iPhone request, " : ""}${h.place}, ${h.people} people: ${ACCESS[s].label}`, s === "cut_off" ? "×" : s === "uncertain" ? "?" : "", () => handlers.current.onHousehold(h.id));
    }
    for (const r of state.roads) {
      const open = r.status === "unresolved";
      place(`road-${r.id}`, r.lon, r.lat, `mk mk-road is-${r.status} ${open && !(r.value! > 0.005) ? "is-zero" : ""} ${selected?.id === r.id ? "is-selected" : ""}`,
        `${r.name}: ${open ? `unresolved, rank ${r.rank}` : `confirmed ${r.status}`}`, open ? String(r.rank) : r.status === "blocked" ? "×" : "✓", () => handlers.current.onRoad(r.id));
    }
    for (const [key, marker] of markers.current) if (!wanted.has(key)) { marker.remove(); markers.current.delete(key); }
    (map.current.getSource("crossings") as GeoJSONSource).setData(collection(state.roads.flatMap((r) => r.lines.map((l) => line(l, {
      color: r.status === "blocked" || (selected?.id === r.id && preview === "blocked") ? "#ff6d78" : r.status === "open" || (selected?.id === r.id && preview === "open") ? "#3ee0cf" : "#f2b33d" })))) as never);
  }, [ready, state, statuses, selected, preview, focus]);

  // Real graph routes from the original routing engine, never straight lines.
  const selectedId = selected?.status === "unresolved" ? selected.id : null;
  useEffect(() => {
    if (!ready) return;
    let stop = false;
    const show = (lines: number[][][]) => { if (!stop) (map.current?.getSource("routes") as GeoJSONSource | undefined)?.setData(collection(lines.filter((l) => l.length > 1).map((l) => line(l))) as never); };
    if (focus) api<{ geometry: number[][] }>(`/api/exercise/${state.id}/route/${focus}`).then((r) => show([r.geometry])).catch(() => show([]));
    else if (selectedId) api<{ routes: { geometry: number[][] }[] }>(`/api/exercise/${state.id}/roads/${selectedId}/routes?state=${preview}`).then((r) => show(r.routes.map((x) => x.geometry))).catch(() => show([]));
    else show([]);
    return () => { stop = true; };
  }, [ready, focus, selectedId, preview, state.id, state.revision]);

  frame.current = (duration) => {
    if (!map.current) return;
    const ids = new Set(selected?.pivotal ?? []);
    const near = selected ? [selected, ...state.households.filter((h) => ids.has(h.id))] : null;
    const box = near ? [[Math.min(...near.map((p) => p.lon)), Math.min(...near.map((p) => p.lat))], [Math.max(...near.map((p) => p.lon)), Math.max(...near.map((p) => p.lat))]] as [[number, number], [number, number]] : bounds;
    map.current.fitBounds(box, { padding: fit(map.current.getContainer(), near ? 40 : 0), maxZoom: 14.2, duration });
  };
  const camera = selected ? `${selected.id}` : "all";
  const moved = useRef("all");
  useEffect(() => {
    if (!ready || !map.current || moved.current === camera) return;
    moved.current = camera;
    touched.current = false;
    frame.current(window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 900);
  }, [ready, camera]);

  return (
    <div className="fx-map">
      <div ref={node} className="fx-map-canvas" />
      {problem ? <p className="fx-map-note">{problem}</p> : offlineMap ? <p className="fx-map-note">Basemap offline. Showing the local road network.</p> : null}
    </div>
  );
}
/** Leave room for the access bar across the top of the map. */
const fit = (box: HTMLElement, extra = 0) => { const small = box.clientWidth < 600; return { top: (small ? 110 : 130) + extra, bottom: 40 + extra, left: 30 + extra, right: 30 + extra }; };
