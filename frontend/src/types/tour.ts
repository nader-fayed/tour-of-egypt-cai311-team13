/**
 * Shared TypeScript domain models and REST API payloads for the Tour of Egypt UI.
 * Shapes match the FastAPI Pydantic v2 schemas in backend/app/schemas.py.
 */

export type SolverName =
  | "random"
  | "genetic_algorithm"
  | "simulated_annealing"
  | "hill_climbing"
  | "local_beam"
  | "nearest_neighbor";

export type ThemeMode = "dark" | "light";

export interface HealthResponse {
  status: string;
  governorate_count: number;
}

export interface Governorate {
  id: string;
  governorate: string;
  capital: string;
  region: string;
  latitude: number;
  longitude: number;
}

export interface GovernorateListResponse {
  governorates: Governorate[];
  count: number;
  source: string;
}

export interface ConvergencePoint {
  step: number;
  distance_km: number;
  progress_pct: number;
}

export interface TourSnapshot {
  step: number;
  distance_km: number;
  tour_ids: string[];
  note: string;
}

export interface TourLeg {
  index: number;
  from_id: string;
  to_id: string;
  from_capital: string;
  to_capital: string;
  distance_km: number;
}

export interface SolverParams {
  beam_width?: number | null;
  stochastic_beam?: boolean | null;
  restarts?: number | null;
  cooling_rate?: number | null;
  sa_steps?: number | null;
  population_size?: number | null;
  generations?: number | null;
  use_2opt_polish?: boolean | null;
}

export interface TourGenerateRequest {
  city_ids?: string[] | null;
  start_id?: string | null;
  count?: number;
  algorithm?: SolverName;
  seed?: number | null;
  params?: SolverParams | null;
}

export interface GeneratedTourItem {
  rank: number;
  algorithm: string;
  label: string;
  tour_ids: string[];
  distance_km: number;
  runtime_ms: number;
  gap_vs_best_pct: number;
}

export interface TourBatchStats {
  shortest_km: number;
  average_km: number;
  longest_km: number;
  total_time_ms: number;
  avg_time_ms: number;
}

export interface TourGenerateResponse {
  algorithm: string;
  start_id: string;
  selected_cities: Governorate[];
  tours: GeneratedTourItem[];
  best_tour: GeneratedTourItem;
  best_heuristic_tour: GeneratedTourItem;
  improvement_vs_random_pct: number;
  stats: TourBatchStats;
  convergence_history: ConvergencePoint[];
  playback_frames?: TourSnapshot[];
  best_tour_legs?: TourLeg[];
}

export interface CompareAlgorithmsRequest {
  city_ids?: string[] | null;
  start_id?: string | null;
  trials?: number;
  random_count?: number;
  seed?: number | null;
}

export interface RandomBaselineSummary {
  count: number;
  best_km: number;
  mean_km: number;
  worst_km: number;
}

export interface AlgorithmComparisonItem {
  rank: number;
  algorithm: string;
  label: string;
  tour_ids: string[];
  distance_km: number;
  mean_distance_km: number;
  worst_distance_km: number;
  runtime_ms: number;
  evaluations: number;
  improvement_vs_random_pct: number;
  convergence: ConvergencePoint[];
}

export interface CompareAlgorithmsResponse {
  start_id: string;
  trials: number;
  selected_cities: Governorate[];
  random_baseline: RandomBaselineSummary;
  results: AlgorithmComparisonItem[];
}

export interface CompareBruteForceRequest {
  city_ids?: string[] | null;
  start_id?: string | null;
  seed?: number | null;
}

export interface BruteForceOptimalTour {
  algorithm: string;
  label: string;
  tour_ids: string[];
  distance_km: number;
  runtime_ms: number;
  unique_cycles_evaluated: number;
}

export interface AStarExactSummary {
  algorithm: string;
  label: string;
  tour_ids: string[];
  distance_km: number;
  runtime_ms: number;
  nodes_expanded: number;
  peak_frontier: number;
  pruning_ratio_vs_brute_force: number;
}

export interface BruteForceSolverComparisonItem {
  algorithm: string;
  label: string;
  tour_ids: string[];
  distance_km: number;
  runtime_ms: number;
  evaluations: number;
  gap_km: number;
  optimality_gap_pct: number;
  is_optimal: boolean;
}

export interface CompareBruteForceResponse {
  start_id: string;
  city_count: number;
  unique_cycles_evaluated: number;
  optimal_tour: BruteForceOptimalTour;
  astar_exact?: AStarExactSummary;
  solvers: BruteForceSolverComparisonItem[];
  selected_cities: Governorate[];
}

export interface GeoJSONGeometry {
  type: "Polygon" | "MultiPolygon";
  coordinates: number[][][] | number[][][][];
}

export interface GeoJSONFeature {
  type: "Feature";
  properties: {
    shapeName?: string;
    shapeISO?: string;
    shapeID?: string;
    shapeGroup?: string;
    shapeType?: string;
    [key: string]: unknown;
  };
  geometry: GeoJSONGeometry;
}

export interface GeoJSONFeatureCollection {
  type: "FeatureCollection";
  crs?: {
    type: string;
    properties: { name: string };
  };
  features: GeoJSONFeature[];
}

export interface WorkspaceViewProps {
  governorates: Governorate[];
  selectedIds: string[];
  homeId: string;
  geoJson: GeoJSONFeatureCollection | null;
  theme: ThemeMode;
  onToggleCity: (id: string) => void;
  onSetHome: (id: string) => void;
  onSelectMany: (ids: string[]) => void;
}
