/**
 * Interactive Leaflet map displaying Egypt's governorate polygons, numbered
 * tour stop markers, primary/secondary closed-loop routes, and basemap styles
 * with automatic offline fallback to pure ADM1 vector boundaries.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import {
  Map as MapIcon,
  MapPin as MapPinIcon,
  Maximize2,
  Tag,
  WifiOff,
} from "lucide-react";
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import type { GeoJSONFeatureCollection, Governorate, ThemeMode } from "../types/tour";

export type MapStyleMode = "atlas" | "satellite" | "street" | "dark" | "vector";

export interface EgyptMapProps {
  cities: Governorate[];
  selectedIds: string[];
  homeId: string;
  primaryRoute?: string[];
  secondaryRoute?: string[];
  primaryLabel?: string;
  secondaryLabel?: string;
  primaryColor?: string;
  secondaryColor?: string;
  geoJson?: GeoJSONFeatureCollection | null;
  theme?: ThemeMode;
  forceVectorOnly?: boolean;
  onCityClick?: (city: Governorate) => void;
  className?: string;
}

const EGYPT_CENTER: [number, number] = [26.8206, 30.8025];
const EGYPT_ZOOM = 6;
const EMPTY_ROUTE: string[] = [];

const ATLAS_TOPO_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_IMAGERY_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_LABELS_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";
const STREET_OSM_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const DARK_BASE_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}";
const DARK_REF_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}";

const MAP_STYLE_OPTIONS: ReadonlyArray<{ id: MapStyleMode; label: string }> = [
  { id: "atlas", label: "Clear Atlas" },
  { id: "satellite", label: "Satellite" },
  { id: "street", label: "Street" },
  { id: "dark", label: "Dark" },
  { id: "vector", label: "Vector" },
];

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Build an HTML DivIcon pin showing visit sequence number and optional city label. */
function createStopDivIcon(
  labelNumber: string,
  cityName: string,
  isHome: boolean,
  showLabel: boolean,
): L.DivIcon {
  const pinClass = isHome ? "egypt-stop-pin is-home" : "egypt-stop-pin";
  const labelClass = isHome ? "egypt-city-label is-home" : "egypt-city-label";
  const labelHtml = showLabel
    ? `<span class="${labelClass}">${escapeHtml(cityName)}</span>`
    : "";

  return L.divIcon({
    className: "egypt-div-icon",
    iconSize: [0, 0],
    iconAnchor: [0, 0],
    html: `<div class="egypt-stop-marker"><span class="${pinClass}">${escapeHtml(labelNumber)}</span>${labelHtml}</div>`,
  });
}

/** Convert ordered tour IDs into [lat, lon] coordinate pairs for Leaflet polylines. */
function toCoords(
  ids: string[],
  cityById: Map<string, Governorate>,
): [number, number][] {
  const result: [number, number][] = [];
  for (const id of ids) {
    const city = cityById.get(id);
    if (city) {
      result.push([city.latitude, city.longitude]);
    }
  }
  return result;
}

/** Refit the map viewport when the active dataset changes or the Fit Egypt button is clicked. */
function FitBoundsController({
  points,
  datasetKey,
  fitTrigger,
}: {
  points: [number, number][];
  datasetKey: string;
  fitTrigger: number;
}) {
  const map = useMap();
  const lastFittedRef = useRef<{ datasetKey: string; fitTrigger: number } | null>(null);

  useEffect(() => {
    if (points.length < 2) return;
    const prev = lastFittedRef.current;
    if (
      prev &&
      prev.datasetKey === datasetKey &&
      prev.fitTrigger === fitTrigger
    ) {
      return;
    }
    lastFittedRef.current = { datasetKey, fitTrigger };

    try {
      const size = map.getSize();
      if (size.x === 0 || size.y === 0) return;
      const bounds = L.latLngBounds(points);
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [36, 36], maxZoom: 8 });
      }
    } catch {
      // Ignore fitBounds errors in headless/zero-area test containers
    }
  }, [map, points, datasetKey, fitTrigger]);

  return null;
}

