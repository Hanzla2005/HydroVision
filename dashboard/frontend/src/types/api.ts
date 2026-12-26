export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  tagline: string;
  environment: string;
  total_stations: number;
  pakistan_points: number;
  india_points: number;
  weather_points: number;
  total_hydro_rows: number;
  total_weather_rows: number;
  date_range: string;
  attached_models_count: number;
  google_maps_configured: boolean;
  timestamp: string;
}

export interface GeoJSONFeature {
  type: "Feature";
  properties: Record<string, any>;
  geometry: {
    type: string;
    coordinates: any;
  };
}

export interface GeoJSONFeatureCollection {
  type: "FeatureCollection";
  features: GeoJSONFeature[];
}

export interface AppSettings {
  theme: "dark" | "light";
  googleMapsApiKey: string;
  defaultMapView: "river" | "satellite" | "terrain" | "standard";
  apiBaseUrl: string;
}

export interface BasinStation {
  num: number;
  id: string;
  name: string;
  lat: number;
  lon: number;
  country: "India" | "Pakistan";
  category: "storage" | "pass_through";
  river: string;
  river_color: string;
  source_agency: string;
  data_period: string;
  short_role: string;
  plain_explanation: string;
  max_level_ft: number | null;
  max_level_m: number | null;
  has_upstream: boolean;
  has_downstream: boolean;
  flood_thresholds: {
    low: number;
    medium: number;
    high: number;
    very_high: number;
    exceptionally_high: number;
  } | null;
  water_level_status: "Available" | "Missing" | null;
  storage_bcm_status: "Available" | "Missing" | null;
  immediate_upstream_ids: string[];
  immediate_downstream_ids: string[];
  upstream_count: number;
  downstream_count: number;
  journey_summary: string;
}

export interface RiverFlowSegment {
  id: string;
  from_id: string;
  to_id: string;
  from_name: string;
  to_name: string;
  river: string;
  color: string;
  coordinates: Array<[number, number]>;
}

export interface FlyToRegion {
  id: string;
  label: string;
  bounds: [number, number, number, number];
}

export interface FloodStatusLegendItem {
  key: string;
  label: string;
  color: string;
  short: string;
}

export interface BasinNetworkResponse {
  network_name: string;
  summary: {
    total_points: number;
    pakistan_points: number;
    india_points: number;
    storage_total: number;
    storage_india: number;
    storage_pakistan: number;
    pass_through_total: number;
    edges_count: number;
    rivers_count: number;
    simple_overview: string;
  };
  bounds: [number, number, number, number];
  fly_to_regions: FlyToRegion[];
  flood_status_legend: FloodStatusLegendItem[];
  river_colors: Record<string, string>;
  stations: BasinStation[];
  segments: RiverFlowSegment[];
  basin_area_geojson: GeoJSONFeatureCollection;
}

export interface HistoricalSummaryResponse {
  total_stations: number;
  pakistan_ffc: { points: number; min_date: string; max_date: string; rows: number; source: string };
  india_cwc: { points: number; min_date: string; max_date: string; rows: number; source: string };
  weather: { points: number; min_date: string; max_date: string; rows: number; parameters: string[] };
  min_date: string;
  max_date: string;
  default_date: string;
  total_hydro_rows: number;
  total_weather_rows: number;
  notable_events: Array<{
    label: string;
    date: string;
    peak_station: string;
    peak_cusecs: number;
  }>;
}

export interface FfdDailyReading {
  date: string;
  inflow: number | null;
  outflow: number | null;
  discharge: number | null;
  level_ft: number | null;
  storage_maf: number | null;
}

export interface HistoricalStationSnapshot {
  storage_bcm?: number | null;
  bulletin_fallback?: boolean;
  weekly?: Array<{
    date: string;
    storage_pct: number | null;
    storage_bcm: number | null;
    level_m: number | null;
  }>;
  ffd_url?: string;
  daily?: FfdDailyReading[];
  daily_stale?: boolean;
  station_page_reading?: boolean;
  flow_kind?: "inflow" | "outflow" | "discharge";
  num: number;
  id: string;
  name: string;
  country: "India" | "Pakistan";
  river: string;
  category: "storage" | "pass_through";
  lat: number;
  lon: number;
  source_agency: string;
  ffd_station_name?: string | null;
  obs_time: string | null;
  us_cusecs: number | null;
  ds_cusecs: number | null;
  peak_cusecs: number | null;
  level_ft: number | null;
  level_m: number | null;
  max_level_ft: number | null;
  max_level_m: number | null;
  fill_pct: number | null;
  level_margin_m: number | null;
  flood_status: string;
  flood_status_color: string;
  next_24h_status: string;
  next_24h_color: string;
  trend?: "up" | "down" | "right" | null;
  trend_label?: string | null;
  stale?: boolean;
  map_badge_text: string;
  weather: {
    rain_mm: number | null;
    rain_7d_mm: number | null;
    t2m_c: number | null;
    rh2m_pct: number | null;
    temp_max_c?: number | null;
    temp_min_c?: number | null;
    wind_kmh?: number | null;
    weather_code?: number | null;
    weather_label?: string | null;
    observed_at?: string | null;
  };
}

