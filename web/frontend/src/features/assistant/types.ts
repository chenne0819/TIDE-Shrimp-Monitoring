import type { components } from "@/lib/api-schema";

type Schemas = components["schemas"];

export type AssistantCapabilities = Schemas["AssistantCapabilities"];
export type AssistantConversation = Schemas["AssistantConversation"];
export type AssistantDetail = Schemas["AssistantDetail"];
export type AssistantMessage = Schemas["AssistantMessage"];
export type AssistantActivity = Schemas["AssistantActivity"];
export type AnalysisBoard = Schemas["AnalysisBoard"];
export type StatisticalResult = Schemas["StatisticalResult"];
export type StatisticalMethod = StatisticalResult["method"];

// Board fills in missing presentation fields on older charts before rendering.
export type AnalysisChart = Required<Schemas["AnalysisChart"]>;
export type ChartKind = AnalysisChart["type"];