export function EgyptMap({
  cities,
  selectedIds,
  homeId,
  primaryRoute = EMPTY_ROUTE,
  secondaryRoute = EMPTY_ROUTE,
  primaryLabel = "Primary Route",
  secondaryLabel,
  primaryColor = "var(--accent-gold)",
  secondaryColor = "var(--accent-teal)",
  geoJson,
  theme = "dark",
  forceVectorOnly = false,
  onCityClick,
  className = "",
}: EgyptMapProps) {
  const [mapStyle, setMapStyle] = useState<MapStyleMode>("atlas");
  const [showLabels, setShowLabels] = useState<boolean>(true);
  const [tileError, setTileError] = useState(false);
  const [fitTrigger, setFitTrigger] = useState(0);
  const geoJsonLayerRef = useRef<L.GeoJSON | null>(null);

  useEffect(() => {
    setTileError(false);
  }, [theme, mapStyle]);

  // Fall back to pure GeoJSON vector mode if tile loading fails offline or when forced.
  const effectiveStyle: MapStyleMode =
    forceVectorOnly || tileError ? "vector" : mapStyle;
  const isVectorOnly = effectiveStyle === "vector";
  const isBrightBasemap = effectiveStyle === "atlas" || effectiveStyle === "street";

  const cityById = useMemo(() => {
    const map = new Map<string, Governorate>();
    for (const city of cities) {
      map.set(city.id, city);
    }
    return map;
  }, [cities]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  // Index each city's 1-based stop order while skipping the repeated closing home entry.
  const primaryStopIndex = useMemo(() => {
    const map = new Map<string, number>();
    primaryRoute.forEach((id, idx) => {
      if (idx < primaryRoute.length - 1 && !map.has(id)) {
        map.set(id, idx + 1);
      }
    });
    return map;
  }, [primaryRoute]);

  const primaryPositions = useMemo(
    () => toCoords(primaryRoute, cityById),
    [primaryRoute, cityById],
  );
  const secondaryPositions = useMemo(
    () => toCoords(secondaryRoute, cityById),
    [secondaryRoute, cityById],
  );

  const allCityPoints = useMemo<[number, number][]>(
    () => cities.map((c) => [c.latitude, c.longitude]),
    [cities],
  );

  const datasetKey = useMemo(
    () => `${cities.length}:${cities[0]?.id ?? ""}`,
    [cities],
  );

  const geoJsonKey = useMemo(() => {
    if (!geoJson) return "empty";
    const firstId =
      geoJson.features[0]?.properties?.shapeID ??
      geoJson.features[0]?.properties?.shapeName ??
      "";
    return `${geoJson.features.length}:${String(firstId)}`;
  }, [geoJson]);

  const polygonStyle = useMemo(
    () =>
      isVectorOnly
        ? {
            color: theme === "dark" ? "#38BDF8" : "#8C7A5B",
            weight: 1.4,
            opacity: 0.85,
            fillColor: theme === "dark" ? "#132038" : "#F3EDE0",
            fillOpacity: 0.92,
          }
        : {
            color: isBrightBasemap ? "#0F766E" : "#38BDF8",
            weight: 1.25,
            opacity: 0.55,
            fillColor: "transparent",
            fillOpacity: 0,
          },
    [theme, isVectorOnly, isBrightBasemap],
  );

  useEffect(() => {
    geoJsonLayerRef.current?.setStyle(polygonStyle);
  }, [polygonStyle]);

  const tileEventHandlers = useMemo(
    () => ({
      tileerror: () => setTileError(true),
    }),
    [],
  );

  const resolvedGold = theme === "dark" ? "#F59E0B" : "#D97706";
  const resolvedTeal = theme === "dark" ? "#2DD4BF" : "#0F766E";
  const resolvedMuted = theme === "dark" ? "#8B9CB5" : "#4E5D73";
  const resolvedPrimaryColor =
    primaryColor === "var(--accent-gold)" ? resolvedGold : primaryColor;
  const resolvedSecondaryColor =
    secondaryColor === "var(--accent-teal)" ? resolvedTeal : secondaryColor;

  return (
    <div
      data-map-style={effectiveStyle}
      className={`relative h-full min-h-[420px] w-full overflow-hidden rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] ${className}`}
    >
      <div className="pointer-events-auto absolute top-3 right-3 z-[400] flex max-w-[calc(100%-4rem)] flex-wrap items-center justify-end gap-2">
        {isVectorOnly ? (
          <span className="inline-flex items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-2.5 py-1 text-[11px] font-medium text-[var(--accent-gold-text)] shadow-[var(--shadow-floating)]">
            <WifiOff aria-hidden="true" className="h-3.5 w-3.5" />
            <span>ADM1 Vector Mode Active</span>
          </span>
        ) : null}

        <div
          role="group"
          aria-label="Map style"
          className="inline-flex flex-wrap items-center gap-0.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 p-0.5 shadow-[var(--shadow-floating)] backdrop-blur-sm"
        >
          <MapIcon aria-hidden="true" className="mx-1.5 h-3.5 w-3.5 text-[var(--accent-gold)]" />
          {MAP_STYLE_OPTIONS.map((opt) => {
            const active = effectiveStyle === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setTileError(false);
                  setMapStyle(opt.id);
                }}
                className={`cursor-pointer rounded-[4px] px-2 py-1 text-[11px] font-semibold transition-colors ${
                  active
                    ? "bg-[var(--accent-gold)] text-[#070B14]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          aria-pressed={showLabels}
          aria-label="Labels"
          onClick={() => setShowLabels((prev) => !prev)}
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] border px-2.5 py-1 text-[11px] font-semibold shadow-[var(--shadow-floating)] transition-colors ${
            showLabels
              ? "border-[var(--accent-teal)]/50 bg-[var(--bg-surface)]/95 text-[var(--text-primary)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          }`}
        >
          <Tag aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent-teal)]" />
          <span>Labels</span>
        </button>

        <button
          type="button"
          onClick={() => setFitTrigger((n) => n + 1)}
          aria-label="Fit Egypt"
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-2.5 py-1 text-[11px] font-semibold text-[var(--text-primary)] shadow-[var(--shadow-floating)] transition-colors hover:bg-[var(--bg-hover)]"
        >
          <Maximize2 aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent-gold)]" />
          <span>Fit Egypt</span>
        </button>
      </div>

      <MapContainer
        center={EGYPT_CENTER}
        zoom={EGYPT_ZOOM}
        className="h-full w-full"
        zoomControl={true}
      >
        <FitBoundsController
          points={allCityPoints}
          datasetKey={datasetKey}
          fitTrigger={fitTrigger}
        />

        {effectiveStyle === "atlas" ? (
          <TileLayer
            key="atlas-topo"
            url={ATLAS_TOPO_URL}
            maxNativeZoom={18}
            detectRetina={true}
            attribution="Tiles &copy; Esri"
            eventHandlers={tileEventHandlers}
          />
        ) : null}

        {effectiveStyle === "satellite" ? (
          <>
            <TileLayer
              key="sat-imagery"
              url={SATELLITE_IMAGERY_URL}
              maxNativeZoom={18}
              detectRetina={true}
              attribution="Imagery &copy; Esri"
              eventHandlers={tileEventHandlers}
            />
            <TileLayer
              key="sat-labels"
              url={SATELLITE_LABELS_URL}
              maxNativeZoom={18}
              detectRetina={true}
              attribution="&copy; Esri"
            />
          </>
        ) : null}

        {effectiveStyle === "street" ? (
          <TileLayer
            key="street-osm"
            url={STREET_OSM_URL}
            maxNativeZoom={19}
            detectRetina={true}
            attribution="&copy; OpenStreetMap contributors"
            eventHandlers={tileEventHandlers}
          />
        ) : null}

        {effectiveStyle === "dark" ? (
          <>
            <TileLayer
              key="dark-base"
              url={DARK_BASE_URL}
              maxNativeZoom={16}
              className="egypt-dark-base-tiles"
              attribution="&copy; Esri"
              eventHandlers={tileEventHandlers}
            />
            <TileLayer
              key="dark-ref"
              url={DARK_REF_URL}
              maxNativeZoom={16}
              className="egypt-dark-ref-tiles"
              attribution="&copy; Esri"
            />
          </>
        ) : null}

        {geoJson ? (
          <GeoJSON
            key={geoJsonKey}
            ref={geoJsonLayerRef}
            interactive={false}
            data={geoJson as unknown as GeoJSON.GeoJsonObject}
            style={polygonStyle}
          />
        ) : null}

        {secondaryPositions.length >= 2 ? (
          <>
            <Polyline
              positions={secondaryPositions}
              pathOptions={{
                color: "#070B14",
                weight: 5,
                opacity: 0.6,
                dashArray: "7 6",
                lineCap: "round",
                lineJoin: "round",
              }}
            />
            <Polyline
              positions={secondaryPositions}
              pathOptions={{
                color: resolvedSecondaryColor,
                weight: 2.5,
                opacity: 0.92,
                dashArray: "7 6",
                lineCap: "round",
                lineJoin: "round",
              }}
            />
          </>
        ) : null}

        {primaryPositions.length >= 2 ? (
          <>
            <Polyline
              positions={primaryPositions}
              pathOptions={{
                color: "#070B14",
                weight: 7,
                opacity: 0.85,
                lineCap: "round",
                lineJoin: "round",
              }}
            />
            <Polyline
              positions={primaryPositions}
              pathOptions={{
                color: resolvedPrimaryColor,
                weight: 3.8,
                opacity: 1,
                lineCap: "round",
                lineJoin: "round",
              }}
            />
          </>
        ) : null}

        {cities.map((city) => {
          const isHome = city.id === homeId;
          const isSelected = selectedSet.has(city.id);
          const stopNum = primaryStopIndex.get(city.id);

          const tooltipContent = (
            <Tooltip className="egypt-city-tooltip" direction="top" offset={[0, -10]}>
              <div className="flex flex-col gap-0.5">
                <span className="font-semibold text-[var(--text-primary)]">
                  {stopNum ? `#${stopNum} · ` : ""}
                  {city.governorate}
                  {city.capital !== city.governorate ? ` (${city.capital})` : ""}
                </span>
                <span className="font-mono-num text-[10px] text-[var(--text-secondary)]">
                  {isHome ? "Start Hub · " : ""}
                  {city.latitude.toFixed(3)}, {city.longitude.toFixed(3)}
                </span>
              </div>
            </Tooltip>
          );

          if (stopNum !== undefined || isHome) {
            const labelNum = String(stopNum ?? 1);
            return (
              <Marker
                key={city.id}
                position={[city.latitude, city.longitude]}
                icon={createStopDivIcon(labelNum, city.governorate, isHome, showLabels)}
                zIndexOffset={isHome ? 600 : 300}
                eventHandlers={{
                  click: () => onCityClick?.(city),
                }}
              >
                {tooltipContent}
              </Marker>
            );
          }

          return (
            <CircleMarker
              key={city.id}
              center={[city.latitude, city.longitude]}
              radius={isSelected ? 5.5 : 3.5}
              pathOptions={{
                color: isSelected ? resolvedTeal : resolvedMuted,
                weight: 2,
                fillColor: isSelected ? "#F8FAFC" : resolvedMuted,
                fillOpacity: isSelected ? 0.95 : 0.45,
              }}
              eventHandlers={{
                click: () => onCityClick?.(city),
              }}
            >
              {tooltipContent}
            </CircleMarker>
          );
        })}
      </MapContainer>

      <div className="pointer-events-auto absolute bottom-3 left-3 z-[400] flex flex-wrap items-center gap-3 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-3 py-1.5 text-[11px] shadow-[var(--shadow-floating)] backdrop-blur-sm">
        <div className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="h-2.5 w-2.5 rounded-full border-2 border-[var(--accent-gold)] bg-[#070B14]"
          />
          <span className="font-medium text-[var(--text-primary)]">Start Hub</span>
        </div>

        <div className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="h-0.5 w-4 rounded"
            style={{ backgroundColor: resolvedPrimaryColor }}
          />
          <span className="font-medium text-[var(--text-secondary)]">{primaryLabel}</span>
        </div>

        {secondaryLabel && secondaryPositions.length >= 2 ? (
          <div className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="h-0.5 w-4 border-b-2 border-dashed"
              style={{ borderColor: resolvedSecondaryColor }}
            />
            <span className="font-medium text-[var(--text-secondary)]">{secondaryLabel}</span>
          </div>
        ) : null}

        <div className="flex items-center gap-1 text-[var(--text-muted)]">
          <MapPinIcon aria-hidden="true" className="h-3 w-3 text-[var(--accent-teal)]" />
          <span className="font-mono-num">{selectedIds.length} active</span>
        </div>
      </div>
    </div>
  );
}