export interface LiveRiverSummary {
  river: string;
  status: string;
  status_color: string;
  station: string;
  discharge_text: string;
  discharge_cusecs: number | null;
  trend: "up" | "down" | "right" | null;
  trend_label: string | null;
  forecast_label: string | null;
}

export interface HistoricalSnapshotResponse {
  mode?: "live" | "historical";
  source?: string;
  source_url?: string;
  data_provider_note?: string;
  weather_source?: string | null;
  weather_updated_pkt?: string | null;
  updated_pkt?: string;
  updated_iso?: string;
  fetched_at?: string;
  cached?: boolean;
  stale_cache_warning?: string;
  station_pages_loaded?: boolean;
  storage_warning?: string;
  headline?: string;
  national_status?: string;
  national_status_color?: string;
  rivers_summary?: LiveRiverSummary[];
  date: string;
  next_date: string;
  summary: {
    active_hydro_stations: number;
    active_pakistan_stations?: number;
    active_indian_reservoirs?: number;
    active_weather_stations?: number;
    total_stations: number;
    stations_in_flood: number;
    reservoirs_near_max: number;
    peak_discharge: {
      id: string;
      name: string;
      river: string;
      cusecs: number;
      status: string;
    } | null;
    wettest_station: {
      id: string;
      name: string;
      river: string;
      rain_mm: number;
      rain_7d_mm: number | null;
    } | null;
    wettest_7d_station?: {
      id: string;
      name: string;
      river: string;
      rain_mm: number | null;
      rain_7d_mm: number;
    } | null;
    warmest_station?: {
      id: string;
      name: string;
      river: string;
      t2m_c: number;
    } | null;
    coolest_station?: {
      id: string;
      name: string;
      river: string;
      t2m_c: number;
    } | null;
    basin_avg_temp_c: number | null;
    basin_avg_rh2m_pct: number | null;
    basin_avg_rain_mm: number | null;
    basin_avg_rain_7d_mm?: number | null;
    status_counts: Record<string, number>;
  };
  segment_statuses: Record<string, { status: string; color: string }>;
  stations: HistoricalStationSnapshot[];
}

export interface StationTimeseriesPoint {
  date: string;
  us_cusecs: number | null;
  ds_cusecs: number | null;
  level_ft: number | null;
  level_m: number | null;
  flood_status: string;
  flood_status_color: string;
  rain_mm: number | null;
  t2m_c: number | null;
  rh2m_pct: number | null;
}

export interface StationTimeseriesResponse {
  station: {
    num: number;
    id: string;
    name: string;
    country: string;
    river: string;
    category: "storage" | "pass_through";
    lat: number;
    lon: number;
    source_agency: string;
    max_level_ft: number | null;
    max_level_m: number | null;
    flood_thresholds: {
      low: number;
      medium: number;
      high: number;
      very_high: number;
      exceptionally_high: number;
    } | null;
  };
  start_date: string;
  end_date: string;
  effective_center_date?: string;
  records_count: number;
  all_time_stats: {
    total_days: number;
    first_date: string | null;
    last_date: string | null;
    max_discharge_cusecs: number | null;
    avg_discharge_cusecs: number | null;
    peak_discharge_date: string | null;
    min_level_m: number | null;
    max_level_m: number | null;
    min_level_ft: number | null;
    max_level_ft: number | null;
    max_daily_rain_mm: number | null;
    avg_temp_c: number | null;
    avg_humidity_pct: number | null;
  };
  series: StationTimeseriesPoint[];
}

export interface HistoricalPeaksResponse {
  stations: Array<{
    num: number;
    id: string;
    name: string;
    country: string;
    river: string;
    category: string;
    days_recorded: number;
    peak_cusecs: number | null;
    avg_cusecs: number | null;
    min_level_m: number | null;
    max_level_m: number | null;
    max_rain_mm: number | null;
    avg_t2m_c: number | null;
    avg_rh2m_pct: number | null;
  }>;
}

