import axios from "axios";
import type {
  AttachedModelInfo,
  BasinNetworkResponse,
  Exp1Response,
  Exp1TestResponse,
  Exp2Response,
  Exp2TestResponse,
  Exp3Response,
  Exp3TestResponse,
  ExperimentsOverviewResponse,
  HealthResponse,
  HistoricalPeaksResponse,
  HistoricalSnapshotResponse,
  HistoricalSummaryResponse,
  ModelGuideResponse,
  ModelRegistryResponse,
  StationTimeseriesResponse,
  StationTraceResponse,
} from "@/types/api";

const DEFAULT_API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

let runtimeBaseUrl = DEFAULT_API_BASE;

export function setApiBaseUrl(url: string) {
  runtimeBaseUrl = url.trim().replace(/\/$/, "");
}

export function getApiBaseUrl(): string {
  return runtimeBaseUrl;
}

function client() {
  return axios.create({
    baseURL: runtimeBaseUrl,
    timeout: 60000,
  });
}

export const hydroApi = {
  async getHealth(): Promise<HealthResponse> {
    const { data } = await client().get<HealthResponse>("/api/health");
    return data;
  },

  async getNetwork(): Promise<BasinNetworkResponse> {
    const { data } = await client().get<BasinNetworkResponse>("/api/network");
    return data;
  },

  async getStationTrace(stationId: string): Promise<StationTraceResponse> {
    const { data } = await client().get<StationTraceResponse>(
      `/api/network/trace/${encodeURIComponent(stationId)}`
    );
    return data;
  },

  async getHistoricalSummary(): Promise<HistoricalSummaryResponse> {
    const { data } = await client().get<HistoricalSummaryResponse>("/api/historical/summary");
    return data;
  },

  async getHistoricalSnapshot(date: string): Promise<HistoricalSnapshotResponse> {
    const { data } = await client().get<HistoricalSnapshotResponse>("/api/historical/snapshot", {
      params: { date },
    });
    return data;
  },

  async getLivePakistan(refresh = false): Promise<HistoricalSnapshotResponse> {
    const { data } = await client().get<HistoricalSnapshotResponse>("/api/live/pakistan", {
      params: refresh ? { refresh: true } : undefined,
    });
    return data;
  },

  async getStationHistory(
    stationId: string,
    params: { date?: string; window_days?: number; start_date?: string; end_date?: string }
  ): Promise<StationTimeseriesResponse> {
    const { data } = await client().get<StationTimeseriesResponse>(
      `/api/historical/station/${encodeURIComponent(stationId)}`,
      { params }
    );
    return data;
  },

  async getHistoricalPeaks(): Promise<HistoricalPeaksResponse> {
    const { data } = await client().get<HistoricalPeaksResponse>("/api/historical/peaks");
    return data;
  },

  getHistoricalExportUrl(date: string, format: "csv" | "json"): string {
    return `${runtimeBaseUrl}/api/historical/export?date=${encodeURIComponent(date)}&format=${format}`;
  },

  // --- Real HydroVision Experiments 1, 2, 3 ---
  async getExperimentsOverview(): Promise<ExperimentsOverviewResponse> {
    const { data } = await client().get<ExperimentsOverviewResponse>("/api/experiments/overview");
    return data;
  },

  async getExp1(params?: {
    configuration?: string;
    country?: string;
    parameter?: string;
    split?: "test" | "validation" | "all";
    horizon?: number;
  }): Promise<Exp1Response> {
    const { data } = await client().get<Exp1Response>("/api/experiments/exp1", { params });
    return data;
  },

  getExp1ReportUrl(): string {
    return `${runtimeBaseUrl}/api/experiments/exp1/report.pdf`;
  },

  async getExp2(params?: {
    configuration?: string;
    horizon?: number;
    station_id?: string;
  }): Promise<Exp2Response> {
    const { data } = await client().get<Exp2Response>("/api/experiments/exp2", { params });
    return data;
  },

  async getExp3(reservoirId?: string): Promise<Exp3Response> {
    const { data } = await client().get<Exp3Response>("/api/experiments/exp3", {
      params: reservoirId ? { reservoir_id: reservoirId } : undefined,
    });
    return data;
  },

  // --- Model Lab & Checkpoint Attachment ---
  async getModelRegistry(): Promise<ModelRegistryResponse> {
    const { data } = await client().get<ModelRegistryResponse>("/api/models/registry");
    return data;
  },

  async getModelGuide(): Promise<ModelGuideResponse> {
    const { data } = await client().get<ModelGuideResponse>("/api/models/guide");
    return data;
  },

  async uploadModelCheckpoint(formData: FormData): Promise<AttachedModelInfo> {
    const { data } = await client().post<AttachedModelInfo>("/api/models/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },

  async deleteAttachedModel(id: string): Promise<{ deleted: boolean; id: string }> {
    const { data } = await client().delete<{ deleted: boolean; id: string }>(
      `/api/models/${encodeURIComponent(id)}`
    );
    return data;
  },

  async testExp1(body: {
    station_id: string;
    parameter: string;
    origin_date: string;
  }): Promise<Exp1TestResponse> {
    const { data } = await client().post<Exp1TestResponse>("/api/models/test/exp1", body);
    return data;
  },

  async testExp2(body: { station_id: string; origin_date: string }): Promise<Exp2TestResponse> {
    const { data } = await client().post<Exp2TestResponse>("/api/models/test/exp2", body);
    return data;
  },

  async testExp3(body: {
    reservoir_id: string;
    month?: string;
    custom_indices?: Record<string, number>;
  }): Promise<Exp3TestResponse> {
    const { data } = await client().post<Exp3TestResponse>("/api/models/test/exp3", body);
    return data;
  },
};

export const floodApi = hydroApi;
