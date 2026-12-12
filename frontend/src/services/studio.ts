import { api } from "./api";
import type { RangeParams } from "./analytics";
import type {
  Backlog,
  Experiment,
  Feature,
  FeatureInput,
  Matrix,
  Releases,
  Roadmap,
  Story,
  StoryInput,
} from "../types/studio";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function fetchBacklog(workspaceId: number): Promise<Backlog> {
  return api.get<Backlog>(`${base(workspaceId)}/backlog`);
}

export function createFeature(workspaceId: number, input: FeatureInput): Promise<Feature> {
  return api.post<Feature>(`${base(workspaceId)}/backlog`, input);
}

export function addStory(
  workspaceId: number,
  featureId: number,
  input: StoryInput,
): Promise<Story> {
  return api.post<Story>(`${base(workspaceId)}/backlog/${featureId}/stories`, input);
}

export function updateStory(
  workspaceId: number,
  storyId: number,
  input: Partial<StoryInput>,
): Promise<Story> {
  return api.patch<Story>(`${base(workspaceId)}/stories/${storyId}`, input);
}

export function fetchRoadmap(workspaceId: number): Promise<Roadmap> {
  return api.get<Roadmap>(`${base(workspaceId)}/roadmap`);
}

export function fetchMatrix(workspaceId: number): Promise<Matrix> {
  return api.get<Matrix>(`${base(workspaceId)}/rice-matrix`);
}

export function fetchReleases(workspaceId: number, params: RangeParams = {}): Promise<Releases> {
  return api.get<Releases>(`${base(workspaceId)}/releases${suffix(params)}`);
}

export function fetchExperiments(workspaceId: number): Promise<Experiment[]> {
  return api
    .get<{ experiments: Experiment[] }>(`${base(workspaceId)}/experiments`)
    .then((data) => data.experiments);
}