export interface StationTraceResponse {
  station_id: string;
  station_name: string;
  station_num: number;
  category: "storage" | "pass_through";
  country: string;
  river: string;
  upstream_ids: string[];
  downstream_ids: string[];
  upstream_segment_ids: string[];
  downstream_segment_ids: string[];
  downstream_chain: Array<{
    num: number;
    id: string;
    name: string;
    river: string;
    category: string;
    country: string;
  }>;
  upstream_sources: Array<{
    num: number;
    id: string;
    name: string;
    river: string;
    category: string;
    country: string;
  }>;
  journey_summary: string;
}

// ------------------------------------------------------------
// Real HydroVision Experiments 1, 2, 3 Types
// ------------------------------------------------------------

export interface ExperimentsOverviewResponse {
  repository: string;
  experiments: Array<{
    id: string;
    name: string;
    phase: string;
    records_count: number;
    models_count: number;
    headline: string;
  }>;
}

export interface Exp1Record {
  configuration: string;
  country: string;
  parameter: string;
  group_key: string;
  group_label: string;
  unit: string;
  model: string;
  split: string;
  horizon: number;
  mae: number | null;
  rmse: number | null;
  nmae_pct: number | null;
  kge: number | null;
  high_flow_mae: number | null;
  n: number | null;
  n_high: number | null;
  negative_predictions: number | null;
  stations: number | null;
}

export interface Exp1LearnedCell {
  configuration: string;
  country: string;
  parameter: string;
  model: string;
  train_used: number | null;
  validation_origins: number | null;
  test_origins: number | null;
  status: string | null;
  selected_parameters: string | null;
  validation_scaled_mae: number | null;
  seconds: number | null;
}

export interface Exp1Response {
  experiment_id: string;
  title: string;
  source_path: string;
  summary: {
    total_macro_records: number;
    total_grid_trials: number;
    completed_ml_dl_cells: number;
    total_test_comparisons: number;
    configurations: string[];
    models: string[];
    horizons: number[];
    groups: Array<[string, string, string, string]>;
    test_mae_win_counts: Record<string, number>;
    c1_day21_best: Exp1Record[];
    c4_vs_c1: {
      compared: number;
      high_tail_mae_improved: number;
      overall_mae_improved: number;
    };
    has_pdf_report: boolean;
  };
  config_descriptions: Record<string, string>;
  records: Exp1Record[];
  learned_cells: Exp1LearnedCell[];
}

export interface Exp2Record {
  configuration: string;
  station_raw: string;
  station_id: string | null;
  station_name: string;
  river: string;
  river_group: string;
  country: string;
  horizon: number;
  model: string;
  rmse: number | null;
  mae: number | null;
  nse: number | null;
  correlation: number | null;
  bias_pct: number | null;
}

export interface Exp2Response {
  experiment_id: string;
  title: string;
  source_path: string;
  summary: {
    total_records: number;
    total_cases: number;
    dl_beat_both_baselines: number;
    stations_count: number;
    configurations: string[];
    horizons: number[];
    models: string[];
    lowest_rmse_wins: Record<string, number>;
  };
  config_descriptions: Record<string, string>;
  horizon_gain_vs_seasonal: Array<{
    horizon: number;
    dl_beat_baselines: number;
    total_cases: number;
    LSTM: number | null;
    Attention: number | null;
    GRU: number | null;
  }>;
  river_gain_vs_seasonal: Array<{
    river_group: string;
    avg_rmse_gain_pct: number;
    cases: number;
  }>;
  model_averages: Array<{
    model: string;
    wins: number;
    avg_rmse: number | null;
    avg_mae: number | null;
    avg_nse: number | null;
    avg_correlation: number | null;
    avg_bias_pct: number | null;
  }>;
  slice_comparison: Array<{
    model: string;
    rmse: number | null;
    mae: number | null;
    nse: number | null;
    correlation: number | null;
    bias_pct: number | null;
  }>;
  records: Exp2Record[];
}

export interface Exp3Response {
  experiment_id: string;
  title: string;
  source_path: string;
  summary: {
    total_index_months: number;
    total_quality_log_entries: number;
    quality_status_counts: Record<string, number>;
    reservoirs_count: number;
    protocol_counts: {
      common_samples: number;
      train: number;
      validation: number;
      test: number;
    } | null;
    input_configurations: Record<string, string>;
    reproducibility_note: string;
  };
  selected_reservoir_id: string;
  reservoirs: Array<{
    station_id: string;
    site_key: string;
    name: string;
    country: string;
    river: string;
    max_level_m: number | null;
    total_months: number;
    s1_pass: number;
    s2_pass: number;
    paired_pass: number;
    paired_with_ground_truth: number;
  }>;
  reported_test_models: Array<{
    configuration: string;
    model: string;
    mae_m: number | null;
    rmse_m: number | null;
    r2: number | null;
    nrmse_pct: number | null;
    bias_m: number | null;
    skill: number | null;
  }>;
  hyperparameters: Array<Record<string, string>>;
  satellite_series: Array<{
    station_id: string;
    site_key: string;
    reservoir_name: string;
    month: string;
    s1_status: string;
    s2_status: string;
    s1_vv: number | null;
    s1_vh: number | null;
    s1_water_area_km2: number | null;
    s2_ndwi: number | null;
    s2_mndwi: number | null;
    s2_water_area_km2: number | null;
    observed_level_m: number | null;
    both_sensors_pass: boolean;
  }>;
}

// ------------------------------------------------------------
// Model Lab & Checkpoint Attachment Types
// ------------------------------------------------------------

export interface AttachedModelInfo {
  id: string;
  experiment: string;
  model_name: string;
  filename: string;
  format: string;
  size_kb: number;
  station_id: string;
  configuration: string;
  parameter: string;
  notes: string;
  uploaded_at: string;
  loadable: boolean;
  runtime_note: string;
}

export interface ModelRegistryResponse {
  attached_models: AttachedModelInfo[];
  runtime_capabilities: Record<string, boolean>;
}

export interface ModelGuideResponse {
  drop_in_directory: string;
  runtime_capabilities: Record<string, boolean>;
  hosting_note: string;
  experiments: Array<{
    id: string;
    name: string;
    folder: string;
    accepted_formats: string[];
    input_contract: string;
    output_contract: string;
    source_scripts: string;
  }>;
}

export interface HorizonPredictionRow {
  horizon: number;
  target_date: string;
  predicted: number;
  actual: number | null;
  error: number | null;
  abs_error: number | null;
}

export interface Exp1TestResponse {
  experiment: string;
  station: { id: string; name: string; river: string; country: string };
  parameter: string;
  unit: string;
  origin_date: string;
  origin_value: number;
  split_regime: string;
  train_cutoff: string;
  valid_history_days: number;
  predictions: Array<{
    model: string;
    source: string;
    mean_abs_error: number | null;
    horizons: HorizonPredictionRow[];
  }>;
  timeline: Array<{
    date: string;
    observed: number | null;
    phase: "history" | "future";
  }>;
  csv_benchmarks?: {
    source_file: string;
    group_label: string;
    unit: string;
    configurations: string[];
    config_descriptions: Record<string, string>;
    records: Exp1Record[];
    learned_cells: Exp1LearnedCell[];
  };
}

export interface Exp2TestResponse {
  experiment: string;
  station: { id: string; name: string; river: string; country: string };
  unit: string;
  origin_date: string;
  origin_rain_mm: number;
  train_cutoff: string;
  split_regime: string;
  input_window_7d: Array<{
    date: string;
    t2m: number | null;
    rh2m: number | null;
    rain_mm: number;
  }>;
  predictions: Array<{
    model: string;
    source: string;
    mean_abs_error: number | null;
    horizons: HorizonPredictionRow[];
  }>;
  csv_benchmarks?: {
    source_file: string;
    station_name: string;
    configurations: string[];
    config_descriptions: Record<string, string>;
    records: Exp2Record[];
  };
}

export interface Exp3TestResponse {
  experiment: string;
  reservoir: { id: string; name: string; country: string; river: string; max_level_m: number | null };
  month: string | null;
  train_cutoff_month: string;
  split_regime: string;
  available_months: string[];
  input_indices: Record<string, number>;
  predictions: Array<{
    model: string;
    source: string;
    predicted_level_m: number;
    actual_level_m: number | null;
    error_m: number | null;
    abs_error_m: number | null;
  }>;
  csv_benchmarks?: {
    source_file: string;
    protocol_counts: {
      common_samples: number;
      train: number;
      validation: number;
      test: number;
    } | null;
    reported_test_models: Array<{
      configuration: string;
      model: string;
      mae_m: number | null;
      rmse_m: number | null;
      r2: number | null;
      nrmse_pct: number | null;
      bias_m: number | null;
      skill: number | null;
    }>;
    reservoir_stats: {
      station_id: string;
      site_key: string;
      name: string;
      country: string;
      river: string;
      max_level_m: number | null;
      total_months: number;
      s1_pass: number;
      s2_pass: number;
      paired_pass: number;
      paired_with_ground_truth: number;
    } | null;
  };
}
